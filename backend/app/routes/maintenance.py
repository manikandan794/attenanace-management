from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, MaintenanceRequest, MaintenanceStatus, Room, RoomRequirement, RoomRequirementItem, Student
from app.schemas.hostel_ops import (
    MaintenanceCreateRequest, MaintenanceUpdateRequest,
    StudentMaintenanceCreateRequest, RoomAssetSetRequest,
)
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services import room_inventory_service, room_service
from app.services.audit_service import log_action
from app.utils.enum_util import parse_enum_filter

router = APIRouter(prefix="/api/v1/maintenance", tags=["maintenance"])

_STATUS_LABELS = {
    MaintenanceStatus.OPEN: "Received",
    MaintenanceStatus.IN_PROGRESS: "Ongoing",
    MaintenanceStatus.RESOLVED: "Resolved",
    MaintenanceStatus.CLOSED: "Resolved",
}

_STATUS_ALIASES = {
    "OPEN": MaintenanceStatus.OPEN,
    "RECEIVED": MaintenanceStatus.OPEN,
    "IN_PROGRESS": MaintenanceStatus.IN_PROGRESS,
    "IN PROGRESS": MaintenanceStatus.IN_PROGRESS,
    "ONGOING": MaintenanceStatus.IN_PROGRESS,
    "RESOLVED": MaintenanceStatus.RESOLVED,
    "CLOSED": MaintenanceStatus.CLOSED,
}


def _parse_maintenance_status(raw_status: str) -> MaintenanceStatus:
    normalized = (raw_status or "").strip().upper()
    if normalized in _STATUS_ALIASES:
        return _STATUS_ALIASES[normalized]
    return MaintenanceStatus(raw_status)


def _to_dict(m: MaintenanceRequest) -> dict:
    return {
        "id": m.id,
        "room_id": m.room_id,
        "room_number": m.room.room_number if m.room else None,
        "student_id": m.student_id,
        "student_name": m.student.name if m.student else None,
        "register_number": m.student.register_number if m.student else None,
        "hostel_name": m.hostel.hostel_name if m.hostel else None,
        "requirement_item_id": m.requirement_item_id,
        "item_name": m.requirement_item.requirement.name if m.requirement_item and m.requirement_item.requirement else None,
        "asset_name": m.asset_name or (m.requirement_item.requirement.name if m.requirement_item and m.requirement_item.requirement else None),
        "complaint_id": m.complaint_id,
        "issue": m.issue,
        "priority": m.priority,
        "status": m.status.value,
        "status_label": _STATUS_LABELS.get(m.status, m.status.value),
        "assigned_to": m.assigned_to,
        "cost": m.cost,
        "remarks": m.remarks,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "resolved_at": m.resolved_at.isoformat() if m.resolved_at else None,
    }


# ==========================================
# STUDENT ENDPOINTS
# ==========================================

@router.get("/my-room")
def get_my_room_maintenance_info(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Returns student's assigned room and its registered maintenance assets/inventory."""
    if not student.room_id:
        return {"assigned": False, "message": "Not yet assigned to a room."}

    room = db.query(Room).filter(Room.id == student.room_id).first()
    if not room:
        return {"assigned": False, "message": "Assigned room could not be found."}

    items = (
        db.query(RoomRequirementItem)
        .filter(RoomRequirementItem.room_id == room.id)
        .join(RoomRequirement)
        .filter(RoomRequirement.active == True)
        .all()
    )

    assets = []
    for it in items:
        qty = max(it.quantity, 1)
        units = [f"{it.requirement.name} {i+1}" for i in range(qty)] if qty > 1 else [it.requirement.name]
        assets.append({
            "id": it.id,
            "requirement_id": it.requirement_id,
            "name": it.requirement.name,
            "category": it.requirement.category or "General",
            "quantity": it.quantity,
            "condition": it.condition,
            "remarks": it.remarks,
            "units": units,
        })

    return {
        "assigned": True,
        "room_id": room.id,
        "room_number": room.room_number,
        "floor": room.floor,
        "block": room.block,
        "assets": assets,
    }


@router.post("/student")
def student_create_maintenance(
    payload: StudentMaintenanceCreateRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Student submits a maintenance request for an item in their own room."""
    if not student.room_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"code": "NO_ROOM_ASSIGNED", "message": "You must be assigned to a room to submit maintenance requests."}
        )

    record = MaintenanceRequest(
        hostel_id=student.hostel_id,
        room_id=student.room_id,
        student_id=student.id,
        asset_name=payload.asset_name,
        requirement_item_id=payload.requirement_item_id,
        issue=payload.issue,
        priority=payload.priority,
        status=MaintenanceStatus.OPEN,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log_action(
        db, hostel_id=student.hostel_id, actor_type="STUDENT", actor_id=student.id,
        actor_label=student.register_number, action="STUDENT_MAINTENANCE_CREATED", module="maintenance",
        target_type="room", target_id=student.room_id, summary=f"{payload.asset_name}: {payload.issue[:60]}"
    )
    return _to_dict(record)


@router.get("/my-requests")
def get_my_maintenance_requests(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Returns all maintenance requests submitted by the logged-in student."""
    items = (
        db.query(MaintenanceRequest)
        .filter(MaintenanceRequest.student_id == student.id, MaintenanceRequest.hostel_id == student.hostel_id)
        .order_by(MaintenanceRequest.created_at.desc())
        .all()
    )
    return [_to_dict(m) for m in items]


# ==========================================
# ADMIN ENDPOINTS
# ==========================================

@router.get("/rooms")
def list_maintenance_rooms(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """
    Returns rooms for Admin Maintenance page using the same room cards
    layout as Admin -> Rooms, enriched with open maintenance counts and asset counts.
    """
    rooms = room_service.list_rooms(db, admin.hostel_id)
    room_ids = [r["room_id"] for r in rooms]

    # Open maintenance counts per room
    open_requests = (
        db.query(MaintenanceRequest.room_id)
        .filter(
            MaintenanceRequest.hostel_id == admin.hostel_id,
            MaintenanceRequest.room_id.in_(room_ids),
            MaintenanceRequest.status.in_([MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS]),
        )
        .all()
    )
    open_counts: dict[int, int] = {}
    for (rid,) in open_requests:
        open_counts[rid] = open_counts.get(rid, 0) + 1

    # Total maintenance counts per room
    total_requests = (
        db.query(MaintenanceRequest.room_id)
        .filter(
            MaintenanceRequest.hostel_id == admin.hostel_id,
            MaintenanceRequest.room_id.in_(room_ids),
        )
        .all()
    )
    total_counts: dict[int, int] = {}
    for (rid,) in total_requests:
        total_counts[rid] = total_counts.get(rid, 0) + 1

    # Asset counts per room
    items = (
        db.query(RoomRequirementItem.room_id)
        .filter(RoomRequirementItem.room_id.in_(room_ids))
        .all()
    )
    asset_counts: dict[int, int] = {}
    for (rid,) in items:
        asset_counts[rid] = asset_counts.get(rid, 0) + 1

    result = []
    for r in rooms:
        rid = r["room_id"]
        result.append({
            **r,
            "open_maintenance_count": open_counts.get(rid, 0),
            "total_maintenance_count": total_counts.get(rid, 0),
            "asset_count": asset_counts.get(rid, 0),
        })
    return result


@router.get("/rooms/{room_id}")
def get_room_maintenance_overview(room_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """
    Detailed room view for Admin:
    - Room metadata
    - Room assets/inventory (Fan, Light, Switch, etc. with quantity and status)
    - Maintenance requests filed for this room (with student details and status)
    """
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)

    items = (
        db.query(RoomRequirementItem)
        .filter(RoomRequirementItem.room_id == room.id)
        .join(RoomRequirement)
        .all()
    )

    assets = []
    for it in items:
        qty = max(it.quantity, 1)
        units = [f"{it.requirement.name} {i+1}" for i in range(qty)] if qty > 1 else [it.requirement.name]
        assets.append({
            "id": it.id,
            "requirement_id": it.requirement_id,
            "name": it.requirement.name,
            "category": it.requirement.category or "General",
            "quantity": it.quantity,
            "condition": it.condition,
            "remarks": it.remarks,
            "units": units,
        })

    requests = (
        db.query(MaintenanceRequest)
        .filter(MaintenanceRequest.room_id == room.id, MaintenanceRequest.hostel_id == admin.hostel_id)
        .order_by(MaintenanceRequest.created_at.desc())
        .all()
    )

    open_count = sum(
        1 for m in requests if m.status in (MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS)
    )

    return {
        "room": room_service.room_to_dict(db, room),
        "open_maintenance_count": open_count,
        "assets": assets,
        "requests": [_to_dict(m) for m in requests],
    }


@router.post("/rooms/{room_id}/assets")
def set_room_asset(
    room_id: int,
    payload: RoomAssetSetRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Allows Admin to add or update an asset in a specific room."""
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)

    requirement = None
    if payload.requirement_id:
        requirement = db.query(RoomRequirement).filter(
            RoomRequirement.id == payload.requirement_id,
            RoomRequirement.hostel_id == admin.hostel_id,
        ).first()

    if not requirement and payload.name:
        # Find or create requirement by name
        requirement = db.query(RoomRequirement).filter(
            RoomRequirement.hostel_id == admin.hostel_id,
            RoomRequirement.name == payload.name.strip(),
        ).first()
        if not requirement:
            requirement = room_inventory_service.create_requirement(
                db, admin.hostel_id, name=payload.name.strip(),
                category=payload.category, default_quantity=payload.quantity
            )

    if not requirement:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset name or valid requirement_id must be provided.")

    item = room_inventory_service.set_room_item(
        db, room, requirement, quantity=payload.quantity, condition=payload.condition, remarks=payload.remarks,
    )
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="ROOM_MAINTENANCE_ASSET_UPDATED", module="maintenance",
        target_type="room", target_id=room.id, summary=f"{requirement.name} x {payload.quantity} ({payload.condition})"
    )
    return {
        "id": item.id,
        "requirement_id": requirement.id,
        "name": requirement.name,
        "category": requirement.category,
        "quantity": item.quantity,
        "condition": item.condition,
        "remarks": item.remarks,
    }


@router.delete("/rooms/{room_id}/assets/{requirement_id}")
def delete_room_asset(
    room_id: int,
    requirement_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin removes an asset from a room."""
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    requirement = db.query(RoomRequirement).filter(
        RoomRequirement.id == requirement_id,
        RoomRequirement.hostel_id == admin.hostel_id,
    ).first()
    if not requirement:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Asset requirement not found")

    room_inventory_service.delete_room_item(db, room, requirement)
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="ROOM_MAINTENANCE_ASSET_DELETED", module="maintenance",
        target_type="room", target_id=room.id, summary=requirement.name
    )
    return {"success": True}


@router.get("")
def list_maintenance(
    room_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(MaintenanceRequest).filter(
        MaintenanceRequest.hostel_id == admin.hostel_id,
    )
    if room_id is not None:
        query = query.filter(MaintenanceRequest.room_id == room_id)
    normalized_filter = status_filter.strip().upper() if status_filter else status_filter
    if normalized_filter in _STATUS_ALIASES:
        parsed_status = _STATUS_ALIASES[normalized_filter]
    else:
        parsed_status = parse_enum_filter(MaintenanceStatus, status_filter, allow_all=True)
    if parsed_status is not None:
        query = query.filter(MaintenanceRequest.status == parsed_status)

    items = query.order_by(MaintenanceRequest.created_at.desc()).all()
    return [_to_dict(m) for m in items]


@router.post("")
def create_maintenance(payload: MaintenanceCreateRequest, admin: Admin = Depends(get_current_admin),
                        db: Session = Depends(get_db)):
    room_service.get_room_or_404(db, admin.hostel_id, payload.room_id)  # validates hostel ownership
    record = MaintenanceRequest(
        hostel_id=admin.hostel_id, room_id=payload.room_id, issue=payload.issue,
        priority=payload.priority, requirement_item_id=payload.requirement_item_id,
        asset_name=payload.asset_name,
        complaint_id=payload.complaint_id, assigned_to=payload.assigned_to,
        status=MaintenanceStatus.OPEN,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="MAINTENANCE_CREATED", module="maintenance",
               target_type="room", target_id=payload.room_id)
    return _to_dict(record)


@router.patch("/{maintenance_id}")
def update_maintenance(maintenance_id: int, payload: MaintenanceUpdateRequest,
                        admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    record = db.query(MaintenanceRequest).filter(MaintenanceRequest.id == maintenance_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Maintenance request not found")
    require_hostel_match(record.hostel_id, admin.hostel_id)

    if payload.status is not None:
        try:
            new_status = _parse_maintenance_status(payload.status)
        except ValueError:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                 {"code": "INVALID_STATUS", "message": f"Unknown status '{payload.status}'."})
        record.status = new_status
        if new_status in (MaintenanceStatus.RESOLVED, MaintenanceStatus.CLOSED):
            record.resolved_at = datetime.utcnow()
        else:
            record.resolved_at = None

    for field in ("assigned_to", "cost", "remarks"):
        value = getattr(payload, field)
        if value is not None:
            setattr(record, field, value)

    db.commit()
    db.refresh(record)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="MAINTENANCE_UPDATED", module="maintenance",
               target_type="maintenance", target_id=record.id)
    return _to_dict(record)
