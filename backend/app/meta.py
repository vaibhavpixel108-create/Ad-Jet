from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests

from app.config import settings

GRAPH_BASE = "https://graph.instagram.com"
OAUTH_AUTHORIZE = "https://www.instagram.com/oauth/authorize"
OAUTH_EXCHANGE = "https://api.instagram.com/oauth/access_token"


@dataclass
class MetaAPIError(Exception):
    message: str
    code: str | None = None
    status_code: int | None = None
    transient: bool = False
    retry_after_seconds: int | None = None

    def __str__(self):
        return self.message


def _json_response(response: requests.Response) -> dict[str, Any]:
    retry_after = None
    retry_after_header = response.headers.get("Retry-After")
    if retry_after_header:
        try:
            retry_after = max(0, int(float(retry_after_header)))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after_header)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                retry_after = max(0, int((retry_at - datetime.now(timezone.utc)).total_seconds()))
            except (TypeError, ValueError, OverflowError):
                retry_after = None
    try:
        data = response.json()
    except ValueError as exc:
        raise MetaAPIError(f"Meta returned a non-JSON response ({response.status_code}).", status_code=response.status_code, transient=response.status_code == 429 or response.status_code >= 500, retry_after_seconds=retry_after) from exc
    error = data.get("error")
    if not error and isinstance(data.get("data"), list) and data["data"]:
        error = data["data"][0].get("error")
    if not response.ok or error:
        error = error or {}
        code = str(error.get("code") or error.get("error_subcode") or "") or None
        if response.status_code == 429 and not code:
            code = "rate_limited"
        transient = response.status_code == 429 or response.status_code >= 500 or code in {"4", "17", "32", "80002"}
        raise MetaAPIError(error.get("message") or error.get("error_message") or data.get("error_message") or f"Meta API request failed ({response.status_code}).", code=code or (str(data.get("code")) if data.get("code") else None), status_code=response.status_code, transient=transient, retry_after_seconds=retry_after)
    return data


def _url(path: str) -> str:
    version = settings.meta_api_version.strip("/")
    return f"{GRAPH_BASE}/{version}/{path.lstrip('/')}"


def graph_get(path: str, token: str, params: dict | None = None, timeout: int = 30) -> dict:
    try:
        response = requests.get(_url(path), params=params or {}, headers={"Authorization": f"Bearer {token}"}, timeout=timeout)
    except requests.RequestException as exc:
        raise MetaAPIError("Could not reach Meta. Check the network and try again.", transient=True) from exc
    return _json_response(response)


def graph_post(path: str, token: str, data: dict, timeout: int = 45) -> dict:
    try:
        response = requests.post(_url(path), data=data, headers={"Authorization": f"Bearer {token}"}, timeout=timeout)
    except requests.RequestException as exc:
        raise
    return _json_response(response)


def exchange_code(code: str) -> dict:
    try:
        response = requests.post(OAUTH_EXCHANGE, data={
            "client_id": settings.meta_app_id,
            "client_secret": settings.meta_app_secret,
            "grant_type": "authorization_code",
            "redirect_uri": settings.meta_redirect_uri,
            "code": code,
        }, timeout=30)
    except requests.RequestException as exc:
        raise MetaAPIError("Could not reach Meta token exchange.", transient=True) from exc
    data = _json_response(response)
    if isinstance(data.get("data"), list) and data["data"]:
        return data["data"][0]
    return data


def exchange_long_lived(short_token: str) -> dict:
    try:
        response = requests.get(f"{GRAPH_BASE}/access_token", params={"grant_type": "ig_exchange_token", "client_secret": settings.meta_app_secret, "access_token": short_token}, timeout=30)
    except requests.RequestException as exc:
        raise MetaAPIError("Could not reach Meta long-lived token exchange.", transient=True) from exc
    return _json_response(response)


def refresh_long_lived(token: str) -> dict:
    try:
        response = requests.get(f"{GRAPH_BASE}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30)
    except requests.RequestException as exc:
        raise MetaAPIError("Could not reach Meta token refresh.", transient=True) from exc
    return _json_response(response)


def fetch_profile(token: str, ig_user_id: str | None = None) -> dict:
    path = f"{ig_user_id}" if ig_user_id else "me"
    params = {"fields": "user_id,username,account_type,profile_picture_url,followers_count"}
    try:
        return graph_get(path, token, params=params)
    except MetaAPIError as first:
        if first.code not in {"100", "2500"}:
            raise
        return graph_get(path, token, params={"fields": "id,username,account_type,profile_picture_url"})


def create_reel_container(ig_user_id: str, token: str, video_url: str, caption: str, cover_url: str | None) -> str:
    body = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
    if cover_url:
        body["cover_url"] = cover_url
    result = graph_post(f"{ig_user_id}/media", token, body)
    if not result.get("id"):
        raise MetaAPIError("Meta did not return a Reel container ID.")
    return str(result["id"])


def container_status(container_id: str, token: str) -> str:
    result = graph_get(container_id, token, params={"fields": "status_code"})
    return str(result.get("status_code", "UNKNOWN"))


def check_publish_quota(ig_user_id: str, token: str) -> tuple[bool, int | None]:
    result = graph_get(f"{ig_user_id}/content_publishing_limit", token)
    items = result.get("data", [])
    entry = items[0] if isinstance(items, list) and items else result
    used = entry.get("quota_usage")
    total = entry.get("quota_total")
    if total is None:
        total = (entry.get("config") or {}).get("quota_total")
    if used is None or total is None:
        raise MetaAPIError("Meta did not return complete publishing quota data; this account was not published to.", code="quota_unavailable")
    try:
        remaining = max(0, int(total) - int(used))
    except (TypeError, ValueError) as exc:
        raise MetaAPIError("Meta returned invalid publishing quota data; this account was not published to.", code="quota_unavailable") from exc
    return remaining > 0, remaining


def publish_container(ig_user_id: str, token: str, container_id: str) -> str:
    result = graph_post(f"{ig_user_id}/media_publish", token, {"creation_id": container_id}, timeout=60)
    if not result.get("id"):
        raise MetaAPIError("Meta did not return the published media ID.")
    return str(result["id"])


def read_account_insights(ig_user_id: str, token: str) -> dict:
    return graph_get(f"{ig_user_id}/insights", token, params={"metric": "reach,profile_views,total_interactions", "period": "day"})


def read_media_insights(media_id: str, token: str) -> dict:
    return graph_get(media_id + "/insights", token, params={"metric": "views,reach,likes,comments,saved,shares"})
