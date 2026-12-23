from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd()
TASKS = ROOT / "backend" / "app" / "tasks.py"
CELERY = ROOT / "backend" / "app" / "celery_app.py"
LEASE_SERVICE = ROOT / "backend" / "app" / "services" / "job_leases.py"


def fail(message: str) -> None:
    raise SystemExit(f"PATCH ABORTED: {message}")


def write_backup(path: Path, backup_root: Path) -> None:
    if not path.exists():
        fail(f"Required file not found: {path.relative_to(ROOT)}")
    destination = backup_root / path.relative_to(ROOT)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, destination)


def patch_tasks(text: str) -> str:
    if "def recover_expired_job_leases(" in text:
        fail("recover_expired_job_leases already exists in tasks.py; refusing to duplicate it.")

    if "def _renew_job_lease_or_retry(" not in text:
        anchor = (
            "def _set_job_error(job, status: str, message: str, code: str | None = None):\n"
            "    job.status = status\n"
            "    job.error_message = message[:2000]\n"
            "    job.error_code = code\n"
        )
        if anchor not in text:
            fail("Could not find _set_job_error() anchor in tasks.py.")
        helper = anchor + '''\n\ndef _renew_job_lease_or_retry(task, job_id: str, owner: str):
    """Renew the PostgreSQL lease before another external publishing step."""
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
'''
        text = text.replace(anchor, helper, 1)

    old_start = '''    publish_started = False
    try:
        with SessionLocal() as db:
'''
    new_start = '''    publish_started = False
    lease_acquired = False
    lease_owner = f"{self.request.id or 'publish'}:{uuid4().hex}"

    try:
        from app.services.job_leases import acquire_job_lease

        try:
            lease_acquired = acquire_job_lease(UUID(job_id), lease_owner)
        except Exception as exc:
            raise self.retry(
                exc=exc,
                countdown=30,
                max_retries=MAX_PUBLISH_RETRIES,
            )

        # Another worker still owns an unexpired lease. Do not burn through
        # Celery's bounded retry count; the lease recovery task will re-enqueue
        # the job if that owner has actually died.
        if not lease_acquired:
            return {"status": "lease_held"}

        with SessionLocal() as db:
'''
    if "lease_owner = f\"{self.request.id or 'publish'}:{uuid4().hex}\"" not in text:
        if old_start not in text:
            fail("Could not find publish_reel() lease insertion point.")
        text = text.replace(old_start, new_start, 1)

    renewals = [
        (
            "                container_id = create_reel_container(account.ig_user_id, token, video_url, campaign.caption, cover_url)\n",
            "                _renew_job_lease_or_retry(self, job_id, lease_owner)\n"
            "                container_id = create_reel_container(account.ig_user_id, token, video_url, campaign.caption, cover_url)\n",
            "create_reel_container",
        ),
        (
            "            state = container_status(job.container_id, token)\n",
            "            _renew_job_lease_or_retry(self, job_id, lease_owner)\n"
            "            state = container_status(job.container_id, token)\n",
            "container_status",
        ),
        (
            "            allowed, remaining = check_publish_quota(account.ig_user_id, token)\n",
            "            _renew_job_lease_or_retry(self, job_id, lease_owner)\n"
            "            allowed, remaining = check_publish_quota(account.ig_user_id, token)\n",
            "check_publish_quota",
        ),
        (
            "            job.status = \"publishing\"\n",
            "            _renew_job_lease_or_retry(self, job_id, lease_owner)\n"
            "            job.status = \"publishing\"\n",
            "publishing transition",
        ),
    ]
    for old, new, label in renewals:
        if new not in text:
            if old not in text:
                fail(f"Could not find {label} insertion point in publish_reel().")
            text = text.replace(old, new, 1)

    old_finally = '''    finally:
        if lock_client:
            try:
                lock_client.eval(_RELEASE_LOCK_SCRIPT, 1, lock_key, lock_token)
                if account_lock_key and account_lock_acquired:
                    lock_client.eval(_RELEASE_LOCK_SCRIPT, 1, account_lock_key, lock_token)
            except redis.RedisError:
                pass
'''
    new_finally = '''    finally:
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
'''
    if new_finally not in text:
        if old_finally not in text:
            fail("Could not find publish_reel() finally block to add lease release.")
        text = text.replace(old_finally, new_finally, 1)

    recovery_task = '''\n\n@celery.task(name="app.tasks.recover_expired_job_leases")
def recover_expired_job_leases(limit: int = 100):
    """Recover jobs whose PostgreSQL worker lease has expired.

    Jobs in `publishing` are never automatically requeued: the remote publish
    outcome may be ambiguous, so they are moved to `needs_review`.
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

            # Terminal or otherwise ineligible states are left unchanged; the
            # expired lease itself is still removed so it cannot block future work.
            db.delete(lease)

        db.commit()

    return {
        "recovered": recovered,
        "needs_review": uncertain,
        "failed": failed,
        "already_published": already_published,
        "checked": len(rows),
    }
'''
    text = text.rstrip() + recovery_task + "\n"
    return text


def patch_celery(text: str) -> str:
    if '"recover-expired-job-leases"' in text:
        return text

    pattern = re.compile(
        r'(?P<entry>^[ \t]*"dispatch-pending-outbox"[ \t]*:[ \t]*\{.*?^[ \t]*\},[ \t]*$)',
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        fail(
            "Could not find the existing dispatch-pending-outbox Beat entry in celery_app.py. "
            "No Celery configuration changes were made."
        )

    addition = '''\n        "recover-expired-job-leases": {
            "task": "app.tasks.recover_expired_job_leases",
            "schedule": 60.0,
        },'''
    return text[:match.end()] + addition + text[match.end():]


def main() -> None:
    for path in (TASKS, CELERY, LEASE_SERVICE):
        if not path.exists():
            fail(f"Required file not found: {path.relative_to(ROOT)}")

    tasks_text = TASKS.read_text(encoding="utf-8")
    celery_text = CELERY.read_text(encoding="utf-8")
    lease_text = LEASE_SERVICE.read_text(encoding="utf-8")

    for required in ("def acquire_job_lease(", "def renew_job_lease(", "def release_job_lease("):
        if required not in lease_text:
            fail(f"job_leases.py is missing {required}")

    patched_tasks = patch_tasks(tasks_text)
    patched_celery = patch_celery(celery_text)

    backup_root = ROOT / f"phase2_patch_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    write_backup(TASKS, backup_root)
    write_backup(CELERY, backup_root)
    write_backup(LEASE_SERVICE, backup_root)

    TASKS.write_text(patched_tasks, encoding="utf-8", newline="\n")
    CELERY.write_text(patched_celery, encoding="utf-8", newline="\n")

    print("Phase 2 source patch applied.")
    print(f"Backup: {backup_root}")
    print("Modified:")
    print(" - backend/app/tasks.py")
    print(" - backend/app/celery_app.py")
    print("Preserved:")
    print(" - backend/app/services/job_leases.py")
    print(" - existing Redis locks and publishing logic")
    print(" - existing dispatch_outbox task and Beat schedule")
    print(" - existing token refresh and Insights schedules")
    print("No database migration or Docker restart was performed.")


if __name__ == "__main__":
    main()
