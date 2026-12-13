"""Milestone 3 orchestration service for scheduling, execution control,
duplication, simulation config, and feedback."""

from __future__ import annotations

import calendar
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.distribution.adapters import (
    DEFAULT_CHANNEL_DELIVERY_PROBS,
    DEFAULT_CHANNEL_ENGAGEMENT_RATES,
    DEFAULT_RETRY_BACKOFF_SECONDS,
)
from app.distribution.simulator import (
    HybridSimulationEngine,
    SimulationRunResult,
    as_utc,
    classify_feedback_sentiment,
)
from app.models.distribution import (
    CampaignFeedback,
    CampaignSchedule,
    DeliveryEvent,
    DistributionJob,
    DistributionMessage,
    EngagementEvent,
    SimulationConfig,
    SimulationProfile,
)
from app.models.governance import (
    Campaign,
    CampaignApproval,
    CampaignExecution,
    CampaignVersion,
)
from app.schemas.distribution import (
    CampaignExecuteRequest,
    FeedbackCreate,
    RunSimulationRequest,
    ScheduleCreate,
    ScheduleUpdate,
    SimulationConfigCreate,
    SimulationConfigUpdate,
    SimulationProfileCreate,
    SimulationProfileUpdate,
)
from app.services.governance_service import GovernanceService, content_sha256


def compute_next_occurrence(
    *,
    current_utc: datetime,
    schedule_type: str,
    timezone_name: str,
    recurrence_rule: dict[str, Any] | None = None,
) -> datetime | None:
    """Compute the next UTC occurrence preserving wall-clock time across DST in
    timezone_name."""
    if schedule_type in {"immediate", "once"}:
        return None
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown timezone: {timezone_name}",
        ) from exc

    interval = int((recurrence_rule or {}).get("interval", 1) or 1)
    if interval < 1:
        interval = 1

    local_dt = as_utc(current_utc).astimezone(tz)
    if schedule_type == "daily":
        next_local = local_dt + timedelta(days=interval)
    elif schedule_type == "weekly":
        next_local = local_dt + timedelta(weeks=interval)
    elif schedule_type == "monthly":
        total_months = (local_dt.year * 12 + (local_dt.month - 1)) + interval
        target_year = total_months // 12
        target_month = (total_months % 12) + 1
        max_day = calendar.monthrange(target_year, target_month)[1]
        next_local = local_dt.replace(
            year=target_year,
            month=target_month,
            day=min(local_dt.day, max_day),
        )
    else:
        return None
    return next_local.astimezone(UTC)


class DistributionService:
    """Tenant-scoped service managing Milestone 3 distribution workflows."""

    def __init__(self, session: AsyncSession, organization_id: uuid.UUID):
        self.session = session
        self.organization_id = organization_id
        self.governance = GovernanceService(session, organization_id)

    async def _require_approved_campaign_version(
        self,
        *,
        campaign_id: uuid.UUID,
        version_id: uuid.UUID | None,
    ) -> tuple[Campaign, CampaignVersion]:
        campaign = await self.session.scalar(
            select(Campaign)
            .where(
                Campaign.organization_id == self.organization_id,
                Campaign.id == campaign_id,
            )
            .with_for_update()
        )
        if campaign is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Campaign not found",
            )

        if campaign.status == "cancelled":
            raise HTTPException(status_code=409, detail="Campaign is cancelled")
        query = select(CampaignVersion).where(
            CampaignVersion.organization_id == self.organization_id,
            CampaignVersion.campaign_id == campaign_id,
        )
        if version_id is not None:
            query = query.where(CampaignVersion.id == version_id)
        else:
            query = query.where(CampaignVersion.status == "approved").order_by(
                CampaignVersion.version_number.desc()
            )
        version = await self.session.scalar(query.limit(1))
        if version is None or version.status != "approved":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Campaign requires an approved version before "
                    "scheduling or execution"
                ),
            )
        if content_sha256(version.content_snapshot) != version.content_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Campaign version content hash verification failed",
            )
        approval = await self.session.scalar(
            select(CampaignApproval).where(
                CampaignApproval.organization_id == self.organization_id,
                CampaignApproval.campaign_version_id == version.id,
                CampaignApproval.decision == "approved",
                CampaignApproval.version_hash == version.content_hash,
            )
        )
        if approval is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A matching independent approval decision is required",
            )
        return campaign, version

    # ---------- Simulation Profiles & Configs ----------

    async def ensure_default_simulation_config(
        self, actor_id: uuid.UUID | None = None
    ) -> SimulationConfig:
        existing = await self.session.scalar(
            select(SimulationConfig)
            .where(
                SimulationConfig.organization_id == self.organization_id,
                SimulationConfig.is_active.is_(True),
            )
            .order_by(SimulationConfig.version_number.desc())
            .limit(1)
        )
        if existing is not None:
            return existing
        cfg = SimulationConfig(
            organization_id=self.organization_id,
            version_number=1,
            name="Default Hybrid Simulation",
            default_audience_size=10_000,
            audience_mode="hybrid",
            simulation_speed="accelerated",
            channel_delivery_probs=dict(DEFAULT_CHANNEL_DELIVERY_PROBS),
            channel_engagement_rates={
                k: dict(v) for k, v in DEFAULT_CHANNEL_ENGAGEMENT_RATES.items()
            },
            max_retries=3,
            retry_backoff_seconds=list(DEFAULT_RETRY_BACKOFF_SECONDS),
            is_active=True,
            created_by=actor_id,
        )
        self.session.add(cfg)
        await self.session.flush()
        return cfg

    async def list_simulation_configs(self) -> list[SimulationConfig]:
        await self.ensure_default_simulation_config()
        res = await self.session.scalars(
            select(SimulationConfig)
            .where(SimulationConfig.organization_id == self.organization_id)
            .order_by(SimulationConfig.version_number.desc())
        )
        return list(res.all())

    async def create_simulation_config(
        self, payload: SimulationConfigCreate, *, actor_id: uuid.UUID
    ) -> SimulationConfig:
        max_ver = int(
            await self.session.scalar(
                select(func.max(SimulationConfig.version_number)).where(
                    SimulationConfig.organization_id == self.organization_id
                )
            )
            or 0
        )
        if payload.is_active:
            existing_active = (
                await self.session.scalars(
                    select(SimulationConfig).where(
                        SimulationConfig.organization_id == self.organization_id,
                        SimulationConfig.is_active.is_(True),
                    )
                )
            ).all()
            for item in existing_active:
                item.is_active = False

        probs = dict(DEFAULT_CHANNEL_DELIVERY_PROBS)
        if payload.channel_delivery_probs:
            probs.update(
                {k: float(v) for k, v in payload.channel_delivery_probs.items()}
            )

        eng = {k: dict(v) for k, v in DEFAULT_CHANNEL_ENGAGEMENT_RATES.items()}
        if payload.channel_engagement_rates:
            for ch, rates in payload.channel_engagement_rates.items():
                if ch in eng:
                    eng[ch].update({k: float(v) for k, v in rates.items()})

        cfg = SimulationConfig(
            organization_id=self.organization_id,
            version_number=max_ver + 1,
            name=payload.name.strip(),
            default_audience_size=payload.default_audience_size,
            audience_mode=payload.audience_mode,
            simulation_speed=payload.simulation_speed,
            channel_delivery_probs=probs,
            channel_engagement_rates=eng,
            max_retries=payload.max_retries,
            retry_backoff_seconds=list(payload.retry_backoff_seconds),
            is_active=payload.is_active,
            created_by=actor_id,
        )
        self.session.add(cfg)
        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="simulation_config.created",
            entity_type="simulation_config",
            entity_id=cfg.id,
            event_data={
                "version_number": cfg.version_number,
                "audience_size": cfg.default_audience_size,
            },
        )
        return cfg

    async def update_simulation_config(
        self,
        config_id: uuid.UUID,
        payload: SimulationConfigUpdate,
        *,
        actor_id: uuid.UUID,
    ) -> SimulationConfig:
        cfg = await self.session.scalar(
            select(SimulationConfig).where(
                SimulationConfig.organization_id == self.organization_id,
                SimulationConfig.id == config_id,
            )
        )
        if cfg is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Simulation configuration not found",
            )

        if payload.name is not None:
            cfg.name = payload.name.strip()
        if payload.default_audience_size is not None:
            cfg.default_audience_size = payload.default_audience_size
        if payload.audience_mode is not None:
            cfg.audience_mode = payload.audience_mode
        if payload.simulation_speed is not None:
            cfg.simulation_speed = payload.simulation_speed
        if payload.channel_delivery_probs is not None:
            merged = dict(cfg.channel_delivery_probs or DEFAULT_CHANNEL_DELIVERY_PROBS)
            merged.update(
                {k: float(v) for k, v in payload.channel_delivery_probs.items()}
            )
            cfg.channel_delivery_probs = merged
        if payload.channel_engagement_rates is not None:
            merged_eng = {
                k: dict(v)
                for k, v in (
                    cfg.channel_engagement_rates or DEFAULT_CHANNEL_ENGAGEMENT_RATES
                ).items()
            }
            for ch, rates in payload.channel_engagement_rates.items():
                merged_eng.setdefault(ch, {}).update(
                    {k: float(v) for k, v in rates.items()}
                )
            cfg.channel_engagement_rates = merged_eng
        if payload.max_retries is not None:
            cfg.max_retries = payload.max_retries
        if payload.retry_backoff_seconds is not None:
            cfg.retry_backoff_seconds = list(payload.retry_backoff_seconds)
        if payload.is_active is not None:
            if payload.is_active:
                others = (
                    await self.session.scalars(
                        select(SimulationConfig).where(
                            SimulationConfig.organization_id == self.organization_id,
                            SimulationConfig.id != cfg.id,
                            SimulationConfig.is_active.is_(True),
                        )
                    )
                ).all()
                for item in others:
                    item.is_active = False
            cfg.is_active = payload.is_active

        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="simulation_config.updated",
            entity_type="simulation_config",
            entity_id=cfg.id,
            event_data={"version_number": cfg.version_number},
        )
        return cfg

    async def list_simulation_profiles(self) -> list[SimulationProfile]:
        res = await self.session.scalars(
            select(SimulationProfile)
            .where(SimulationProfile.organization_id == self.organization_id)
            .order_by(SimulationProfile.created_at.desc())
        )
        return list(res.all())

    async def create_simulation_profile(
        self, payload: SimulationProfileCreate, *, actor_id: uuid.UUID
    ) -> SimulationProfile:
        existing = await self.session.scalar(
            select(SimulationProfile).where(
                SimulationProfile.organization_id == self.organization_id,
                SimulationProfile.name == payload.name.strip(),
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Simulation profile name already exists in this organization",
            )
        profile = SimulationProfile(
            organization_id=self.organization_id,
            name=payload.name.strip(),
            description=payload.description,
            preferred_language=payload.preferred_language,
            preferred_channel=payload.preferred_channel,
            engagement_propensity=payload.engagement_propensity,
            reachability_score=payload.reachability_score,
            read_probability=payload.read_probability,
            response_probability=payload.response_probability,
            metadata_json=dict(payload.metadata_json),
        )
        self.session.add(profile)
        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="simulation_profile.created",
            entity_type="simulation_profile",
            entity_id=profile.id,
            event_data={
                "name": profile.name,
                "preferred_channel": profile.preferred_channel,
            },
        )
        return profile

    async def update_simulation_profile(
        self,
        profile_id: uuid.UUID,
        payload: SimulationProfileUpdate,
        *,
        actor_id: uuid.UUID,
    ) -> SimulationProfile:
        profile = await self.session.scalar(
            select(SimulationProfile).where(
                SimulationProfile.organization_id == self.organization_id,
                SimulationProfile.id == profile_id,
            )
        )
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Simulation profile not found",
            )
        for field in (
            "description",
            "preferred_language",
            "preferred_channel",
            "engagement_propensity",
            "reachability_score",
            "read_probability",
            "response_probability",
            "metadata_json",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(profile, field, val)
        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="simulation_profile.updated",
            entity_type="simulation_profile",
            entity_id=profile.id,
            event_data={"name": profile.name},
        )
        return profile

    # ---------- Scheduling & Campaign Duplication ----------

    async def create_schedule(
        self, payload: ScheduleCreate, *, actor_id: uuid.UUID
    ) -> CampaignSchedule:
        try:
            ZoneInfo(payload.timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid timezone: {payload.timezone_name}",
            ) from exc

        if payload.idempotency_key:
            existing = await self.session.scalar(
                select(CampaignSchedule).where(
                    CampaignSchedule.organization_id == self.organization_id,
                    CampaignSchedule.idempotency_key == payload.idempotency_key,
                )
            )
            if existing is not None:
                return existing

        _, version = await self._require_approved_campaign_version(
            campaign_id=payload.campaign_id,
            version_id=payload.campaign_version_id,
        )

        # Ensure selected languages/channels are compatible with approved campaign
        # snapshot?
        # Allow any supported M3 channel; fall back or preserve approved channels
        now_utc = datetime.now(UTC)
        scheduled_at_utc = as_utc(payload.scheduled_at_utc) or now_utc
        next_run_at_utc = (
            None if payload.schedule_type == "immediate" else scheduled_at_utc
        )

        schedule = CampaignSchedule(
            organization_id=self.organization_id,
            campaign_id=payload.campaign_id,
            campaign_version_id=version.id,
            simulation_config_id=payload.simulation_config_id,
            schedule_type=payload.schedule_type,
            status="active",
            timezone_name=payload.timezone_name,
            scheduled_at_utc=scheduled_at_utc,
            next_run_at_utc=next_run_at_utc,
            recurrence_rule=payload.recurrence_rule,
            channels=list(payload.channels),
            languages=list(payload.languages),
            audience_mode=payload.audience_mode,
            target_audience_size=payload.target_audience_size,
            simulation_speed=payload.simulation_speed,
            deterministic_seed=payload.deterministic_seed,
            idempotency_key=payload.idempotency_key,
            created_by=actor_id,
        )
        self.session.add(schedule)
        await self.session.flush()

        await self.governance._audit(
            actor_id=actor_id,
            action="campaign_schedule.created",
            entity_type="campaign_schedule",
            entity_id=schedule.id,
            event_data={
                "campaign_id": str(payload.campaign_id),
                "schedule_type": payload.schedule_type,
                "timezone_name": payload.timezone_name,
                "channels": list(payload.channels),
            },
        )

        # For immediate schedule, create execution + run simulation right away and
        # complete schedule
        if payload.schedule_type == "immediate":
            exec_req = CampaignExecuteRequest(
                campaign_version_id=version.id,
                simulation_config_id=payload.simulation_config_id,
                channels=payload.channels,
                languages=payload.languages,
                audience_mode=payload.audience_mode,
                target_audience_size=payload.target_audience_size,
                simulation_speed=payload.simulation_speed,
                deterministic_seed=payload.deterministic_seed,
                idempotency_key=f"sched:{schedule.id}:1",
                run_immediately=True,
            )
            await self.execute_campaign(
                campaign_id=payload.campaign_id,
                payload=exec_req,
                actor_id=actor_id,
                schedule_id=schedule.id,
            )
            schedule.last_run_at_utc = now_utc
            schedule.occurrence_count = 1
            schedule.status = "completed"
            schedule.next_run_at_utc = None
            await self.session.flush()

        return schedule

    async def list_schedules(self) -> list[CampaignSchedule]:
        res = await self.session.scalars(
            select(CampaignSchedule)
            .where(CampaignSchedule.organization_id == self.organization_id)
            .order_by(CampaignSchedule.created_at.desc())
        )
        return list(res.all())

    async def update_schedule(
        self, schedule_id: uuid.UUID, payload: ScheduleUpdate, *, actor_id: uuid.UUID
    ) -> CampaignSchedule:
        schedule = await self.session.scalar(
            select(CampaignSchedule).where(
                CampaignSchedule.organization_id == self.organization_id,
                CampaignSchedule.id == schedule_id,
            )
        )
        if schedule is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found"
            )
        if payload.timezone_name is not None:
            try:
                ZoneInfo(payload.timezone_name)
            except ZoneInfoNotFoundError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid timezone: {payload.timezone_name}",
                ) from exc
            schedule.timezone_name = payload.timezone_name
        if payload.status is not None:
            schedule.status = payload.status
        if payload.scheduled_at_utc is not None:
            schedule.scheduled_at_utc = as_utc(payload.scheduled_at_utc)
        if payload.next_run_at_utc is not None:
            schedule.next_run_at_utc = as_utc(payload.next_run_at_utc)
        if payload.recurrence_rule is not None:
            schedule.recurrence_rule = payload.recurrence_rule
        if payload.channels is not None:
            schedule.channels = list(payload.channels)
        if payload.languages is not None:
            schedule.languages = list(payload.languages)
        if payload.audience_mode is not None:
            schedule.audience_mode = payload.audience_mode
        if payload.target_audience_size is not None:
            schedule.target_audience_size = payload.target_audience_size
        if payload.simulation_speed is not None:
            schedule.simulation_speed = payload.simulation_speed

        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign_schedule.updated",
            entity_type="campaign_schedule",
            entity_id=schedule.id,
            event_data={"status": schedule.status},
        )
        return schedule

    async def delete_schedule(
        self, schedule_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> CampaignSchedule:
        schedule = await self.session.scalar(
            select(CampaignSchedule).where(
                CampaignSchedule.organization_id == self.organization_id,
                CampaignSchedule.id == schedule_id,
            )
        )
        if schedule is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found"
            )
        schedule.status = "cancelled"
        schedule.next_run_at_utc = None
        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign_schedule.cancelled",
            entity_type="campaign_schedule",
            entity_id=schedule.id,
            event_data={},
        )
        return schedule

    async def duplicate_campaign(
        self, campaign_id: uuid.UUID, *, title: str | None, actor_id: uuid.UUID
    ) -> tuple[Campaign, CampaignVersion]:
        source = await self.session.scalar(
            select(Campaign).where(
                Campaign.organization_id == self.organization_id,
                Campaign.id == campaign_id,
            )
        )
        if source is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found"
            )

        latest_version = await self.session.scalar(
            select(CampaignVersion)
            .where(
                CampaignVersion.organization_id == self.organization_id,
                CampaignVersion.campaign_id == campaign_id,
            )
            .order_by(CampaignVersion.version_number.desc())
            .limit(1)
        )
        if latest_version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Campaign version not found",
            )

        new_title = (title or f"{source.name} (Copy)").strip()[:200]
        copied_campaign = Campaign(
            organization_id=self.organization_id,
            name=new_title,
            objective=source.objective,
            purpose_code=source.purpose_code,
            status="draft",
            created_by=actor_id,
        )
        self.session.add(copied_campaign)
        await self.session.flush()

        copied_snapshot = dict(latest_version.content_snapshot)
        copied_snapshot["name"] = new_title
        copied_version = CampaignVersion(
            organization_id=self.organization_id,
            campaign_id=copied_campaign.id,
            version_number=1,
            template_version_id=latest_version.template_version_id,
            segment_version_id=latest_version.segment_version_id,
            purpose_code=latest_version.purpose_code,
            channels=list(latest_version.channels),
            languages=list(latest_version.languages),
            content_snapshot=copied_snapshot,
            content_hash=content_sha256(copied_snapshot),
            status="draft",
            created_by=actor_id,
        )
        self.session.add(copied_version)
        await self.session.flush()

        await self.governance._audit(
            actor_id=actor_id,
            action="campaign.duplicated",
            entity_type="campaign",
            entity_id=copied_campaign.id,
            event_data={
                "source_campaign_id": str(campaign_id),
                "new_version_id": str(copied_version.id),
            },
        )
        return copied_campaign, copied_version

    # ---------- Execution, Pause / Resume / Cancel, Manual Simulation Run ----------

    async def execute_campaign(
        self,
        *,
        campaign_id: uuid.UUID,
        payload: CampaignExecuteRequest,
        actor_id: uuid.UUID | None,
        schedule_id: uuid.UUID | None = None,
    ) -> CampaignExecution:
        if payload.idempotency_key:
            existing = await self.session.scalar(
                select(CampaignExecution).where(
                    CampaignExecution.organization_id == self.organization_id,
                    CampaignExecution.idempotency_key == payload.idempotency_key,
                )
            )
            if existing is not None:
                return existing

        campaign, version = await self._require_approved_campaign_version(
            campaign_id=campaign_id,
            version_id=payload.campaign_version_id,
        )

        channels = list(payload.channels or version.channels or ["sms"])
        languages = list(payload.languages or version.languages or ["en"])
        now_utc = datetime.now(UTC)
        sim_cfg_id = payload.simulation_config_id
        if sim_cfg_id is None:
            default_cfg = await self.ensure_default_simulation_config(actor_id=actor_id)
            sim_cfg_id = default_cfg.id

        execution = CampaignExecution(
            organization_id=self.organization_id,
            campaign_id=campaign.id,
            campaign_version_id=version.id,
            schedule_id=schedule_id,
            simulation_config_id=sim_cfg_id,
            execution_mode="hybrid_sim",
            execution_speed=payload.simulation_speed,
            audience_mode=payload.audience_mode,
            target_audience_size=payload.target_audience_size,
            channels=channels,
            languages=languages,
            deterministic_seed=payload.deterministic_seed,
            idempotency_key=payload.idempotency_key,
            config_snapshot={
                "channels": channels,
                "languages": languages,
                "audience_mode": payload.audience_mode,
                "target_audience_size": payload.target_audience_size,
                "simulation_speed": payload.simulation_speed,
            },
            status="queued",
            initiated_by=actor_id or version.created_by,
            scheduled_for=now_utc,
        )
        self.session.add(execution)
        await self.session.flush()

        job = DistributionJob(
            organization_id=self.organization_id,
            execution_id=execution.id,
            schedule_id=schedule_id,
            job_type="initial_dispatch",
            idempotency_key=payload.idempotency_key,
            status="queued",
            scheduled_for=now_utc,
        )
        self.session.add(job)
        await self.session.flush()

        await self.governance._audit(
            actor_id=actor_id,
            action="campaign.distribution_queued",
            entity_type="campaign_execution",
            entity_id=execution.id,
            event_data={
                "campaign_id": str(campaign.id),
                "campaign_version_id": str(version.id),
                "channels": channels,
                "target_audience_size": payload.target_audience_size,
                "simulated": True,
            },
        )

        if payload.run_immediately and payload.simulation_speed in {
            "instant",
            "accelerated",
        }:
            engine = HybridSimulationEngine(self.session, self.organization_id)
            await engine.run_execution(execution=execution, job=job)
            await self.governance._audit(
                actor_id=actor_id,
                action="campaign.distribution_completed",
                entity_type="campaign_execution",
                entity_id=execution.id,
                event_data={
                    "eligible_recipients": execution.eligible_recipients,
                    "simulated": True,
                },
            )

        return execution

    async def trigger_simulation_run(
        self,
        *,
        execution_id: uuid.UUID,
        payload: RunSimulationRequest,
        actor_id: uuid.UUID,
    ) -> SimulationRunResult:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
            )
        if execution.status == "cancelled":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cancelled execution cannot be simulated",
            )
        if payload.target_audience_size is not None and execution.status in {
            "queued",
            "paused",
        }:
            execution.target_audience_size = payload.target_audience_size
        if payload.simulation_speed is not None:
            execution.execution_speed = payload.simulation_speed
        if payload.deterministic_seed is not None and execution.status in {
            "queued",
            "paused",
        }:
            execution.deterministic_seed = payload.deterministic_seed

        job = await self.session.scalar(
            select(DistributionJob)
            .where(
                DistributionJob.organization_id == self.organization_id,
                DistributionJob.execution_id == execution.id,
            )
            .order_by(DistributionJob.created_at.desc())
            .limit(1)
        )
        engine = HybridSimulationEngine(self.session, self.organization_id)
        result = await engine.run_execution(
            execution=execution,
            job=job,
            include_engagement=payload.include_engagement,
            include_feedback=payload.include_feedback,
        )
        await self.governance._audit(
            actor_id=actor_id,
            action="simulation.run_executed",
            entity_type="campaign_execution",
            entity_id=execution.id,
            event_data={
                "processed_messages": result.processed_messages,
                "delivered_count": result.delivered_count,
                "duration_ms": result.duration_ms,
                "simulated": True,
            },
        )
        return result

    async def pause_execution(
        self, execution_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> CampaignExecution:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
            )
        if execution.status in {"completed", "cancelled", "failed"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot pause execution in '{execution.status}' state",
            )
        execution.status = "paused"
        execution.paused_at = datetime.now(UTC)

        jobs = (
            await self.session.scalars(
                select(DistributionJob).where(
                    DistributionJob.organization_id == self.organization_id,
                    DistributionJob.execution_id == execution.id,
                    DistributionJob.status.in_(["queued", "processing"]),
                )
            )
        ).all()
        for job in jobs:
            job.status = "paused"

        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign.distribution_paused",
            entity_type="campaign_execution",
            entity_id=execution.id,
            event_data={"paused_at": execution.paused_at.isoformat()},
        )
        return execution

    async def resume_execution(
        self,
        execution_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        run_immediately: bool = False,
    ) -> CampaignExecution:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
            )
        if execution.status != "paused":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only paused executions can be resumed",
            )
        execution.status = "queued"
        execution.paused_at = None

        jobs = (
            await self.session.scalars(
                select(DistributionJob).where(
                    DistributionJob.organization_id == self.organization_id,
                    DistributionJob.execution_id == execution.id,
                    DistributionJob.status == "paused",
                )
            )
        ).all()
        active_job = jobs[0] if jobs else None
        for job in jobs:
            job.status = "queued"
        if active_job is None:
            active_job = DistributionJob(
                organization_id=self.organization_id,
                execution_id=execution.id,
                schedule_id=execution.schedule_id,
                job_type="resume_dispatch",
                status="queued",
            )
            self.session.add(active_job)

        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign.distribution_resumed",
            entity_type="campaign_execution",
            entity_id=execution.id,
            event_data={},
        )
        if run_immediately and execution.execution_speed in {"instant", "accelerated"}:
            engine = HybridSimulationEngine(self.session, self.organization_id)
            await engine.run_execution(execution=execution, job=active_job)
        return execution

    async def cancel_execution(
        self, execution_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> CampaignExecution:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
            )
        if execution.status in {"completed", "cancelled"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel execution in '{execution.status}' state",
            )
        now_utc = datetime.now(UTC)
        execution.status = "cancelled"
        execution.cancelled_at = now_utc

        jobs = (
            await self.session.scalars(
                select(DistributionJob).where(
                    DistributionJob.organization_id == self.organization_id,
                    DistributionJob.execution_id == execution.id,
                    DistributionJob.status.in_(["queued", "processing", "paused"]),
                )
            )
        ).all()
        for job in jobs:
            job.status = "cancelled"

        pending_msgs = (
            await self.session.scalars(
                select(DistributionMessage).where(
                    DistributionMessage.organization_id == self.organization_id,
                    DistributionMessage.execution_id == execution.id,
                    DistributionMessage.status.in_(
                        ["queued", "pending", "processing", "retrying"]
                    ),
                )
            )
        ).all()
        for msg in pending_msgs:
            msg.status = "cancelled"
            self.session.add(
                DeliveryEvent(
                    organization_id=self.organization_id,
                    execution_id=execution.id,
                    message_id=msg.id,
                    status="cancelled",
                    attempt_number=msg.retry_count + 1,
                    failure_reason="execution_cancelled",
                    adapter_name="DistributionService",
                    metadata_json={"simulated": True},
                    simulated=True,
                )
            )

        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign.distribution_cancelled",
            entity_type="campaign_execution",
            entity_id=execution.id,
            event_data={"cancelled_messages": len(pending_msgs)},
        )
        return execution

    # ---------- Execution, Message & Event Queries ----------

    async def list_executions(self, *, limit: int = 50) -> list[dict[str, Any]]:
        rows = (
            await self.session.scalars(
                select(CampaignExecution)
                .where(CampaignExecution.organization_id == self.organization_id)
                .order_by(CampaignExecution.created_at.desc())
                .limit(limit)
            )
        ).all()
        items: list[dict[str, Any]] = []
        for ex in rows:
            counts_rows = (
                await self.session.execute(
                    select(
                        DistributionMessage.status, func.count(DistributionMessage.id)
                    )
                    .where(
                        DistributionMessage.organization_id == self.organization_id,
                        DistributionMessage.execution_id == ex.id,
                    )
                    .group_by(DistributionMessage.status)
                )
            ).all()
            status_map = {st: int(cnt) for st, cnt in counts_rows}
            total = sum(status_map.values())
            delivered = status_map.get("delivered", 0)
            items.append(
                {
                    "execution": ex,
                    "summary": {
                        "total_messages": total,
                        "delivered": delivered,
                        "permanently_failed": status_map.get("permanently_failed", 0),
                        "retrying": status_map.get("retrying", 0),
                        "queued": status_map.get("queued", 0),
                        "cancelled": status_map.get("cancelled", 0),
                        "delivery_rate": round((delivered / total) * 100.0, 2)
                        if total
                        else 0.0,
                    },
                }
            )
        return items

    async def get_execution(self, execution_id: uuid.UUID) -> CampaignExecution:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
            )
        return execution

    async def list_messages(
        self,
        *,
        execution_id: uuid.UUID | None = None,
        channel: str | None = None,
        status_filter: str | None = None,
        language: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DistributionMessage], int]:
        filters = [DistributionMessage.organization_id == self.organization_id]
        if execution_id is not None:
            filters.append(DistributionMessage.execution_id == execution_id)
        if channel is not None:
            filters.append(DistributionMessage.channel == channel)
        if status_filter is not None:
            filters.append(DistributionMessage.status == status_filter)
        if language is not None:
            filters.append(DistributionMessage.language == language)

        total = int(
            await self.session.scalar(
                select(func.count(DistributionMessage.id)).where(*filters)
            )
            or 0
        )
        rows = (
            await self.session.scalars(
                select(DistributionMessage)
                .where(*filters)
                .order_by(
                    DistributionMessage.created_at.desc(), DistributionMessage.id.asc()
                )
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return list(rows), total

    async def get_message_events(
        self, message_id: uuid.UUID
    ) -> tuple[DistributionMessage, list[DeliveryEvent], list[EngagementEvent]]:
        msg = await self.session.scalar(
            select(DistributionMessage).where(
                DistributionMessage.organization_id == self.organization_id,
                DistributionMessage.id == message_id,
            )
        )
        if msg is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution message not found",
            )

        delivery_events = (
            await self.session.scalars(
                select(DeliveryEvent)
                .where(
                    DeliveryEvent.organization_id == self.organization_id,
                    DeliveryEvent.message_id == message_id,
                )
                .order_by(
                    DeliveryEvent.attempt_number.asc(), DeliveryEvent.occurred_at.asc()
                )
            )
        ).all()
        engagement_events = (
            await self.session.scalars(
                select(EngagementEvent)
                .where(
                    EngagementEvent.organization_id == self.organization_id,
                    EngagementEvent.message_id == message_id,
                )
                .order_by(EngagementEvent.occurred_at.asc())
            )
        ).all()
        return msg, list(delivery_events), list(engagement_events)

    # ---------- Feedback ----------

    async def submit_feedback(
        self, payload: FeedbackCreate, *, actor_id: uuid.UUID
    ) -> CampaignFeedback:
        execution = await self.get_execution(payload.execution_id)
        if payload.message_id is not None:
            msg = await self.session.scalar(
                select(DistributionMessage.id).where(
                    DistributionMessage.organization_id == self.organization_id,
                    DistributionMessage.id == payload.message_id,
                    DistributionMessage.execution_id == execution.id,
                )
            )
            if msg is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced message not found",
                )

        sentiment_cat, sentiment_score = classify_feedback_sentiment(
            feedback_text=payload.feedback_text,
            channel=payload.channel,
            language=payload.language,
        )
        fb = CampaignFeedback(
            organization_id=self.organization_id,
            execution_id=execution.id,
            message_id=payload.message_id,
            channel=payload.channel,
            language=payload.language,
            source=payload.source,
            feedback_text=payload.feedback_text.strip(),
            sentiment_category=sentiment_cat,
            sentiment_score=sentiment_score,
            simulated=(payload.source == "synthetic"),
            submitted_by_user_id=actor_id if payload.source == "real" else None,
        )
        self.session.add(fb)
        await self.session.flush()
        await self.governance._audit(
            actor_id=actor_id,
            action="campaign_feedback.submitted",
            entity_type="campaign_feedback",
            entity_id=fb.id,
            event_data={
                "execution_id": str(execution.id),
                "source": fb.source,
                "sentiment_category": fb.sentiment_category,
            },
        )
        return fb

    async def list_feedback(
        self,
        *,
        execution_id: uuid.UUID | None = None,
        source: str | None = None,
        sentiment: str | None = None,
        limit: int = 100,
    ) -> list[CampaignFeedback]:
        filters = [CampaignFeedback.organization_id == self.organization_id]
        if execution_id is not None:
            filters.append(CampaignFeedback.execution_id == execution_id)
        if source is not None:
            filters.append(CampaignFeedback.source == source)
        if sentiment is not None:
            filters.append(CampaignFeedback.sentiment_category == sentiment)
        rows = (
            await self.session.scalars(
                select(CampaignFeedback)
                .where(*filters)
                .order_by(CampaignFeedback.created_at.desc())
                .limit(limit)
            )
        ).all()
        return list(rows)
