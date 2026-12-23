import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.routers import accounts, analytics, assets, auth, campaigns, oauth, progress, queue

logger = logging.getLogger("massmedia.api")
if len(settings.session_secret) < 32:
    raise RuntimeError(
        "SESSION_SECRET must contain at least 32 characters."
    )

if settings.app_env.lower() == "production" and not settings.session_https_only:
    raise RuntimeError(
        "SESSION_HTTPS_ONLY must be enabled in production."
    )

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="MassMedia Manager API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,Get-Content .\backend\app\schemas.py | Select-Object -First 65
    session_cookie="mm_session",
    max_age=60 * 60 * 12,
    same_site="lax",
    https_only=settings.session_https_only,
)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled request error", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "The server could not complete this request."})


@app.get("/api/health")
def health():
    return {"status": "ok", "meta_configured": settings.meta_configured, "storage_configured": settings.storage_configured, "local_uploads_configured": settings.local_uploads_configured, "publishing_ready": settings.publishing_ready, "token_encryption_configured": bool(settings.token_encryption_key), "environment": settings.app_env}


for router in (auth.router, oauth.router, accounts.router, assets.router, campaigns.router, progress.router, queue.router, analytics.router):
    app.include_router(router)
