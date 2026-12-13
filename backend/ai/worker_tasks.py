"""Celery integration tasks invoking the durable AI job worker."""

from __future__ import annotations

import asyncio

from ai.config import get_ai_settings
from ai.job_worker import discover_and_process_next_job
from app.core.celery_app import celery_app
from app.db.session import get_session_factory


@celery_app.task(
    name="ai.worker_tasks.poll_ai_generation_jobs",
    acks_late=True,
    reject_on_worker_lost=True,
)
def poll_ai_generation_jobs() -> str | None:
    """Poll and process one pending/recoverable AI generation job under RLS."""
    session_factory = get_session_factory()
    ai_settings = get_ai_settings()
    job_id = asyncio.run(discover_and_process_next_job(session_factory, ai_settings))
    return str(job_id) if job_id else None
