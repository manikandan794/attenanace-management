"""
Attendance recording orchestration (section 24/25/26/27/28).

This is the ONLY code path that can create an attendance record - there is
no manual "mark present" endpoint anywhere in the application (section 53).
"""
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.attendance import extra_attendance_service
from app.attendance.window import window_status
from app.models import Attendance, Student


def try_record_attendance(db: Session, student: Student, confidence: float) -> dict:
    """
    Returns a dict with:
      success: bool
      event: one of ATTENDANCE_SUCCESS / ATTENDANCE_ALREADY_PRESENT /
             ATTENDANCE_OUTSIDE_WINDOW / EXTRA_ATTENDANCE_SUCCESS
      message: str
      attendance_type: "Normal" | "Extra" | None
    Machine-readable events per section 28, consumed by the future
    frontend for success/warning/error sounds.
    """
    status = window_status()
    now = status["now"]
    attendance_type = "Normal"

    extra_active = extra_attendance_service.is_enabled(db, student.hostel_id, now=now)
    if extra_active:
        attendance_type = "Extra"
    elif status.get("is_open"):
        attendance_type = "Normal"
    else:
        return {
            "success": False, "event": "ATTENDANCE_OUTSIDE_WINDOW",
            "message": "Attendance window is closed.", "attendance_type": None,
        }


    record = Attendance(
        hostel_id=student.hostel_id, student_id=student.id,
        attendance_date=now.date(), attendance_time=now.time(),
        confidence=confidence, attendance_type=attendance_type,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        # The DB-level unique constraint (hostel_id, student_id, date) is
        # what actually prevents a race between two near-simultaneous
        # recognitions from both succeeding (section 65 concurrency).
        db.rollback()
        existing = (
            db.query(Attendance)
            .filter(
                Attendance.hostel_id == student.hostel_id,
                Attendance.student_id == student.id,
                Attendance.attendance_date == now.date(),
            )
            .first()
        )
        return {
            "success": False,
            "event": "ATTENDANCE_ALREADY_PRESENT",
            "message": "Attendance already recorded for today.",
            "attendance_type": existing.attendance_type if existing else None,
            "attendance_time": existing.attendance_time.strftime("%H:%M:%S") if existing and existing.attendance_time else None,
            "attendance_date": existing.attendance_date.isoformat() if existing and existing.attendance_date else now.date().isoformat(),
            "record_id": existing.id if existing else None,
        }

    db.refresh(record)
    event = "EXTRA_ATTENDANCE_SUCCESS" if attendance_type == "Extra" else "ATTENDANCE_SUCCESS"
    return {
        "success": True,
        "event": event,
        "message": "Attendance recorded.",
        "attendance_type": attendance_type,
        "attendance_time": record.attendance_time.strftime("%H:%M:%S") if record.attendance_time else now.time().strftime("%H:%M:%S"),
        "attendance_date": record.attendance_date.isoformat() if record.attendance_date else now.date().isoformat(),
        "record_id": record.id,
    }
