from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Campaign, InstagramAccount, Publication, PublishJob
from app.schemas import QueueJobOut, ResolveJobRequest
from app.security import require_workspace
from app.services.campaigns import dispatch_jobs, publish_record


router = APIRouter(prefix="/api", tags=["publishing queue"])


SAFE_RETRY_ERROR_CODES = {
    "queue_unavailable",
    "publishing_limit",
    "container_expired",
    "container_timeout",
    "retry_limit",
    "rate_limited",
    "4",
    "17",
    "32",
    "80002",
}


# ============================================================
# GET PUBLISHING QUEUE
# ============================================================

@router.get("/queue")
def get_queue(
    workspace_id: str = Depends(require_workspace),
    db: Session = Depends(get_db),
    limit: int = Query(1000, ge=1, le=2000),
    offset: int = Query(0, ge=0),
):
    rows = db.execute(
        select(
            PublishJob,
            Campaign,
            InstagramAccount
        )
        .join(
            Campaign,
            Campaign.id == PublishJob.campaign_id
        )
        .join(
            InstagramAccount,
            InstagramAccount.id == PublishJob.account_id
        )
        .where(
            PublishJob.workspace_id == workspace_id
        )
        .order_by(
            PublishJob.created_at.desc()
        )
        .offset(offset)
        .limit(limit)
    ).all()

    items = []

    for job, campaign, account in rows:

        items.append(
            QueueJobOut(
                id=job.id,
                campaign_id=campaign.id,
                campaign_name=campaign.name,

                account={
                    "id": account.id,
                    "username": account.username,
                    "full_name": account.full_name,
                    "niche": account.niche,
                    "profile_picture_url": account.profile_picture_url,
                },

                status=job.status,
                scheduled_at=job.scheduled_at,
                published_media_id=job.published_media_id,

                error_code=job.error_code,
                error_message=job.error_message,

                attempts=job.attempts,
                retry_count=job.retry_count,

                created_at=job.created_at,
                updated_at=job.updated_at,
            ).model_dump(mode="json")
        )

    status_rows = db.execute(
        select(
            PublishJob.status,
            func.count(PublishJob.id)
        )
        .where(
            PublishJob.workspace_id == workspace_id
        )
        .group_by(
            PublishJob.status
        )
    ).all()

    statuses = dict(status_rows)

    return {
        "items": items,
        "total": sum(statuses.values()),
        "statuses": statuses,
        "limit": limit,
        "offset": offset,
    }


# ============================================================
# RETRY FAILED PUBLISHING JOBS
# ============================================================

@router.post("/campaigns/{campaign_id}/retry", status_code=202)
def retry_failed(
    campaign_id: UUID,
    workspace_id: str = Depends(require_workspace),
    db: Session = Depends(get_db),
):

    if not settings.meta_configured:
        raise HTTPException(
            503,
            "Meta publishing is not configured."
        )

    candidates = list(
        db.scalars(
            select(PublishJob).where(
                PublishJob.workspace_id == workspace_id,
                PublishJob.campaign_id == campaign_id,
                PublishJob.status == "failed",
                PublishJob.error_code.in_(SAFE_RETRY_ERROR_CODES),
                PublishJob.retry_count < 5,
            )
        )
    )

    jobs = []
    reconciled = 0

    for job in candidates:

        # Check whether publication already exists.
        publication = db.scalar(
            select(Publication).where(
                Publication.job_id == job.id
            )
        )

        if publication:

            job.status = "published"
            job.published_media_id = publication.ig_media_id

            job.error_code = None
            job.error_message = None

            reconciled += 1
            continue

        # Reset only known safe failures.
        job.status = "queued"

        job.error_code = None
        job.error_message = None

        job.retry_count += 1

        jobs.append(job)

    if not jobs:

        db.commit()

        if reconciled:
            return {
                "queued": 0,
                "reconciled_as_published": reconciled,
            }

        raise HTTPException(
            409,
            "No safely retryable jobs were found. "
            "Review-needed jobs require manual verification."
        )

    # Create outbox events in the current transaction.
    dispatch_jobs(db, jobs)

    # Commit jobs and outbox events together.
    db.commit()

    return {
        "queued": len(jobs),
        "reconciled_as_published": reconciled,
    }


# ============================================================
# RESOLVE UNCERTAIN PUBLISHING JOB
# ============================================================

@router.post("/queue/{job_id}/resolve", status_code=200)
def resolve_uncertain(
    job_id: UUID,
    body: ResolveJobRequest,
    workspace_id: str = Depends(require_workspace),
    db: Session = Depends(get_db),
):

    job = db.scalar(
        select(PublishJob).where(
            PublishJob.id == job_id,
            PublishJob.workspace_id == workspace_id,
        )
    )

    if job is None:
        raise HTTPException(
            404,
            "Job not found."
        )

    if job.status != "needs_review":
        raise HTTPException(
            409,
            "Only a review-needed job can be resolved."
        )

    # CASE 1: Operator confirms publication succeeded.
    if body.published:

        job.published_media_id = body.published_media_id

        publish_record(
            db,
            job,
            body.published_media_id
        )

        job.status = "published"

        job.error_code = None
        job.error_message = None

        db.commit()

        return {
            "status": job.status
        }

    # CASE 2: Operator confirms publication did not happen.
    if not settings.meta_configured:
        raise HTTPException(
            503,
            "Meta is not configured."
        )

    job.status = "queued"

    job.error_code = None
    job.error_message = None

    # Create a durable outbox event instead of
    # directly sending the task to Celery.
    dispatch_jobs(db, [job])

    db.commit()

    return {
        "status": job.status
    }