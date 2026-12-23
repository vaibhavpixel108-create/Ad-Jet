from datetime import datetime, timedelta, timezone
import logging
import socket

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .models import OutboxEvent

logger = logging.getLogger(__name__)


def enqueue_celery_task(
    db: Session,
    *,
    task_name: str,
    args: list | None = None,
    kwargs: dict | None = None,
    aggregate_type: str,
    aggregate_id: str,
) -> OutboxEvent:
    """Add a task request to the same DB transaction as the business change.

    The caller owns the transaction and must commit/rollback it.
    """
    if not task_name or "." not in task_name:
        raise ValueError("task_name must be a fully-qualified Celery task name")
    event = OutboxEvent(
        event_type="celery.task",
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        payload={"task_name": task_name, "args": args or [], "kwargs": kwargs or {}},
        status="pending",
    )
    db.add(event)
    db.flush()
    return event


def dispatch_pending_events(db_factory, celery_app, *, limit: int = 100) -> int:
    """Dispatch due events. Delivery is at-least-once; consumers must be idempotent."""
    worker_id = f"outbox-{socket.gethostname()}"
    now = datetime.now(timezone.utc)
    claimed: list[tuple[str, dict]] = []

    # Claim and commit before contacting Redis. Expired claims can be recovered
    # after a dispatcher crash. A crash after send but before marking dispatched
    # can cause redelivery, which is why the Celery consumer must be idempotent.
    with db_factory() as db:
        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.status.in_(["pending", "dispatching"]),
                OutboxEvent.available_at <= now,
                or_(OutboxEvent.locked_until.is_(None), OutboxEvent.locked_until < now),
            )
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        events = db.scalars(stmt).all()
        for event in events:
            event.status = "dispatching"
            event.locked_by = worker_id
            event.locked_until = now + timedelta(seconds=settings.outbox_lease_seconds)
            event.attempts += 1
            claimed.append((event.id, dict(event.payload)))
        db.commit()

    dispatched = 0
    for event_id, payload in claimed:
        try:
            celery_app.send_task(
                payload["task_name"],
                args=payload.get("args", []),
                kwargs=payload.get("kwargs", {}),
            )
        except Exception as exc:  # keep event recoverable
            logger.exception("Outbox dispatch failed for event_id=%s", event_id)
            with db_factory() as db:
                event = db.get(OutboxEvent, event_id)
                if event and event.status == "dispatching" and event.locked_by == worker_id:
                    event.status = "pending"
                    event.locked_by = None
                    event.locked_until = None
                    event.available_at = datetime.now(timezone.utc) + timedelta(seconds=min(300, 2 ** min(event.attempts, 8)))
                    event.last_error = str(exc)[:2000]
                    db.commit()
            continue

        with db_factory() as db:
            event = db.get(OutboxEvent, event_id)
            if event and event.status == "dispatching" and event.locked_by == worker_id:
                event.status = "dispatched"
                event.published_at = datetime.now(timezone.utc)
                event.locked_by = None
                event.locked_until = None
                event.last_error = None
                db.commit()
        dispatched += 1

    return dispatched
