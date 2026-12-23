from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import JobLease


# A long enough lease for current bounded Meta API operations. The worker
# renews this lease before each major external operation.
LEASE_TTL_SECONDS = 45 * 60


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def acquire_job_lease(job_id: UUID, owner: str) -> bool:
    """Acquire a lease if none exists or the previous lease has expired."""
    now = utcnow()
    lease_until = now + timedelta(seconds=LEASE_TTL_SECONDS)

    statement = (
        insert(JobLease)
        .values(
            job_id=job_id,
            owner=owner,
            lease_until=lease_until,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[JobLease.job_id],
            set_={
                "owner": owner,
                "lease_until": lease_until,
                "updated_at": now,
            },
            where=JobLease.lease_until <= now,
        )
        .returning(JobLease.job_id)
    )

    with SessionLocal() as db:
        acquired_id = db.execute(statement).scalar_one_or_none()
        db.commit()
        return acquired_id is not None


def renew_job_lease(job_id: UUID, owner: str) -> bool:
    """Renew only a currently unexpired lease owned by this worker."""
    now = utcnow()
    statement = (
        update(JobLease)
        .where(
            JobLease.job_id == job_id,
            JobLease.owner == owner,
            JobLease.lease_until > now,
        )
        .values(
            lease_until=now + timedelta(seconds=LEASE_TTL_SECONDS),
            updated_at=now,
        )
    )

    with SessionLocal() as db:
        result = db.execute(statement)
        db.commit()
        return result.rowcount == 1


def release_job_lease(job_id: UUID, owner: str) -> bool:
    """Release only the lease owned by this worker."""
    statement = delete(JobLease).where(
        JobLease.job_id == job_id,
        JobLease.owner == owner,
    )

    with SessionLocal() as db:
        result = db.execute(statement)
        db.commit()
        return result.rowcount == 1
