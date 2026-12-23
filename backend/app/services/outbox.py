import logging
import uuid

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select

from app.models import OutboxEvent


logger = logging.getLogger("massmedia.outbox")


OUTBOX_LEASE_SECONDS = 300
MAX_BATCH_SIZE = 100


def utcnow():
    return datetime.now(timezone.utc)


def enqueue_publish_jobs(db, jobs):
    """
    Record publishing events inside the same PostgreSQL
    transaction as campaign and publish-job creation.

    No Redis/Celery communication happens here.
    """

    now = utcnow()

    for job in jobs:

        available_at = job.scheduled_at

        if available_at is None or available_at <= now:
            available_at = now

        event = OutboxEvent(
            event_type="publish_reel",
            aggregate_type="publish_job",
            aggregate_id=str(job.id),
            payload={
                "job_id": str(job.id)
            },
            status="pending",
            attempts=0,
            available_at=available_at
        )

        db.add(event)

    return jobs


def dispatch_pending_outbox(
    session_factory,
    celery,
    limit=MAX_BATCH_SIZE
):
    """
    Claim pending events using PostgreSQL row locks.

    Send the corresponding task to Celery.

    If sending fails, release the event with exponential
    backoff so it can be processed again.
    """

    owner = uuid.uuid4().hex
    now = utcnow()

    claimed_events = []

    with session_factory() as db:

        query = (
            select(OutboxEvent)
            .where(
                or_(
                    and_(
                        OutboxEvent.status == "pending",
                        OutboxEvent.available_at <= now
                    ),
                    and_(
                        OutboxEvent.status == "processing",
                        or_(
                            OutboxEvent.locked_until.is_(None),
                            OutboxEvent.locked_until <= now
                        )
                    )
                )
            )
            .order_by(
                OutboxEvent.available_at,
                OutboxEvent.created_at
            )
            .limit(min(limit, MAX_BATCH_SIZE))
            .with_for_update(skip_locked=True)
        )

        events = list(db.scalars(query))

        for event in events:

            event.status = "processing"
            event.locked_by = owner

            event.locked_until = (
                now + timedelta(seconds=OUTBOX_LEASE_SECONDS)
            )

            event.attempts += 1

            claimed_events.append({
                "id": event.id,
                "payload": dict(event.payload),
                "attempts": event.attempts
            })

        db.commit()

    dispatched = 0

    for item in claimed_events:

        try:

            job_id = item["payload"].get("job_id")

            if not job_id:
                raise ValueError("Missing publish job ID")

            # Only allow the existing publishing task.
            celery.send_task(
                "app.tasks.publish_reel",
                args=[job_id]
            )

            with session_factory() as db:

                event = db.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.id == item["id"],
                        OutboxEvent.locked_by == owner,
                        OutboxEvent.status == "processing"
                    )
                )

                if event:

                    event.status = "dispatched"
                    event.dispatched_at = utcnow()

                    event.locked_by = None
                    event.locked_until = None
                    event.last_error = None

                    db.commit()

            dispatched += 1

        except Exception as exc:

            logger.exception(
                "Outbox dispatch failed for event %s",
                item["id"]
            )

            delay = min(
                5 * (2 ** min(item["attempts"] - 1, 6)),
                300
            )

            with session_factory() as db:

                event = db.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.id == item["id"],
                        OutboxEvent.locked_by == owner
                    )
                )

                if event:

                    event.status = "pending"

                    event.available_at = (
                        utcnow() + timedelta(seconds=delay)
                    )

                    event.locked_by = None
                    event.locked_until = None

                    event.last_error = (
                        f"{type(exc).__name__}: {str(exc)}"
                    )[:2000]

                    db.commit()

    return dispatched