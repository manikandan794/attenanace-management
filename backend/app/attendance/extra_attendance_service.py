from datetime import datetime, time as dtime
from typing import Optional

from sqlalchemy.orm import Session

from app.attendance.window import evaluate_window, get_now, is_time_in_range, _parse_hhmm
from app.config import get_settings
from app.models import Admin, ExtraAttendanceWindow

settings = get_settings()


def get_or_create(db: Session, hostel_id: int) -> ExtraAttendanceWindow:
    row = db.query(ExtraAttendanceWindow).filter(ExtraAttendanceWindow.hostel_id == hostel_id).first()
    if not row:
        row = ExtraAttendanceWindow(hostel_id=hostel_id, enabled=False)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def is_enabled(db: Session, hostel_id: int, now: Optional[datetime] = None) -> bool:
    row = get_or_create(db, hostel_id)
    if not row.enabled:
        return False
    if row.start_time is not None and row.end_time is not None:
        curr_time = (now or get_now()).time()
        return is_time_in_range(row.start_time, row.end_time, curr_time)
    return True


def enable(
    db: Session,
    hostel_id: int,
    admin: Admin,
    reason: Optional[str] = None,
    start_time: Optional[dtime] = None,
    end_time: Optional[dtime] = None,
) -> ExtraAttendanceWindow:
    row = get_or_create(db, hostel_id)
    row.enabled = True
    row.enabled_by = admin.id
    row.enabled_at = datetime.utcnow()
    row.disabled_at = None
    row.reason = reason
    row.start_time = start_time
    row.end_time = end_time
    db.commit()
    db.refresh(row)
    return row


def disable(db: Session, hostel_id: int) -> ExtraAttendanceWindow:
    row = get_or_create(db, hostel_id)
    row.enabled = False
    row.disabled_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


def get_window_status(db: Session, hostel_id: int, now: Optional[datetime] = None) -> dict:
    now = now or get_now()
    curr_time = now.time()
    row = get_or_create(db, hostel_id)

    normal_start = _parse_hhmm(settings.ATTENDANCE_WINDOW_START)
    normal_end = _parse_hhmm(settings.ATTENDANCE_WINDOW_END)

    evaluated = evaluate_window(
        normal_start=normal_start,
        normal_end=normal_end,
        override_enabled=row.enabled,
        override_start=row.start_time,
        override_end=row.end_time,
        current_time=curr_time,
    )

    return {
        "enabled": row.enabled,
        "enabled_at": row.enabled_at.isoformat() if row.enabled_at else None,
        "reason": row.reason,
        "start_time": row.start_time.strftime("%H:%M") if row.start_time else None,
        "end_time": row.end_time.strftime("%H:%M") if row.end_time else None,
        "is_open": evaluated["is_open"],
        "mode": evaluated["mode"],
        "active_start": evaluated["active_start"],
        "active_end": evaluated["active_end"],
        "normal_start": settings.ATTENDANCE_WINDOW_START,
        "normal_end": settings.ATTENDANCE_WINDOW_END,
        "now": now.isoformat(),
    }

