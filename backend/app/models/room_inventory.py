from sqlalchemy import Column, Integer, String, Text, Boolean, Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin

CONDITION_CHOICES = (
    "Working",
    "Damaged",
    "Under Repair",
    "Not Working",
    "Missing",
    "Needs Repair",
    "Replaced",
    "New",
)


class RoomRequirement(Base, TimestampMixin, HostelScopedMixin):
    """
    Admin-defined requirement/inventory TYPE (e.g. "Fan", "Water Heater").
    Deliberately a table of rows, not an enum (section 17) - admin can add
    new types at any time without a code change.
    """
    __tablename__ = "room_requirements"
    __table_args__ = (
        UniqueConstraint("hostel_id", "name", name="uq_requirement_hostel_name"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    category = Column(String(60), nullable=True)
    unit = Column(String(30), nullable=True)
    default_quantity = Column(Integer, default=1, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    description = Column(Text, nullable=True)


class RoomRequirementItem(Base, TimestampMixin, HostelScopedMixin):
    """Per-room, per-condition stock of a given requirement type (supports mixed conditions)."""
    __tablename__ = "room_requirement_items"
    __table_args__ = (
        UniqueConstraint("room_id", "requirement_id", "condition", name="uq_room_requirement_item_condition"),
    )

    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    requirement_id = Column(Integer, ForeignKey("room_requirements.id"), nullable=False, index=True)
    quantity = Column(Integer, default=1, nullable=False)
    condition = Column(String(30), default="Working", nullable=False)
    remarks = Column(Text, nullable=True)

    room = relationship("Room")
    requirement = relationship("RoomRequirement")
