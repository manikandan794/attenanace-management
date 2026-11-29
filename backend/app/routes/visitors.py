from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Student, Visitor
from app.schemas.requests import VisitorCreateRequest, VisitorExitRequest
from app.security.deps import get_current_admin, require_hostel_match
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/visitors", tags=["visitors"])


def _to_dict(v: Visitor) -> dict:
    return {
        "id": v.id, "visitor_name": v.visitor_name, "phone": v.phone,
        "student_pk": v.student_id, "register_number": v.student.register_number,
        "purpose": v.purpose, "id_reference": v.id_reference,
        "entry_time": v.entry_time, "exit_time": v.exit_time, "remarks": v.remarks,
    }


@router.post("")
def record_visitor(payload: VisitorCreateRequest, admin: Admin = Depends(get_current_admin),
                    db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == payload.student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    visitor = Visitor(
        hostel_id=admin.hostel_id, visitor_name=payload.visitor_name, phone=payload.phone,
        student_id=student.id, purpose=payload.purpose, id_reference=payload.id_reference,
        remarks=payload.remarks, recorded_by_admin_id=admin.id, entry_time=datetime.utcnow(),
    )
    db.add(visitor)
    db.commit()
    db.refresh(visitor)
    return _to_dict(visitor)


@router.post("/{visitor_id}/exit")
def record_exit(visitor_id: int, payload: VisitorExitRequest, admin: Admin = Depends(get_current_admin),
                 db: Session = Depends(get_db)):
    visitor = db.query(Visitor).filter(Visitor.id == visitor_id).first()
    if not visitor:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Visitor record not found")
    require_hostel_match(visitor.hostel_id, admin.hostel_id)

    visitor.exit_time = payload.exit_time or datetime.utcnow()
    db.commit()
    db.refresh(visitor)
    return _to_dict(visitor)


@router.get("")
def list_visitors(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    visitors = db.query(Visitor).filter(Visitor.hostel_id == admin.hostel_id).order_by(
        Visitor.entry_time.desc()).all()
    return [_to_dict(v) for v in visitors]
