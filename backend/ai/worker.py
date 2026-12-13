"""Runnable background worker entrypoint for SandeshVani AI generation jobs.

Usage:
    cd backend
    .venv/bin/python -m ai.worker

Supports graceful shutdown (SIGINT/SIGTERM), RLS-safe tenant-by-tenant job
discovery, and optional mock campaign execution processing in local dev when
Celery/Redis are not running.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys

from sqlalchemy import select

from ai.config import get_ai_settings
from ai.job_worker import discover_and_process_next_job
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.db.sync import create_sync_session_factory
from app.distribution.worker import discover_and_process_distribution_cycle
from app.models.governance import CampaignExecution
from app.models.organization import Organization
from app.workers.mock_campaign_worker import MockCampaignWorker, _set_tenant_context

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ai.worker")


def _process_pending_mock_executions_sync() -> int:
    """Process any queued R1 mock executions when Celery/Redis is offline in local
    dev."""
    settings = get_settings()
    engine, session_factory = create_sync_session_factory(settings.get_database_url())
    processed = 0
    try:
        with session_factory() as org_session:
            org_ids = list(
                org_session.scalars(
                    select(Organization.id).where(Organization.status == "active")
                ).all()
            )
        pending_pairs: list[tuple] = []
        for org_id in org_ids:
            with session_factory.begin() as session:
                _set_tenant_context(session, org_id)
                exec_ids = list(
                    session.scalars(
                        select(CampaignExecution.id).where(
                            CampaignExecution.organization_id == org_id,
                            CampaignExecution.execution_mode == "mock",
                            CampaignExecution.status == "queued",
                        )
                    ).all()
                )
                for exec_id in exec_ids:
                    pending_pairs.append((exec_id, org_id))

        if pending_pairs:
            mock_worker = MockCampaignWorker(session_factory, batch_size=500)
            for exec_id, org_id in pending_pairs:
                logger.info(
                    "Executing queued mock campaign %s (org=%s)", exec_id, org_id
                )
                mock_worker.process(exec_id, org_id)
                processed += 1
    finally:
        engine.dispose()
    return processed


async def run_worker_loop(
    *,
    poll_interval: float = 2.0,
    with_mock_executions: bool = True,
    once: bool = False,
) -> None:
    session_factory = get_session_factory()
    ai_settings = get_ai_settings()
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    logger.info(
        "SandeshVani AI Worker started (provider=%s, "
        "poll_interval=%.1fs, mock_exec=%s)",
        ai_settings.ai_provider,
        poll_interval,
        with_mock_executions,
    )

    while not stop_event.is_set():
        worked = False
        try:
            job_id = await discover_and_process_next_job(session_factory, ai_settings)
            if job_id is not None:
                logger.info("Processed AI generation job %s", job_id)
                worked = True
        except Exception:  # noqa: BLE001
            logger.exception("Error polling/processing AI generation jobs")

        if with_mock_executions:
            try:
                count = await asyncio.to_thread(_process_pending_mock_executions_sync)
                if count:
                    logger.info("Processed %d queued mock campaign execution(s)", count)
                    worked = True
            except Exception:  # noqa: BLE001
                logger.exception("Error polling/processing mock campaign executions")

        try:
            sched_count, dist_jobs = await discover_and_process_distribution_cycle(
                session_factory
            )
            if sched_count or dist_jobs:
                logger.info(
                    "Processed Milestone 3 distribution cycle: %d "
                    "schedule(s), %d job(s)",
                    sched_count,
                    dist_jobs,
                )
                worked = True
        except Exception:  # noqa: BLE001
            logger.exception("Error polling/processing Milestone 3 distribution cycle")

        if once:
            break

        if not worked:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
            except TimeoutError:
                pass

    logger.info("SandeshVani AI Worker stopped gracefully.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SandeshVani AI Generation Worker")
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds to sleep when no jobs are queued (default: 2.0)",
    )
    parser.add_argument(
        "--no-mock-executions",
        action="store_true",
        help="Disable polling queued R1 mock campaign executions",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one polling cycle and exit",
    )
    args = parser.parse_args(argv)
    try:
        asyncio.run(
            run_worker_loop(
                poll_interval=args.poll_interval,
                with_mock_executions=not args.no_mock_executions,
                once=args.once,
            )
        )
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
