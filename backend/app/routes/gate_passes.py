from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, GatePass, RequestStatus, Student
from app.schemas.requests import DecisionRequest, GatePassCreateRequest
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services import request_workflow_service
from app.services.audit_service import log_action
from app.utils.enum_util import parse_enum_filter

router = APIRouter(prefix="/api/v1/gate-passes", tags=["gate-passes"])


def _to_dict(g: GatePass) -> dict:
    return {
        "id": g.id, "student_pk": g.student_id, "register_number": g.student.register_number,
        "reason": g.reason,
        "departure_time": g.departure_time, "expected_return_time": g.expected_return_time,
        "destination": g.destination, "emergency_contact": g.emergency_contact,
        "status": g.status.value, "approved_by_admin_id": g.approved_by_admin_id,
        "approved_at": g.approved_at, "created_at": g.created_at,
    }


@router.post("")
def create_gate_pass(payload: GatePassCreateRequest, student: Student = Depends(get_current_student),
                      db: Session = Depends(get_db)):
    record = GatePass(
        hostel_id=student.hostel_id, student_id=student.id, reason=payload.reason,
        departure_time=payload.departure_time, expected_return_time=payload.expected_return_time,
        destination=payload.destination, emergency_contact=payload.emergency_contact,
        status=RequestStatus.PENDING,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_dict(record)


@router.get("/me")
def my_gate_passes(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    records = db.query(GatePass).filter(
        GatePass.student_id == student.id, GatePass.hostel_id == student.hostel_id,
    ).order_by(GatePass.created_at.desc()).all()
    return [_to_dict(r) for r in records]


@router.post("/{gate_pass_id}/cancel")
def cancel_gate_pass(gate_pass_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    record = db.query(GatePass).filter(GatePass.id == gate_pass_id, GatePass.student_id == student.id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gate pass not found")
    updated = request_workflow_service.cancel(db, record)
    return _to_dict(updated)


@router.get("")
def list_gate_passes(status_filter: str | None = None, student_pk: int | None = None,
                      admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    query = db.query(GatePass).filter(GatePass.hostel_id == admin.hostel_id)
    parsed_status = parse_enum_filter(RequestStatus, status_filter)
    if parsed_status is not None:
        query = query.filter(GatePass.status == parsed_status)
    if student_pk:
        query = query.filter(GatePass.student_id == student_pk)
    return [_to_dict(r) for r in query.order_by(GatePass.created_at.desc()).all()]


@router.post("/{gate_pass_id}/approve")
def approve_gate_pass(gate_pass_id: int, payload: DecisionRequest, admin: Admin = Depends(get_current_admin),
                       db: Session = Depends(get_db)):
    record = db.query(GatePass).filter(GatePass.id == gate_pass_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gate pass not found")
    require_hostel_match(record.hostel_id, admin.hostel_id)
    updated = request_workflow_service.approve(db, record, admin.id, payload.remarks)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="GATE_PASS_APPROVED", module="gate-passes",
               target_type="gate_pass", target_id=record.id)
    return _to_dict(updated)


@router.post("/{gate_pass_id}/reject")
def reject_gate_pass(gate_pass_id: int, payload: DecisionRequest, admin: Admin = Depends(get_current_admin),
                      db: Session = Depends(get_db)):
    record = db.query(GatePass).filter(GatePass.id == gate_pass_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gate pass not found")
    require_hostel_match(record.hostel_id, admin.hostel_id)
    updated = request_workflow_service.reject(db, record, admin.id, payload.remarks)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="GATE_PASS_REJECTED", module="gate-passes",
               target_type="gate_pass", target_id=record.id)
    return _to_dict(updated)
