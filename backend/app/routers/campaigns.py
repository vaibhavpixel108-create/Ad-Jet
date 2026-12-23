from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Campaign, InstagramAccount, PublishJob
from app.schemas import CampaignCreate, CampaignOut, PublishDraftRequest
from app.security import require_workspace
from app.services.campaigns import campaign_summary, create_jobs, dispatch_jobs, validate_campaign_inputs

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


@router.get("")
def list_campaigns(workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db), limit: int = Query(1000, ge=1, le=1000), offset: int = Query(0, ge=0)):
    query = select(Campaign).where(Campaign.workspace_id == workspace_id).order_by(Campaign.created_at.desc()).offset(offset).limit(limit)
    campaigns = list(db.scalars(query))
    total = db.scalar(select(func.count()).select_from(Campaign).where(Campaign.workspace_id == workspace_id)) or 0
    return {"items": [campaign_summary(db, campaign) for campaign in campaigns], "total": total, "limit": limit, "offset": offset}


@router.post("", status_code=201)
def create_campaign(
    body: CampaignCreate,
    workspace_id: str = Depends(require_workspace),
    db: Session = Depends(get_db),
):
    video, accounts = validate_campaign_inputs(
        db,
        workspace_id,
        body.video_asset_id,
        body.cover_asset_id,
        body.account_ids,
        require_accounts=not body.save_as_draft,
    )

    if not body.save_as_draft and not body.publishing_authorized:
        raise HTTPException(
            422,
            "Confirm that you are authorized to publish this Reel from every selected account."
        )

    scheduled_at = body.scheduled_at

    if scheduled_at and scheduled_at.tzinfo is None:
        raise HTTPException(
            422,
            "Scheduled time must include a timezone."
        )

    if not body.save_as_draft and not settings.publishing_ready:
        raise HTTPException(
            503,
            "Live publishing is not ready. Configure Meta OAuth, token encryption, and public S3-compatible media storage."
        )

    campaign = Campaign(
        workspace_id=workspace_id,
        name=body.name.strip(),
        caption=body.caption,
        video_asset_id=video.id,
        cover_asset_id=body.cover_asset_id,
        account_ids=[str(account.id) for account in accounts],
        status=(
            "draft"
            if body.save_as_draft
            else (
                "scheduled"
                if scheduled_at and scheduled_at > datetime.now(timezone.utc)
                else "queued"
            )
        ),
        publishing_authorized_at=(
            datetime.now(timezone.utc)
            if body.publishing_authorized
            else None
        ),
        scheduled_at=scheduled_at,
    )

    db.add(campaign)
    db.flush()

    jobs = []

    if not body.save_as_draft:
        jobs = create_jobs(
            db,
            campaign,
            [account.id for account in accounts],
            scheduled_at,
        )

    if jobs:
        dispatch_jobs(db, jobs)

    db.commit()

    return CampaignOut.model_validate(
        campaign_summary(db, campaign)
    )
@router.post("/{campaign_id}/publish", status_code=202)
def publish_draft(
    campaign_id: UUID,
    body: PublishDraftRequest,
    workspace_id: str = Depends(require_workspace),
    db: Session = Depends(get_db),
):
    if not settings.publishing_ready:
        raise HTTPException(
            503,
            "Live publishing is not ready. Configure Meta OAuth, token encryption, and public S3-compatible media storage."
        )

    if not body.publishing_authorized:
        raise HTTPException(
            422,
            "Confirm that you are authorized to publish this Reel from every selected account."
        )

    campaign = db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace_id,
        )
    )

    if campaign is None:
        raise HTTPException(
            404,
            "Campaign not found."
        )

    if campaign.status != "draft":
        raise HTTPException(
            409,
            "Only a draft campaign can be published."
        )

    ids = [
        UUID(item)
        for item in campaign.account_ids
    ]

    _, accounts = validate_campaign_inputs(
        db,
        workspace_id,
        campaign.video_asset_id,
        campaign.cover_asset_id,
        ids,
    )

    jobs = create_jobs(
        db,
        campaign,
        [account.id for account in accounts],
        None,
    )

    campaign.status = "queued"

    campaign.publishing_authorized_at = datetime.now(
        timezone.utc
    )

    campaign.scheduled_at = None

    # Save publishing instructions into PostgreSQL
    # within the same transaction.
    dispatch_jobs(db, jobs)

    db.commit()

    return CampaignOut.model_validate(
        campaign_summary(db, campaign)
    )

