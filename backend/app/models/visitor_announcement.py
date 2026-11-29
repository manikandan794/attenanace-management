from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class Visitor(Base, TimestampMixin, HostelScopedMixin):
    """Admin-recorded (section 34) - a student cannot log their own visitors."""
    __tablename__ = "visitors"

    id = Column(Integer, primary_key=True)
    visitor_name = Column(String(120), nullable=False)
    phone = Column(String(20), nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    purpose = Column(String(255), nullable=True)
    id_reference = Column(String(80), nullable=True)
    entry_time = Column(DateTime, nullable=False, default=datetime.utcnow)
    exit_time = Column(DateTime, nullable=True)
    remarks = Column(Text, nullable=True)
    recorded_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)

    student = relationship("Student")


class Announcement(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    target_audience = Column(String(80), default="ALL", nullable=False)
    priority = Column(String(20), default="Normal", nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)
    expires_at = Column(DateTime, nullable=True)
