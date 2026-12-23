from sqlalchemy.orm import Session

from .models import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    object_type: str,
    workspace_id: str | None = None,
    actor_id: str | None = None,
    object_id: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    """Add an audit row to the caller's transaction; never put secrets in details."""
    event = AuditLog(
        workspace_id=str(workspace_id) if workspace_id is not None else None,
        actor_id=str(actor_id) if actor_id is not None else None,
        action=action,
        object_type=object_type,
        object_id=str(object_id) if object_id is not None else None,
        details=details or {},
    )
    db.add(event)
    db.flush()
    return event
