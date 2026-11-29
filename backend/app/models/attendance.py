from sqlalchemy import (
    Column, Integer, String, Float, Date, Time, DateTime, ForeignKey,
    UniqueConstraint, Boolean,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class FaceProfile(Base, TimestampMixin, HostelScopedMixin):
    """One row per student - the DB-side half of the student_id -> face
    association described in master prompt section 18. The actual
    512-d embedding vectors live in FACE_DATA_DIR/<hostel_code>/<student.id>.npy
    (see app/face_recognition/engine.py) for fast vectorized search;
    this table is the durable, queryable record of *how many* samples
    exist and when they were last updated, which is what the student
    dashboard / admin views need without touching the .npy files.
    """
    __tablename__ = "face_profiles"
    __table_args__ = (
        UniqueConstraint("student_id", name="uq_face_profile_student"),
    )

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    sample_count = Column(Integer, default=0, nullable=False)
    ready = Column(Boolean, default=False, nullable=False)  # True once >= FACE_MIN_SAMPLES accepted

    student = relationship("Student")


class Attendance(Base, TimestampMixin, HostelScopedMixin):
    __tablename__ = "attendance"
    __table_args__ = (
        # The DB itself refuses a second row for the same student+date -
        # duplicate prevention (section 26) is structural, not just
        # application logic that could race under concurrency.
        UniqueConstraint("hostel_id", "student_id", "attendance_date",
                          name="uq_attendance_student_date"),
    )

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    attendance_date = Column(Date, nullable=False, index=True)
    attendance_time = Column(Time, nullable=False)
    confidence = Column(Float, nullable=True)
    attendance_type = Column(String(20), nullable=False, default="Normal")  # Normal | Extra
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    student = relationship("Student")
