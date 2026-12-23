from celery import Celery

from app.config import settings


celery = Celery(
    "massmedia_manager",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks"],
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_transport_options={"visibility_timeout": 3600},
    beat_schedule={
        "refresh-instagram-tokens": {
            "task": "app.tasks.refresh_tokens",
            "schedule": 12 * 60 * 60,
        },
        "sync-authorized-insights": {
            "task": "app.tasks.sync_insights",
            "schedule": 24 * 60 * 60,
        },
        "dispatch-pending-outbox": {
            "task": "app.tasks.dispatch_outbox",
            "schedule": 5.0,
        },
        "recover-expired-job-leases": {
            "task": "app.tasks.recover_expired_job_leases",
            "schedule": 60.0,
        },
    },
)
