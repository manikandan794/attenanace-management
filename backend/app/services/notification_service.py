"""
Parent/guardian absence notification (section 36). Provider-agnostic: if
SMS_PROVIDER is unset, the app runs completely normally and every attempt
is recorded with status=DISABLED - never a faked SUCCESS.
"""
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Notification, NotificationStatus, Student

settings = get_settings()


def _send_via_provider(provider: str, api_key: str, sender: str, to_mobile: str, message: str) -> tuple:
    """
    Real provider integration point. No provider is wired up in this
    build (section 36 says not to assume a specific one) - this raises so
    callers never mistake "not implemented" for "delivered".
    """
    raise NotImplementedError(
        f"SMS provider '{provider}' is not implemented in this build. "
        "Wire up your provider's SDK/HTTP API here."
    )


def notify_absence(db: Session, student: Student, event_date: date) -> Notification:
    """
    Idempotent: calling this twice for the same student+date returns the
    existing record rather than sending (or attempting to send) twice.
    """
    date_str = event_date.isoformat()
    existing = db.query(Notification).filter(
        Notification.hostel_id == student.hostel_id, Notification.student_id == student.id,
        Notification.notification_type == "ABSENCE", Notification.event_date == date_str,
    ).first()
    if existing:
        return existing

    message = f"Your ward {student.name} ({student.register_number}) was marked absent from hostel attendance on {date_str}."

    notification = Notification(
        hostel_id=student.hostel_id, student_id=student.id, notification_type="ABSENCE",
        event_date=date_str, parent_mobile=student.parent_mobile, message=message,
        provider=settings.SMS_PROVIDER or None,
    )

    if not settings.SMS_PROVIDER:
        notification.status = NotificationStatus.DISABLED
        notification.error = "No SMS provider configured (SMS_PROVIDER is empty) - notification recorded, not sent."
    elif not student.parent_mobile:
        notification.status = NotificationStatus.FAILED
        notification.error = "No parent/guardian mobile number on file for this student."
    else:
        try:
            _send_via_provider(settings.SMS_PROVIDER, settings.SMS_API_KEY, settings.SMS_SENDER,
                                student.parent_mobile, message)
            notification.status = NotificationStatus.SENT
        except (NotImplementedError, Exception) as e:
            notification.status = NotificationStatus.FAILED
            notification.error = str(e)

    db.add(notification)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with another call for the same student+date - fetch
        # and return the one that won, rather than erroring.
        db.rollback()
        return db.query(Notification).filter(
            Notification.hostel_id == student.hostel_id, Notification.student_id == student.id,
            Notification.notification_type == "ABSENCE", Notification.event_date == date_str,
        ).first()

    db.refresh(notification)
    return notification


def run_daily_absence_check(db: Session, hostel_id: int, target_date: date) -> list:
    """
    Section 36 orchestration: for every applicable (active) student who
    has no attendance record on target_date, record/attempt an absence
    notification. Safe to call more than once for the same date -
    notify_absence() is idempotent per student+date.
    """
    from app.reports.attendance_report import get_applicable_students, present_today_ids

    students = get_applicable_students(db, hostel_id)
    present_ids = present_today_ids(db, hostel_id, target_date)

    results = []
    for student in students:
        if student.id in present_ids:
            continue
        results.append(notify_absence(db, student, target_date))
    return results


def retry_failed(db: Session, notification: Notification) -> Notification:
    """
    Retry a FAILED notification. Never fakes SENT when no provider is
    configured or when delivery fails; preserves non-FAILED statuses.
    """
    if notification.status != NotificationStatus.FAILED:
        return notification

    notification.retry_count += 1
    notification.attempted_at = datetime.utcnow()

    if not settings.SMS_PROVIDER:
        notification.status = NotificationStatus.DISABLED
        notification.error = "No SMS provider configured (SMS_PROVIDER is empty) - notification recorded, not sent."
    elif not notification.parent_mobile:
        notification.status = NotificationStatus.FAILED
        notification.error = "No parent/guardian mobile number on file for this student."
    else:
        try:
            _send_via_provider(settings.SMS_PROVIDER, settings.SMS_API_KEY, settings.SMS_SENDER,
                                notification.parent_mobile, notification.message)
            notification.status = NotificationStatus.SENT
            notification.error = None
        except (NotImplementedError, Exception) as e:
            notification.status = NotificationStatus.FAILED
            notification.error = str(e)

    db.commit()
    db.refresh(notification)
    return notification
