from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Announcement, Student
from app.schemas.requests import AnnouncementCreateRequest
from app.security.deps import get_current_admin, get_current_student, require_hostel_match
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/announcements", tags=["announcements"])


def _to_dict(a: Announcement) -> dict:
    return {
        "id": a.id, "title": a.title, "message": a.message, "target_audience": a.target_audience,
        "priority": a.priority, "active": a.active, "created_at": a.created_at, "expires_at": a.expires_at,
    }


@router.post("")
def create_announcement(payload: AnnouncementCreateRequest, admin: Admin = Depends(get_current_admin),
                         db: Session = Depends(get_db)):
    announcement = Announcement(
        hostel_id=admin.hostel_id, title=payload.title, message=payload.message,
        target_audience=payload.target_audience, priority=payload.priority,
        expires_at=payload.expires_at, active=True, created_by_admin_id=admin.id,
    )
    db.add(announcement)
    db.commit()
    db.refresh(announcement)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ANNOUNCEMENT_CREATED", module="announcements",
               summary=announcement.title)
    return _to_dict(announcement)


@router.get("")
def list_announcements_admin(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    items = db.query(Announcement).filter(Announcement.hostel_id == admin.hostel_id).order_by(
        Announcement.created_at.desc()).all()
    return [_to_dict(a) for a in items]


@router.patch("/{announcement_id}/deactivate")
def deactivate_announcement(announcement_id: int, admin: Admin = Depends(get_current_admin),
                             db: Session = Depends(get_db)):
    announcement = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not announcement:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Announcement not found")
    require_hostel_match(announcement.hostel_id, admin.hostel_id)
    announcement.active = False
    db.commit()
    db.refresh(announcement)
    return _to_dict(announcement)


@router.get("/me")
def my_announcements(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Active, unexpired announcements for the student's own hostel only."""
    now = datetime.utcnow()
    items = (
        db.query(Announcement)
        .filter(
            Announcement.hostel_id == student.hostel_id,
            Announcement.active == True,  # noqa: E712
            or_(Announcement.expires_at.is_(None), Announcement.expires_at > now),
        )
        .order_by(Announcement.created_at.desc())
        .all()
    )
    return [_to_dict(a) for a in items]
