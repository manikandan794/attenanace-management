import enum
import secrets

from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey,
    Enum as SAEnum,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from app.models.base import Base, TimestampMixin, HostelScopedMixin


def generate_token() -> str:
    # Cryptographically random, URL-safe, effectively unguessable
    # (section 10 requirement).
    return secrets.token_urlsafe(32)


class RegistrationLink(Base, TimestampMixin, HostelScopedMixin):
    """
    A shareable, revocable link admin generates so students can submit
    their own admission details instead of the admin typing all of them
    (section 10/27).
    """
    __tablename__ = "registration_links"

    id = Column(Integer, primary_key=True)
    token = Column(String(64), unique=True, nullable=False, index=True, default=generate_token)
    label = Column(String(120), nullable=True)  # e.g. "2026 Admission Batch"
    active = Column(Boolean, default=True, nullable=False)
    max_submissions = Column(Integer, nullable=True)  # None = unlimited
    submission_count = Column(Integer, default=0, nullable=False)
    expires_at = Column(DateTime, nullable=True)  # None = never expires
    restrict_year_id = Column(Integer, ForeignKey("academic_years.id"), nullable=True)
    restrict_department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    created_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)

    hostel = relationship("Hostel")

    def is_usable(self) -> bool:
        if not self.active:
            return False
        if self.expires_at:
            exp = self.expires_at
            if exp.tzinfo is not None:
                exp = exp.astimezone(timezone.utc).replace(tzinfo=None)
            if exp < datetime.utcnow():
                return False
        if self.max_submissions is not None and self.submission_count >= self.max_submissions:
            return False
        return True


class PendingRegistrationStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class PendingRegistration(Base, TimestampMixin, HostelScopedMixin):
    """
    A student's self-submitted admission details, held for admin review
    (section 12) before a real Student profile + login is ever created.
    Never inserted directly into the active student database.
    """
    __tablename__ = "pending_registrations"

    id = Column(Integer, primary_key=True)
    registration_link_id = Column(Integer, ForeignKey("registration_links.id"), nullable=False)

    register_number = Column(String(40), nullable=False)
    name = Column(String(120), nullable=False)
    year_id = Column(Integer, ForeignKey("academic_years.id"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    student_mobile = Column(String(20), nullable=True)
    email = Column(String(120), nullable=True)
    parent_name = Column(String(120), nullable=True)
    parent_mobile = Column(String(20), nullable=True)
    photo_path = Column(String(255), nullable=True)
    password_hash = Column(String(255), nullable=True)

    status = Column(SAEnum(PendingRegistrationStatus), default=PendingRegistrationStatus.PENDING,
                     nullable=False, index=True)
    reviewed_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)
    created_student_id = Column(Integer, ForeignKey("students.id"), nullable=True)

    registration_link = relationship("RegistrationLink")
    year = relationship("AcademicYear")
    department = relationship("Department")
    hostel = relationship("Hostel")
