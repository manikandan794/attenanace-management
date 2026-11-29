import enum

from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey,
    Enum as SAEnum, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class ComplaintStatus(str, enum.Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"
    CLOSED = "CLOSED"


class ComplaintCategory(Base, TimestampMixin, HostelScopedMixin):
    """Admin-configurable, not hardcoded (section 30)."""
    __tablename__ = "complaint_categories"
    __table_args__ = (
        UniqueConstraint("hostel_id", "name", name="uq_complaint_category_hostel_name"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    active = Column(Boolean, default=True, nullable=False)


class Complaint(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("complaint_categories.id"), nullable=True)
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)
    priority = Column(String(20), default="Normal", nullable=False)  # Low/Normal/High/Urgent - admin free-text
    status = Column(SAEnum(ComplaintStatus), default=ComplaintStatus.OPEN, nullable=False, index=True)
    assigned_to_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)
    admin_response = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    student = relationship("Student")
    category = relationship("ComplaintCategory")
    room = relationship("Room")
    hostel = relationship("Hostel")
