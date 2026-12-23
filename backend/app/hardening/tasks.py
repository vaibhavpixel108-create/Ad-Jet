from celery.utils.log import get_task_logger

from .celery_app import celery_app
from .database import SessionLocal
from .outbox import dispatch_pending_events

logger = get_task_logger(__name__)


@celery_app.task(name="massmedia.dispatch_outbox", ignore_result=True)
def dispatch_outbox() -> int:
    """Periodic dispatcher. It sends the task names stored in committed outbox rows."""
    count = dispatch_pending_events(SessionLocal, celery_app, limit=100)
    if count:
        logger.info("Dispatched %s outbox events", count)
    return count
