from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.orm import relationship

from datetime import datetime

from app.models.base import Base, HostelScopedMixin


class AuditLog(Base, HostelScopedMixin):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    actor_type = Column(String(20), nullable=False)   # "ADMIN" | "STUDENT" | "SYSTEM"
    actor_id = Column(Integer, nullable=True)
    actor_label = Column(String(120), nullable=True)  # denormalized username/name for readability
    action = Column(String(80), nullable=False)        # e.g. "STUDENT_CREATED"
    module = Column(String(60), nullable=False)        # e.g. "students"
    target_type = Column(String(60), nullable=True)
    target_id = Column(Integer, nullable=True)
    summary = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    hostel = relationship("Hostel")
