"""RLS-safe durable PostgreSQL-backed background worker for Milestone 3 schedules
and distribution jobs."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.distribution.service import DistributionService, compute_next_occurrence
from app.distribution.simulator import HybridSimulationEngine, as_utc
from app.models.distribution import CampaignSchedule, DistributionJob
from app.models.governance import CampaignExecution
from app.models.organization import Organization
from app.schemas.distribution import CampaignExecuteRequest

logger = logging.getLogger(__name__)


async def _set_rls_org(session: AsyncSession, organization_id: uuid.UUID) -> None:
    bind = session.bind
    if bind is not None and bind.dialect.name == "postgresql":
        from sqlalchemy import text

        await session.execute(
            text("SELECT set_config('app.current_org', :org_id, true)"),
            {"org_id": str(organization_id)},
        )


async def dispatch_due_schedules_for_org(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    now_utc: datetime | None = None,
    run_immediately: bool = False,
) -> int:
    """Scan active due schedules for one tenant and enqueue executions idempotently."""
    now = now_utc or datetime.now(UTC)
    stmt = (
        select(CampaignSchedule)
        .where(
            CampaignSchedule.organization_id == organization_id,
            CampaignSchedule.status == "active",
            CampaignSchedule.next_run_at_utc.is_not(None),
            CampaignSchedule.next_run_at_utc <= now,
        )
        .order_by(CampaignSchedule.next_run_at_utc.asc())
        .with_for_update(skip_locked=True)
    )
    due_schedules = list((await session.scalars(stmt)).all())
    if not due_schedules:
        return 0

    service = DistributionService(session, organization_id)
    dispatched = 0
    for sched in due_schedules:
        occ_num = int(sched.occurrence_count or 0) + 1
        idem_key = f"sched:{sched.id}:{occ_num}"
        exec_req = CampaignExecuteRequest(
            campaign_version_id=sched.campaign_version_id,
            simulation_config_id=sched.simulation_config_id,
            channels=list(sched.channels),
            languages=list(sched.languages),
            audience_mode=sched.audience_mode,
            target_audience_size=sched.target_audience_size,
            simulation_speed=sched.simulation_speed,
            deterministic_seed=sched.deterministic_seed or f"{sched.id}:{occ_num}",
            idempotency_key=idem_key,
            run_immediately=run_immediately,
        )
        try:
            await service.execute_campaign(
                campaign_id=sched.campaign_id,
                payload=exec_req,
                actor_id=sched.created_by,
                schedule_id=sched.id,
            )
            sched.last_run_at_utc = now
            sched.occurrence_count = occ_num
            next_utc = compute_next_occurrence(
                current_utc=as_utc(sched.next_run_at_utc) or now,
                schedule_type=sched.schedule_type,
                timezone_name=sched.timezone_name,
                recurrence_rule=sched.recurrence_rule,
            )
            sched.next_run_at_utc = next_utc
            if next_utc is None:
                sched.status = "completed"
            dispatched += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Failed to dispatch schedule %s (org=%s): %s",
                sched.id,
                organization_id,
                exc,
            )
    await session.flush()
    return dispatched


async def process_next_distribution_job_for_org(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    worker_token: str | None = None,
    now_utc: datetime | None = None,
) -> uuid.UUID | None:
    """Claim and process the next queued DistributionJob for one organization."""
    now = now_utc or datetime.now(UTC)
    stmt = (
        select(DistributionJob)
        .where(
            DistributionJob.organization_id == organization_id,
            DistributionJob.status == "queued",
            DistributionJob.scheduled_for <= now,
        )
        .order_by(DistributionJob.scheduled_for.asc(), DistributionJob.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = await session.scalar(stmt)
    if job is None:
        return None

    token = worker_token or f"dist-worker-{uuid.uuid4().hex[:8]}"
    job.worker_token = token

    execution = await session.scalar(
        select(CampaignExecution)
        .where(
            CampaignExecution.organization_id == organization_id,
            CampaignExecution.id == job.execution_id,
        )
        .with_for_update()
    )
    if execution is None:
        job.status = "failed"
        job.error_code = "EXECUTION_NOT_FOUND"
        await session.flush()
        return job.id

    if execution.status == "paused":
        job.status = "paused"
        await session.flush()
        return job.id

    if execution.status == "cancelled":
        job.status = "cancelled"
        await session.flush()
        return job.id

    engine = HybridSimulationEngine(session, organization_id)
    try:
        await engine.run_execution(execution=execution, job=job)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Distribution job %s failed: %s", job.id, exc)
        job.status = "failed"
        job.error_code = str(exc)[:60]
        execution.status = "failed"
        await session.flush()
    return job.id


async def discover_and_process_distribution_cycle(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[int, int]:
    """RLS-safe worker cycle across all active organizations: schedules + queued
    distribution jobs."""
    async with session_factory() as org_session:
        org_ids = list(
            (
                await org_session.scalars(
                    select(Organization.id).where(Organization.status == "active")
                )
            ).all()
        )

    schedules_triggered = 0
    jobs_processed = 0
    for org_id in org_ids:
        async with session_factory() as session:
            async with session.begin():
                await _set_rls_org(session, org_id)
                schedules_triggered += await dispatch_due_schedules_for_org(
                    session, org_id, run_immediately=False
                )
                processed_job = await process_next_distribution_job_for_org(
                    session, org_id
                )
                if processed_job is not None:
                    jobs_processed += 1

    return schedules_triggered, jobs_processed
