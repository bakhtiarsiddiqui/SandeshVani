"""Milestone 3 FastAPI router for scheduling, distribution, simulation,
engagement, feedback, and analytics."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    TenantContext,
    get_current_user,
    get_tenant_context,
    require_permissions,
    verify_csrf,
    verify_origin,
)
from app.db.session import get_db
from app.distribution.analytics import DistributionAnalyticsService
from app.distribution.service import DistributionService
from app.schemas.distribution import (
    AnalyticsComparisonResponse,
    AnalyticsSummaryResponse,
    CampaignDuplicateRequest,
    CampaignDuplicateResponse,
    CampaignExecuteRequest,
    DeliveryEventResponse,
    DistributionExecutionResponse,
    DistributionMessageResponse,
    EngagementEventResponse,
    FeedbackCreate,
    FeedbackResponse,
    MessageEventsResponse,
    MessageListResponse,
    RunSimulationRequest,
    RunSimulationResponse,
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
    SimulationConfigCreate,
    SimulationConfigResponse,
    SimulationConfigUpdate,
    SimulationProfileCreate,
    SimulationProfileResponse,
    SimulationProfileUpdate,
)

router = APIRouter(prefix="/distribution", tags=["Distribution & Analytics"])


def _serialize_execution(
    ex, summary: dict | None = None
) -> DistributionExecutionResponse:
    return DistributionExecutionResponse(
        id=ex.id,
        organization_id=ex.organization_id,
        campaign_id=ex.campaign_id,
        campaign_version_id=ex.campaign_version_id,
        schedule_id=ex.schedule_id,
        simulation_config_id=ex.simulation_config_id,
        execution_mode=ex.execution_mode,
        execution_speed=ex.execution_speed,
        audience_mode=ex.audience_mode,
        target_audience_size=ex.target_audience_size,
        channels=list(ex.channels or []),
        languages=list(ex.languages or []),
        deterministic_seed=ex.deterministic_seed,
        idempotency_key=ex.idempotency_key,
        status=ex.status,
        simulated=True,
        initiated_by=ex.initiated_by,
        scheduled_for=ex.scheduled_for,
        started_at=ex.started_at,
        paused_at=ex.paused_at,
        cancelled_at=ex.cancelled_at,
        completed_at=ex.completed_at,
        delivered_count=ex.delivered_count,
        failed_count=ex.failed_count,
        summary=summary or {},
        created_at=ex.created_at,
    )


# ---------- Scheduling ----------


@router.post(
    "/schedules",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_schedule(
    data: ScheduleCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ScheduleResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    schedule = await service.create_schedule(data, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(schedule)
    await db.commit()
    return ScheduleResponse.model_validate(schedule)


@router.get("/schedules", response_model=list[ScheduleResponse])
async def list_schedules(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ScheduleResponse]:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows = await service.list_schedules()
    return [ScheduleResponse.model_validate(row) for row in rows]


@router.patch(
    "/schedules/{schedule_id}",
    response_model=ScheduleResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def update_schedule(
    schedule_id: uuid.UUID,
    data: ScheduleUpdate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ScheduleResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    schedule = await service.update_schedule(
        schedule_id, data, actor_id=auth_ctx.user.id
    )
    await db.flush()
    await db.refresh(schedule)
    await db.commit()
    return ScheduleResponse.model_validate(schedule)


@router.delete(
    "/schedules/{schedule_id}",
    response_model=ScheduleResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def delete_schedule(
    schedule_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ScheduleResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    schedule = await service.delete_schedule(schedule_id, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(schedule)
    await db.commit()
    return ScheduleResponse.model_validate(schedule)


# ---------- Campaign Execution, Duplication, Pause / Resume / Cancel ----------


@router.post(
    "/campaigns/{campaign_id}/duplicate",
    response_model=CampaignDuplicateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def duplicate_campaign(
    campaign_id: uuid.UUID,
    data: CampaignDuplicateRequest,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CampaignDuplicateResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    copied, version = await service.duplicate_campaign(
        campaign_id, title=data.title, actor_id=auth_ctx.user.id
    )
    await db.commit()
    return CampaignDuplicateResponse(
        source_campaign_id=campaign_id,
        campaign_id=copied.id,
        campaign_version_id=version.id,
        title=copied.name,
        status=copied.status,
    )


@router.post(
    "/campaigns/{campaign_id}/execute",
    response_model=DistributionExecutionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def execute_campaign(
    campaign_id: uuid.UUID,
    data: CampaignExecuteRequest,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DistributionExecutionResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    execution = await service.execute_campaign(
        campaign_id=campaign_id,
        payload=data,
        actor_id=auth_ctx.user.id,
    )
    await db.flush()
    await db.refresh(execution)
    await db.commit()
    return _serialize_execution(execution)


@router.get("/executions", response_model=list[DistributionExecutionResponse])
async def list_executions(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[DistributionExecutionResponse]:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows = await service.list_executions(limit=limit)
    return [_serialize_execution(item["execution"], item["summary"]) for item in rows]


@router.get("/executions/{execution_id}", response_model=DistributionExecutionResponse)
async def get_execution(
    execution_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DistributionExecutionResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    ex = await service.get_execution(execution_id)
    return _serialize_execution(ex)


@router.post(
    "/executions/{execution_id}/pause",
    response_model=DistributionExecutionResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def pause_execution(
    execution_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DistributionExecutionResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    ex = await service.pause_execution(execution_id, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(ex)
    await db.commit()
    return _serialize_execution(ex)


@router.post(
    "/executions/{execution_id}/resume",
    response_model=DistributionExecutionResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def resume_execution(
    execution_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    run_immediately: bool = Query(default=False),
) -> DistributionExecutionResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    ex = await service.resume_execution(
        execution_id, actor_id=auth_ctx.user.id, run_immediately=run_immediately
    )
    await db.flush()
    await db.refresh(ex)
    await db.commit()
    return _serialize_execution(ex)


@router.delete(
    "/executions/{execution_id}",
    response_model=DistributionExecutionResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def cancel_execution(
    execution_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DistributionExecutionResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    ex = await service.cancel_execution(execution_id, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(ex)
    await db.commit()
    return _serialize_execution(ex)


# ---------- Messages & Events ----------


@router.get("/messages", response_model=MessageListResponse)
async def list_messages(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    execution_id: uuid.UUID | None = None,
    channel: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    language: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MessageListResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows, total = await service.list_messages(
        execution_id=execution_id,
        channel=channel,
        status_filter=status_filter,
        language=language,
        limit=limit,
        offset=offset,
    )
    return MessageListResponse(
        items=[DistributionMessageResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/messages/{message_id}/events", response_model=MessageEventsResponse)
async def get_message_events(
    message_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.distribution.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageEventsResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    msg, del_events, eng_events = await service.get_message_events(message_id)
    return MessageEventsResponse(
        message=DistributionMessageResponse.model_validate(msg),
        delivery_events=[DeliveryEventResponse.model_validate(e) for e in del_events],
        engagement_events=[
            EngagementEventResponse.model_validate(e) for e in eng_events
        ],
    )


# ---------- Analytics & Reporting ----------


@router.get("/analytics/compare", response_model=AnalyticsComparisonResponse)
async def compare_analytics(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.analytics.view"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=10, ge=1, le=50),
) -> AnalyticsComparisonResponse:
    analytics = DistributionAnalyticsService(db, tenant_ctx.organization.id)
    return await analytics.compare_executions(limit=limit)


@router.get("/analytics/{execution_id}", response_model=AnalyticsSummaryResponse)
async def get_execution_analytics(
    execution_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.analytics.view"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AnalyticsSummaryResponse:
    analytics = DistributionAnalyticsService(db, tenant_ctx.organization.id)
    return await analytics.get_execution_analytics(execution_id)


@router.get("/analytics/{execution_id}/export")
async def export_execution_analytics(
    execution_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.analytics.view"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    format: str = Query(default="csv", pattern="^(csv|json)$"),
):
    analytics = DistributionAnalyticsService(db, tenant_ctx.organization.id)
    csv_body, json_payload = await analytics.export_csv(execution_id)
    if format == "json":
        return json_payload
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="sandeshvani-analytics-{execution_id}.csv"'
            )
        },
    )


# ---------- Feedback & Sentiment ----------


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def submit_feedback(
    data: FeedbackCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeedbackResponse:
    user_perms = set(tenant_ctx.permissions)
    if not (user_perms & {"campaigns.analytics.view", "campaigns.distribution.manage"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Required permission missing: campaigns.analytics.view",
        )
    service = DistributionService(db, tenant_ctx.organization.id)
    fb = await service.submit_feedback(data, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(fb)
    await db.commit()
    return FeedbackResponse.model_validate(fb)


@router.get("/feedback", response_model=list[FeedbackResponse])
async def list_feedback(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.analytics.view"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    execution_id: uuid.UUID | None = None,
    source: str | None = None,
    sentiment: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[FeedbackResponse]:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows = await service.list_feedback(
        execution_id=execution_id, source=source, sentiment=sentiment, limit=limit
    )
    return [FeedbackResponse.model_validate(r) for r in rows]


# ---------- Simulation Engine, Configs & Profiles ----------


@router.post(
    "/simulations/{execution_id}/run",
    response_model=RunSimulationResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def run_simulation(
    execution_id: uuid.UUID,
    data: RunSimulationRequest,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RunSimulationResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    res = await service.trigger_simulation_run(
        execution_id=execution_id,
        payload=data,
        actor_id=auth_ctx.user.id,
    )
    await db.flush()
    await db.refresh(res.execution)
    await db.commit()
    return RunSimulationResponse(
        execution=_serialize_execution(res.execution),
        processed_messages=res.processed_messages,
        delivered_count=res.delivered_count,
        retrying_recovered_count=res.retrying_recovered_count,
        permanently_failed_count=res.permanently_failed_count,
        engagement_events_created=res.engagement_events_created,
        feedback_created=res.feedback_created,
        duration_ms=res.duration_ms,
        simulated=True,
    )


@router.get("/simulation-configs", response_model=list[SimulationConfigResponse])
async def list_simulation_configs(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SimulationConfigResponse]:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows = await service.list_simulation_configs()
    await db.commit()
    return [SimulationConfigResponse.model_validate(r) for r in rows]


@router.post(
    "/simulation-configs",
    response_model=SimulationConfigResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_simulation_config(
    data: SimulationConfigCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SimulationConfigResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    cfg = await service.create_simulation_config(data, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(cfg)
    await db.commit()
    return SimulationConfigResponse.model_validate(cfg)


@router.patch(
    "/simulation-configs/{config_id}",
    response_model=SimulationConfigResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def update_simulation_config(
    config_id: uuid.UUID,
    data: SimulationConfigUpdate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SimulationConfigResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    cfg = await service.update_simulation_config(
        config_id, data, actor_id=auth_ctx.user.id
    )
    await db.flush()
    await db.refresh(cfg)
    await db.commit()
    return SimulationConfigResponse.model_validate(cfg)


@router.get("/simulation-profiles", response_model=list[SimulationProfileResponse])
async def list_simulation_profiles(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SimulationProfileResponse]:
    service = DistributionService(db, tenant_ctx.organization.id)
    rows = await service.list_simulation_profiles()
    return [SimulationProfileResponse.model_validate(r) for r in rows]


@router.post(
    "/simulation-profiles",
    response_model=SimulationProfileResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_simulation_profile(
    data: SimulationProfileCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SimulationProfileResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    profile = await service.create_simulation_profile(data, actor_id=auth_ctx.user.id)
    await db.flush()
    await db.refresh(profile)
    await db.commit()
    return SimulationProfileResponse.model_validate(profile)


@router.patch(
    "/simulation-profiles/{profile_id}",
    response_model=SimulationProfileResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def update_simulation_profile(
    profile_id: uuid.UUID,
    data: SimulationProfileUpdate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns.simulation.manage"))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SimulationProfileResponse:
    service = DistributionService(db, tenant_ctx.organization.id)
    profile = await service.update_simulation_profile(
        profile_id, data, actor_id=auth_ctx.user.id
    )
    await db.flush()
    await db.refresh(profile)
    await db.commit()
    return SimulationProfileResponse.model_validate(profile)
