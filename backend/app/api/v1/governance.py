import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    TenantContext,
    get_current_user,
    require_permissions,
    verify_csrf,
    verify_origin,
)
from app.db.session import get_db
from app.models.audience_member import AudienceMember
from app.models.governance import (
    AudienceSegment,
    AudienceSegmentVersion,
    AuditEvent,
    Campaign,
    CampaignApproval,
    CampaignExecution,
    CampaignVersion,
    ChannelDelivery,
    ExecutionRecipient,
    MessageTemplate,
    MessageTemplateVersion,
)
from app.schemas.governance import (
    ApprovalDecisionCreate,
    CampaignAnalyticsResponse,
    CampaignContentRevisionCreate,
    CampaignCreate,
    CampaignExecutionResponse,
    CampaignVersionCreate,
    ChannelConsentEventCreate,
    ProcessingBasisEventCreate,
    SegmentCreate,
    SegmentPreviewRequest,
    SegmentPreviewResponse,
    SegmentVersionCreate,
    SuppressionEventCreate,
    TemplateCreate,
    TemplateVersionCreate,
)
from app.services.governance_service import GovernanceService
from app.services.segment_filters import preview_filter, validate_segment_filter

router = APIRouter(prefix="/governance", tags=["Governance"])


@router.post(
    "/consent/processing-basis",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_processing_basis_event(
    data: ProcessingBasisEventCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("consent:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    event = await service.create_processing_basis(data.model_dump(), auth_ctx.user.id)
    await session.commit()
    return {
        "id": event.id,
        "audience_member_id": event.audience_member_id,
        "purpose_code": event.purpose_code,
        "event_type": event.event_type,
        "basis_code": event.basis_code,
        "created_at": event.created_at,
    }


@router.post(
    "/consent/channel-events",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_channel_consent_event(
    data: ChannelConsentEventCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("consent:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    event = await service.create_channel_consent_event(
        data.model_dump(), auth_ctx.user.id
    )
    await session.commit()
    return {
        "id": event.id,
        "audience_member_id": event.audience_member_id,
        "channel": event.channel,
        "purpose_code": event.purpose_code,
        "decision": event.decision,
        "captured_at": event.captured_at,
        "created_at": event.created_at,
    }


@router.post(
    "/consent/suppressions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_suppression_event(
    data: SuppressionEventCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("suppression:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    event = await service.create_suppression_event(data.model_dump(), auth_ctx.user.id)
    await session.commit()
    return {
        "id": event.id,
        "audience_member_id": event.audience_member_id,
        "channel": event.channel,
        "event_type": event.event_type,
        "reason_code": event.reason_code,
        "created_at": event.created_at,
    }


@router.get("/segments")
async def list_segments(
    tenant_ctx: Annotated[TenantContext, Depends(require_permissions("segments:read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    segments = list(
        (
            await session.scalars(
                select(AudienceSegment)
                .where(
                    AudienceSegment.organization_id == tenant_ctx.organization.id,
                    AudienceSegment.status != "deleted",
                )
                .order_by(AudienceSegment.created_at.desc())
            )
        ).all()
    )
    versions = list(
        (
            await session.scalars(
                select(AudienceSegmentVersion)
                .where(
                    AudienceSegmentVersion.organization_id == tenant_ctx.organization.id
                )
                .order_by(AudienceSegmentVersion.version_number.desc())
            )
        ).all()
    )
    versions_by_seg: dict[uuid.UUID, list[AudienceSegmentVersion]] = {}
    for v in versions:
        versions_by_seg.setdefault(v.segment_id, []).append(v)

    service = GovernanceService(session, tenant_ctx.organization.id)
    results = []
    for seg in segments:
        seg_versions = versions_by_seg.get(seg.id, [])
        latest = seg_versions[0] if seg_versions else None
        matched_count = (
            await service.preview_segment(seg.id, latest.id) if latest else 0
        )
        results.append(
            {
                "id": seg.id,
                "name": seg.name,
                "description": seg.description,
                "status": seg.status,
                "latest_version_id": latest.id if latest else None,
                "latest_version_number": latest.version_number if latest else None,
                "matched_count": matched_count,
                "versions": [
                    {
                        "id": v.id,
                        "version_number": v.version_number,
                        "filter_ast": v.filter_ast,
                        "filter_hash": v.filter_hash,
                        "created_at": v.created_at,
                    }
                    for v in seg_versions
                ],
            }
        )
    from app.core.demographics import ENABLED

    return {"data": results, "demographics_enabled": ENABLED}


@router.post(
    "/segments",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_segment(
    data: SegmentCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("segments:create"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    segment = await service.create_segment(data.model_dump(), auth_ctx.user.id)
    await session.commit()
    return {
        "id": segment.id,
        "name": segment.name,
        "description": segment.description,
        "status": segment.status,
    }


@router.post(
    "/segments/{segment_id}/versions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_segment_version(
    segment_id: uuid.UUID,
    data: SegmentVersionCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("segments:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await service.create_segment_version(segment_id, data, auth_ctx.user.id)
    await session.commit()
    return {
        "id": version.id,
        "segment_id": version.segment_id,
        "version_number": version.version_number,
        "filter_ast": version.filter_ast,
        "filter_hash": version.filter_hash,
    }


@router.post(
    "/segments/{segment_id}/preview",
    response_model=SegmentPreviewResponse,
)
async def preview_segment(
    segment_id: uuid.UUID,
    data: SegmentPreviewRequest,
    tenant_ctx: Annotated[TenantContext, Depends(require_permissions("segments:read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    matched_count = await service.preview_segment(segment_id, data.version_id)
    return SegmentPreviewResponse(
        segment_id=segment_id,
        version_id=data.version_id,
        matched_count=matched_count,
    )


@router.get("/templates")
async def list_templates(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("templates:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    org_id = tenant_ctx.organization.id
    templates = await session.scalars(
        select(MessageTemplate)
        .where(MessageTemplate.organization_id == org_id)
        .order_by(MessageTemplate.name)
    )
    versions = await session.scalars(
        select(MessageTemplateVersion)
        .where(MessageTemplateVersion.organization_id == org_id)
        .order_by(MessageTemplateVersion.version_number.desc())
    )
    grouped = {}
    for version in versions:
        grouped.setdefault(version.template_id, []).append(
            {
                "id": version.id,
                "version_number": version.version_number,
                "variants": version.variants,
            }
        )
    return {
        "data": [
            {
                "id": row.id,
                "name": row.name,
                "description": row.description,
                "status": row.status,
                "versions": grouped.get(row.id, []),
            }
            for row in templates
        ]
    }


@router.post(
    "/templates",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_template(
    data: TemplateCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("templates:create"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    template = await service.create_template(data.model_dump(), auth_ctx.user.id)
    await session.commit()
    return {"id": template.id, "name": template.name, "status": template.status}


@router.post(
    "/templates/{template_id}/versions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_template_version(
    template_id: uuid.UUID,
    data: TemplateVersionCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("templates:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await service.create_template_version(template_id, data, auth_ctx.user.id)
    await session.commit()
    return {
        "id": version.id,
        "template_id": version.template_id,
        "version_number": version.version_number,
        "content_hash": version.content_hash,
        "variants": version.variants,
    }


@router.get("/campaigns")
async def list_campaigns(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    campaigns = list(
        (
            await session.scalars(
                select(Campaign)
                .where(Campaign.organization_id == tenant_ctx.organization.id)
                .order_by(Campaign.created_at.desc())
            )
        ).all()
    )
    versions = list(
        (
            await session.scalars(
                select(CampaignVersion)
                .where(CampaignVersion.organization_id == tenant_ctx.organization.id)
                .order_by(CampaignVersion.version_number.desc())
            )
        ).all()
    )
    approvals = list(
        (
            await session.scalars(
                select(CampaignApproval).where(
                    CampaignApproval.organization_id == tenant_ctx.organization.id
                )
            )
        ).all()
    )
    executions = list(
        (
            await session.scalars(
                select(CampaignExecution)
                .where(CampaignExecution.organization_id == tenant_ctx.organization.id)
                .order_by(CampaignExecution.created_at.desc())
            )
        ).all()
    )

    versions_by_campaign: dict[uuid.UUID, list[CampaignVersion]] = {}
    for v in versions:
        versions_by_campaign.setdefault(v.campaign_id, []).append(v)
    approval_by_version = {a.campaign_version_id: a for a in approvals}
    exec_by_version: dict[uuid.UUID, CampaignExecution] = {}
    for ex in executions:
        exec_by_version.setdefault(ex.campaign_version_id, ex)

    data = []
    for c in campaigns:
        c_versions = versions_by_campaign.get(c.id, [])
        latest = c_versions[0] if c_versions else None
        latest_approval = approval_by_version.get(latest.id) if latest else None
        latest_exec = exec_by_version.get(latest.id) if latest else None
        data.append(
            {
                "id": c.id,
                "name": c.name,
                "objective": c.objective,
                "purpose_code": c.purpose_code,
                "status": c.status,
                "created_at": c.created_at,
                "version_count": len(c_versions),
                "latest_version": (
                    {
                        "id": latest.id,
                        "version_number": latest.version_number,
                        "status": latest.status,
                        "channels": latest.channels,
                        "languages": latest.languages,
                        "content_hash": latest.content_hash,
                        "segment_version_id": latest.segment_version_id,
                        "created_by": latest.created_by,
                        "submitted_by": latest.submitted_by,
                        "submitted_at": latest.submitted_at,
                        "content_snapshot": latest.content_snapshot,
                        "approval": (
                            {
                                "id": latest_approval.id,
                                "decision": latest_approval.decision,
                                "rationale": latest_approval.rationale,
                                "decided_by": latest_approval.decided_by,
                                "created_at": latest_approval.created_at,
                            }
                            if latest_approval
                            else None
                        ),
                        "execution": (
                            CampaignExecutionResponse.model_validate(
                                latest_exec
                            ).model_dump()
                            if latest_exec
                            else None
                        ),
                    }
                    if latest
                    else None
                ),
            }
        )
    return {"data": data}


@router.get("/campaigns/{campaign_id}")
async def get_campaign_detail(
    campaign_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    campaign = await session.scalar(
        select(Campaign).where(
            Campaign.organization_id == tenant_ctx.organization.id,
            Campaign.id == campaign_id,
        )
    )
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found")

    versions = list(
        (
            await session.scalars(
                select(CampaignVersion)
                .where(
                    CampaignVersion.organization_id == tenant_ctx.organization.id,
                    CampaignVersion.campaign_id == campaign_id,
                )
                .order_by(CampaignVersion.version_number.desc())
            )
        ).all()
    )
    version_ids = [v.id for v in versions]
    approvals = (
        list(
            (
                await session.scalars(
                    select(CampaignApproval).where(
                        CampaignApproval.organization_id == tenant_ctx.organization.id,
                        CampaignApproval.campaign_version_id.in_(version_ids),
                    )
                )
            ).all()
        )
        if version_ids
        else []
    )
    executions = (
        list(
            (
                await session.scalars(
                    select(CampaignExecution).where(
                        CampaignExecution.organization_id == tenant_ctx.organization.id,
                        CampaignExecution.campaign_version_id.in_(version_ids),
                    )
                )
            ).all()
        )
        if version_ids
        else []
    )
    approval_map = {a.campaign_version_id: a for a in approvals}
    exec_map = {e.campaign_version_id: e for e in executions}

    return {
        "id": campaign.id,
        "name": campaign.name,
        "objective": campaign.objective,
        "purpose_code": campaign.purpose_code,
        "status": campaign.status,
        "created_at": campaign.created_at,
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "status": v.status,
                "channels": v.channels,
                "languages": v.languages,
                "content_hash": v.content_hash,
                "segment_version_id": v.segment_version_id,
                "created_by": v.created_by,
                "submitted_by": v.submitted_by,
                "submitted_at": v.submitted_at,
                "created_at": v.created_at,
                "content_snapshot": v.content_snapshot,
                "approval": (
                    {
                        "id": approval_map[v.id].id,
                        "decision": approval_map[v.id].decision,
                        "rationale": approval_map[v.id].rationale,
                        "decided_by": approval_map[v.id].decided_by,
                        "created_at": approval_map[v.id].created_at,
                    }
                    if v.id in approval_map
                    else None
                ),
                "execution": (
                    CampaignExecutionResponse.model_validate(
                        exec_map[v.id]
                    ).model_dump()
                    if v.id in exec_map
                    else None
                ),
            }
            for v in versions
        ],
    }


@router.post(
    "/campaigns",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_campaign(
    data: CampaignCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:create"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    campaign = await service.create_campaign(data.model_dump(), auth_ctx.user.id)
    await session.commit()
    return {
        "id": campaign.id,
        "name": campaign.name,
        "objective": campaign.objective,
        "purpose_code": campaign.purpose_code,
        "status": campaign.status,
    }


@router.post(
    "/campaigns/{campaign_id}/versions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_campaign_version(
    campaign_id: uuid.UUID,
    data: CampaignVersionCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await service.create_campaign_version(campaign_id, data, auth_ctx.user.id)
    await session.commit()
    return {
        "id": version.id,
        "campaign_id": version.campaign_id,
        "version_number": version.version_number,
        "status": version.status,
        "content_hash": version.content_hash,
        "content_snapshot": version.content_snapshot,
    }


@router.post(
    "/campaigns/{campaign_id}/versions/{version_id}/content-revisions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_campaign_content_revision(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    data: CampaignContentRevisionCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await service.create_content_revision(
        campaign_id, version_id, data, auth_ctx.user.id
    )
    await session.commit()
    return {
        "id": version.id,
        "campaign_id": version.campaign_id,
        "version_number": version.version_number,
        "status": version.status,
        "content_hash": version.content_hash,
        "content_snapshot": version.content_snapshot,
    }


@router.post(
    "/campaigns/{campaign_id}/versions/{version_id}/submit",
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def submit_campaign_version(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:submit"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await service.submit_campaign_version(
        campaign_id, version_id, auth_ctx.user.id
    )
    await session.commit()
    return {
        "id": version.id,
        "status": version.status,
        "submitted_by": version.submitted_by,
        "submitted_at": version.submitted_at,
        "content_hash": version.content_hash,
    }


@router.post(
    "/campaigns/{campaign_id}/versions/{version_id}/approval",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def decide_campaign_approval(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    data: ApprovalDecisionCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("approvals:approve"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    version = await session.scalar(
        select(CampaignVersion).where(
            CampaignVersion.organization_id == tenant_ctx.organization.id,
            CampaignVersion.campaign_id == campaign_id,
            CampaignVersion.id == version_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Campaign version not found")
    approval = await service.approve_campaign_version(
        campaign_id,
        version_id,
        decision=data.decision,
        rationale=data.rationale,
        version_hash=version.content_hash,
        actor_id=auth_ctx.user.id,
    )
    await session.commit()
    return {
        "id": approval.id,
        "campaign_version_id": approval.campaign_version_id,
        "version_hash": approval.version_hash,
        "decision": approval.decision,
        "rationale": approval.rationale,
        "decided_by": approval.decided_by,
    }


@router.post(
    "/campaigns/{campaign_id}/versions/{version_id}/execute",
    response_model=CampaignExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def enqueue_mock_campaign_execution(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("distribution:mock_execute"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    execution = await service.enqueue_mock_execution(
        campaign_id, version_id, auth_ctx.user.id
    )
    await session.commit()
    return CampaignExecutionResponse.model_validate(execution)


@router.get(
    "/executions/{execution_id}/analytics",
    response_model=CampaignAnalyticsResponse,
)
async def get_campaign_execution_analytics(
    execution_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("analytics:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    execution = await session.scalar(
        select(CampaignExecution).where(
            CampaignExecution.organization_id == tenant_ctx.organization.id,
            CampaignExecution.id == execution_id,
        )
    )
    if execution is None:
        raise HTTPException(status_code=404, detail="Campaign execution not found")
    rows = (
        await session.execute(
            select(
                ChannelDelivery.channel,
                ChannelDelivery.status,
                func.count(ChannelDelivery.id),
            )
            .where(
                ChannelDelivery.organization_id == tenant_ctx.organization.id,
                ChannelDelivery.recipient_id.in_(
                    select(ExecutionRecipient.id).where(
                        ExecutionRecipient.organization_id
                        == tenant_ctx.organization.id,
                        ExecutionRecipient.execution_id == execution_id,
                    )
                ),
            )
            .group_by(ChannelDelivery.channel, ChannelDelivery.status)
        )
    ).all()
    channel_data: dict[str, dict[str, int]] = {}
    for channel, delivery_status, count in rows:
        channel_data.setdefault(channel, {})[delivery_status] = int(count)
    return CampaignAnalyticsResponse(
        execution_id=execution.id,
        simulated=True,
        target_recipients=execution.target_recipients,
        eligible_recipients=execution.eligible_recipients,
        excluded_recipients=execution.excluded_recipients,
        delivery_intents=execution.delivery_intents,
        accepted=execution.accepted_count,
        delivered=execution.delivered_count,
        failed=execution.failed_count,
        retrying=execution.retrying_count,
        unknown=execution.unknown_count,
        channel_deliveries=channel_data,
    )


@router.get("/audit")
async def list_audit_events(
    tenant_ctx: Annotated[TenantContext, Depends(require_permissions("audit:read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    rows = list(
        (
            await session.scalars(
                select(AuditEvent)
                .where(AuditEvent.organization_id == tenant_ctx.organization.id)
                .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
                .limit(limit)
            )
        ).all()
    )
    return {
        "data": [
            {
                "id": event.id,
                "actor_id": event.actor_id,
                "action": event.action,
                "entity_type": event.entity_type,
                "entity_id": event.entity_id,
                "event_data": event.event_data,
                "created_at": event.created_at,
            }
            for event in rows
        ]
    }


@router.post(
    "/campaigns/{campaign_id}/cancel",
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def cancel_campaign(
    campaign_id: uuid.UUID,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:cancel"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    service = GovernanceService(session, tenant_ctx.organization.id)
    campaign = await service.cancel_campaign(campaign_id, auth_ctx.user.id)
    await session.commit()
    return {"id": campaign.id, "status": campaign.status}


class SegmentDraft(SegmentCreate):
    filter_ast: dict
    previous_version_id: uuid.UUID | None = None


@router.post(
    "/segments/preview", dependencies=[Depends(verify_origin), Depends(verify_csrf)]
)
async def preview_filter_members(
    data: SegmentVersionCreate,
    ctx: Annotated[
        TenantContext, Depends(require_permissions("segments:read", "audiences:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        expr = preview_filter(data.filter_ast)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rows = (
        (
            await session.execute(
                select(
                    AudienceMember.id,
                    AudienceMember.full_name,
                    AudienceMember.city,
                    AudienceMember.status,
                    AudienceMember.preferred_language,
                    func.count().over().label("total"),
                )
                .where(AudienceMember.organization_id == ctx.organization.id, expr)
                .order_by(AudienceMember.full_name, AudienceMember.id)
                .limit(25)
            )
        )
        .mappings()
        .all()
    )
    return {"matched_count": rows[0]["total"] if rows else 0, "items": rows}


SegmentDB = Annotated[AsyncSession, Depends(get_db)]
SegmentActor = Annotated[AuthContext, Depends(get_current_user)]
SegmentEditor = Annotated[
    TenantContext, Depends(require_permissions("segments:update"))
]
segment_guards = [Depends(verify_origin), Depends(verify_csrf)]


async def _segment(session, org, segment_id):
    row = await session.scalar(
        select(AudienceSegment)
        .where(
            AudienceSegment.organization_id == org,
            AudienceSegment.id == segment_id,
            AudienceSegment.status != "deleted",
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Segment not found")
    return row


@router.post("/segments/save", status_code=201, dependencies=segment_guards)
@router.put("/segments/{segment_id}", dependencies=segment_guards)
async def save_segment(
    data: SegmentDraft,
    actor: SegmentActor,
    ctx: SegmentEditor,
    session: SegmentDB,
    segment_id: uuid.UUID | None = None,
):
    org = ctx.organization.id
    service = GovernanceService(session, org)
    try:
        validate_segment_filter(data.filter_ast)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        if segment_id is None:
            if "segments:create" not in ctx.permissions:
                raise HTTPException(403, "Segment creation permission required")
            row = await service.create_segment(
                {"name": data.name, "description": data.description}, actor.user.id
            )
        else:
            row = await _segment(session, org, segment_id)
            latest = await session.scalar(
                select(AudienceSegmentVersion.id)
                .where(
                    AudienceSegmentVersion.organization_id == org,
                    AudienceSegmentVersion.segment_id == row.id,
                )
                .order_by(AudienceSegmentVersion.version_number.desc())
                .limit(1)
            )
            if latest != data.previous_version_id or row.status != "active":
                raise HTTPException(
                    409, "Segment changed or archived. Refresh before editing."
                )
            row.name, row.description = data.name, data.description
        version = await service.create_segment_version(
            row.id, SegmentVersionCreate(filter_ast=data.filter_ast), actor.user.id
        )
        result = {"id": row.id, "latest_version_id": version.id}
        await session.commit()
        return result
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, "Unable to save segment. Choose a unique name."
        ) from exc


@router.post("/segments/{segment_id}/archive", dependencies=segment_guards)
async def archive_segment(
    segment_id: uuid.UUID, actor: SegmentActor, ctx: SegmentEditor, session: SegmentDB
):
    return await _change_segment_status(session, ctx, actor, segment_id, "archived")


@router.delete("/segments/{segment_id}", dependencies=segment_guards)
async def delete_segment(
    segment_id: uuid.UUID, actor: SegmentActor, ctx: SegmentEditor, session: SegmentDB
):
    return await _change_segment_status(session, ctx, actor, segment_id, "deleted")


async def _change_segment_status(session, ctx, actor, segment_id, target):
    org = ctx.organization.id
    row = await _segment(session, org, segment_id)
    if target == "deleted":
        if row.status != "archived":
            raise HTTPException(409, "Archive the segment first.")
        referenced = await session.scalar(
            select(CampaignVersion.id)
            .join(
                AudienceSegmentVersion,
                AudienceSegmentVersion.id == CampaignVersion.segment_version_id,
            )
            .where(
                CampaignVersion.organization_id == org,
                AudienceSegmentVersion.organization_id == org,
                AudienceSegmentVersion.segment_id == segment_id,
            )
            .limit(1)
        )
        if referenced:
            raise HTTPException(
                409, "A campaign references this segment. Keep it archived."
            )
    row.status = target
    await GovernanceService(session, org)._audit(
        actor_id=actor.user.id,
        action="segment." + target,
        entity_type="audience_segment",
        entity_id=segment_id,
    )
    await session.commit()
    return {"status": target}
