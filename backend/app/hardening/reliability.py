from datetime import datetime, timedelta, timezone
import random

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .models import JobLease


class SafeToRetryError(Exception):
    """Use only when the operation is known not to have been published."""


class AmbiguousPublishOutcome(Exception):
    """The final publish request may have succeeded; require reconciliation/manual review."""


class PermanentPublishError(Exception):
    """A known non-retryable failure, such as invalid media or insufficient permission."""


def acquire_job_lease(db: Session, *, job_id: str, worker_id: str, lease_seconds: int) -> bool:
    """Atomically acquire or take over an expired lease (PostgreSQL only)."""
    now = datetime.now(timezone.utc)
    stmt = pg_insert(JobLease).values(
        job_id=str(job_id),
        owner=worker_id,
        lease_until=now + timedelta(seconds=lease_seconds),
        updated_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[JobLease.job_id],
        set_={
            "owner": worker_id,
            "lease_until": now + timedelta(seconds=lease_seconds),
            "updated_at": now,
        },
        where=JobLease.lease_until < now,
    ).returning(JobLease.job_id)
    return db.execute(stmt).scalar_one_or_none() is not None


def renew_job_lease(db: Session, *, job_id: str, worker_id: str, lease_seconds: int) -> bool:
    now = datetime.now(timezone.utc)
    stmt = (
        update(JobLease)
        .where(
            JobLease.job_id == str(job_id),
            JobLease.owner == worker_id,
            JobLease.lease_until > now,
        )
        .values(lease_until=now + timedelta(seconds=lease_seconds), updated_at=now)
    )
    result = db.execute(stmt)
    return result.rowcount == 1


def release_job_lease(db: Session, *, job_id: str, worker_id: str) -> bool:
    result = db.execute(
        delete(JobLease).where(
            JobLease.job_id == str(job_id),
            JobLease.owner == worker_id,
        )
    )
    return result.rowcount == 1


def retry_delay_seconds(attempt: int, *, base: int = 5, cap: int = 900, jitter: float = 0.25) -> int:
    """Exponential backoff with bounded positive/negative jitter."""
    if attempt < 1:
        raise ValueError("attempt must be >= 1")
    raw = min(cap, base * (2 ** min(attempt - 1, 16)))
    spread = raw * jitter
    return max(1, int(raw + random.uniform(-spread, spread)))


def classify_publish_exception(exc: Exception) -> str:
    """Map explicit publishing exceptions to safe operational states.

    Unknown exceptions fail closed as `needs_review`; do not guess that retry is safe.
    """
    if isinstance(exc, SafeToRetryError):
        return "retry"
    if isinstance(exc, PermanentPublishError):
        return "failed"
    if isinstance(exc, AmbiguousPublishOutcome):
        return "needs_review"
    return "needs_review"
