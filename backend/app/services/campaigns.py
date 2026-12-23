from datetime import datetime, timezone
from uuid import UUID
from typing import Iterable

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Campaign,
    CampaignReel,
    InstagramAccount,
    MediaAsset,
    Publication,
    PublishJob,
)


JOB_INSERT_BATCH_SIZE = 500


def _unique_uuids(values: Iterable[UUID | str] | None) -> list[UUID]:
    """Normalize UUID inputs and retain their original order."""
    result: list[UUID] = []
    seen: set[UUID] = set()
    for value in values or []:
        try:
            account_id = value if isinstance(value, UUID) else UUID(str(value))
        except (TypeError, ValueError, AttributeError) as exc:
            raise HTTPException(422, "One or more account IDs are invalid.") from exc
        if account_id not in seen:
            seen.add(account_id)
            result.append(account_id)
    return result


def validate_campaign_inputs(
    db: Session,
    workspace_id: str,
    video_asset_id: UUID,
    cover_asset_id: UUID | None,
    account_ids: list[UUID],
    require_accounts: bool = True,
):
    """Validate one video's assets and its selected connected accounts."""
    video = db.scalar(
        select(MediaAsset).where(
            MediaAsset.id == video_asset_id,
            MediaAsset.workspace_id == workspace_id,
            MediaAsset.kind == "video",
        )
    )
    if video is None:
        raise HTTPException(422, "Choose a video uploaded to this workspace.")

    if cover_asset_id:
        cover = db.scalar(
            select(MediaAsset).where(
                MediaAsset.id == cover_asset_id,
                MediaAsset.workspace_id == workspace_id,
                MediaAsset.kind == "cover",
            )
        )
        if cover is None:
            raise HTTPException(
                422, "The cover image is not available in this workspace."
            )

    normalized_ids = _unique_uuids(account_ids)
    if not normalized_ids and not require_accounts:
        return video, []
    if not normalized_ids:
        raise HTTPException(422, "Select at least one connected account.")

    accounts = list(
        db.scalars(
            select(InstagramAccount).where(
                InstagramAccount.id.in_(normalized_ids),
                InstagramAccount.workspace_id == workspace_id,
                InstagramAccount.status == "connected",
            )
        )
    )
    if len(accounts) != len(normalized_ids):
        raise HTTPException(
            422,
            "One or more selected accounts are unavailable or need to be reconnected.",
        )
    return video, accounts


def validate_reel_inputs(
    db: Session,
    workspace_id: str,
    video_asset_id: UUID,
    cover_asset_id: UUID | None,
    account_ids: list[UUID],
    require_accounts: bool = True,
):
    """Validate a Reel's media and its explicitly assigned accounts.

    Niche is intentionally not consulted: any connected workspace account may
    be assigned to any Reel.
    """
    return validate_campaign_inputs(
        db=db,
        workspace_id=workspace_id,
        video_asset_id=video_asset_id,
        cover_asset_id=cover_asset_id,
        account_ids=account_ids,
        require_accounts=require_accounts,
    )


def _get_or_create_legacy_reel(
    db: Session,
    campaign: Campaign,
    account_ids: list[UUID],
    scheduled_at: datetime | None,
) -> CampaignReel:
    """Keep the old single-video service call working during API migration."""
    reel = db.scalar(
        select(CampaignReel)
        .where(CampaignReel.campaign_id == campaign.id)
        .order_by(CampaignReel.position.asc(), CampaignReel.created_at.asc())
        .limit(1)
    )
    if reel is not None:
        return reel

    # This fallback supports campaigns created through the legacy API. Normal
    # multi-Reel creation should create CampaignReel rows explicitly.
    reel = CampaignReel(
        campaign_id=campaign.id,
        video_asset_id=campaign.video_asset_id,
        cover_asset_id=campaign.cover_asset_id,
        caption=campaign.caption or "",
        scheduled_at=scheduled_at if scheduled_at is not None else campaign.scheduled_at,
        account_ids=[str(account_id) for account_id in account_ids],
        position=0,
    )
    db.add(reel)
    db.flush()
    return reel


def create_jobs(
    db: Session,
    campaign: Campaign,
    account_ids: list[UUID],
    scheduled_at: datetime | None,
    campaign_reel: CampaignReel | None = None,
) -> list[PublishJob]:
    """Create idempotent publishing jobs for one Reel and account set.

    The optional fifth argument preserves existing call sites while the
    campaign router is being upgraded to pass an explicit CampaignReel.
    """
    normalized_ids = _unique_uuids(account_ids)
    if not normalized_ids:
        return []

    reel = campaign_reel or _get_or_create_legacy_reel(
        db, campaign, normalized_ids, scheduled_at
    )
    if reel.campaign_id != campaign.id:
        raise HTTPException(422, "The selected Reel does not belong to this campaign.")

    now = datetime.now(timezone.utc)
    target_status = (
        "scheduled"
        if scheduled_at is not None and scheduled_at > now
        else "queued"
    )

    # Use bounded queries/inserts so campaigns with thousands of target
    # accounts do not require one unbounded IN clause or one huge flush.
    for start in range(0, len(normalized_ids), JOB_INSERT_BATCH_SIZE):
        batch_ids = normalized_ids[start : start + JOB_INSERT_BATCH_SIZE]
        existing_ids = set(
            db.scalars(
                select(PublishJob.account_id).where(
                    PublishJob.campaign_reel_id == reel.id,
                    PublishJob.account_id.in_(batch_ids),
                )
            )
        )
        for account_id in batch_ids:
            if account_id in existing_ids:
                continue
            db.add(
                PublishJob(
                    workspace_id=campaign.workspace_id,
                    campaign_id=campaign.id,
                    campaign_reel_id=reel.id,
                    account_id=account_id,
                    scheduled_at=scheduled_at,
                    status=target_status,
                )
            )
        db.flush()

    jobs: list[PublishJob] = []
    for start in range(0, len(normalized_ids), JOB_INSERT_BATCH_SIZE):
        batch_ids = normalized_ids[start : start + JOB_INSERT_BATCH_SIZE]
        jobs.extend(
            db.scalars(
                select(PublishJob)
                .where(
                    PublishJob.campaign_reel_id == reel.id,
                    PublishJob.account_id.in_(batch_ids),
                )
                .order_by(PublishJob.created_at.asc())
            ).all()
        )
    return jobs


def create_jobs_for_reels(
    db: Session,
    campaign: Campaign,
    reels: list[CampaignReel],
    default_account_ids: list[UUID] | None = None,
    distribution_mode: str = "all",
) -> list[PublishJob]:
    """Fan out one job per Reel-account pair.

    `all`: every Reel is assigned to default_account_ids.
    `custom`: each Reel uses its own CampaignReel.account_ids list.

    Scheduling uses the Reel's schedule first, then the campaign schedule.
    Account niche is never used as an assignment or filtering criterion.
    """
    mode = (distribution_mode or "all").strip().lower()
    if mode not in {"all", "custom"}:
        raise HTTPException(
            422,
            "Unsupported distribution mode. Use 'all' or 'custom'.",
        )
    if not reels:
        raise HTTPException(422, "Add at least one Reel to the campaign.")

    campaign_accounts = _unique_uuids(default_account_ids)
    all_jobs: list[PublishJob] = []
    seen_reel_ids: set[UUID] = set()

    for reel in reels:
        if reel.campaign_id != campaign.id:
            raise HTTPException(422, "A selected Reel belongs to another campaign.")
        if reel.id in seen_reel_ids:
            raise HTTPException(422, "A Reel was included more than once.")
        seen_reel_ids.add(reel.id)

        assigned_ids = (
            campaign_accounts
            if mode == "all"
            else _unique_uuids(reel.account_ids)
        )
        if not assigned_ids:
            raise HTTPException(
                422,
                f"Select at least one account for Reel position {reel.position + 1}.",
            )

        # Re-check workspace ownership and connected status at fan-out time.
        validate_reel_inputs(
            db,
            campaign.workspace_id,
            reel.video_asset_id,
            reel.cover_asset_id,
            assigned_ids,
            require_accounts=True,
        )

        reel.account_ids = [str(account_id) for account_id in assigned_ids]
        effective_schedule = (
            reel.scheduled_at
            if reel.scheduled_at is not None
            else campaign.scheduled_at
        )
        reel.scheduled_at = effective_schedule
        all_jobs.extend(
            create_jobs(
                db,
                campaign,
                assigned_ids,
                effective_schedule,
                campaign_reel=reel,
            )
        )

    return all_jobs


def dispatch_jobs(db: Session, jobs: list[PublishJob]):
    """Store publishing instructions in PostgreSQL.

    The independent outbox dispatcher handles actual Celery dispatch. Keep
    this call in the same transaction as the job writes.
    """
    from app.services.outbox import enqueue_publish_jobs

    return enqueue_publish_jobs(db, jobs)


def campaign_summary(db: Session, campaign: Campaign) -> dict:
    jobs = list(
        db.scalars(
            select(PublishJob).where(PublishJob.campaign_id == campaign.id)
        )
    )
    published = sum(1 for job in jobs if job.status == "published")
    if campaign.status == "draft":
        current_status = "draft"
    elif jobs and all(job.status == "published" for job in jobs):
        current_status = "published"
    elif jobs and all(
        job.status in {"published", "failed", "needs_review", "paused"}
        for job in jobs
    ):
        current_status = "partial" if published else "failed"
    elif any(job.status in {"preparing", "publishing"} for job in jobs):
        current_status = "publishing"
    elif any(job.status == "scheduled" for job in jobs) or (
        campaign.scheduled_at is not None
        and campaign.scheduled_at > datetime.now(timezone.utc)
    ):
        current_status = "scheduled"
    else:
        current_status = campaign.status

    reels = list(
        db.scalars(
            select(CampaignReel)
            .where(CampaignReel.campaign_id == campaign.id)
            .order_by(CampaignReel.position.asc(), CampaignReel.created_at.asc())
        )
    )

    reel_summaries: list[dict] = []
    reel_video_ids: list[UUID] = []
    reel_cover_ids: list[UUID] = []
    for reel in reels:
        video = db.get(MediaAsset, reel.video_asset_id)
        cover = db.get(MediaAsset, reel.cover_asset_id) if reel.cover_asset_id else None
        reel_jobs = [job for job in jobs if job.campaign_reel_id == reel.id]
        reel_published = sum(1 for job in reel_jobs if job.status == "published")
        reel_video_ids.append(reel.video_asset_id)
        if reel.cover_asset_id:
            reel_cover_ids.append(reel.cover_asset_id)
        reel_summaries.append(
            {
                "id": reel.id,
                "position": reel.position,
                "video_asset_id": reel.video_asset_id,
                "cover_asset_id": reel.cover_asset_id,
                "caption": reel.caption,
                "scheduled_at": reel.scheduled_at,
                "account_ids": reel.account_ids or [],
                "video_filename": video.original_filename if video else None,
                "cover_filename": cover.original_filename if cover else None,
                "job_count": len(reel_jobs),
                "published_count": reel_published,
            }
        )

    # Legacy columns remain populated for existing API clients until the
    # schemas and routers are fully migrated. For multi-Reel campaigns these
    # fields represent the first Reel only.
    first_reel = reels[0] if reels else None
    legacy_video_id = first_reel.video_asset_id if first_reel else campaign.video_asset_id
    legacy_cover_id = first_reel.cover_asset_id if first_reel else campaign.cover_asset_id
    video = db.get(MediaAsset, legacy_video_id)
    cover = db.get(MediaAsset, legacy_cover_id) if legacy_cover_id else None

    unique_account_ids = list(dict.fromkeys(job.account_id for job in jobs))
    if not unique_account_ids:
        unique_account_ids = _unique_uuids(campaign.account_ids or [])

    return {
        "id": campaign.id,
        "name": campaign.name,
        "caption": campaign.caption,
        "status": current_status,
        "scheduled_at": campaign.scheduled_at,
        "created_at": campaign.created_at,
        "account_count": len(unique_account_ids),
        "published_count": published,
        "account_ids": [str(value) for value in (campaign.account_ids or unique_account_ids)],
        "video_asset_id": legacy_video_id,
        "cover_asset_id": legacy_cover_id,
        "video_filename": video.original_filename if video else None,
        "cover_filename": cover.original_filename if cover else None,
        "reel_count": len(reels),
        "job_count": len(jobs),
        "reels": reel_summaries,
    }


def publish_record(db: Session, job: PublishJob, media_id: str):
    existing = db.scalar(
        select(Publication).where(Publication.job_id == job.id)
    )
    if existing:
        return existing
    publication = Publication(
        job_id=job.id,
        campaign_id=job.campaign_id,
        account_id=job.account_id,
        ig_media_id=media_id,
    )
    db.add(publication)
    return publication
