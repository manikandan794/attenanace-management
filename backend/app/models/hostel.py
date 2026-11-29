import enum

from sqlalchemy import Column, Integer, String, Boolean, Enum as SAEnum
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class HostelType(str, enum.Enum):
    BOYS = "BOYS"
    GIRLS = "GIRLS"


class Hostel(Base, TimestampMixin):
    __tablename__ = "hostels"

    id = Column(Integer, primary_key=True)
    hostel_code = Column(String(20), unique=True, nullable=False, index=True)  # e.g. "BOYS", "GIRLS"
    hostel_name = Column(String(120), nullable=False)
    hostel_type = Column(SAEnum(HostelType), nullable=False)
    active = Column(Boolean, default=True, nullable=False)

    admins = relationship("Admin", back_populates="hostel", cascade="all, delete-orphan")
    students = relationship("Student", back_populates="hostel", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Hostel {self.hostel_code}>"
