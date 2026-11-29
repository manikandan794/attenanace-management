from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Time
from sqlalchemy.orm import relationship

from app.models.base import Base, HostelScopedMixin


class ExtraAttendanceWindow(Base, HostelScopedMixin):
    """
    One row per hostel holding the current Extra Attendance Mode state.
    Only ever toggled by an authenticated admin (enforced in the route,
    not here) - students still authenticate purely via face recognition
    while it's on; this table only controls whether attendance OUTSIDE
    the normal 7-9 PM window is accepted at all (section 27/28).
    """
    __tablename__ = "extra_attendance_windows"

    id = Column(Integer, primary_key=True)
    enabled = Column(Boolean, default=False, nullable=False)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    enabled_by = Column(Integer, ForeignKey("admins.id"), nullable=True)
    enabled_at = Column(DateTime, nullable=True)
    disabled_at = Column(DateTime, nullable=True)
    reason = Column(String(255), nullable=True)

    hostel = relationship("Hostel")
    enabled_by_admin = relationship("Admin")
