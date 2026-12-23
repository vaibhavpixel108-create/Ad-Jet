import time
import random
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import redis
from celery.exceptions import MaxRetriesExceededError, Retry
from sqlalchemy import select

from app.celery_app import celery
from app.config import settings
from app.database import SessionLocal
from app.meta import MetaAPIError, check_publish_quota, container_status, create_reel_container, graph_get, publish_container, read_account_insights, read_media_insights, refresh_long_lived
from app.models import Campaign, InstagramAccount, InsightSnapshot, MediaAsset, Publication, PublishJob
from app.security import access_token_expires_soon, decrypt_token, encrypt_token
from app.services.campaigns import publish_record
from app.storage import signed_media_url

MAX_PUBLISH_RETRIES = 5
_RELEASE_LOCK_SCRIPT = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end"


def _queue_client():
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def _retry_delay(retries: int, retry_after_seconds: int | None = None) -> int:
    base = min(15 * (2 ** retries), 15 * 60)
    jitter = random.randint(0, max(1, min(30, base // 4)))
    return max(base + jitter, retry_after_seconds or 0)


def _set_job_error(job, status: str, message: str, code: str | None = None):
    job.status = status
    job.error_message = message[:2000]
    job.error_code = code

def _renew_job_lease_or_retry(task, job_id: str, owner: str):
    """Renew the current task's PostgreSQL lease before an external API step."""
    from app.services.job_leases import renew_job_lease

    try:
        renewed = renew_job_lease(UUID(job_id), owner)
    except Exception as exc:
        raise task.retry(
            exc=exc,
            countdown=30,
            max_retries=MAX_PUBLISH_RETRIES,
        )

    if not renewed:
        raise task.retry(
            countdown=15,
            max_retries=MAX_PUBLISH_RETRIES,
        )

def _refresh_account_token(db, account: InstagramAccount) -> str | None:
    token = decrypt_token(account.access_token_encrypted)
    if not access_token_expires_soon(account.token_expires_at):
        return token
    if account.token_expires_at <= datetime.now(timezone.utc):
        account.status = "reauthorization_required"
        account.last_error = "The Meta access token expired. Reconnect this Instagram account."
        return None
    try:
        refreshed = refresh_long_lived(token)
    except MetaAPIError as exc:
        account.last_error = f"Token refresh failed: {exc.message}"
        if exc.code == "190":
            account.status = "reauthorization_required"
        elif exc.transient:
            raise
        else:
            account.status = "reauthorization_required"
        return None
    account.access_token_encrypted = encrypt_token(refreshed["access_token"])
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(refreshed.get("expires_in", 60 * 24 * 60 * 60)))
    account.last_error = None
    account.status = "connected"
    db.commit()
    return refreshed["access_token"]


@celery.task(bind=True, name="app.tasks.publish_reel", max_retries=MAX_PUBLISH_RETRIES, acks_late=True)
def publish_reel(self, job_id: str):
    lock_key = f"massmedia:publish-lock:{job_id}"
    lock_token = uuid4().hex
    lock_client = None
    account_lock_key = None
    account_lock_acquired = False
    try:
        lock_client = _queue_client()
        locked = lock_client.set(lock_key, lock_token, nx=True, ex=30 * 60)
    except redis.RedisError:
        raise self.retry(countdown=30, max_retries=MAX_PUBLISH_RETRIES)
    if not locked:
        return {"status": "already_running"}

    publish_started = False
    lease_acquired = False
    lease_owner = f"{self.request.id or 'publish'}:{uuid4().hex}"

    try:
        with SessionLocal() as db:
            job = db.get(PublishJob, UUID(job_id))
            if job is None:
                return {"status": "missing"}
            existing_publication = db.scalar(select(Publication).where(Publication.job_id == job.id))
            if existing_publication:
                job.status = "published"
                job.published_media_id = existing_publication.ig_media_id
                job.error_code = None
                job.error_message = None
                db.commit()
                return {"status": "published", "media_id": existing_publication.ig_media_id}
            if job.status in {"failed", "needs_review", "paused"}:
                return {"status": job.status}
            if job.status not in {"queued", "scheduled", "preparing", "publishing"}:
                return {"status": job.status}

            # The lease row has a foreign key to publish_jobs, so acquire it only
            # after confirming that this job exists. Redis remains the fast lock;
            # PostgreSQL lease ownership is the durable recovery record.
            from app.services.job_leases import acquire_job_lease

            try:
                lease_acquired = acquire_job_lease(UUID(job_id), lease_owner)
            except Exception as exc:
                raise self.retry(
                    exc=exc,
                    countdown=30,
                    max_retries=MAX_PUBLISH_RETRIES,
                )

            if not lease_acquired:
                return {"status": "lease_held"}

            account_lock_key = f"massmedia:publish-account-lock:{job.account_id}"
            try:
                account_lock_acquired = bool(lock_client.set(account_lock_key, lock_token, nx=True, ex=30 * 60))
            except redis.RedisError as exc:
                raise self.retry(exc=exc, countdown=30, max_retries=MAX_PUBLISH_RETRIES)
            if not account_lock_acquired:
                raise self.retry(countdown=30, max_retries=MAX_PUBLISH_RETRIES)
            if job.status == "published" or job.status in {"needs_review", "paused"}:
                return {"status": job.status}
            if job.status == "publishing":
                _set_job_error(job, "needs_review", "A previous worker stopped after the final publish request began. Verify the post in Instagram before resolving this job.", "publish_outcome_unknown")
                db.commit()
                return {"status": job.status}
            campaign = db.get(Campaign, job.campaign_id)
            account = db.get(InstagramAccount, job.account_id)
            if not campaign or not account or account.status != "connected":
                _set_job_error(job, "paused", "Reconnect this Instagram account before resuming its job.", "account_unavailable")
                db.commit()
                return {"status": job.status}
            if job.scheduled_at and job.scheduled_at > datetime.now(timezone.utc):
                return {"status": "scheduled"}
            token = _refresh_account_token(db, account)
            if not token:
                _set_job_error(job, "paused", account.last_error or "Reconnect this Instagram account.", "token_unavailable")
                db.commit()
                return {"status": job.status}
            if not job.container_id:
                video = db.get(MediaAsset, campaign.video_asset_id)
                cover = db.get(MediaAsset, campaign.cover_asset_id) if campaign.cover_asset_id else None
                if not video:
                    _set_job_error(job, "failed", "Campaign video is no longer available.", "asset_missing")
                    db.commit()
                    return {"status": job.status}
                video_url = signed_media_url(video.storage_key)
                cover_url = signed_media_url(cover.storage_key) if cover else None
                _renew_job_lease_or_retry(self, job_id, lease_owner)
                container_id = create_reel_container(account.ig_user_id, token, video_url, campaign.caption, cover_url)
                job.container_id = container_id
                job.status = "preparing"
                job.attempts += 1
                job.error_code = None
                job.error_message = None
                db.commit()

            _renew_job_lease_or_retry(self, job_id, lease_owner)
            state = container_status(job.container_id, token)
            if state == "ERROR":
                _set_job_error(job, "failed", "Meta could not process the Reel container. Check the video format and try a new upload.", "container_processing")
                db.commit()
                return {"status": job.status}
            if state == "EXPIRED":
                _set_job_error(job, "failed", "The Meta media container expired before it was published. Retry the campaign to create a fresh container.", "container_expired")
                job.container_id = None
                db.commit()
                return {"status": job.status}
            if state != "FINISHED":
                job.status = "preparing"
                job.attempts += 1
                db.commit()
                try:
                    raise self.retry(countdown=45, max_retries=MAX_PUBLISH_RETRIES)
                except MaxRetriesExceededError:
                    _set_job_error(job, "failed", "The Reel container did not become ready in time. Retry to create a fresh container.", "container_timeout")
                    job.container_id = None
                    db.commit()
                    return {"status": job.status}

            _renew_job_lease_or_retry(self, job_id, lease_owner)
            allowed, remaining = check_publish_quota(account.ig_user_id, token)
            if not allowed:
                _set_job_error(job, "failed", "Meta reports that this account has reached its current 24-hour publishing limit.", "publishing_limit")
                db.commit()
                return {"status": job.status, "remaining": remaining}

            # Renew immediately before persisting the irreversible publishing intent.
            _renew_job_lease_or_retry(self, job_id, lease_owner)

            # Persist the intent before the irreversible publish call. If the process dies after
            # Meta accepts it, a redelivery moves this row to review instead of publishing again.
            job.status = "publishing"
            job.attempts += 1
            db.commit()
            publish_started = True
            try:
                media_id = publish_container(account.ig_user_id, token, job.container_id)
            except MetaAPIError as exc:
                retry_is_definitely_safe = exc.status_code == 429 or exc.code in {"4", "17", "32", "80002"}
                if retry_is_definitely_safe and self.request.retries < MAX_PUBLISH_RETRIES:
                    job.status = "preparing"
                    job.retry_count += 1
                    job.error_code = exc.code
                    job.error_message = exc.message[:2000]
                    db.commit()
                    raise self.retry(exc=exc, countdown=_retry_delay(self.request.retries, exc.retry_after_seconds), max_retries=MAX_PUBLISH_RETRIES)
                uncertain = exc.status_code is None or exc.status_code >= 500
                _set_job_error(job, "needs_review" if uncertain else "failed", exc.message, "publish_outcome_unknown" if uncertain else exc.code)
                db.commit()
                return {"status": job.status}
            except Exception as exc:
                _set_job_error(job, "needs_review", f"Meta's response was ambiguous ({type(exc).__name__}). Verify in Instagram before resolving; automatic retry is disabled.", "publish_outcome_unknown")
                db.commit()
                return {"status": job.status}

            job.published_media_id = media_id
            job.status = "published"
            job.error_code = None
            job.error_message = None
            publication = publish_record(db, job, media_id)
            account.last_error = None
            db.commit()
            try:
                sync_publication_insights.apply_async(args=[str(publication.id)], countdown=300)
            except Exception:
                # Publishing has already been confirmed. Insights can be collected by the
                # scheduled reconciliation pass; never change the publication result here.
                pass
            return {"status": "published", "media_id": media_id}
    except MaxRetriesExceededError:
        with SessionLocal() as db:
            job = db.get(PublishJob, UUID(job_id))
            if job and job.status not in {"published", "needs_review"}:
                _set_job_error(job, "failed", "Meta remained temporarily unavailable after the retry limit. Retry when the API recovers.", "retry_limit")
                db.commit()
        return {"status": "failed"}
    except Retry:
        raise
    except MetaAPIError as exc:
        if exc.transient and self.request.retries < MAX_PUBLISH_RETRIES:
            with SessionLocal() as db:
                job = db.get(PublishJob, UUID(job_id))
                if job:
                    job.status = "preparing" if job.container_id else "queued"
                    job.retry_count += 1
                    job.error_code = exc.code
                    job.error_message = exc.message[:2000]
                    db.commit()
            raise self.retry(exc=exc, countdown=_retry_delay(self.request.retries, exc.retry_after_seconds), max_retries=MAX_PUBLISH_RETRIES)
        with SessionLocal() as db:
            job = db.get(PublishJob, UUID(job_id))
            if job and job.status not in {"published", "needs_review"}:
                _set_job_error(job, "needs_review" if publish_started else "failed", exc.message, exc.code)
                db.commit()
        return {"status": "needs_review" if publish_started else "failed"}
    except Exception as exc:
        with SessionLocal() as db:
            job = db.get(PublishJob, UUID(job_id))
            if job and job.status not in {"published", "needs_review"}:
                _set_job_error(job, "needs_review" if publish_started else "failed", f"Publishing stopped ({type(exc).__name__}).", "worker_error")
                db.commit()
        return {"status": "needs_review" if publish_started else "failed"}
    finally:
        if lease_acquired:
            try:
                from app.services.job_leases import release_job_lease

                release_job_lease(UUID(job_id), lease_owner)
            except Exception:
                # If PostgreSQL is unavailable, the lease will expire naturally.
                pass

        if lock_client:
            try:
                lock_client.eval(_RELEASE_LOCK_SCRIPT, 1, lock_key, lock_token)
                if account_lock_key and account_lock_acquired:
                    lock_client.eval(_RELEASE_LOCK_SCRIPT, 1, account_lock_key, lock_token)
            except redis.RedisError:
                pass


@celery.task(name="app.tasks.refresh_tokens")
def refresh_tokens():
    refreshed = 0
    expired = 0
    with SessionLocal() as db:
        accounts = list(db.scalars(select(InstagramAccount).where(InstagramAccount.status == "connected")))
        for account in accounts:
            if not access_token_expires_soon(account.token_expires_at):
                continue
            if account.token_expires_at <= datetime.now(timezone.utc):
                account.status = "reauthorization_required"
                account.last_error = "The Meta access token expired. Reconnect this Instagram account."
                expired += 1
                continue
            try:
                token = decrypt_token(account.access_token_encrypted)
                result = refresh_long_lived(token)
                account.access_token_encrypted = encrypt_token(result["access_token"])
                account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(result.get("expires_in", 60 * 24 * 60 * 60)))
                account.last_error = None
                refreshed += 1
            except MetaAPIError as exc:
                account.last_error = f"Token refresh failed: {exc.message}"[:2000]
                if exc.code == "190":
                    account.status = "reauthorization_required"
                    expired += 1
        db.commit()
    return {"refreshed": refreshed, "reauthorization_required": expired}


def _metric_values(result: dict) -> dict:
    metrics = {}
    for metric in result.get("data", []):
        values = metric.get("values") or []
        value = values[-1].get("value") if values else metric.get("value")
        if isinstance(value, (int, float)):
            metrics[metric.get("name", "metric")] = value
    return metrics


@celery.task(name="app.tasks.sync_insights")
def sync_insights():
    synced = 0
    unavailable = 0
    with SessionLocal() as db:
        accounts = list(db.scalars(select(InstagramAccount).where(InstagramAccount.status == "connected")))
        for account in accounts:
            try:
                token = _refresh_account_token(db, account)
                if not token:
                    continue
                result = read_account_insights(account.ig_user_id, token)
                snapshot = InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, metrics=_metric_values(result), source="instagram_account_insights")
                db.add(snapshot)
                synced += 1
            except MetaAPIError as exc:
                db.add(InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, metrics={}, unavailable_reason=exc.message[:1000]))
                unavailable += 1
            db.commit()
            time.sleep(0.15)

        # The most recently published media are refreshed here. Each new publication also
        # gets its own delayed Insights task, so large workspaces fill in incrementally.
        publications = list(db.scalars(select(Publication).order_by(Publication.published_at.desc()).limit(250)))
        for publication in publications:
            account = db.get(InstagramAccount, publication.account_id)
            if not account or account.status != "connected":
                continue
            try:
                token = decrypt_token(account.access_token_encrypted)
                metrics = _metric_values(read_media_insights(publication.ig_media_id, token))
                db.add(InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, publication_id=publication.id, metrics=metrics))
                synced += 1
            except MetaAPIError as exc:
                db.add(InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, publication_id=publication.id, metrics={}, unavailable_reason=exc.message[:1000]))
                unavailable += 1
            db.commit()
            time.sleep(0.15)
    return {"synced": synced, "unavailable": unavailable}


@celery.task(bind=True, name="app.tasks.sync_publication_insights", max_retries=3)
def sync_publication_insights(self, publication_id: str):
    with SessionLocal() as db:
        publication = db.get(Publication, UUID(publication_id))
        if not publication:
            return {"status": "missing"}
        account = db.get(InstagramAccount, publication.account_id)
        if not account or account.status != "connected":
            return {"status": "unavailable"}
        try:
            token = _refresh_account_token(db, account)
            if not token:
                return {"status": "unavailable"}
            metrics = _metric_values(read_media_insights(publication.ig_media_id, token))
            db.add(InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, publication_id=publication.id, metrics=metrics))
            db.commit()
            return {"status": "synced"}
        except MetaAPIError as exc:
            db.add(InsightSnapshot(workspace_id=account.workspace_id, account_id=account.id, publication_id=publication.id, metrics={}, unavailable_reason=exc.message[:1000]))
            db.commit()
            if exc.transient and self.request.retries < 3:
                raise self.retry(exc=exc, countdown=_retry_delay(self.request.retries), max_retries=3)
            return {"status": "unavailable"}
@celery.task(name="app.tasks.dispatch_outbox")
def dispatch_outbox():

    from app.services.outbox import dispatch_pending_outbox

    dispatched = dispatch_pending_outbox(
        SessionLocal,
        celery,
        limit=100
    )

    return {
        "status": "completed",
        "dispatched": dispatched
    }

@celery.task(name="app.tasks.recover_expired_job_leases")
def recover_expired_job_leases(limit: int = 100):
    """Recover jobs whose durable worker lease has expired.

    Jobs already in the irreversible `publishing` state are moved to
    `needs_review`; they are never automatically submitted a second time.
    """
    from app.models import JobLease
    from app.services.outbox import enqueue_publish_jobs

    now = datetime.now(timezone.utc)
    recovered = 0
    uncertain = 0
    failed = 0
    already_published = 0
    batch_limit = max(1, min(int(limit), 500))

    with SessionLocal() as db:
        statement = (
            select(JobLease, PublishJob)
            .join(PublishJob, PublishJob.id == JobLease.job_id)
            .where(JobLease.lease_until <= now)
            .order_by(JobLease.lease_until.asc())
            .limit(batch_limit)
            .with_for_update(skip_locked=True, of=JobLease)
        )
        rows = list(db.execute(statement).all())

        for lease, job in rows:
            publication = db.scalar(
                select(Publication).where(Publication.job_id == job.id)
            )

            if publication is not None:
                job.status = "published"
                job.published_media_id = publication.ig_media_id
                job.error_code = None
                job.error_message = None
                already_published += 1

            elif job.status == "publishing":
                job.status = "needs_review"
                job.error_code = "publish_outcome_unknown"
                job.error_message = (
                    "The worker lease expired after the final publishing stage began. "
                    "Verify the post in Instagram before resolving this job. "
                    "Automatic republishing is disabled."
                )
                uncertain += 1

            elif job.status in {"queued", "scheduled", "preparing"}:
                if job.retry_count >= MAX_PUBLISH_RETRIES:
                    job.status = "failed"
                    job.error_code = "worker_recovery_limit"
                    job.error_message = (
                        "The worker recovery limit was reached. Operator review is required."
                    )
                    failed += 1
                else:
                    is_future_scheduled = (
                        job.scheduled_at is not None and job.scheduled_at > now
                    )
                    job.status = "scheduled" if is_future_scheduled else "queued"
                    job.retry_count += 1
                    job.error_code = None
                    job.error_message = None
                    enqueue_publish_jobs(db, [job])
                    recovered += 1

            # Terminal or unknown states are not retried. Remove the expired
            # lease so it cannot block future operator action.
            db.delete(lease)

        db.commit()

    return {
        "recovered": recovered,
        "needs_review": uncertain,
        "failed": failed,
        "already_published": already_published,
        "checked": len(rows),
    }

