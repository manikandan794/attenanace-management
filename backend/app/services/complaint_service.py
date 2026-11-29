from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Complaint, ComplaintCategory, ComplaintStatus


def create_category(db: Session, hostel_id: int, name: str) -> ComplaintCategory:
    existing = db.query(ComplaintCategory).filter(
        ComplaintCategory.hostel_id == hostel_id, ComplaintCategory.name == name,
    ).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             {"code": "CATEGORY_EXISTS", "message": f"Category '{name}' already exists."})
    category = ComplaintCategory(hostel_id=hostel_id, name=name, active=True)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def create_complaint(db: Session, student, *, title: str, description: Optional[str],
                      category_id: Optional[int], priority: str = "Normal") -> Complaint:
    complaint = Complaint(
        hostel_id=student.hostel_id, student_id=student.id, category_id=category_id,
        title=title, description=description, room_id=student.room_id, priority=priority,
        status=ComplaintStatus.OPEN,
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)
    return complaint


# Only these transitions are allowed - keeps the workflow honest and
# prevents e.g. jumping straight from OPEN to CLOSED without resolution.
_ALLOWED_TRANSITIONS = {
    ComplaintStatus.OPEN: {ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED, ComplaintStatus.CLOSED},
    ComplaintStatus.IN_PROGRESS: {ComplaintStatus.RESOLVED, ComplaintStatus.CLOSED},
    ComplaintStatus.RESOLVED: {ComplaintStatus.REOPENED, ComplaintStatus.CLOSED},
    ComplaintStatus.REOPENED: {ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED, ComplaintStatus.CLOSED},
    ComplaintStatus.CLOSED: {ComplaintStatus.REOPENED},
}


def change_status(db: Session, complaint: Complaint, new_status: ComplaintStatus,
                   admin_response: Optional[str] = None, assigned_to_admin_id: Optional[int] = None) -> Complaint:
    if new_status not in _ALLOWED_TRANSITIONS.get(complaint.status, set()):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"code": "INVALID_STATUS_TRANSITION",
             "message": f"Cannot move complaint from {complaint.status.value} to {new_status.value}."},
        )
    complaint.status = new_status
    if admin_response is not None:
        complaint.admin_response = admin_response
    if assigned_to_admin_id is not None:
        complaint.assigned_to_admin_id = assigned_to_admin_id
    if new_status == ComplaintStatus.RESOLVED:
        complaint.resolved_at = datetime.utcnow()
    db.commit()
    db.refresh(complaint)
    return complaint
