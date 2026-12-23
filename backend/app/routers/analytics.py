from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Campaign, InstagramAccount, InsightSnapshot, Publication, PublishJob
from app.security import require_workspace

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _number(metrics: dict, *keys: str) -> int:
    for key in keys:
        value = metrics.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    return 0


def _has_metric(metrics: dict, *keys: str) -> bool:
    return any(isinstance(metrics.get(key), (int, float)) for key in keys)


@router.get("")
def get_analytics(workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    accounts = list(db.scalars(select(InstagramAccount).where(InstagramAccount.workspace_id == workspace_id, InstagramAccount.status != "disconnected")))
    account_map = {account.id: account for account in accounts}
    account_count = sum(1 for account in accounts if account.status == "connected")
    publications = list(db.scalars(select(Publication).join(Campaign, Campaign.id == Publication.campaign_id).where(Campaign.workspace_id == workspace_id, Publication.published_at >= cutoff)))
    jobs = list(db.scalars(select(PublishJob).where(PublishJob.workspace_id == workspace_id)))
    successful = sum(1 for item in publications)
    failed = sum(1 for job in jobs if job.status in {"failed", "needs_review"})
    pending = sum(1 for job in jobs if job.status in {"queued", "scheduled", "preparing", "publishing"})

    snapshots = list(db.scalars(select(InsightSnapshot).where(InsightSnapshot.workspace_id == workspace_id, InsightSnapshot.recorded_at >= cutoff).order_by(InsightSnapshot.recorded_at.desc())))
    account_latest, media_latest = {}, {}
    for snapshot in snapshots:
        if snapshot.publication_id:
            media_latest.setdefault(snapshot.publication_id, snapshot)
        else:
            account_latest.setdefault(snapshot.account_id, snapshot)
    media_metrics = [row.metrics for row in media_latest.values() if row.metrics]
    account_metrics = [row.metrics for row in account_latest.values() if row.metrics]
    view_keys = ("views", "total_views", "video_views", "plays")
    reach_keys = ("reach", "accounts_reached")
    interaction_keys = ("likes", "comments", "saved", "saves", "shares")
    views_available = any(_has_metric(metric, *view_keys) for metric in media_metrics)
    media_reach_available = any(_has_metric(metric, *reach_keys) for metric in media_metrics)
    account_reach_available = any(_has_metric(metric, *reach_keys) for metric in account_metrics)
    media_interactions_available = any(_has_metric(metric, *interaction_keys) for metric in media_metrics)
    account_interactions_available = any(_has_metric(metric, "total_interactions", "accounts_engaged") for metric in account_metrics)
    views = sum(_number(metric, *view_keys) for metric in media_metrics)
    media_reach = sum(_number(metric, *reach_keys) for metric in media_metrics)
    reach = media_reach if media_reach_available else sum(_number(metric, *reach_keys) for metric in account_metrics)
    media_engagements = sum(_number(metric, "likes") + _number(metric, "comments") + _number(metric, "saved", "saves") + _number(metric, "shares") for metric in media_metrics)
    engagements = media_engagements if media_interactions_available else sum(_number(metric, "total_interactions", "accounts_engaged") for metric in account_metrics)
    engagement_breakdown = {
        "likes": sum(_number(metric, "likes") for metric in media_metrics),
        "comments": sum(_number(metric, "comments") for metric in media_metrics),
        "saves": sum(_number(metric, "saved", "saves") for metric in media_metrics),
        "shares": sum(_number(metric, "shares") for metric in media_metrics),
    }

    per_account: dict = {}
    for snapshot in snapshots:
        if not snapshot.publication_id or not snapshot.metrics:
            continue
        account = account_map.get(snapshot.account_id)
        if not account:
            continue
        row = per_account.setdefault(account.id, {"id": str(account.id), "username": account.username, "niche": account.niche, "profile_picture_url": account.profile_picture_url, "views": None, "reach": None, "engagements": None, "published": 0})
        if _has_metric(snapshot.metrics, *view_keys):
            row["views"] = (row["views"] or 0) + _number(snapshot.metrics, *view_keys)
        if _has_metric(snapshot.metrics, *reach_keys):
            row["reach"] = (row["reach"] or 0) + _number(snapshot.metrics, *reach_keys)
        if _has_metric(snapshot.metrics, *interaction_keys):
            row["engagements"] = (row["engagements"] or 0) + _number(snapshot.metrics, "likes") + _number(snapshot.metrics, "comments") + _number(snapshot.metrics, "saved", "saves") + _number(snapshot.metrics, "shares")
    for publication in publications:
        if publication.account_id in per_account:
            per_account[publication.account_id]["published"] += 1
        elif publication.account_id in account_map:
            account = account_map[publication.account_id]
            per_account[account.id] = {"id": str(account.id), "username": account.username, "niche": account.niche, "profile_picture_url": account.profile_picture_url, "views": None, "reach": None, "engagements": None, "published": 1}
    top_accounts = sorted(per_account.values(), key=lambda item: (item["views"] is not None, item["views"] or 0), reverse=True)[:20]
    return {
        "connected_accounts": account_count,
        "successful_publications": successful,
        "failed_publications": failed,
        "pending_publications": pending,
        "views": views if views_available else None,
        "reach": reach if media_reach_available or account_reach_available else None,
        "engagements": engagements if media_interactions_available or account_interactions_available else None,
        "engagement_breakdown": engagement_breakdown if media_interactions_available else None,
        "insights_available": bool(media_metrics or account_metrics),
        "daily_average": round(successful / 30, 1),
        "top_accounts": top_accounts,
        "last_synced_at": snapshots[0].recorded_at if snapshots else None,
    }
