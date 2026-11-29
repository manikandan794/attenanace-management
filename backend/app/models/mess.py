from sqlalchemy import (
    Column, Integer, String, Boolean, Time, Date, DateTime, ForeignKey,
    UniqueConstraint, Float,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class MessMeal(Base, TimestampMixin, HostelScopedMixin):
    """
    Admin-defined meal period (name/window/applicable days) - not hardcoded
    to Breakfast/Lunch/Dinner (section 29).
    applicable_days: comma-separated weekday codes (MO,TU,WE,TH,FR,SA,SU);
    empty/NULL means every day.
    """
    __tablename__ = "mess_meals"
    __table_args__ = (
        UniqueConstraint("hostel_id", "name", name="uq_meal_hostel_name"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(60), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    applicable_days = Column(String(30), nullable=True)
    active = Column(Boolean, default=True, nullable=False)


class MessTransaction(Base, HostelScopedMixin):
    __tablename__ = "mess_transactions"
    __table_args__ = (
        # DB-level duplicate prevention, same pattern as Attendance
        # (section 29: "If same student tries again for the same meal
        # period: DO NOT create another transaction").
        UniqueConstraint("hostel_id", "student_id", "meal_id", "transaction_date",
                          name="uq_mess_student_meal_date"),
    )

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    meal_id = Column(Integer, ForeignKey("mess_meals.id"), nullable=False, index=True)
    transaction_date = Column(Date, nullable=False, index=True)
    transaction_time = Column(Time, nullable=False)
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    student = relationship("Student")
    meal = relationship("MessMeal")


class MessOverrideWindow(Base, HostelScopedMixin):
    """
    Hostel-scoped Mess Attendance Timing Override.
    Admin can temporarily extend or configure a custom meal attendance window.
    """
    __tablename__ = "mess_override_windows"

    id = Column(Integer, primary_key=True)
    meal_id = Column(Integer, ForeignKey("mess_meals.id"), nullable=True, index=True)
    enabled = Column(Boolean, default=False, nullable=False)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    enabled_by = Column(Integer, ForeignKey("admins.id"), nullable=True)
    enabled_at = Column(DateTime, nullable=True)
    disabled_at = Column(DateTime, nullable=True)
    reason = Column(String(255), nullable=True)

    hostel = relationship("Hostel")
    meal = relationship("MessMeal")
    enabled_by_admin = relationship("Admin")
