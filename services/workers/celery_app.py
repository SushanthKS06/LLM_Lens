# services/workers/celery_app.py
# Celery application configuration
# Dependencies: celery, redis

import os
from celery import Celery
from celery.schedules import crontab

# Redis URL
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

# Create Celery app
celery_app = Celery(
    "llm_lens_workers",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=[
        "services.workers.embedding_worker",
        "services.workers.judge_worker",
        "services.workers.clustering_worker",
        "services.workers.alert_worker",
    ],
)

# Configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max
    task_soft_time_limit=240,  # 4 minutes soft limit
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    result_expires=3600,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)

# Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    # Check alerts every minute
    "check-alerts-every-minute": {
        "task": "services.workers.alert_worker.check_alerts",
        "schedule": 60.0,
    },
    # Run clustering every hour per project (handled dynamically)
    "cleanup-old-events": {
        "task": "services.workers.maintenance.cleanup_old_events",
        "schedule": crontab(hour=3, minute=0),  # 3 AM daily
    },
}


if __name__ == "__main__":
    celery_app.start()
