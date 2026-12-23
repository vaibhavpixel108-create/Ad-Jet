import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import redis
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.meta import OAUTH_AUTHORIZE, MetaAPIError, exchange_code, exchange_long_lived, fetch_profile
from app.models import InstagramAccount, PublishJob, Workspace
from app.security import encrypt_token, require_workspace
from app.services.campaigns import dispatch_jobs

router = APIRouter(prefix="/api/oauth", tags=["Meta OAuth"])
logger = logging.getLogger("massmedia.oauth")


def redis_client():
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


@router.get("/start")
def start_oauth(workspace_id: str = Depends(require_workspace)):
    if not settings.meta_configured:
        raise HTTPException(status_code=503, detail="Meta OAuth is not configured. Add META_APP_ID, META_APP_SECRET, and META_REDIRECT_URI.")
    state = secrets.token_urlsafe(32)
    try:
        redis_client().setex(f"oauth:state:{state}", settings.oauth_state_ttl_seconds, workspace_id)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="The OAuth state service is unavailable. Try again shortly.") from exc
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": settings.meta_redirect_uri,
        "response_type": "code",
        "scope": settings.meta_scopes,
        "state": state,
        "enable_fb_login": "false",
    }
    return {"authorization_url": f"{OAUTH_AUTHORIZE}?{urlencode(params)}"}


@router.get("/callback")
def oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    redirect = f"{settings.frontend_origin}/?oauth=error"
    if error:
        return RedirectResponse(redirect + "&reason=cancelled", status_code=303)
    if not code or not state:
        return RedirectResponse(redirect + "&reason=invalid_callback", status_code=303)
    try:
        workspace_id = redis_client().getdel(f"oauth:state:{state}")
    except redis.RedisError:
        workspace_id = None
    if not workspace_id:
        return RedirectResponse(redirect + "&reason=state", status_code=303)
    if not settings.meta_configured or not settings.token_encryption_key:
        return RedirectResponse(redirect + "&reason=configuration", status_code=303)
    try:
        short = exchange_code(code)
        short_token = short.get("access_token")
        if not short_token:
            raise MetaAPIError("Meta did not return an access token.")
        long = exchange_long_lived(short_token)
        token = long.get("access_token")
        expires_in = int(long.get("expires_in", 0))
        if not token or expires_in <= 0:
            raise MetaAPIError("Meta did not return a long-lived token.")
        profile = fetch_profile(token, short.get("user_id"))
        account_type = (profile.get("account_type") or "").upper()
        if account_type not in {"BUSINESS", "CREATOR", "MEDIA_CREATOR", "PROFESSIONAL"}:
            raise MetaAPIError("Only eligible Instagram Professional accounts can connect.")
        ig_user_id = str(profile.get("user_id") or profile.get("id") or short.get("user_id") or "")
        if not ig_user_id or not profile.get("username"):
            raise MetaAPIError("Meta did not return the Instagram account profile.")
        workspace = db.get(Workspace, workspace_id)
        if workspace is None:
            db.add(Workspace(id=workspace_id, name="Maison Studio"))
            db.flush()
        account = db.scalar(select(InstagramAccount).where(InstagramAccount.workspace_id == workspace_id, InstagramAccount.ig_user_id == ig_user_id))
        if account is None:
            connected_count = db.scalar(select(func.count()).select_from(InstagramAccount).where(InstagramAccount.workspace_id == workspace_id, InstagramAccount.status != "disconnected")) or 0
            if connected_count >= 1000:
                raise MetaAPIError("This workspace already has 1,000 connected accounts.")
            account = InstagramAccount(workspace_id=workspace_id, ig_user_id=ig_user_id, username=profile["username"], account_type=account_type, access_token_encrypted="", token_expires_at=datetime.now(timezone.utc))
            db.add(account)
        account.username = profile["username"]
        account.full_name = profile.get("name")
        account.profile_picture_url = profile.get("profile_picture_url")
        account.account_type = account_type
        account.followers_count = profile.get("followers_count")
        account.access_token_encrypted = encrypt_token(token)
        account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        account.permissions = short.get("permissions", []) if isinstance(short.get("permissions"), list) else str(short.get("permissions", "")).split(",")
        account.status = "connected"
        account.last_error = None
        db.commit()
        pending = list(db.scalars(select(PublishJob).where(PublishJob.account_id == account.id, PublishJob.status == "paused", PublishJob.error_code == "token_unavailable")))
        for job in pending:
            job.status = "queued"
            job.error_code = None
            job.error_message = None
        if pending:
            db.commit()
            dispatch_jobs(pending)
            db.commit()
    except MetaAPIError as exc:
        db.rollback()
        logger.warning("Meta OAuth callback rejected (code=%s)", exc.code or "unavailable")
        return RedirectResponse(redirect + "&reason=meta", status_code=303)
    except Exception as exc:
        db.rollback()
        logger.warning("Meta OAuth callback failed (exception_type=%s)", type(exc).__name__)
        return RedirectResponse(redirect + "&reason=meta", status_code=303)
    return RedirectResponse(f"{settings.frontend_origin}/?oauth=connected", status_code=303)
