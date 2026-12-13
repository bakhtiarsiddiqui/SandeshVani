"""AI Campaign Assistant router.

Browser-facing endpoints (JWT + TenantContext + RBAC + CSRF/Origin):
  POST   /api/v1/ai/jobs                      — enqueue durable AI generation job
  GET    /api/v1/ai/jobs/{job_id}             — poll job status & retrieve results
  POST   /api/v1/ai/jobs/{job_id}/cancel      — cancel a non-terminal job
  POST   /api/v1/ai/translate                 — translate content preserving key anchors
  POST   /api/v1/ai/personalize               — segment-aware personalization (no PII sent to LLM)
  POST   /api/v1/ai/analyze-tone              — deterministic rule-based tone & sentiment analyzer
  POST   /api/v1/ai/quality-check             — heuristic pre-review quality & compliance checks

Service-to-service endpoints (X-API-Key):
  POST   /api/v1/ai/campaigns/generate        — synchronous pipeline draft generation
  POST   /api/v1/ai/campaigns/{id}/approve    — record reviewer decision on AI request
  GET    /api/v1/ai/campaigns/{id}            — retrieve request + draft

The AI **never publishes** content. Campaign revisions must be saved into
the Governance workflow and approved by an independent human reviewer.
"""
# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai.config import AISettings, get_ai_settings
from ai.job_models import AIGenerationJob
from ai.job_service import AIGenerationJobService
from ai.job_worker import discover_and_process_next_job
from ai.models import (
    AIApprovalRecord,
    AIGeneratedContent,
    AIGenerationRequest,
    AIUsageLog,
)
from ai.pipeline import run_pipeline
from ai.privacy import (
    classify_sensitive,
    contains_direct_identifier,
    mask_direct_identifiers,
)
from ai.providers.base import LLMProvider, ProviderError
from ai.providers.factory import build_provider
from ai.providers.translator import translate_text
from ai.schemas import (
    CHANNEL_LIMITS,
    ApprovalRequest,
    ApprovalResponse,
    CampaignBrief,
    GenerateResponse,
    GenerationJobCreate,
    GenerationJobResponse,
    PersonalizeRequest,
    PersonalizeResponse,
    QualityCheckRequest,
    QualityCheckResponse,
    RenderRequest,
    SentimentAnalyzeRequest,
    SentimentAnalyzeResponse,
    TranslateRequest,
    TranslateResponse,
)
from ai.security import require_api_key
from ai.sentiment import analyze_and_optimize_tone
from ai.structured_output import extract_variations
from ai.validators import (
    ALLOWED_PERSONALIZATION_TOKENS,
    check_translation_preservation,
    evaluate_quality_checks,
)
from app.api.deps import (
    AuthContext,
    TenantContext,
    get_current_user,
    require_permissions,
    verify_csrf,
    verify_origin,
)
from app.core.security import ensure_utc
from app.db.session import get_db, get_session_factory
from app.models.audience_member import AudienceMember
from app.models.governance import (
    AudienceSegment,
    AudienceSegmentVersion,
    AuditEvent,
    ChannelConsentEvent,
    ProcessingBasisEvent,
    SuppressionEvent,
)
from app.services.segment_filters import compile_segment_filter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["AI Campaign Assistant"])


@router.get("/providers/status")
async def provider_status(
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
    settings: Annotated[AISettings, Depends(get_ai_settings)],
):
    from ai.providers.factory import configured_providers

    configured = configured_providers(settings)
    result = []
    for name in ("gemini", "groq", "ollama"):
        provider = configured.get(name)
        status = "not configured"
        if provider:
            status = (
                "reachable"
                if await provider.health_check()
                else "check connection, credentials and model"
            )
        result.append(
            {
                "name": name,
                "model": getattr(settings, name + "_model"),
                "status": status,
            }
        )
    return {"providers": result}


def _resolve_redaction_override(
    tenant_ctx: TenantContext,
    *,
    confirmed: bool,
    reason: str | None,
) -> str | None:
    if not confirmed:
        return None
    if "ai.redaction.override" not in tenant_ctx.permissions:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Missing ai.redaction.override permission"
        )
    if not reason or not reason.strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Redaction override requires a justification",
        )
    return reason.strip()


def _latest_scalar_event(model, *, organization_id, purpose_code=None, channel=None):
    if model is ProcessingBasisEvent:
        val_col = model.event_type
    elif model is ChannelConsentEvent:
        val_col = model.decision
    else:
        val_col = model.event_type
    q = select(val_col).where(
        model.organization_id == organization_id,
        model.audience_member_id == AudienceMember.id,
    )
    if purpose_code is not None and hasattr(model, "purpose_code"):
        q = q.where(model.purpose_code == purpose_code)
    if channel is not None:
        q = q.where(model.channel == channel)
    return (
        q.order_by(model.created_at.desc(), model.id.desc()).limit(1).scalar_subquery()
    )


# ---------------------------------------------------------------------------
# Browser-facing durable job & AI workflow endpoints
# ---------------------------------------------------------------------------


async def _dispatch(factory, settings, target):
    try:
        await discover_and_process_next_job(factory, settings, target=target)
    except Exception as exc:
        # The durable lease remains recoverable by a standalone worker.
        logging.getLogger(__name__).error("AI dispatch failed (%s)", type(exc).__name__)


def _enqueue_local(request, tasks, settings, job):
    if not request.app.state.embedded_ai:
        return
    factory = getattr(request.app.state, "ai_session_factory", None)
    if not factory:
        # Never escape a dependency-overridden database (tests / isolated hosts).
        if get_db in request.app.dependency_overrides:
            return
        factory = get_session_factory()
    tasks.add_task(_dispatch, factory, settings, (job.organization_id, job.id))


@router.post(
    "/jobs",
    response_model=GenerationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def create_generation_job(
    request: Request,
    tasks: BackgroundTasks,
    settings: Annotated[AISettings, Depends(get_ai_settings)],
    body: GenerationJobCreate,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> GenerationJobResponse:
    override_reason = _resolve_redaction_override(
        tenant_ctx,
        confirmed=body.redaction_override_confirmed,
        reason=body.redaction_override_reason,
    )
    service = AIGenerationJobService(session, tenant_ctx.organization.id)
    job = await service.create(
        auth_ctx.user.id,
        body.idempotency_key,
        body.brief.model_dump(exclude={"organization_id"}),
        override_reason,
    )
    if (
        job.redaction_override_reason
        and "ai.redaction.override" not in tenant_ctx.permissions
    ):
        raise HTTPException(403, "Override permission required")
    if override_reason:
        session.add(
            AuditEvent(
                organization_id=tenant_ctx.organization.id,
                actor_id=auth_ctx.user.id,
                action="ai.redaction_override_authorized",
                entity_type="ai_generation_job",
                entity_id=job.id,
                event_data={"reason": override_reason, "provider": "not-selected"},
            )
        )
    await session.flush()
    await session.refresh(job)
    response = GenerationJobResponse.model_validate(job, from_attributes=True)
    await session.commit()
    if job.status == "queued":
        _enqueue_local(request, tasks, settings, job)
    return response


@router.post(
    "/jobs/{job_id}/resume", dependencies=[Depends(verify_origin), Depends(verify_csrf)]
)
async def resume_generation_job(
    job_id: uuid.UUID,
    request: Request,
    tasks: BackgroundTasks,
    settings: Annotated[AISettings, Depends(get_ai_settings)],
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    job = await AIGenerationJobService(session, tenant_ctx.organization.id).get(
        job_id, lock=True
    )
    if job.requested_by_user_id != auth_ctx.user.id:
        raise HTTPException(404, "Generation job not found")
    now = datetime.now(UTC)
    if job.status not in ("completed", "failed", "cancelled"):
        if ensure_utc(job.deadline_at) <= now:
            job.status = job.stage = "failed"
            job.error_code = "DEADLINE_EXCEEDED"
            job.completed_at = now
            job.worker_token = job.lease_expires_at = None
        elif not job.lease_expires_at or ensure_utc(job.lease_expires_at) <= now:
            if (
                job.redaction_override_reason
                and "ai.redaction.override" not in tenant_ctx.permissions
            ):
                raise HTTPException(403, "Override permission required")
            _enqueue_local(request, tasks, settings, job)
    response = GenerationJobResponse.model_validate(job, from_attributes=True)
    await session.commit()
    return response


@router.get("/jobs")
async def my_generation_history(
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await session.scalars(
        select(AIGenerationJob)
        .where(
            AIGenerationJob.organization_id == tenant_ctx.organization.id,
            AIGenerationJob.requested_by_user_id == auth_ctx.user.id,
        )
        .order_by(AIGenerationJob.created_at.desc())
        .limit(25)
    )
    return {
        "jobs": [
            {
                "id": job.id,
                "status": job.status,
                "stage": job.stage,
                "error_code": job.error_code,
                "created_at": job.created_at,
            }
            for job in rows
        ]
    }


@router.get("/jobs/{job_id}", response_model=GenerationJobResponse)
async def get_generation_job(
    job_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> GenerationJobResponse:
    return GenerationJobResponse.model_validate(
        await AIGenerationJobService(session, tenant_ctx.organization.id).get(job_id),
        from_attributes=True,
    )


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=GenerationJobResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def cancel_generation_job(
    job_id: uuid.UUID,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> GenerationJobResponse:
    job = await AIGenerationJobService(session, tenant_ctx.organization.id).cancel(
        job_id
    )
    await session.flush()
    await session.refresh(job)
    response = GenerationJobResponse.model_validate(job, from_attributes=True)
    await session.commit()
    return response


@router.post(
    "/translate",
    response_model=TranslateResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def translate_campaign_content(
    body: TranslateRequest,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
    ai_settings: Annotated[AISettings, Depends(get_ai_settings)],
) -> TranslateResponse:
    override_reason = _resolve_redaction_override(
        tenant_ctx,
        confirmed=body.redaction_override_confirmed,
        reason=body.redaction_override_reason,
    )
    if override_reason:
        session.add(
            AuditEvent(
                organization_id=tenant_ctx.organization.id,
                actor_id=auth_ctx.user.id,
                action="ai.redaction_override_authorized",
                entity_type="ai_translation",
                entity_id=None,
                event_data={"reason": override_reason, "provider": "not-selected"},
            )
        )
        await session.flush()

    had_pii = contains_direct_identifier(body.text)
    masked_input = mask_direct_identifiers(body.text)
    is_sensitive = classify_sensitive(
        body.text,
        authorized_override=False if override_reason else None,
    )
    try:
        provider = build_provider(ai_settings, sensitive=is_sensitive)
        translated = await translate_text(
            masked_input,
            body.source_language,
            body.target_language,
            provider,
        )
    except (ProviderError, ValueError) as exc:
        logger.warning("Translation provider error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Translation provider unavailable: {exc}",
        ) from exc

    if override_reason:
        await session.commit()

    warnings = check_translation_preservation(masked_input, translated)
    limit = CHANNEL_LIMITS.get(body.channel, 10_000)
    return TranslateResponse(
        original_text=body.text,
        translated_text=translated,
        source_language=body.source_language,
        target_language=body.target_language,
        channel=body.channel,
        char_count=len(translated),
        within_limit=len(translated) <= limit,
        provider=provider.name,
        model=provider.model,
        preservation_warnings=warnings,
        sensitive_masked=had_pii,
    )


@router.post(
    "/personalize",
    response_model=PersonalizeResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def personalize_for_audience(
    body: PersonalizeRequest,
    auth_ctx: Annotated[AuthContext, Depends(get_current_user)],
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:content:update"))
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
    ai_settings: Annotated[AISettings, Depends(get_ai_settings)],
) -> PersonalizeResponse:
    override_reason = _resolve_redaction_override(
        tenant_ctx,
        confirmed=body.redaction_override_confirmed,
        reason=body.redaction_override_reason,
    )
    if override_reason:
        session.add(
            AuditEvent(
                organization_id=tenant_ctx.organization.id,
                actor_id=auth_ctx.user.id,
                action="ai.redaction_override_authorized",
                entity_type="ai_personalization",
                entity_id=body.segment_id,
                event_data={"reason": override_reason, "provider": "not-selected"},
            )
        )
        await session.flush()

    segment_summary: dict | None = None
    segment_context_label = body.audience_profile or "General Citizen Segment"

    if body.segment_id is not None:
        segment = await session.scalar(
            select(AudienceSegment).where(
                AudienceSegment.organization_id == tenant_ctx.organization.id,
                AudienceSegment.id == body.segment_id,
                AudienceSegment.status == "active",
            )
        )
        if segment is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Audience segment not found")

        version_stmt = select(AudienceSegmentVersion).where(
            AudienceSegmentVersion.organization_id == tenant_ctx.organization.id,
            AudienceSegmentVersion.segment_id == segment.id,
        )
        if body.segment_version_id is not None:
            version_stmt = version_stmt.where(
                AudienceSegmentVersion.id == body.segment_version_id
            )
        else:
            version_stmt = version_stmt.order_by(
                AudienceSegmentVersion.version_number.desc()
            ).limit(1)
        seg_ver = await session.scalar(version_stmt)

        matched_count = 0
        eligible_count = 0
        filter_summary = None
        if seg_ver is not None:
            filter_expr = compile_segment_filter(seg_ver.filter_ast)
            matched_count = int(
                (
                    await session.scalar(
                        select(func.count(AudienceMember.id)).where(
                            AudienceMember.organization_id
                            == tenant_ctx.organization.id,
                            AudienceMember.status == "active",
                            filter_expr,
                        )
                    )
                )
                or 0
            )
            basis_latest = _latest_scalar_event(
                ProcessingBasisEvent,
                organization_id=tenant_ctx.organization.id,
                purpose_code=body.purpose_code,
            )
            consent_latest = _latest_scalar_event(
                ChannelConsentEvent,
                organization_id=tenant_ctx.organization.id,
                purpose_code=body.purpose_code,
                channel=body.channel,
            )
            suppression_latest = _latest_scalar_event(
                SuppressionEvent,
                organization_id=tenant_ctx.organization.id,
                channel=body.channel,
            )
            eligible_count = int(
                (
                    await session.scalar(
                        select(func.count(AudienceMember.id)).where(
                            AudienceMember.organization_id
                            == tenant_ctx.organization.id,
                            AudienceMember.status == "active",
                            filter_expr,
                            basis_latest == "established",
                            consent_latest == "granted",
                            func.coalesce(suppression_latest, "") != "suppressed",
                        )
                    )
                )
                or 0
            )
            filter_summary = seg_ver.filter_ast

        segment_summary = {
            "segment_id": str(segment.id),
            "segment_version_id": str(seg_ver.id) if seg_ver else None,
            "name": segment.name,
            "description": segment.description,
            "matched_count": matched_count,
            "consent_eligible_count": eligible_count,
            "purpose_code": body.purpose_code,
            "filter_ast": filter_summary,
        }
        segment_context_label = f"{segment.name}" + (
            f" ({segment.description})" if segment.description else ""
        )

    # Privacy boundary: mask any direct identifier before sending text to external LLM;
    # personal audience rows are NEVER sent to the provider.
    masked_text = mask_direct_identifiers(body.text)
    is_sensitive = classify_sensitive(
        body.text,
        authorized_override=False if override_reason else None,
    )
    allowed_list = sorted(ALLOWED_PERSONALIZATION_TOKENS)
    limit = CHANNEL_LIMITS.get(body.channel, 10_000)

    system_prompt = (
        "You are SandeshVani's audience personalization assistant. Adapt the supplied public message "
        "for the described non-PII audience segment metadata using ONLY these whitelisted template tokens: "
        f"{', '.join(allowed_list)}. Never invent phone numbers, URLs, or personal details. "
        'Return strictly JSON: {"text":"personalized message","variations":[{"label":"...","text":"..."}]}'
    )
    user_prompt = (
        f"Channel: {body.channel} (max {limit} chars)\n"
        f"Language: {body.language}\n"
        f"Tone: {body.tone}\n"
        f"Audience Segment Metadata (no PII): {segment_context_label}\n"
        f"Base Message:\n{masked_text}\n\n"
        f"Generate an audience-tailored version preserving all factual anchors:"
    )

    try:
        provider = build_provider(ai_settings, sensitive=is_sensitive)
        raw = await provider.generate(user_prompt, system_prompt)
        personalized_text, variations = extract_variations(raw)
    except (ProviderError, ValueError) as exc:
        logger.warning("Personalization provider error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Personalization provider unavailable: {exc}",
        ) from exc

    if override_reason:
        await session.commit()

    found_tokens = re.findall(r"\{\{[^}]+\}\}", personalized_text)
    invalid_tokens = [
        t for t in found_tokens if t not in ALLOWED_PERSONALIZATION_TOKENS
    ]

    return PersonalizeResponse(
        original_text=body.text,
        personalized_text=personalized_text,
        variations=variations,
        segment_summary=segment_summary,
        allowed_tokens=allowed_list,
        invalid_tokens=invalid_tokens,
        provider=provider.name,
        model=provider.model,
        privacy_notice=(
            "Only aggregate segment metadata was provided to the AI model. "
            "No personal audience-member records or PII were transmitted."
        ),
    )


@router.post(
    "/analyze-tone",
    response_model=SentimentAnalyzeResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def analyze_tone_and_sentiment(
    body: SentimentAnalyzeRequest,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
) -> SentimentAnalyzeResponse:
    _ = tenant_ctx
    return analyze_and_optimize_tone(
        text=body.text,
        target_tone=body.target_tone,
        channel=body.channel,
        language=body.language,
    )


@router.post("/render", dependencies=[Depends(verify_origin), Depends(verify_csrf)])
async def render_campaign_text(
    body: RenderRequest,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
):
    from app.services.campaign_text import render

    return {
        lang: render(text, body.values, organization=tenant_ctx.organization.name)
        for lang, text in body.texts.items()
    }


@router.post(
    "/quality-check",
    response_model=QualityCheckResponse,
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
async def run_quality_check(
    body: QualityCheckRequest,
    tenant_ctx: Annotated[
        TenantContext, Depends(require_permissions("campaigns:read"))
    ],
) -> QualityCheckResponse:
    _ = tenant_ctx
    return evaluate_quality_checks(
        text=body.text,
        channel=body.channel,
        language=body.language,
        tone=body.tone,
        key_facts=body.key_facts.model_dump() if body.key_facts else None,
        source_text=body.source_text,
    )


# ---------------------------------------------------------------------------
# Provider dependency & service-to-service endpoints (X-API-Key)
# ---------------------------------------------------------------------------


def get_provider(
    ai_settings: Annotated[AISettings, Depends(get_ai_settings)],
) -> LLMProvider:
    """Build the LLM provider chain once from validated settings."""
    try:
        return build_provider(ai_settings)
    except ValueError as exc:
        raise HTTPException(
            status_code=503, detail="No eligible AI provider configured"
        ) from exc


def _make_db_writer(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
):
    async def _write(request_id, brief, draft, warnings):
        gen_req = AIGenerationRequest(
            id=request_id,
            organization_id=organization_id,
            requested_by_user_id=user_id,
            channel=brief.channel,
            language=brief.language,
            tone=brief.tone,
            content_type=brief.content_type,
            regeneration_instructions=brief.regeneration_instructions,
            key_facts=brief.key_facts.model_dump(),
            status="pending_approval",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        session.add(gen_req)
        await session.flush()

        content = AIGeneratedContent(
            id=uuid.uuid4(),
            request_id=request_id,
            organization_id=organization_id,
            draft_text=draft.text,
            char_count=draft.char_count,
            within_limit=draft.within_limit,
            provider=draft.provider,
            model=draft.model,
            validation_warnings=warnings,
            variations=[],
            created_at=datetime.now(UTC),
        )
        session.add(content)

        usage = AIUsageLog(
            id=uuid.uuid4(),
            request_id=request_id,
            organization_id=organization_id,
            provider=draft.provider,
            model=draft.model,
            success=True,
            logged_at=datetime.now(UTC),
        )
        session.add(usage)

        await session.flush()

    return _write


@router.post(
    "/campaigns/generate",
    response_model=GenerateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
    summary="Generate AI campaign message drafts",
    description=(
        "Accepts a structured campaign brief, generates drafts using a free-tier "
        "LLM, validates them, and saves them with status=pending_approval. "
        "The AI never publishes. Human approval is required before use."
    ),
)
async def generate_campaign_drafts(
    brief: CampaignBrief,
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[LLMProvider, Depends(get_provider)],
) -> GenerateResponse:
    request_id = uuid.uuid4()

    organization_id = brief.organization_id
    db_writer = _make_db_writer(session, organization_id, user_id=None)

    try:
        final_state = await run_pipeline(
            brief=brief,
            provider=provider,
            db_writer=db_writer,
            request_id=request_id,
        )
    except ProviderError as exc:
        logger.error("Provider error during generation: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM provider error: {exc}",
        ) from exc

    if not final_state.get("persisted"):
        logger.error("Draft persistence failed: %s", final_state.get("error"))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist generated draft.",
        )

    await session.commit()

    draft = final_state["draft"]
    warnings = final_state.get("validation_warnings", [])
    variations = final_state.get("variations", [])

    return GenerateResponse(
        request_id=request_id,
        status="pending_approval",
        drafts=[draft],
        variations=variations,
        content_type=brief.content_type,
        validation_warnings=warnings,
    )


@router.get(
    "/campaigns/{request_id}",
    dependencies=[Depends(require_api_key)],
    summary="Retrieve a generation request and its draft",
)
async def get_generation_request(
    request_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    result = await session.execute(
        select(AIGenerationRequest).where(AIGenerationRequest.id == request_id)
    )
    gen_req = result.scalar_one_or_none()
    if not gen_req:
        raise HTTPException(status_code=404, detail="Generation request not found")

    content_result = await session.execute(
        select(AIGeneratedContent).where(AIGeneratedContent.request_id == request_id)
    )
    content = content_result.scalar_one_or_none()

    return {
        "request_id": gen_req.id,
        "status": gen_req.status,
        "channel": gen_req.channel,
        "language": gen_req.language,
        "tone": gen_req.tone,
        "content_type": getattr(gen_req, "content_type", "public_announcement"),
        "key_facts": gen_req.key_facts,
        "created_at": gen_req.created_at,
        "draft": {
            "text": content.draft_text if content else None,
            "char_count": content.char_count if content else None,
            "within_limit": content.within_limit if content else None,
            "provider": content.provider if content else None,
            "model": content.model if content else None,
            "validation_warnings": content.validation_warnings if content else [],
            "variations": getattr(content, "variations", []) if content else [],
        },
    }


@router.post(
    "/campaigns/{request_id}/approve",
    response_model=ApprovalResponse,
    dependencies=[Depends(require_api_key)],
    summary="Approve or reject a pending AI-generated draft",
    description=(
        "Records a human approve/reject decision. "
        "Approved drafts may then be used as campaign content. "
        "This endpoint never triggers distribution."
    ),
)
async def approve_generation_request(
    request_id: uuid.UUID,
    body: ApprovalRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalResponse:
    from sqlalchemy import update  # noqa: PLC0415

    result = await session.execute(
        select(AIGenerationRequest).where(AIGenerationRequest.id == request_id)
    )
    gen_req = result.scalar_one_or_none()
    if not gen_req:
        raise HTTPException(status_code=404, detail="Generation request not found")

    if gen_req.status != "pending_approval":
        raise HTTPException(
            status_code=400,
            detail=f"Request is already in status '{gen_req.status}'.",
        )

    new_status = "approved" if body.action == "approve" else "rejected"

    await session.execute(
        update(AIGenerationRequest)
        .where(AIGenerationRequest.id == request_id)
        .values(status=new_status, updated_at=datetime.now(UTC))
    )

    record = AIApprovalRecord(
        id=uuid.uuid4(),
        request_id=request_id,
        organization_id=gen_req.organization_id,
        reviewer_user_id=None,
        action=body.action,
        reviewer_note=body.reviewer_note,
        decided_at=datetime.now(UTC),
    )
    session.add(record)
    await session.commit()

    return ApprovalResponse(
        request_id=request_id,
        action=body.action,
        status=new_status,
        reviewer_note=body.reviewer_note,
    )
