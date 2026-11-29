from sqlalchemy import Column, Integer, String, Boolean, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin, HostelScopedMixin


class Room(Base, TimestampMixin, HostelScopedMixin):
    """
    Phase 2: full room entity. occupied_count/available_count/status are
    NEVER stored columns (section 64) - they're always computed from live
    Student.room_id assignments in app/services/room_service.py, so they
    can never go stale or drift from reality.

    Rooms are never hard-deleted (section 13) - `active=False` is the only
    removal path, which preserves historical attendance/transfer records
    tied to a room_id.
    """
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("hostel_id", "room_number", name="uq_room_hostel_number"),
    )

    id = Column(Integer, primary_key=True)
    room_number = Column(String(20), nullable=False, index=True)

    floor = Column(String(20), nullable=True)
    block = Column(String(20), nullable=True)
    room_type = Column(String(40), nullable=True)  # e.g. "Standard", "AC" - admin-defined, not an enum
    capacity = Column(Integer, nullable=False, default=6)

    staff_room = Column(Boolean, default=False, nullable=False)
    allocation_enabled = Column(Boolean, default=True, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    remarks = Column(Text, nullable=True)

    hostel = relationship("Hostel")


class RoomTransfer(Base, TimestampMixin, HostelScopedMixin):
    """
    Section 16: every room change is recorded here permanently - a
    student's old room history is never deleted, only superseded by a
    new transfer row (and Student.room_id moving to the new room).
    """
    __tablename__ = "room_transfers"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, nullable=False, index=True)
    from_room_id = Column(Integer, nullable=True)
    to_room_id = Column(Integer, nullable=False)
    transferred_by_admin_id = Column(Integer, nullable=True)
    reason = Column(Text, nullable=True)
