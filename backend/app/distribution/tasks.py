"""Optional Celery Beat acceleration task for Milestone 3 schedules and
distribution jobs."""

from __future__ import annotations

import asyncio

from app.core.celery_app import celery_app
from app.db.session import get_session_factory
from app.distribution.worker import discover_and_process_distribution_cycle


@celery_app.task(name="app.distribution.tasks.poll_distribution_jobs")
def poll_distribution_jobs() -> dict[str, int]:
    async def _run() -> tuple[int, int]:
        factory = get_session_factory()
        return await discover_and_process_distribution_cycle(factory)

    schedules_triggered, jobs_processed = asyncio.run(_run())
    return {
        "schedules_triggered": schedules_triggered,
        "jobs_processed": jobs_processed,
    }
