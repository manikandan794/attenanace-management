from sqlalchemy import Column, Integer, String, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class Department(Base, TimestampMixin, HostelScopedMixin):
    """
    Departments are seeded with sensible defaults (ECE, CSE, IT, EEE, MECH,
    CIVIL, Cyber Security, AIDS) but are fully admin-editable rows, not an enum -
    business logic must never hardcode this list (master prompt section 8).
    """
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("hostel_id", "code", name="uq_department_hostel_code"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    active = Column(Boolean, default=True, nullable=False)

    hostel = relationship("Hostel")


class AcademicYear(Base, TimestampMixin, HostelScopedMixin):
    """Same rationale as Department: configurable rows, not a hardcoded enum."""
    __tablename__ = "academic_years"
    __table_args__ = (
        UniqueConstraint("hostel_id", "code", name="uq_year_hostel_code"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)   # e.g. "1", "2", "3", "4"
    label = Column(String(40), nullable=False)  # e.g. "1st Year"
    active = Column(Boolean, default=True, nullable=False)

    hostel = relationship("Hostel")
