"""
Room management business logic (master prompt sections 9-17).

occupied_count/available_count/status are computed live from
Student.room_id on every call - never cached columns - so they can never
drift from reality (section 64).

Concurrency (section 65): assignment is guarded by a per-room, per-process
lock (sufficient for a single-worker deployment and for this test suite's
concurrent-request simulation) PLUS a SELECT ... FOR UPDATE on PostgreSQL
in production (a no-op on SQLite, which is fine for local dev where true
concurrent writers are not expected). Either layer alone would be enough
for its respective environment; running both is a deliberate belt-and-
braces choice given how costly a silently over-filled room would be.
"""
import threading
from collections import defaultdict
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models import MaintenanceRequest, MaintenanceStatus, Room, RoomRequirement, RoomRequirementItem, RoomTransfer, Student

_UNRESOLVED_MAINT_STATUSES = (MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS)

_room_locks: dict = defaultdict(threading.Lock)
_room_locks_guard = threading.Lock()


def _lock_for(room_id: int) -> threading.Lock:
    with _room_locks_guard:
        return _room_locks[room_id]


def compute_status(room: Room, occupied_count: int) -> str:
    if room.staff_room:
        return "STAFF_ROOM"
    if occupied_count <= 0:
        return "AVAILABLE"
    if occupied_count < room.capacity:
        return "PARTIALLY_FILLED"
    return "FULL"


def occupied_count(db: Session, room: Room) -> int:
    return db.query(Student).filter(Student.room_id == room.id, Student.active == True).count()  # noqa: E712


def _room_maintenance_counts(db: Session, room: Room) -> tuple[int, int]:
    row = (
        db.query(
            func.count(MaintenanceRequest.id),
            func.coalesce(
                func.sum(case((func.lower(MaintenanceRequest.priority) == "urgent", 1), else_=0)),
                0,
            ),
        )
        .filter(
            MaintenanceRequest.hostel_id == room.hostel_id,
            MaintenanceRequest.room_id == room.id,
            MaintenanceRequest.status.in_(_UNRESOLVED_MAINT_STATUSES),
        )
        .first()
    )
    if not row:
        return 0, 0
    return int(row[0] or 0), int(row[1] or 0)


def room_to_dict(
    db: Session,
    room: Room,
    *,
    occupied: Optional[int] = None,
    pending_maint: Optional[int] = None,
    urgent_maint: Optional[int] = None,
) -> dict:
    occ = occupied if occupied is not None else occupied_count(db, room)
    if pending_maint is None or urgent_maint is None:
        p_cnt, u_cnt = _room_maintenance_counts(db, room)
    else:
        p_cnt, u_cnt = int(pending_maint), int(urgent_maint)
    available = max(room.capacity - occ, 0)
    return {
        "room_id": room.id,
        "room_number": room.room_number,
        "hostel_id": room.hostel_id,
        "floor": room.floor,
        "block": room.block,
        "room_type": room.room_type,
        "capacity": room.capacity,
        "occupied_count": occ,
        "available_count": available,
        "occupancy_percentage": round((occ / room.capacity) * 100, 1) if room.capacity else 0.0,
        "allocation_status": "DISABLED" if not room.allocation_enabled else "ENABLED",
        "active": room.active,
        "staff_room": room.staff_room,
        "allocation_enabled": room.allocation_enabled,
        "room_status": compute_status(room, occ),
        "pending_maintenance_count": p_cnt,
        "open_maintenance_count": p_cnt,
        "urgent_maintenance_count": u_cnt,
        "has_urgent_maintenance": u_cnt > 0,
        "created_at": room.created_at,
        "updated_at": room.updated_at,
    }


def list_rooms(db: Session, hostel_id: int, active_only: bool = False) -> list:
    """
    Return all rooms for this hostel with live occupancy and unresolved
    maintenance counts computed via grouped SQL aggregation (no N+1 queries).
    """
    query = db.query(Room).filter(Room.hostel_id == hostel_id)
    if active_only:
        query = query.filter(Room.active == True)  # noqa: E712
    rooms = query.order_by(Room.room_number).all()
    if not rooms:
        return []

    occ_rows = (
        db.query(Student.room_id, func.count(Student.id))
        .filter(
            Student.hostel_id == hostel_id,
            Student.active == True,  # noqa: E712
            Student.room_id.isnot(None),
        )
        .group_by(Student.room_id)
        .all()
    )
    occ_map = {int(rid): int(cnt) for rid, cnt in occ_rows if rid is not None}

    maint_rows = (
        db.query(
            MaintenanceRequest.room_id,
            func.count(MaintenanceRequest.id),
            func.coalesce(
                func.sum(case((func.lower(MaintenanceRequest.priority) == "urgent", 1), else_=0)),
                0,
            ),
        )
        .filter(
            MaintenanceRequest.hostel_id == hostel_id,
            MaintenanceRequest.status.in_(_UNRESOLVED_MAINT_STATUSES),
        )
        .group_by(MaintenanceRequest.room_id)
        .all()
    )
    maint_map = {
        int(rid): (int(total_cnt or 0), int(urg_cnt or 0))
        for rid, total_cnt, urg_cnt in maint_rows
        if rid is not None
    }

    return [
        room_to_dict(
            db,
            r,
            occupied=occ_map.get(r.id, 0),
            pending_maint=maint_map.get(r.id, (0, 0))[0],
            urgent_maint=maint_map.get(r.id, (0, 0))[1],
        )
        for r in rooms
    ]


def get_room_or_404(db: Session, hostel_id: int, room_id: int) -> Room:
    room = db.query(Room).filter(Room.id == room_id, Room.hostel_id == hostel_id).first()
    if not room:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                             {"code": "ROOM_NOT_FOUND", "message": f"Room {room_id} not found."})
    return room


def create_room(db: Session, hostel_id: int, *, room_number: str, floor: Optional[str] = None,
                 block: Optional[str] = None, room_type: Optional[str] = None, capacity: int = 6,
                 staff_room: bool = False, allocation_enabled: Optional[bool] = None,
                 remarks: Optional[str] = None) -> Room:
    existing = db.query(Room).filter(Room.hostel_id == hostel_id, Room.room_number == room_number).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             {"code": "ROOM_ALREADY_EXISTS", "message": f"Room {room_number} already exists."})

    room = Room(
        hostel_id=hostel_id, room_number=room_number, floor=floor, block=block,
        room_type=room_type, capacity=capacity, staff_room=staff_room,
        allocation_enabled=(not staff_room) if allocation_enabled is None else allocation_enabled,
        active=True, remarks=remarks,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


def update_room(db: Session, room: Room, **fields) -> Room:
    if "room_number" in fields and fields["room_number"]:
        new_rn = fields["room_number"].strip()
        if new_rn != room.room_number:
            existing = db.query(Room).filter(
                Room.hostel_id == room.hostel_id, Room.room_number == new_rn, Room.id != room.id
            ).first()
            if existing:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                     {"code": "ROOM_ALREADY_EXISTS", "message": f"Room {new_rn} already exists."})
            room.room_number = new_rn

    editable = {"floor", "block", "room_type", "capacity", "staff_room",
                "allocation_enabled", "active", "remarks"}
    for key, value in fields.items():
        if key in editable and value is not None:
            setattr(room, key, value)
    db.commit()
    db.refresh(room)
    return room


def delete_room(db: Session, room: Room) -> dict:
    """Safe room deletion:
    - 400 error if occupied.
    - Soft deactivate (active=False, allocation_enabled=False) if historical records exist.
    - Permanent deletion only if completely unused.
    """
    occ = occupied_count(db, room)
    if occ > 0:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"code": "ROOM_OCCUPIED",
             "message": f"Cannot delete room {room.room_number} because it currently has {occ} occupant(s). Please transfer or unassign them first."}
        )

    has_transfers = db.query(RoomTransfer).filter(
        (RoomTransfer.from_room_id == room.id) | (RoomTransfer.to_room_id == room.id)
    ).first() is not None
    has_maintenance = db.query(MaintenanceRequest).filter(MaintenanceRequest.room_id == room.id).first() is not None
    has_student_history = db.query(Student).filter(Student.room_id == room.id).first() is not None

    if has_transfers or has_maintenance or has_student_history:
        room.active = False
        room.allocation_enabled = False
        db.commit()
        db.refresh(room)
        return {
            "action": "deactivated",
            "message": f"Room {room.room_number} has historical records and was deactivated instead of deleted.",
            "room_id": room.id,
        }
    else:
        db.query(RoomRequirementItem).filter(RoomRequirementItem.room_id == room.id).delete()
        db.delete(room)
        db.commit()
        return {
            "action": "deleted",
            "message": f"Room {room.room_number} was permanently deleted.",
            "room_id": room.id,
        }



def room_details(db: Session, room: Room) -> dict:
    """Section 14: room info + occupants + inventory + everything a future
    'View Details' screen needs, in one call."""
    base = room_to_dict(db, room)

    occupants = db.query(Student).filter(Student.room_id == room.id, Student.active == True).all()  # noqa: E712
    base["occupants"] = [
        {"student_pk": s.id, "register_number": s.register_number, "name": s.name} for s in occupants
    ]

    items = (
        db.query(RoomRequirementItem)
        .filter(RoomRequirementItem.room_id == room.id)
        .join(RoomRequirement)
        .all()
    )
    base["inventory"] = [
        {"requirement": it.requirement.name, "quantity": it.quantity,
         "condition": it.condition, "remarks": it.remarks}
        for it in items
    ]

    transfers = (
        db.query(RoomTransfer)
        .filter((RoomTransfer.to_room_id == room.id) | (RoomTransfer.from_room_id == room.id))
        .order_by(RoomTransfer.created_at.desc())
        .all()
    )
    transfer_student_ids = {t.student_id for t in transfers}
    register_numbers = {
        s.id: s.register_number
        for s in db.query(Student).filter(Student.id.in_(transfer_student_ids)).all()
    } if transfer_student_ids else {}
    base["transfer_history"] = [
        {"student_pk": t.student_id, "register_number": register_numbers.get(t.student_id),
         "from_room_id": t.from_room_id, "to_room_id": t.to_room_id,
         "reason": t.reason, "at": t.created_at}
        for t in transfers
    ]
    maintenance_records = (
        db.query(MaintenanceRequest)
        .filter(MaintenanceRequest.room_id == room.id, MaintenanceRequest.hostel_id == room.hostel_id)
        .order_by(MaintenanceRequest.created_at.desc())
        .all()
    )
    base["maintenance_requests"] = [
        {"id": m.id, "issue": m.issue, "priority": m.priority,
         "status": m.status.value, "assigned_to": m.assigned_to,
         "cost": m.cost, "remarks": m.remarks, "created_at": m.created_at}
        for m in maintenance_records
    ]
    unresolved = [m for m in maintenance_records if m.status in _UNRESOLVED_MAINT_STATUSES]
    urgent_open = sum(1 for m in unresolved if (m.priority or "").strip().lower() == "urgent")
    base["open_maintenance_count"] = len(unresolved)
    base["pending_maintenance_count"] = len(unresolved)
    base["urgent_maintenance_count"] = urgent_open
    base["has_urgent_maintenance"] = urgent_open > 0

    return base


def assign_student_to_room(db: Session, student: Student, room: Room) -> None:
    """Section 15. Raises HTTPException with a clear error code on any
    validation failure; never silently exceeds capacity."""
    if room.hostel_id != student.hostel_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "HOSTEL_MISMATCH", "message": "Room and student belong to different hostels."})
    if not room.active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "ROOM_INACTIVE", "message": f"Room {room.room_number} is inactive."})
    if room.staff_room or not room.allocation_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "ALLOCATION_DISABLED",
                              "message": f"Room {room.room_number} is not available for student allocation."})

    lock = _lock_for(room.id)
    with lock:
        # On PostgreSQL, acquire a row-level lock on the room so multi-worker
        # deployments also serialize capacity checks (no-op on SQLite).
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.query(Room).filter(Room.id == room.id).with_for_update().first()

        # Re-check capacity while holding the lock - this is what actually
        # stops two near-simultaneous assignments from both succeeding.
        current = occupied_count(db, room)
        if current >= room.capacity:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                 {"code": "ROOM_FULL",
                                  "message": f"Room {room.room_number} has no available capacity."})
        student.room_id = room.id
        db.commit()


def transfer_student(db: Session, student: Student, destination_room: Room,
                      admin_id: Optional[int] = None, reason: Optional[str] = None) -> RoomTransfer:
    """Section 16 - never deletes prior room history."""
    from_room_id = student.room_id
    assign_student_to_room(db, student, destination_room)  # validates + updates student.room_id

    transfer = RoomTransfer(
        hostel_id=student.hostel_id, student_id=student.id,
        from_room_id=from_room_id, to_room_id=destination_room.id,
        transferred_by_admin_id=admin_id, reason=reason,
    )
    db.add(transfer)
    db.commit()
    db.refresh(transfer)
    return transfer
