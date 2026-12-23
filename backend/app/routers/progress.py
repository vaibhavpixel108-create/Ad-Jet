from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Campaign, PublishJob
from app.security import require_workspace

router = APIRouter(prefix="/api/campaigns", tags=["campaign progress"])


@router.get("/{campaign_id}/progress")
def campaign_progress(campaign_id: UUID, workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db)):
    campaign = db.scalar(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == workspace_id))
    if campaign is None:
        raise HTTPException(404, "Campaign not found.")
    counts = dict(db.execute(select(PublishJob.status, func.count(PublishJob.id)).where(PublishJob.campaign_id == campaign.id).group_by(PublishJob.status)).all())
    return {"campaign_id": campaign.id, "total": sum(counts.values()), "statuses": counts}
