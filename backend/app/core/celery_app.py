from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "sandeshvani",
    broker=settings.redis_url,
    include=[
        "app.workers.audience_import_tasks",
        "app.workers.campaign_distribution_tasks",
        "app.workers.outbox_publisher",
        "app.distribution.tasks",
        "ai.worker_tasks",
    ],
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    beat_schedule={
        "publish-pending-outbox-events": {
            "task": "app.workers.outbox_publisher.publish_pending_outbox",
            "schedule": 10.0,
        },
        "cleanup-expired-audience-import-files": {
            "task": "app.workers.audience_import_tasks.cleanup_expired_audience_files",
            "schedule": 86400.0,
        },
        "poll-ai-generation-jobs": {
            "task": "ai.worker_tasks.poll_ai_generation_jobs",
            "schedule": 5.0,
        },
        "poll-milestone3-distribution": {
            "task": "app.distribution.tasks.poll_distribution_jobs",
            "schedule": 5.0,
        },
    },
)
