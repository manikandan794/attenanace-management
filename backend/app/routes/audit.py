from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, AuditLog
from app.security.deps import get_current_admin

router = APIRouter(prefix="/api/v1/audit-logs", tags=["audit"])


@router.get("")
def list_audit_logs(module: str | None = None, limit: int = 200,
                     admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    query = db.query(AuditLog).filter(AuditLog.hostel_id == admin.hostel_id)
    if module:
        query = query.filter(AuditLog.module == module)
    items = query.order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)).all()
    return [
        {"id": a.id, "actor_type": a.actor_type, "actor_label": a.actor_label, "action": a.action,
         "module": a.module, "target_type": a.target_type, "target_id": a.target_id,
         "summary": a.summary, "created_at": a.created_at}
        for a in items
    ]
