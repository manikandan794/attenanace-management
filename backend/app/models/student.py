from sqlalchemy import (
    Column, Integer, String, Boolean, Date, DateTime, ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class Student(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "students"
    __table_args__ = (
        # register_number unique WITHIN a hostel, matching section 7/8.
        UniqueConstraint("hostel_id", "register_number", name="uq_student_hostel_registernumber"),
    )

    id = Column(Integer, primary_key=True)
    register_number = Column(String(40), nullable=False, index=True)  # primary human-readable student identity
    name = Column(String(120), nullable=False)
    date_of_birth = Column(Date, nullable=True)
    gender = Column(String(20), nullable=True)
    year_id = Column(Integer, ForeignKey("academic_years.id"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)

    photo_path = Column(String(255), nullable=True)
    student_mobile = Column(String(20), nullable=True)
    email = Column(String(120), nullable=True)
    parent_name = Column(String(120), nullable=True)
    parent_mobile = Column(String(20), nullable=True)
    emergency_contact = Column(String(20), nullable=True)
    address = Column(String(255), nullable=True)

    admission_date = Column(Date, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    face_registered = Column(Boolean, default=False, nullable=False)
    face_sample_count = Column(Integer, default=0, nullable=False)

    hostel = relationship("Hostel", back_populates="students")
    credentials = relationship(
        "StudentCredential", back_populates="student",
        uselist=False, cascade="all, delete-orphan",
    )
    department = relationship("Department")
    year = relationship("AcademicYear")
    room = relationship("Room")


class StudentCredential(Base, TimestampMixin):
    """
    Separate from Student on purpose (master prompt section 48): a student
    profile can exist (created by admin at admission) before the student
    ever sets a password / logs in for the first time.
    """
    __tablename__ = "student_credentials"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    # True for admin-created / self-service-approved accounts until the
    # student sets their own password (section 7/8 of this update) - a
    # freely self-registered account (legacy path, still supported) never
    # needs this since the student chose their own password at signup.
    must_change_password = Column(Boolean, default=False, nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)

    student = relationship("Student", back_populates="credentials")
