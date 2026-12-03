from celery import Celery
import redis

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ruru_assistant",
    broker=settings.resolved_redis_url,
    backend=settings.resolved_redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "dispatch-due-job-source-scans": {
            "task": "app.workers.tasks.dispatch_due_source_scans",
            "schedule": 60.0,
        },
        "send-daily-discovery-summaries": {
            "task": "app.workers.tasks.send_daily_summaries_task",
            "schedule": 86400.0,
        },
    },
)


def is_redis_broker_reachable() -> bool:
    """Quickly check whether Redis is reachable before attempting async Celery dispatch."""
    try:
        client = redis.Redis.from_url(
            settings.resolved_redis_url,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        return bool(client.ping())
    except Exception:
        return False
