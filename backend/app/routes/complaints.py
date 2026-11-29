from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Complaint, ComplaintCategory, ComplaintStatus, Student
from app.schemas.hostel_ops import (
    ComplaintCategoryCreateRequest, ComplaintCreateRequest, ComplaintStatusUpdateRequest,
)
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services import complaint_service
from app.services.audit_service import log_action
from app.utils.enum_util import parse_enum_filter

router = APIRouter(prefix="/api/v1/complaints", tags=["complaints"])


from app.utils.datetime_util import to_iso_utc


def _complaint_to_dict(c: Complaint) -> dict:
    room_num = c.room.room_number if c.room else (c.student.room.room_number if c.student and c.student.room else None)
    return {
        "id": c.id,
        "student_pk": c.student_id,
        "student_name": c.student.name if c.student else None,
        "register_number": c.student.register_number if c.student else None,
        "room_id": c.room_id,
        "room_number": room_num,
        "hostel_name": c.hostel.hostel_name if c.hostel else (c.student.hostel.hostel_name if c.student and c.student.hostel else None),
        "category_id": c.category_id,
        "category_name": c.category.name if c.category else None,
        "title": c.title,
        "description": c.description,
        "priority": c.priority,
        "status": c.status.value,
        "admin_response": c.admin_response,
        "assigned_to_admin_id": c.assigned_to_admin_id,
        "created_at": to_iso_utc(c.created_at),
        "resolved_at": to_iso_utc(c.resolved_at),
    }


@router.get("/categories")
def list_categories(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    cats = db.query(ComplaintCategory).filter(ComplaintCategory.hostel_id == admin.hostel_id).all()
    return [{"id": c.id, "name": c.name, "active": c.active} for c in cats]


@router.post("/categories")
def create_category(payload: ComplaintCategoryCreateRequest, admin: Admin = Depends(get_current_admin),
                     db: Session = Depends(get_db)):
    category = complaint_service.create_category(db, admin.hostel_id, payload.name)
    return {"id": category.id, "name": category.name}


@router.post("")
def create_complaint(payload: ComplaintCreateRequest, student: Student = Depends(get_current_student),
                      db: Session = Depends(get_db)):
    complaint = complaint_service.create_complaint(
        db, student, title=payload.title, description=payload.description,
        category_id=payload.category_id, priority=payload.priority,
    )
    return _complaint_to_dict(complaint)


@router.get("/me")
def my_complaints(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    complaints = db.query(Complaint).filter(
        Complaint.student_id == student.id, Complaint.hostel_id == student.hostel_id,
    ).order_by(Complaint.created_at.desc()).all()
    return [_complaint_to_dict(c) for c in complaints]


@router.get("")
def list_complaints(status_filter: str | None = None, student_pk: int | None = None,
                     admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    query = db.query(Complaint).filter(Complaint.hostel_id == admin.hostel_id)
    parsed_status = parse_enum_filter(ComplaintStatus, status_filter)
    if parsed_status is not None:
        query = query.filter(Complaint.status == parsed_status)
    if student_pk:
        query = query.filter(Complaint.student_id == student_pk)
    complaints = query.order_by(Complaint.created_at.desc()).all()
    return [_complaint_to_dict(c) for c in complaints]


@router.patch("/{complaint_id}")
def update_complaint_status(complaint_id: int, payload: ComplaintStatusUpdateRequest,
                             admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Complaint not found")
    require_hostel_match(complaint.hostel_id, admin.hostel_id)

    try:
        new_status = ComplaintStatus(payload.status)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "INVALID_STATUS", "message": f"Unknown status '{payload.status}'."})

    updated = complaint_service.change_status(
        db, complaint, new_status, admin_response=payload.admin_response,
        assigned_to_admin_id=payload.assigned_to_admin_id,
    )
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="COMPLAINT_STATUS_CHANGED", module="complaints",
               target_type="complaint", target_id=complaint.id, summary=new_status.value)
    return _complaint_to_dict(updated)
