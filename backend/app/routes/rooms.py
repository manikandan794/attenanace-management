from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Student
from app.schemas.room import RoomAssignRequest, RoomCreateRequest, RoomTransferRequest, RoomUpdateRequest
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services import room_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/rooms", tags=["rooms"])


def _get_student_or_404(db: Session, admin: Admin, student_pk: int) -> Student:
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)
    return student


@router.get("")
def list_rooms(active_only: bool = False, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    return room_service.list_rooms(db, admin.hostel_id, active_only=active_only)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_room(payload: RoomCreateRequest, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    room = room_service.create_room(db, admin.hostel_id, **payload.model_dump())
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ROOM_CREATED", module="rooms",
               target_type="room", target_id=room.id, summary=room.room_number)
    return room_service.room_to_dict(db, room)


@router.get("/{room_id}")
def get_room_details(room_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    return room_service.room_details(db, room)


@router.patch("/{room_id}")
def update_room(room_id: int, payload: RoomUpdateRequest, admin: Admin = Depends(get_current_admin),
                 db: Session = Depends(get_db)):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    updated = room_service.update_room(db, room, **payload.model_dump(exclude_unset=True))
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ROOM_UPDATED", module="rooms",
               target_type="room", target_id=room.id)
    return room_service.room_to_dict(db, updated)


@router.delete("/{room_id}")
def delete_room(room_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    result = room_service.delete_room(db, room)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ROOM_DELETED", module="rooms",
               target_type="room", target_id=room_id, summary=result["message"])
    return result



@router.post("/assign")
def assign_room(payload: RoomAssignRequest, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    student = _get_student_or_404(db, admin, payload.student_pk)
    room = room_service.get_room_or_404(db, admin.hostel_id, payload.room_id)
    room_service.assign_student_to_room(db, student, room)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ROOM_ASSIGNED", module="rooms",
               target_type="student", target_id=student.id, summary=f"-> room {room.room_number}")
    return {"success": True, "student_pk": student.id, "room_id": room.id}


@router.post("/transfer")
def transfer_room(payload: RoomTransferRequest, admin: Admin = Depends(get_current_admin),
                   db: Session = Depends(get_db)):
    student = _get_student_or_404(db, admin, payload.student_pk)
    destination = room_service.get_room_or_404(db, admin.hostel_id, payload.destination_room_id)
    transfer = room_service.transfer_student(db, student, destination, admin_id=admin.id, reason=payload.reason)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ROOM_TRANSFERRED", module="rooms",
               target_type="student", target_id=student.id,
               summary=f"{transfer.from_room_id} -> {transfer.to_room_id}")
    return {"success": True, "transfer_id": transfer.id}


@router.get("/me/current")
def my_room(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Section 37 - student's own room info, never another student's."""
    if not student.room_id:
        return {"assigned": False}
    room = db.query(room_service.Room).filter(room_service.Room.id == student.room_id).first()
    return {"assigned": True, **room_service.room_to_dict(db, room)}
