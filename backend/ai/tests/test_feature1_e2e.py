"""End-to-end Feature 1 workflow verification with deterministic mocked LLM & real
governance pipeline."""

from __future__ import annotations

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

import ai.models  # noqa: F401
from ai.config import AISettings, get_ai_settings
from ai.job_worker import discover_and_process_next_job
from ai.providers.base import LLMProvider
from app.core.config import Settings, get_settings
from app.core.dev_mail import DevelopmentMailSink
from app.core.rate_limit import AuthRecoveryRateLimiter
from app.db.session import get_db
from app.main import create_app
from app.models.base import Base
from app.workers.mock_campaign_worker import MockCampaignWorker

PASSWORD = "E2EFeature1Password123!"


class DeterministicWorkflowProvider(LLMProvider):
    name = "fake-e2e"
    model = "fake-e2e-model"

    async def generate(self, prompt: str, system: str = "") -> str:
        if "translator" in system.lower():
            return (
                "पल्स पोलियो अभियान 2026-12-15 को गांधी मैदान, "
                "पटना में। निःशुल्क। हेल्पलाइन: 1075।"
            )
        if "personalization" in system.lower():
            return json.dumps(
                {
                    "text": "नमस्ते {{name}} जी, {{district}}: Pulse "
                    "Polio Drive on 2026-12-15 at Gandhi Maidan, "
                    "Patna. Free. Helpline: 1075.",
                    "variations": [
                        {
                            "label": "Segmented Draft",
                            "text": "नमस्ते {{name}} जी, {{district}}: Pulse "
                            "Polio Drive 2026-12-15, Patna. Free. 1075.",
                        }
                    ],
                }
            )
        return json.dumps(
            {
                "text": "Pulse Polio Drive on 2026-12-15 at Gandhi "
                "Maidan, Patna. Free. Helpline: 1075.",
                "variations": [
                    {
                        "label": "Direct & Concise",
                        "text": "Pulse Polio Drive on 2026-12-15 at Gandhi "
                        "Maidan, Patna. Free. Helpline: 1075.",
                    },
                    {
                        "label": "Detailed & Structured",
                        "text": "Notice: Pulse Polio Drive at Gandhi "
                        "Maidan, Patna on 2026-12-15. Cost: Free. Contact: "
                        "1075.",
                    },
                    {
                        "label": "Community-Friendly",
                        "text": "Attend Pulse Polio Drive on 2026-12-15 at "
                        "Gandhi Maidan, Patna! Free entry. Info: 1075.",
                    },
                ],
            }
        )

    async def health_check(self) -> bool:
        return True


async def _register_verify_login(
    client: AsyncClient, mail_sink: DevelopmentMailSink, email: str, name: str
):
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": name},
    )
    assert r.status_code == 201, r.text
    msg = mail_sink.consume_latest(email, "email-verification")
    assert msg is not None and msg.token
    v = await client.post("/api/v1/auth/verify-email", json={"token": msg.token})
    assert v.status_code == 200
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200
    return login.json()


@pytest.mark.asyncio
async def test_feature1_end_to_end_ai_to_mock_execution(tmp_path, monkeypatch):
    db_file = tmp_path / "e2e_feature1.db"
    async_url = f"sqlite+aiosqlite:///{db_file}"
    sync_url = f"sqlite:///{db_file}"

    async_engine = create_async_engine(async_url, echo=False, future=True)
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_factory = async_sessionmaker(bind=async_engine, expire_on_commit=False)

    from sqlalchemy import create_engine

    sync_engine = create_engine(sync_url, future=True)
    sync_factory = sessionmaker(bind=sync_engine, expire_on_commit=False)

    test_settings = Settings(
        _env_file=None,
        app_env="local",
        deployment_environment="development",
        enable_local_mail_sink=True,
    )
    app = create_app(test_settings)
    mail_sink = DevelopmentMailSink()
    app.state.development_mail_sink = mail_sink
    app.state.auth_recovery_rate_limiter = AuthRecoveryRateLimiter(
        email_limit=50, ip_limit=100, window_seconds=900
    )

    async def override_get_db():
        async with async_factory() as s:
            yield s

    provider = DeterministicWorkflowProvider()
    ai_settings = AISettings(_env_file=None, ai_provider="ollama")
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_ai_settings] = lambda: ai_settings
    monkeypatch.setattr("ai.router.build_provider", lambda *args, **kwargs: provider)

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Origin": "http://localhost:5173"},
    ) as client:
        # 1. Authenticate creator & create organization
        creator = await _register_verify_login(
            client, mail_sink, "creator-e2e@example.com", "Creator"
        )
        org_res = await client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {creator['access_token']}"},
            json={"name": "E2E Health Dept", "slug": "e2e-health-dept"},
        )
        assert org_res.status_code == 201
        org_id = org_res.json()["id"]
        creator_headers = {
            "Authorization": f"Bearer {creator['access_token']}",
            "X-Organization-ID": org_id,
            "X-CSRF-Token": creator["csrf_token"],
        }

        # Seed an eligible audience member with established basis + granted consent
        m_res = await client.post(
            "/api/v1/audiences",
            headers=creator_headers,
            json={
                "full_name": "Meera Devi",
                "phone": "+919800000001",
                "preferred_language": "hi",
                "state_code": "UP",
                "city": "Patna",
            },
        )
        assert m_res.status_code == 201
        member_id = m_res.json()["id"]

        await client.post(
            "/api/v1/governance/consent/processing-basis",
            headers=creator_headers,
            json={
                "audience_member_id": member_id,
                "purpose_code": "polio_drive",
                "event_type": "established",
                "basis_code": "consent",
                "evidence_source": "clinic_form",
            },
        )
        await client.post(
            "/api/v1/governance/consent/channel-events",
            headers=creator_headers,
            json={
                "audience_member_id": member_id,
                "channel": "sms",
                "purpose_code": "polio_drive",
                "decision": "granted",
                "evidence_source": "clinic_form",
            },
        )

        # Create real segment + version
        seg_res = await client.post(
            "/api/v1/governance/segments",
            headers=creator_headers,
            json={
                "name": "Patna Polio Segment",
                "description": "Hindi residents in Patna",
            },
        )
        assert seg_res.status_code == 201
        seg_id = seg_res.json()["id"]
        seg_ver_res = await client.post(
            f"/api/v1/governance/segments/{seg_id}/versions",
            headers=creator_headers,
            json={"filter_ast": {"field": "city", "operator": "eq", "value": "Patna"}},
        )
        assert seg_ver_res.status_code == 201
        seg_ver_id = seg_ver_res.json()["id"]

        # 2. Submit campaign brief -> AI generation job created
        job_res = await client.post(
            "/api/v1/ai/jobs",
            headers=creator_headers,
            json={
                "idempotency_key": f"e2e-gen-{uuid.uuid4().hex[:8]}",
                "brief": {
                    "channel": "sms",
                    "language": "en",
                    "tone": "official",
                    "content_type": "public_service_reminder",
                    "key_facts": {
                        "event": "Pulse Polio Drive",
                        "date": "2026-12-15",
                        "venue": "Gandhi Maidan, Patna",
                        "cost": "Free",
                        "contact": "1075",
                    },
                },
            },
        )
        assert job_res.status_code == 202
        job_id = job_res.json()["id"]

        # 3. Worker claims and processes the job
        processed = await discover_and_process_next_job(
            async_factory, ai_settings, provider=provider, heartbeat_interval=10
        )
        assert processed == uuid.UUID(job_id)

        # 4. Poll job result
        polled = await client.get(f"/api/v1/ai/jobs/{job_id}", headers=creator_headers)
        assert polled.status_code == 200
        job_data = polled.json()
        assert job_data["status"] == "completed"
        assert len(job_data["result"]["variations"]) == 3
        english_draft = job_data["result"]["variations"][0]["text"]

        # 5. Translate to Hindi
        tr_res = await client.post(
            "/api/v1/ai/translate",
            headers=creator_headers,
            json={
                "text": english_draft,
                "source_language": "en",
                "target_language": "hi",
                "channel": "sms",
            },
        )
        assert tr_res.status_code == 200
        hindi_draft = tr_res.json()["translated_text"]
        assert "1075" in hindi_draft

        rendered = await client.post(
            "/api/v1/ai/render",
            headers=creator_headers,
            json={
                "texts": {
                    "en": english_draft.replace("2026-12-15", "{{date}}"),
                    "hi": hindi_draft.replace("2026-12-15", "{{date}}"),
                },
                "values": {"date": "2026-12-15"},
            },
        )
        assert rendered.status_code == 200
        assert rendered.json()["en"]["text"] == english_draft
        assert rendered.json()["hi"]["text"] == hindi_draft
        hindi_draft = rendered.json()["hi"]["text"]

        # 6. Audience personalization against real segment
        pers_res = await client.post(
            "/api/v1/ai/personalize",
            headers=creator_headers,
            json={
                "text": english_draft,
                "channel": "sms",
                "language": "hi",
                "segment_id": seg_id,
                "purpose_code": "polio_drive",
            },
        )
        assert pers_res.status_code == 200
        assert pers_res.json()["segment_summary"]["consent_eligible_count"] == 1

        # 7. Deterministic sentiment / tone analysis & quality review
        sent_res = await client.post(
            "/api/v1/ai/analyze-tone",
            headers=creator_headers,
            json={
                "text": english_draft,
                "target_tone": "Official",
                "channel": "sms",
                "language": "en",
            },
        )
        assert sent_res.status_code == 200
        assert sent_res.json()["analyzer_type"] == "rule_based_deterministic"

        qc_res = await client.post(
            "/api/v1/ai/quality-check",
            headers=creator_headers,
            json={
                "text": english_draft,
                "channel": "sms",
                "language": "en",
                "tone": "official",
                "key_facts": {
                    "event": "Pulse Polio Drive",
                    "date": "2026-12-15",
                    "venue": "Gandhi Maidan, Patna",
                    "cost": "Free",
                    "contact": "1075",
                },
            },
        )
        assert qc_res.status_code == 200
        assert qc_res.json()["passed"] is True

        # 8. Save into Campaign Governance -> Version 1 -> Content Revision
        # Version 2 -> Submit
        camp_res = await client.post(
            "/api/v1/governance/campaigns",
            headers=creator_headers,
            json={
                "name": "Patna Pulse Polio 2026",
                "objective": "Polio immunization",
                "purpose_code": "polio_drive",
            },
        )
        assert camp_res.status_code == 201
        campaign_id = camp_res.json()["id"]

        v1_res = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions",
            headers=creator_headers,
            json={
                "channels": ["sms"],
                "languages": ["en", "hi"],
                "segment_version_id": seg_ver_id,
                "campaign_values": {"date": "2026-12-15"},
                "brief_facts": {
                    "event": "Pulse Polio Drive",
                    "date": "2026-12-15",
                    "venue": "Gandhi Maidan, Patna",
                    "cost": "Free",
                    "contact": "1075",
                },
                "rendered_variants": {"sms": {"en": english_draft, "hi": hindi_draft}},
            },
        )
        assert v1_res.status_code == 201
        v1_id = v1_res.json()["id"]

        v2_res = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions/{v1_id}/content-revisions",
            headers=creator_headers,
            json={
                "rendered_variants": {
                    "sms": {
                        "en": sent_res.json()["optimized_text"],
                        "hi": hindi_draft,
                    }
                }
            },
        )
        assert v2_res.status_code == 201
        assert v2_res.json()["version_number"] == 2
        v2_id = v2_res.json()["id"]

        # Verify campaign detail preserves version history
        detail_res = await client.get(
            f"/api/v1/governance/campaigns/{campaign_id}", headers=creator_headers
        )
        assert detail_res.status_code == 200
        assert len(detail_res.json()["versions"]) == 2
        for item in detail_res.json()["versions"]:
            assert item["content_snapshot"]["brief_facts"]["date"] == "2026-12-15"
            assert item["content_snapshot"]["campaign_values"] == {"date": "2026-12-15"}
            assert "fact_warnings" in item["content_snapshot"]

        sub_res = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions/{v2_id}/submit",
            headers=creator_headers,
        )
        assert sub_res.status_code == 200

        # Mock execution BEFORE human approval must fail (409)
        blocked_exec = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions/{v2_id}/execute",
            headers=creator_headers,
        )
        assert blocked_exec.status_code == 409

        # 9. Independent Approver approves
        roles_res = await client.get(
            f"/api/v1/organizations/{org_id}/roles", headers=creator_headers
        )
        approver_role = next(r for r in roles_res.json() if r["name"] == "Approver")
        approver = await _register_verify_login(
            client, mail_sink, "approver-e2e@example.com", "Independent Approver"
        )
        add_member = await client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=creator_headers,
            json={
                "email": "approver-e2e@example.com",
                "role_ids": [approver_role["id"]],
            },
        )
        assert add_member.status_code == 201
        approver_headers = {
            "Authorization": f"Bearer {approver['access_token']}",
            "X-Organization-ID": org_id,
            "X-CSRF-Token": approver["csrf_token"],
        }

        approval_res = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions/{v2_id}/approval",
            headers=approver_headers,
            json={"decision": "approved", "rationale": "All facts and tone verified."},
        )
        assert approval_res.status_code == 201
        assert approval_res.json()["decision"] == "approved"

        # 10. Enqueue & process mock execution ONLY AFTER approval
        exec_res = await client.post(
            f"/api/v1/governance/campaigns/{campaign_id}/versions/{v2_id}/execute",
            headers=creator_headers,
        )
        assert exec_res.status_code == 202
        exec_id = exec_res.json()["id"]

        worker_result = MockCampaignWorker(sync_factory).process(
            uuid.UUID(exec_id), uuid.UUID(org_id)
        )
        assert worker_result["status"] == "completed"
        assert worker_result["eligible_recipients"] == 1

        analytics = await client.get(
            f"/api/v1/governance/executions/{exec_id}/analytics",
            headers=creator_headers,
        )
        assert analytics.status_code == 200
        assert analytics.json()["simulated"] is True
        assert analytics.json()["eligible_recipients"] == 1
        assert analytics.json()["accepted"] == 1

    app.dependency_overrides.clear()
    sync_engine.dispose()
    await async_engine.dispose()
