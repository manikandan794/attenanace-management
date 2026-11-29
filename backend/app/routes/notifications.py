from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Notification, NotificationStatus
from app.security.deps import get_current_admin, require_hostel_match
from app.services import notification_service
from app.utils.enum_util import parse_enum_filter

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _to_dict(n: Notification) -> dict:
    return {
        "id": n.id, "student_pk": n.student_id, "register_number": n.student.register_number,
        "type": n.notification_type,
        "event_date": n.event_date, "status": n.status.value, "provider": n.provider,
        "error": n.error, "retry_count": n.retry_count, "attempted_at": n.attempted_at,
    }


@router.post("/absence-check")
def run_absence_check(target_date: date | None = None, admin: Admin = Depends(get_current_admin),
                       db: Session = Depends(get_db)):
    """
    Admin-triggered (or externally scheduled via cron - see README) daily
    absence-notification pass. Idempotent: re-running for the same date
    never double-sends.
    """
    from app.attendance.window import get_now
    target_date = target_date or get_now().date()
    results = notification_service.run_daily_absence_check(db, admin.hostel_id, target_date)
    return {"date": target_date.isoformat(), "processed": len(results),
            "results": [_to_dict(n) for n in results]}


@router.get("")
def list_notifications(status_filter: str | None = None, admin: Admin = Depends(get_current_admin),
                        db: Session = Depends(get_db)):
    query = db.query(Notification).filter(Notification.hostel_id == admin.hostel_id)
    parsed_status = parse_enum_filter(NotificationStatus, status_filter)
    if parsed_status is not None:
        query = query.filter(Notification.status == parsed_status)
    items = query.order_by(Notification.attempted_at.desc()).all()
    return [_to_dict(n) for n in items]


@router.post("/{notification_id}/retry")
def retry_notification(notification_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    notification = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notification:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    require_hostel_match(notification.hostel_id, admin.hostel_id)
    updated = notification_service.retry_failed(db, notification)
    return _to_dict(updated)
