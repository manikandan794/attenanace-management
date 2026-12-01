from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import PendingRegistration, PendingRegistrationStatus, RegistrationLink, Student
from app.services.student_service import create_student_with_credentials


def _normalize_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def create_link(db: Session, hostel_id: int, admin_id: int, *, label: Optional[str] = None,
                 max_submissions: Optional[int] = None, expires_at=None,
                 restrict_year_id: Optional[int] = None, restrict_department_id: Optional[int] = None) -> RegistrationLink:
    if max_submissions is not None and max_submissions < 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_MAX_SUBMISSIONS", "message": "Maximum submissions must be at least 1."},
        )
    norm_exp = _normalize_utc_naive(expires_at)
    link = RegistrationLink(
        hostel_id=hostel_id, label=label, max_submissions=max_submissions, expires_at=norm_exp,
        restrict_year_id=restrict_year_id, restrict_department_id=restrict_department_id,
        created_by_admin_id=admin_id, active=True,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


def get_usable_link_or_404(db: Session, token: str) -> RegistrationLink:
    link = db.query(RegistrationLink).filter(RegistrationLink.token == token).first()
    if not link:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "LINK_INVALID", "message": "This registration link is invalid or does not exist."},
        )
    if not link.active:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "LINK_INACTIVE", "message": "This registration link has been deactivated by hostel administration."},
        )
    exp = _normalize_utc_naive(link.expires_at)
    if exp and exp < datetime.utcnow():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "LINK_EXPIRED", "message": "This registration link has expired."},
        )
    if link.max_submissions is not None and link.submission_count >= link.max_submissions:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "LINK_EXHAUSTED", "message": "This registration link has reached its maximum submission limit."},
        )
    return link


def submit_pending_registration(db: Session, link: RegistrationLink, *, register_number: str, name: str,
                                 year_id=None, department_id=None, student_mobile=None, email=None,
                                 parent_name=None, parent_mobile=None, photo_path=None,
                                 password_hash: Optional[str] = None) -> PendingRegistration:
    # Atomic guard against concurrent submissions exceeding max_submissions or expiry race
    now_utc = datetime.utcnow()
    upd = (
        update(RegistrationLink)
        .where(
            RegistrationLink.id == link.id,
            RegistrationLink.active == True,  # noqa: E712
            or_(RegistrationLink.expires_at.is_(None), RegistrationLink.expires_at >= now_utc),
            or_(
                RegistrationLink.max_submissions.is_(None),
                RegistrationLink.submission_count < RegistrationLink.max_submissions,
            ),
        )
        .values(submission_count=RegistrationLink.submission_count + 1)
    )
    upd_res = db.execute(upd)
    if upd_res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "LINK_EXHAUSTED", "message": "This registration link is expired, inactive, or has reached its maximum submission limit."},
        )

    # Section 12: never inserted directly into the active student table.
    pending = PendingRegistration(
        hostel_id=link.hostel_id, registration_link_id=link.id, register_number=register_number,
        name=name, year_id=year_id, department_id=department_id, student_mobile=student_mobile,
        email=email, parent_name=parent_name, parent_mobile=parent_mobile, photo_path=photo_path,
        password_hash=password_hash, status=PendingRegistrationStatus.PENDING,
    )
    db.add(pending)
    db.commit()
    db.refresh(pending)
    return pending


def approve_registration(db: Session, pending: PendingRegistration, admin_id: int, note: Optional[str] = None):
    if pending.status != PendingRegistrationStatus.PENDING:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "ALREADY_REVIEWED", "message": f"Already {pending.status.value}."})

    try:
        student, temp_password = create_student_with_credentials(
            db, pending.hostel_id, register_number=pending.register_number, name=pending.name,
            year_id=pending.year_id, department_id=pending.department_id,
            student_mobile=pending.student_mobile, email=pending.email,
            parent_name=pending.parent_name, parent_mobile=pending.parent_mobile,
            photo_path=pending.photo_path, password_hash=pending.password_hash,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "REGISTER_NUMBER_EXISTS", "message": f"A student with register number {pending.register_number} already exists."},
        )

    pending.status = PendingRegistrationStatus.APPROVED
    pending.reviewed_by_admin_id = admin_id
    pending.reviewed_at = datetime.utcnow()
    pending.review_note = note
    pending.created_student_id = student.id
    db.commit()

    return student, temp_password


def reject_registration(db: Session, pending: PendingRegistration, admin_id: int, note: Optional[str] = None):
    if pending.status != PendingRegistrationStatus.PENDING:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "ALREADY_REVIEWED", "message": f"Already {pending.status.value}."})
    pending.status = PendingRegistrationStatus.REJECTED
    pending.reviewed_by_admin_id = admin_id
    pending.reviewed_at = datetime.utcnow()
    pending.review_note = note
    db.commit()
    return pending
