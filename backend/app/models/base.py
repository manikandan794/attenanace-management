from datetime import datetime

from sqlalchemy import Column, Integer, DateTime, ForeignKey
from sqlalchemy.orm import declared_attr

from app.database import Base

__all__ = ["Base", "TimestampMixin", "HostelScopedMixin"]


class TimestampMixin:
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class HostelScopedMixin:
    """
    Every tenant-owned table mixes this in so hostel isolation is
    structural (a real FK + indexed column), not just an app-level
    convention. Repository/query helpers filter on this column on every
    read and write - see app/repositories/base.py.
    """

    @declared_attr
    def hostel_id(cls):
        return Column(Integer, ForeignKey("hostels.id"), nullable=False, index=True)
