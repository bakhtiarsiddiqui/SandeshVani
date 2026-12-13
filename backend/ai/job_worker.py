"""PostgreSQL durable-queue lease operations for AI generation workers."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai.config import AISettings, get_ai_settings
from ai.job_models import AIGenerationJob
from ai.models import AIGeneratedContent, AIGenerationRequest, AIUsageLog
from ai.privacy import classify_sensitive, mask_direct_identifiers
from ai.prompts.campaign import build_campaign_system_prompt, build_campaign_user_prompt
from ai.providers.base import LLMProvider, ProviderError
from ai.providers.factory import build_provider
from ai.schemas import CampaignBrief, GeneratedDraft, GeneratedVariation
from ai.structured_output import extract_variations
from ai.validators import validate_draft
from app.core.security import ensure_utc
from app.db.session import set_tenant_context
from app.models.organization import Organization

logger = logging.getLogger(__name__)

LEASE_SECONDS = 90
HEARTBEAT_INTERVAL_SECONDS = 25


def _mask_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    return mask_direct_identifiers(value)


async def expire_overdue_jobs(session: AsyncSession) -> int:
    """Mark overdue non-terminal jobs within current tenant context as DEADLINE_EXCEEDED."""
    now = datetime.now(UTC)
    stmt = (
        select(AIGenerationJob)
        .where(
            AIGenerationJob.status.in_(
                ("queued", "preparing", "generating", "validating", "saving")
            ),
            AIGenerationJob.deadline_at <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if session.info.get("current_org") is not None:
        stmt = stmt.where(
            AIGenerationJob.organization_id == session.info["current_org"]
        )
    overdue = list((await session.scalars(stmt)).all())
    for job in overdue:
        job.status = "failed"
        job.stage = "failed"
        job.error_code = "DEADLINE_EXCEEDED"
        job.worker_token = None
        job.lease_expires_at = None
        job.completed_at = now
    if overdue:
        await session.flush()
    return len(overdue)


async def claim_next_job(
    session: AsyncSession,
    *,
    job_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> AIGenerationJob | None:
    now = datetime.now(UTC)
    statement = (
        select(AIGenerationJob)
        .where(
            AIGenerationJob.status.in_(
                ("queued", "preparing", "generating", "validating", "saving")
            ),
            AIGenerationJob.deadline_at > now,
            or_(
                AIGenerationJob.lease_expires_at.is_(None),
                AIGenerationJob.lease_expires_at < now,
            ),
        )
        .order_by(AIGenerationJob.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job_id is not None:
        statement = statement.where(AIGenerationJob.id == job_id)
    if organization_id is not None:
        statement = statement.where(AIGenerationJob.organization_id == organization_id)
    job = (await session.execute(statement)).scalar_one_or_none()
    if not job:
        return None
    if job.attempt_count and job.recovery_count >= 3:
        job.status = "failed"
        job.stage = "failed"
        job.error_code = "WORKER_RECOVERY_EXHAUSTED"
        job.worker_token = None
        job.lease_expires_at = None
        job.completed_at = now
        await session.flush()
        return None
    if job.attempt_count:
        job.recovery_count += 1
    job.attempt_count += 1
    job.worker_token = secrets.token_urlsafe(24)
    job.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    job.status = "preparing"
    job.stage = "preparing"
    await session.flush()
    return job


async def heartbeat(session: AsyncSession, job: AIGenerationJob, token: str) -> bool:
    if job.status == "cancelled" or job.worker_token != token:
        return False
    if not job.lease_expires_at or ensure_utc(job.lease_expires_at) <= datetime.now(
        UTC
    ):
        return False
    if ensure_utc(job.deadline_at) <= datetime.now(UTC):
        return False
    job.lease_expires_at = datetime.now(UTC) + timedelta(seconds=LEASE_SECONDS)
    await session.flush()
    return True


async def _heartbeat_loop(
    session_factory: async_sessionmaker[AsyncSession],
    organization_id: uuid.UUID,
    job_id: uuid.UUID,
    token: str,
    interval_seconds: float = HEARTBEAT_INTERVAL_SECONDS,
) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        async with session_factory() as hb_session:
            async with hb_session.begin():
                await set_tenant_context(hb_session, organization_id)
                job = await hb_session.scalar(
                    select(AIGenerationJob)
                    .where(
                        AIGenerationJob.id == job_id,
                        AIGenerationJob.organization_id == organization_id,
                    )
                    .with_for_update()
                )
                if job is None:
                    return
                ok = await heartbeat(hb_session, job, token)
                if not ok:
                    return


async def _run_generation_and_validation(
    job: AIGenerationJob,
    settings: AISettings,
    provider: LLMProvider | None = None,
) -> tuple[
    CampaignBrief, dict[str, str], GeneratedDraft, list[GeneratedVariation], list[str]
]:
    raw = dict(job.instructions)
    facts = dict(raw["key_facts"])
    redacted_facts = {
        key: mask_direct_identifiers(str(value)) for key, value in facts.items()
    }
    redacted_prev = _mask_optional_text(raw.get("previous_text"))
    redacted_regen = _mask_optional_text(raw.get("regeneration_instructions"))

    brief = CampaignBrief.model_validate(
        {
            **raw,
            **{
                key: _mask_optional_text(raw.get(key))
                for key in ("campaign_name", "objective", "audience_profile", "tone")
                if key in raw
            },
            "key_facts": redacted_facts,
            "previous_text": redacted_prev,
            "regeneration_instructions": redacted_regen,
        }
    )

    authorized_override = False if job.redaction_override_reason else None
    is_sensitive = classify_sensitive(
        json.dumps(raw, ensure_ascii=False),
        authorized_override=authorized_override,
    )
    try:
        active_provider = provider or build_provider(settings, sensitive=is_sensitive)
    except ValueError as exc:
        raise ProviderError("configuration", "No eligible provider configured") from exc

    raw_response = await active_provider.generate(
        build_campaign_user_prompt(brief),
        build_campaign_system_prompt(),
    )
    primary_text, raw_variations = extract_variations(raw_response)

    primary_draft = GeneratedDraft.build(
        brief.language,
        brief.channel,
        primary_text,
        active_provider.name,
        active_provider.model,
    )
    primary_warnings = validate_draft(primary_draft, redacted_facts, brief.tone)

    variations: list[GeneratedVariation] = []
    for idx, item in enumerate(raw_variations):
        v_draft = GeneratedDraft.build(
            brief.language,
            brief.channel,
            item["text"],
            active_provider.name,
            active_provider.model,
        )
        v_warnings = validate_draft(v_draft, redacted_facts, brief.tone)
        variations.append(
            GeneratedVariation(
                index=idx,
                label=item["label"],
                text=v_draft.text,
                char_count=v_draft.char_count,
                within_limit=v_draft.within_limit,
                validation_warnings=v_warnings,
            )
        )

    # Prefer an actual provider variation that passes all draft checks over
    # a flagged primary. Keep every option and its warnings for human review.
    if primary_warnings:
        clean = next((v for v in variations if not v.validation_warnings), None)
        if clean:
            primary_draft = GeneratedDraft.build(
                brief.language,
                brief.channel,
                clean.text,
                active_provider.name,
                active_provider.model,
            )
            primary_warnings = clean.validation_warnings
    return brief, redacted_facts, primary_draft, variations, primary_warnings


async def _persist_artifacts(
    session: AsyncSession,
    job: AIGenerationJob,
    brief: CampaignBrief,
    redacted_facts: dict[str, str],
    draft: GeneratedDraft,
    variations: list[GeneratedVariation],
    warnings: list[str],
    now: datetime,
    *,
    existing_request: AIGenerationRequest | None,
) -> dict:
    serialized_variations = [v.model_dump() for v in variations]
    result_payload = {
        "request_id": str(job.id),
        "content_type": brief.content_type,
        "channel": brief.channel,
        "language": brief.language,
        "tone": brief.tone,
        "text": draft.text,
        "char_count": draft.char_count,
        "within_limit": draft.within_limit,
        "provider": draft.provider,
        "model": draft.model,
        "validation_warnings": warnings,
        "variations": serialized_variations,
        "previous_text": brief.previous_text,
        "regeneration_instructions": brief.regeneration_instructions,
        "sensitive_masked": bool(job.sensitive),
    }

    if existing_request is None:
        session.add(
            AIGenerationRequest(
                id=job.id,
                organization_id=job.organization_id,
                requested_by_user_id=job.requested_by_user_id,
                channel=brief.channel,
                language=brief.language,
                tone=brief.tone,
                content_type=brief.content_type,
                regeneration_instructions=brief.regeneration_instructions,
                key_facts=redacted_facts,
                status="pending_approval",
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
        session.add(
            AIGeneratedContent(
                request_id=job.id,
                organization_id=job.organization_id,
                draft_text=draft.text,
                char_count=draft.char_count,
                within_limit=draft.within_limit,
                provider=draft.provider,
                model=draft.model,
                validation_warnings=warnings,
                variations=serialized_variations,
                created_at=now,
            )
        )
        session.add(
            AIUsageLog(
                request_id=job.id,
                organization_id=job.organization_id,
                provider=draft.provider,
                model=draft.model,
                success=True,
                logged_at=now,
            )
        )

    job.result = result_payload
    job.status = "completed"
    job.stage = "completed"
    job.worker_token = None
    job.lease_expires_at = None
    job.completed_at = now
    return result_payload


async def process_claimed_job(
    session: AsyncSession,
    job: AIGenerationJob,
    settings: AISettings,
    *,
    provider: LLMProvider | None = None,
) -> None:
    """Execute one claimed job inline (used by single-session tests and direct calls)."""
    now = datetime.now(UTC)
    if job.status == "cancelled" or ensure_utc(job.deadline_at) <= now:
        job.status = "cancelled" if job.status == "cancelled" else "failed"
        job.stage = job.status
        job.error_code = None if job.status == "cancelled" else "DEADLINE_EXCEEDED"
        job.worker_token = None
        job.lease_expires_at = None
        return

    token = job.worker_token
    job.status, job.stage = "generating", "generating"
    await session.flush()

    try:
        (
            brief,
            redacted_facts,
            draft,
            variations,
            warnings,
        ) = await _run_generation_and_validation(job, settings, provider=provider)
    except ProviderError as exc:
        logger.warning("AI job %s provider unavailable: %s", job.id, exc)
        if job.status != "cancelled":
            job.status, job.stage = "failed", "failed"
            job.error_code = "PROVIDER_UNAVAILABLE"
            job.worker_token = None
            job.lease_expires_at = None
            job.completed_at = datetime.now(UTC)
        return
    except Exception as exc:  # noqa: BLE001
        logger.error("AI job %s unexpected failure: %s", job.id, type(exc).__name__)
        if job.status != "cancelled":
            job.status, job.stage = "failed", "failed"
            job.error_code = "WORKER_PROCESSING_ERROR"
            job.worker_token = None
            job.lease_expires_at = None
            job.completed_at = datetime.now(UTC)
        return

    now = datetime.now(UTC)
    if job.status == "cancelled" or job.worker_token != token:
        return
    if ensure_utc(job.deadline_at) <= now:
        job.status, job.stage, job.error_code = "failed", "failed", "DEADLINE_EXCEEDED"
        job.worker_token = None
        job.lease_expires_at = None
        job.completed_at = now
        return

    job.status, job.stage = "validating", "validating"
    job.status, job.stage = "saving", "saving"
    existing_request = await session.scalar(
        select(AIGenerationRequest).where(AIGenerationRequest.id == job.id)
    )
    await _persist_artifacts(
        session,
        job,
        brief,
        redacted_facts,
        draft,
        variations,
        warnings,
        now,
        existing_request=existing_request,
    )
    await session.flush()


async def discover_and_process_next_job(
    session_factory: async_sessionmaker[AsyncSession],
    settings: AISettings | None = None,
    *,
    provider: LLMProvider | None = None,
    heartbeat_interval: float = HEARTBEAT_INTERVAL_SECONDS,
    target: tuple[uuid.UUID, uuid.UUID] | None = None,
) -> uuid.UUID | None:
    """Discover one queued/recoverable AI job tenant-by-tenant under PostgreSQL RLS and execute it safely."""
    settings = settings or get_ai_settings()

    # Step 1: Discover active organizations (organizations table is global, not RLS-restricted)
    async with session_factory() as org_session:
        active_orgs = select(Organization.id).where(Organization.status == "active")
        if target:
            active_orgs = active_orgs.where(Organization.id == target[0])
        organization_ids = list(await org_session.scalars(active_orgs))

    claimed_job: AIGenerationJob | None = None
    claimed_org_id: uuid.UUID | None = None
    claimed_token: str | None = None

    # Step 2: Under explicit tenant context per organization, expire overdue jobs & claim next job
    for org_id in organization_ids:
        async with session_factory() as claim_session:
            async with claim_session.begin():
                await set_tenant_context(claim_session, org_id)
                if not target:
                    await expire_overdue_jobs(claim_session)
                job = await claim_next_job(
                    claim_session,
                    organization_id=org_id,
                    job_id=target[1] if target else None,
                )
                if job is not None:
                    job.status = "generating"
                    job.stage = "generating"
                    claimed_job = job
                    claimed_org_id = org_id
                    claimed_token = job.worker_token
                    break

    if claimed_job is None or claimed_org_id is None or claimed_token is None:
        return None

    # Step 3: Run provider call + validation while maintaining heartbeat lease renewal
    hb_task = asyncio.create_task(
        _heartbeat_loop(
            session_factory,
            claimed_org_id,
            claimed_job.id,
            claimed_token,
            interval_seconds=heartbeat_interval,
        )
    )

    outcome: tuple | None = None
    failure_code: str | None = None
    try:
        remaining = (
            ensure_utc(claimed_job.deadline_at) - datetime.now(UTC)
        ).total_seconds()
        outcome = await asyncio.wait_for(
            _run_generation_and_validation(claimed_job, settings, provider=provider),
            timeout=min(remaining, 180),
        )
    except TimeoutError:
        failure_code = "PROVIDER_TIMEOUT"
    except ProviderError as exc:
        logger.warning(
            "AI provider failed for job %s (HTTP %s)", claimed_job.id, exc.status_code
        )
        failure_code = {
            401: "PROVIDER_AUTH",
            403: "PROVIDER_AUTH",
            404: "MODEL_UNAVAILABLE",
            429: "RATE_LIMITED",
        }.get(exc.status_code, "PROVIDER_UNAVAILABLE")
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "AI job %s unexpected error: %s", claimed_job.id, type(exc).__name__
        )
        failure_code = "WORKER_PROCESSING_ERROR"
    finally:
        hb_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await hb_task

    # Step 4: Finalize atomically under row lock; refuse saving if cancelled, expired, or lease lost
    async with session_factory() as save_session:
        async with save_session.begin():
            await set_tenant_context(save_session, claimed_org_id)
            fresh_job = await save_session.scalar(
                select(AIGenerationJob)
                .where(
                    AIGenerationJob.id == claimed_job.id,
                    AIGenerationJob.organization_id == claimed_org_id,
                )
                .with_for_update()
            )
            if fresh_job is None:
                return claimed_job.id

            now = datetime.now(UTC)
            # Atomic guard: cancelled or lease stolen/cleared by another actor -> abort without saving
            if (
                fresh_job.status == "cancelled"
                or fresh_job.worker_token != claimed_token
                or not fresh_job.lease_expires_at
                or ensure_utc(fresh_job.lease_expires_at) <= now
            ):
                logger.info(
                    "AI job %s aborted before save (status=%s token_match=%s)",
                    fresh_job.id,
                    fresh_job.status,
                    fresh_job.worker_token == claimed_token,
                )
                return fresh_job.id

            if ensure_utc(fresh_job.deadline_at) <= now:
                fresh_job.status = "failed"
                fresh_job.stage = "failed"
                fresh_job.error_code = "DEADLINE_EXCEEDED"
                fresh_job.worker_token = None
                fresh_job.lease_expires_at = None
                fresh_job.completed_at = now
                return fresh_job.id

            if failure_code is not None:
                fresh_job.status = "failed"
                fresh_job.stage = "failed"
                fresh_job.error_code = failure_code
                fresh_job.worker_token = None
                fresh_job.lease_expires_at = None
                fresh_job.completed_at = now
                return fresh_job.id

            assert outcome is not None
            brief, redacted_facts, draft, variations, warnings = outcome
            fresh_job.status = "saving"
            fresh_job.stage = "saving"
            existing_req = await save_session.scalar(
                select(AIGenerationRequest).where(
                    AIGenerationRequest.id == fresh_job.id
                )
            )
            await _persist_artifacts(
                save_session,
                fresh_job,
                brief,
                redacted_facts,
                draft,
                variations,
                warnings,
                now,
                existing_request=existing_req,
            )

    return claimed_job.id
