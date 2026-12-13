import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ai.models  # noqa: F401
from ai.config import AISettings
from ai.job_service import AIGenerationJobService
from ai.job_worker import (
    claim_next_job,
    discover_and_process_next_job,
    expire_overdue_jobs,
    heartbeat,
    process_claimed_job,
)
from ai.models import AIGenerationRequest
from ai.providers.base import LLMProvider, ProviderError
from app.models.base import Base
from app.models.organization import Organization


class MultiVariationFakeProvider(LLMProvider):
    name = "fake"
    model = "fake-multi-v1"

    async def generate(self, prompt: str, system: str = "") -> str:  # noqa: ARG002
        return json.dumps(
            {
                "text": "Community Health Fair on 2026-12-15 at "
                "Gandhi Maidan, Patna. Free. Helpline "
                "1800-111-2222.",
                "variations": [
                    {
                        "label": "Direct & Concise",
                        "text": "Community Health Fair on 2026-12-15 at "
                        "Gandhi Maidan, Patna. Free. Contact 1800-111-2222.",
                    },
                    {
                        "label": "Detailed & Structured",
                        "text": "Public Announcement: Community Health "
                        "Fair at Gandhi Maidan, Patna on 2026-12-15 (Free "
                        "entry). Call 1800-111-2222.",
                    },
                    {
                        "label": "Community-Friendly",
                        "text": "Join Community Health Fair on 2026-12-15 "
                        "at Gandhi Maidan, Patna! Entry Free. Queries: "
                        "1800-111-2222.",
                    },
                ],
            }
        )

    async def health_check(self) -> bool:
        return True


class BrokenProvider(LLMProvider):
    name = "broken"
    model = "broken-1"

    async def generate(self, prompt: str, system: str = "") -> str:  # noqa: ARG002
        raise ProviderError("broken", "Upstream 503", 503)

    async def health_check(self) -> bool:
        return False


def _sample_instructions() -> dict:
    return {
        "channel": "sms",
        "language": "en",
        "tone": "official",
        "content_type": "public_announcement",
        "key_facts": {
            "event": "Community Health Fair",
            "date": "2026-12-15",
            "venue": "Gandhi Maidan, Patna",
            "cost": "Free",
            "contact": "1800-111-2222",
        },
    }


@pytest.mark.asyncio
async def test_claim_and_heartbeat(test_db_session):
    job = await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-12345", _sample_instructions()
    )
    claimed = await claim_next_job(test_db_session)
    assert claimed and claimed.id == job.id and claimed.worker_token
    assert claimed.status == "preparing"
    assert await heartbeat(test_db_session, claimed, claimed.worker_token)
    assert not await heartbeat(test_db_session, claimed, "wrong-token")


@pytest.mark.asyncio
async def test_expired_lease_is_recovered_and_exhausts_at_limit(test_db_session):
    job = await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-12345", _sample_instructions()
    )
    job.status, job.attempt_count = "generating", 1
    job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    claimed = await claim_next_job(test_db_session)
    assert claimed and claimed.recovery_count == 1

    # Simulate reaching recovery limit (3)
    job.status, job.recovery_count = "generating", 3
    job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    exhausted = await claim_next_job(test_db_session)
    assert exhausted is None
    assert job.status == "failed"
    assert job.error_code == "WORKER_RECOVERY_EXHAUSTED"


@pytest.mark.asyncio
async def test_process_claimed_job_completes_with_variations(test_db_session):
    org_id = uuid.uuid4()
    await AIGenerationJobService(test_db_session, org_id).create(
        uuid.uuid4(), "key-complete-1", _sample_instructions()
    )
    claimed = await claim_next_job(test_db_session)
    assert claimed is not None

    settings = AISettings(_env_file=None, ai_provider="ollama")
    await process_claimed_job(
        test_db_session, claimed, settings, provider=MultiVariationFakeProvider()
    )

    assert claimed.status == "completed"
    assert claimed.stage == "completed"
    assert claimed.worker_token is None
    assert claimed.completed_at is not None
    assert claimed.result is not None
    assert len(claimed.result["variations"]) == 3
    assert claimed.result["provider"] == "fake"

    req = await test_db_session.scalar(
        select(AIGenerationRequest).where(AIGenerationRequest.id == claimed.id)
    )
    assert req is not None
    assert req.status == "pending_approval"


@pytest.mark.asyncio
async def test_provider_failure_sets_failed_error_code(test_db_session):
    await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-fail-1", _sample_instructions()
    )
    claimed = await claim_next_job(test_db_session)
    assert claimed is not None

    settings = AISettings(_env_file=None, ai_provider="ollama")
    await process_claimed_job(
        test_db_session, claimed, settings, provider=BrokenProvider()
    )
    assert claimed.status == "failed"
    assert claimed.error_code == "PROVIDER_UNAVAILABLE"


@pytest.mark.asyncio
async def test_overdue_deadline_expires_job(test_db_session):
    job = await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-deadline-1", _sample_instructions()
    )
    job.deadline_at = datetime.now(UTC) - timedelta(seconds=10)
    await test_db_session.flush()
    expired = await expire_overdue_jobs(test_db_session)
    assert expired == 1
    assert job.status == "failed"
    assert job.error_code == "DEADLINE_EXCEEDED"


@pytest.mark.asyncio
async def test_cancelled_job_does_not_persist_results_across_sessions():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:", echo=False, future=True
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    org_id = uuid.uuid4()
    async with factory() as s:
        async with s.begin():
            s.add(
                Organization(
                    id=org_id, name="Worker Org", slug="worker-org", status="active"
                )
            )
            job = await AIGenerationJobService(s, org_id).create(
                uuid.uuid4(), "key-cancel-race", _sample_instructions()
            )
            job_id = job.id

    class CancellingProvider(LLMProvider):
        name = "fake"
        model = "fake-cancel"

        async def generate(self, prompt: str, system: str = "") -> str:  # noqa: ARG002
            # Cancel job concurrently while provider call is in-flight
            async with factory() as cancel_session:
                async with cancel_session.begin():
                    await AIGenerationJobService(cancel_session, org_id).cancel(job_id)
            return '{"text": "Should never be persisted"}'

        async def health_check(self) -> bool:
            return True

    settings = AISettings(_env_file=None, ai_provider="ollama")
    processed_id = await discover_and_process_next_job(
        factory, settings, provider=CancellingProvider(), heartbeat_interval=10
    )
    assert processed_id == job_id

    async with factory() as check_session:
        final_job = await AIGenerationJobService(check_session, org_id).get(job_id)
        assert final_job.status == "cancelled"
        assert final_job.result is None
        req = await check_session.scalar(
            select(AIGenerationRequest).where(AIGenerationRequest.id == job_id)
        )
        assert req is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_campaign_context_redacted_before_provider(test_db_session):
    class InspectProvider(MultiVariationFakeProvider):
        async def generate(self, prompt, system=""):
            assert "Clinic registration" in prompt
            assert "Encourage visits" in prompt
            assert "@example.org" not in prompt
            return await super().generate(prompt, system)

    instructions = {
        **_sample_instructions(),
        "campaign_name": "Clinic registration a@example.org",
        "objective": "Encourage visits b@example.org",
        "audience_profile": "Residents c@example.org",
    }
    await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-context", instructions
    )
    job = await claim_next_job(test_db_session)
    await process_claimed_job(
        test_db_session, job, AISettings(_env_file=None), provider=InspectProvider()
    )
    assert job.status == "completed"


@pytest.mark.asyncio
async def test_flagged_primary_prefers_valid_provider_variation(test_db_session):
    verified = "Join Open Clinic on 2026-12-15 at Town Hall. Free. Call 1075."

    class DraftProvider(MultiVariationFakeProvider):
        async def generate(self, prompt, system=""):
            return json.dumps(
                {
                    "text": "Open Clinic",
                    "variations": [
                        {"label": "Incomplete", "text": "Open Clinic"},
                        {"label": "Complete", "text": verified},
                    ],
                }
            )

    instructions = _sample_instructions()
    instructions["key_facts"].update(
        event="Open Clinic", venue="Town Hall", contact="1075"
    )
    await AIGenerationJobService(test_db_session, uuid.uuid4()).create(
        uuid.uuid4(), "key-variation", instructions
    )
    job = await claim_next_job(test_db_session)
    await process_claimed_job(
        test_db_session, job, AISettings(_env_file=None), provider=DraftProvider()
    )
    assert job.result["text"] == verified
    assert job.result["variations"][0]["validation_warnings"]
    assert not job.result["validation_warnings"]


@pytest.mark.asyncio
async def test_targeted_worker_does_not_claim_other_jobs_or_cross_tenants():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org, other, user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with factory.begin() as db:
        for tenant in (org, other):
            db.add(
                Organization(
                    id=tenant, name="Council", slug=tenant.hex, status="active"
                )
            )
        service = AIGenerationJobService(db, org)
        first = await service.create(user, "old-job-id", _sample_instructions())
        second = await service.create(user, "new-job-id", _sample_instructions())

    class Throttled(BrokenProvider):
        async def generate(self, prompt, system=""):
            raise ProviderError("test", "private upstream detail", 429)

    settings = AISettings(_env_file=None)
    try:
        assert (
            await discover_and_process_next_job(
                factory, settings, provider=Throttled(), target=(other, second.id)
            )
            is None
        )
        assert (
            await discover_and_process_next_job(
                factory, settings, provider=Throttled(), target=(org, second.id)
            )
            == second.id
        )
        async with factory() as db:
            service = AIGenerationJobService(db, org)
            assert (await service.get(first.id)).status == "queued"
            result = await service.get(second.id)
            assert result.status == "failed"
            assert result.error_code == "RATE_LIMITED"
            assert result.worker_token is None and result.lease_expires_at is None
    finally:
        await engine.dispose()
