from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, LeaveRequest, RequestStatus, Student
from app.schemas.requests import DecisionRequest, LeaveCreateRequest
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services import request_workflow_service
from app.services.audit_service import log_action
from app.utils.enum_util import parse_enum_filter

router = APIRouter(prefix="/api/v1/leave", tags=["leave"])


def _to_dict(r: LeaveRequest) -> dict:
    return {
        "id": r.id, "student_pk": r.student_id, "register_number": r.student.register_number,
        "from_date": r.from_date.isoformat(),
        "to_date": r.to_date.isoformat(), "reason": r.reason, "destination": r.destination,
        "emergency_contact": r.emergency_contact, "status": r.status.value,
        "approved_by_admin_id": r.approved_by_admin_id, "approved_at": r.approved_at,
        "admin_remarks": r.admin_remarks, "created_at": r.created_at,
    }


@router.post("")
def create_leave(payload: LeaveCreateRequest, student: Student = Depends(get_current_student),
                  db: Session = Depends(get_db)):
    record = LeaveRequest(
        hostel_id=student.hostel_id, student_id=student.id, from_date=payload.from_date,
        to_date=payload.to_date, reason=payload.reason, destination=payload.destination,
        emergency_contact=payload.emergency_contact, status=RequestStatus.PENDING,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_dict(record)


@router.get("/me")
def my_leave_requests(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    records = db.query(LeaveRequest).filter(
        LeaveRequest.student_id == student.id, LeaveRequest.hostel_id == student.hostel_id,
    ).order_by(LeaveRequest.created_at.desc()).all()
    return [_to_dict(r) for r in records]


@router.post("/{leave_id}/cancel")
def cancel_leave(leave_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    record = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id, LeaveRequest.student_id == student.id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    updated = request_workflow_service.cancel(db, record)
    return _to_dict(updated)


@router.get("")
def list_leave_requests(status_filter: str | None = None, student_pk: int | None = None,
                         admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    query = db.query(LeaveRequest).filter(LeaveRequest.hostel_id == admin.hostel_id)
    parsed_status = parse_enum_filter(RequestStatus, status_filter)
    if parsed_status is not None:
        query = query.filter(LeaveRequest.status == parsed_status)
    if student_pk:
        query = query.filter(LeaveRequest.student_id == student_pk)
    return [_to_dict(r) for r in query.order_by(LeaveRequest.created_at.desc()).all()]


@router.post("/{leave_id}/approve")
def approve_leave(leave_id: int, payload: DecisionRequest, admin: Admin = Depends(get_current_admin),
                   db: Session = Depends(get_db)):
    record = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    require_hostel_match(record.hostel_id, admin.hostel_id)
    updated = request_workflow_service.approve(db, record, admin.id, payload.remarks)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="LEAVE_APPROVED", module="leave",
               target_type="leave_request", target_id=record.id)
    return _to_dict(updated)


@router.post("/{leave_id}/reject")
def reject_leave(leave_id: int, payload: DecisionRequest, admin: Admin = Depends(get_current_admin),
                  db: Session = Depends(get_db)):
    record = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    require_hostel_match(record.hostel_id, admin.hostel_id)
    updated = request_workflow_service.reject(db, record, admin.id, payload.remarks)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="LEAVE_REJECTED", module="leave",
               target_type="leave_request", target_id=record.id)
    return _to_dict(updated)
