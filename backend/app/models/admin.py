from sqlalchemy import Column, Integer, String, Boolean, DateTime, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class Admin(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "admins"
    __table_args__ = (
        # username unique within a hostel (not globally) - Boys admin and
        # Girls admin can both be called "admin".
        UniqueConstraint("hostel_id", "username", name="uq_admin_hostel_username"),
    )

    id = Column(Integer, primary_key=True)
    username = Column(String(80), nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(120), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)

    hostel = relationship("Hostel", back_populates="admins")

    def __repr__(self):
        return f"<Admin {self.username}@hostel:{self.hostel_id}>"
