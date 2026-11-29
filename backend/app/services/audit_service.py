from typing import Optional

from sqlalchemy.orm import Session

from app.models import AuditLog


def log_action(
    db: Session, *, hostel_id: int, actor_type: str, action: str, module: str,
    actor_id: Optional[int] = None, actor_label: Optional[str] = None,
    target_type: Optional[str] = None, target_id: Optional[int] = None,
    summary: Optional[str] = None, ip_address: Optional[str] = None,
    commit: bool = True,
) -> AuditLog:
    entry = AuditLog(
        hostel_id=hostel_id, actor_type=actor_type, actor_id=actor_id,
        actor_label=actor_label, action=action, module=module,
        target_type=target_type, target_id=target_id, summary=summary,
        ip_address=ip_address,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry
