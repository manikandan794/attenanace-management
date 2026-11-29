import enum

from sqlalchemy import Column, Integer, String, Text, Date, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class RequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class LeaveRequest(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    from_date = Column(Date, nullable=False)
    to_date = Column(Date, nullable=False)
    reason = Column(Text, nullable=False)
    destination = Column(String(160), nullable=True)
    emergency_contact = Column(String(20), nullable=True)
    status = Column(SAEnum(RequestStatus), default=RequestStatus.PENDING, nullable=False, index=True)
    approved_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    admin_remarks = Column(Text, nullable=True)

    student = relationship("Student")


class GatePass(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "gate_passes"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    reason = Column(Text, nullable=False)
    departure_time = Column(DateTime, nullable=False)
    expected_return_time = Column(DateTime, nullable=True)
    destination = Column(String(160), nullable=True)
    emergency_contact = Column(String(20), nullable=True)
    status = Column(SAEnum(RequestStatus), default=RequestStatus.PENDING, nullable=False, index=True)
    approved_by_admin_id = Column(Integer, ForeignKey("admins.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)

    student = relationship("Student")
