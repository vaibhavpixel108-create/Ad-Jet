import hmac
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, status

from app.config import settings


def _fernet() -> Fernet:
    if not settings.token_encryption_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(settings.token_encryption_key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY must be a Fernet key") from exc


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_token(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("Stored token could not be decrypted; restore the configured encryption key") from exc


def verify_admin(username: str, password: str) -> bool:
    if not settings.admin_password:
        return False
    return hmac.compare_digest(username.encode("utf-8"), settings.admin_username.encode("utf-8")) and hmac.compare_digest(password.encode("utf-8"), settings.admin_password.encode("utf-8"))


def require_workspace(request: Request) -> str:
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to the workspace.")
    workspace_id = request.session.get("workspace_id")
    if not workspace_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Workspace session is missing.")
    return workspace_id


def access_token_expires_soon(expires_at: datetime) -> bool:
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return (expires_at - datetime.now(timezone.utc)).total_seconds() < 7 * 24 * 3600
