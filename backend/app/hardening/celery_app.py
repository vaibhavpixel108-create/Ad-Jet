from celery import Celery
from celery.schedules import crontab

from .config import settings

celery_app = Celery(
    "massmedia",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    task_publish_retry=True,
    task_publish_retry_policy={"max_retries": 5, "interval_start": 0, "interval_step": 0.5, "interval_max": 5},
    result_expires=3600,
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "dispatch-outbox-every-five-seconds": {
            "task": "massmedia.dispatch_outbox",
            "schedule": 5.0,
        },
    },
)

# Import task modules only after the Celery app is configured.
from . import tasks as _tasks  # noqa: E402,F401
