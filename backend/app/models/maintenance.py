import enum

from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class MaintenanceStatus(str, enum.Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class MaintenanceRequest(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "maintenance_requests"

    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    requirement_item_id = Column(Integer, ForeignKey("room_requirement_items.id"), nullable=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id"), nullable=True)

    student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True)
    asset_name = Column(String(120), nullable=True)

    issue = Column(Text, nullable=False)
    priority = Column(String(20), default="Normal", nullable=False)
    status = Column(SAEnum(MaintenanceStatus), default=MaintenanceStatus.OPEN, nullable=False, index=True)
    assigned_to = Column(String(120), nullable=True)  # free-text (in-house staff / vendor name)
    cost = Column(Float, nullable=True)
    remarks = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    room = relationship("Room")
    requirement_item = relationship("RoomRequirementItem")
    complaint = relationship("Complaint")
    student = relationship("Student")
    hostel = relationship("Hostel")
