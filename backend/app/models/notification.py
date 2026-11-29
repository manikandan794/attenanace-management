import enum

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum as SAEnum, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, HostelScopedMixin


class NotificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    DISABLED = "DISABLED"  # no provider configured - app still runs normally


class Notification(Base, HostelScopedMixin):
    __tablename__ = "notifications"
    __table_args__ = (
        # One absence notification per student per date - never re-notify
        # for the same event (section 36 duplicate prevention).
        UniqueConstraint("hostel_id", "student_id", "notification_type", "event_date",
                          name="uq_notification_dedup"),
    )

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    notification_type = Column(String(40), nullable=False)  # e.g. "ABSENCE"
    event_date = Column(String(10), nullable=False)  # ISO date the notification concerns
    parent_mobile = Column(String(20), nullable=True)
    message = Column(Text, nullable=False)
    provider = Column(String(40), nullable=True)
    status = Column(SAEnum(NotificationStatus), default=NotificationStatus.PENDING, nullable=False, index=True)
    attempted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    error = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)

    student = relationship("Student")
