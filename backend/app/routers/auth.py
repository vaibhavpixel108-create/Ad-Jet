import hashlib

import redis
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Workspace
from app.schemas import LoginRequest
from app.security import verify_admin

router = APIRouter(prefix="/api/auth", tags=["authentication"])


def login_counter_key(request: Request):
    ip = request.client.host if request.client else "unknown"
    return f"massmedia:login-failures:{hashlib.sha256(ip.encode()).hexdigest()}"


def check_login_limit(request: Request):
    try:
        client = redis.Redis.from_url(settings.redis_url)
        count = int(client.get(login_counter_key(request)) or 0)
        if count >= 10:
            raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again in 15 minutes.")
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="The sign-in protection service is unavailable. Try again shortly.") from exc


def record_login_failure(request: Request):
    try:
        client = redis.Redis.from_url(settings.redis_url)
        pipe = client.pipeline()
        pipe.incr(login_counter_key(request))
        pipe.expire(login_counter_key(request), 15 * 60)
        pipe.execute()
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="The sign-in protection service is unavailable. Try again shortly.") from exc


def clear_login_failures(request: Request):
    try:
        redis.Redis.from_url(settings.redis_url).delete(login_counter_key(request))
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="The sign-in protection service is unavailable. Try again shortly.") from exc


@router.get("/session")
def session_status(request: Request):
    return {"authenticated": bool(request.session.get("authenticated"))}


@router.post("/login")
def login(body: LoginRequest, request: Request):
    if not settings.admin_password or len(settings.session_secret) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Workspace admin credentials and a 32-character session secret must be configured.")
    check_login_limit(request)
    if not verify_admin(body.username, body.password):
        record_login_failure(request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password.")
    clear_login_failures(request)
    request.session.clear()
    request.session["authenticated"] = True
    request.session["workspace_id"] = settings.default_workspace_id
    with SessionLocal() as db:
        workspace = db.get(Workspace, settings.default_workspace_id)
        if workspace is None:
            db.add(Workspace(id=settings.default_workspace_id, name="Maison Studio"))
            db.commit()
    return {"authenticated": True}


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
