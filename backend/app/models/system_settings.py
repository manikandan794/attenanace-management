from sqlalchemy import Column, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class SystemSetting(Base, TimestampMixin, HostelScopedMixin):
    """
    Generic per-hostel key/value settings store (attendance window,
    extra-attendance state, report defaults, etc). Security-critical
    secrets never live here - those stay in environment variables
    (app/config.py) per master prompt section 60.
    """
    __tablename__ = "system_settings"
    __table_args__ = (
        UniqueConstraint("hostel_id", "key", name="uq_setting_hostel_key"),
    )

    id = Column(Integer, primary_key=True)
    key = Column(String(80), nullable=False)
    value = Column(Text, nullable=True)

    hostel = relationship("Hostel")
