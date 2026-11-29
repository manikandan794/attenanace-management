from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import RequestStatus


def approve(db: Session, record, admin_id: int, remarks: Optional[str] = None):
    _require_pending(record)
    record.status = RequestStatus.APPROVED
    record.approved_by_admin_id = admin_id
    record.approved_at = datetime.utcnow()
    if hasattr(record, "admin_remarks") and remarks is not None:
        record.admin_remarks = remarks
    db.commit()
    db.refresh(record)
    return record


def reject(db: Session, record, admin_id: int, remarks: Optional[str] = None):
    _require_pending(record)
    record.status = RequestStatus.REJECTED
    record.approved_by_admin_id = admin_id
    record.approved_at = datetime.utcnow()
    if hasattr(record, "admin_remarks") and remarks is not None:
        record.admin_remarks = remarks
    db.commit()
    db.refresh(record)
    return record


def cancel(db: Session, record):
    """Student or admin can cancel only while still PENDING."""
    if record.status != RequestStatus.PENDING:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"code": "CANNOT_CANCEL", "message": f"Request is already {record.status.value}; cannot cancel."},
        )
    record.status = RequestStatus.CANCELLED
    db.commit()
    db.refresh(record)
    return record


def _require_pending(record):
    if record.status != RequestStatus.PENDING:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"code": "ALREADY_DECIDED", "message": f"Request is already {record.status.value}."},
        )
