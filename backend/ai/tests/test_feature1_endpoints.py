"""Tests for browser-facing Feature 1 endpoints (jobs, translate, personalize,
sentiment, quality)."""

from __future__ import annotations

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ai.config import AISettings, get_ai_settings
from ai.providers.base import LLMProvider
from ai.sentiment import analyze_and_optimize_tone
from ai.validators import evaluate_quality_checks
from app.core.config import Settings, get_settings
from app.core.dev_mail import DevelopmentMailSink
from app.core.rate_limit import AuthRecoveryRateLimiter
from app.db.session import get_db
from app.main import create_app
from app.models.governance import AuditEvent

PASSWORD = "Feature1TestPassword123!"


class CaptureProvider(LLMProvider):
    """Fake provider that records prompts sent to LLM to verify zero PII leakage."""

    name = "fake"
    model = "fake-capture-v1"

    def __init__(self, response_text: str | None = None):
        self.prompts: list[tuple[str, str]] = []
        self.response_text = response_text

    async def generate(self, prompt: str, system: str = "") -> str:
        self.prompts.append((system, prompt))
        if self.response_text is not None:
            return self.response_text
        if "translator" in system.lower():
            return (
                "सार्वजनिक स्वास्थ्य मेला 2026-12-15 को गांधी "
                "मैदान, पटना में। निःशुल्क। हेल्पलाइन: "
                "1800-111-2222।"
            )
        return json.dumps(
            {
                "text": "नमस्ते {{name}} जी, {{district}}: "
                "Community Health Fair on 2026-12-15 at Gandhi "
                "Maidan, Patna. Free. Helpline: 1800-111-2222.",
                "variations": [
                    {
                        "label": "Personalized Primary",
                        "text": "नमस्ते {{name}} जी, {{district}}: "
                        "2026-12-15 को मेला। निःशुल्क। 1800-111-2222.",
                    }
                ],
            }
        )

    async def health_check(self) -> bool:
        return True


@pytest.fixture
async def browser_env(test_db_session, monkeypatch):
    test_settings = Settings(
        _env_file=None,
        app_env="local",
        deployment_environment="development",
        enable_local_mail_sink=True,
    )
    app = create_app(test_settings)
    app.state.development_mail_sink = DevelopmentMailSink()
    app.state.auth_recovery_rate_limiter = AuthRecoveryRateLimiter(
        email_limit=50, ip_limit=100, window_seconds=900
    )

    async def override_get_db():
        yield test_db_session

    capture = CaptureProvider()
    mock_settings = AISettings(
        _env_file=None,
        ai_provider="ollama",
        ollama_enabled=True,
        ollama_base_url="http://localhost:11434",
        gemini_api_key="test-gemini-key",
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_ai_settings] = lambda: mock_settings
    monkeypatch.setattr("ai.router.build_provider", lambda *args, **kwargs: capture)

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Origin": "http://localhost:5173"},
    ) as client:
        yield client, app, capture, test_db_session

    app.dependency_overrides.clear()


async def _bootstrap_org_admin(client: AsyncClient, app, email: str):
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Admin User"},
    )
    assert reg.status_code == 201
    msg = app.state.development_mail_sink.consume_latest(email, "email-verification")
    assert msg is not None
    await client.post("/api/v1/auth/verify-email", json={"token": msg.token})
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200
    data = login.json()

    org = await client.post(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {data['access_token']}"},
        json={"name": "AI Test Dept", "slug": f"ai-dept-{uuid.uuid4().hex[:6]}"},
    )
    assert org.status_code == 201
    org_id = org.json()["id"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Organization-ID": org_id,
        "X-CSRF-Token": data["csrf_token"],
    }, org_id


@pytest.mark.asyncio
async def test_jobs_api_rbac_and_redaction_override_audit(browser_env):
    client, app, _, db = browser_env
    headers, org_id = await _bootstrap_org_admin(client, app, "job-admin@example.com")

    brief_payload = {
        "channel": "sms",
        "language": "en",
        "tone": "official",
        "content_type": "emergency_notice",
        "key_facts": {
            "event": "Flood Safety Advisory",
            "date": "2026-12-15",
            "venue": "Riverbank Relief Camp",
            "cost": "Free",
            "contact": "1077",
        },
    }

    # Missing justification for override -> 422
    bad = await client.post(
        "/api/v1/ai/jobs",
        headers=headers,
        json={
            "brief": brief_payload,
            "idempotency_key": "override-missing-reason-1",
            "redaction_override_confirmed": True,
            "redaction_override_reason": "   ",
        },
    )
    assert bad.status_code == 422

    # Valid override creates AuditEvent
    ok = await client.post(
        "/api/v1/ai/jobs",
        headers=headers,
        json={
            "brief": brief_payload,
            "idempotency_key": "override-valid-key-1",
            "redaction_override_confirmed": True,
            "redaction_override_reason": "Verified public institutional notice",
        },
    )
    assert ok.status_code == 202
    job_id = ok.json()["id"]

    audit = await db.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == uuid.UUID(job_id),
            AuditEvent.action == "ai.redaction_override_authorized",
        )
    )
    assert audit is not None
    assert audit.event_data["reason"] == "Verified public institutional notice"

    # Poll & cancel
    got = await client.get(f"/api/v1/ai/jobs/{job_id}", headers=headers)
    assert got.status_code == 200
    assert got.json()["status"] == "queued"

    cancelled = await client.post(f"/api/v1/ai/jobs/{job_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_translate_endpoint_preserves_original_and_masks_pii(browser_env):
    client, app, capture, _ = browser_env
    headers, _ = await _bootstrap_org_admin(client, app, "translator@example.com")

    res = await client.post(
        "/api/v1/ai/translate",
        headers=headers,
        json={
            "text": "Health fair on 2026-12-15. Contact "
            "secret@citizen.org or 1800-111-2222.",
            "source_language": "en",
            "target_language": "hi",
            "channel": "sms",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert "secret@citizen.org" in body["original_text"]
    assert body["sensitive_masked"] is True
    assert body["source_language"] == "en"
    assert body["target_language"] == "hi"
    # Verify PII never sent in prompt to provider
    assert capture.prompts
    assert "secret@citizen.org" not in capture.prompts[-1][1]


@pytest.mark.asyncio
async def test_personalize_reads_real_segment_without_leaking_member_pii(browser_env):
    client, app, capture, _ = browser_env
    headers, _ = await _bootstrap_org_admin(client, app, "person-admin@example.com")

    # Add an audience member with PII
    member_res = await client.post(
        "/api/v1/audiences",
        headers=headers,
        json={
            "full_name": "Ramesh Secretcitizen",
            "email": "ramesh.private@example.com",
            "phone": "+919876543210",
            "preferred_language": "hi",
            "state_code": "UP",
            "city": "Meerut",
        },
    )
    assert member_res.status_code == 201

    # Create segment + version + verify GET /governance/segments works
    seg = await client.post(
        "/api/v1/governance/segments",
        headers=headers,
        json={
            "name": "Meerut Hindi Families",
            "description": "Hindi residents in Meerut",
        },
    )
    assert seg.status_code == 201
    seg_id = seg.json()["id"]
    seg_ver = await client.post(
        f"/api/v1/governance/segments/{seg_id}/versions",
        headers=headers,
        json={
            "filter_ast": {
                "op": "and",
                "children": [
                    {"field": "city", "operator": "eq", "value": "Meerut"},
                    {"field": "preferred_language", "operator": "eq", "value": "hi"},
                ],
            }
        },
    )
    assert seg_ver.status_code == 201

    seg_list = await client.get("/api/v1/governance/segments", headers=headers)
    assert seg_list.status_code == 200
    assert seg_list.json()["data"][0]["matched_count"] == 1

    # Personalize against that real segment
    res = await client.post(
        "/api/v1/ai/personalize",
        headers=headers,
        json={
            "text": "Community Health Fair on 2026-12-15 at "
            "Gandhi Maidan, Patna. Helpline: 1800-111-2222.",
            "channel": "sms",
            "language": "hi",
            "segment_id": seg_id,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["segment_summary"]["name"] == "Meerut Hindi Families"
    assert body["segment_summary"]["matched_count"] == 1
    assert body["segment_summary"]["consent_eligible_count"] == 0
    assert "{{name}}" in body["personalized_text"]

    # CRITICAL: Member PII must NEVER appear in the LLM prompt
    sent_prompt = capture.prompts[-1][1]
    assert "Ramesh Secretcitizen" not in sent_prompt
    assert "ramesh.private@example.com" not in sent_prompt
    assert "9876543210" not in sent_prompt


def test_rule_based_sentiment_flags_aggression_and_preserves_original():
    res = analyze_and_optimize_tone(
        text="ACT NOW!!! Last chance pursuant to order! Helpline 1075.",
        target_tone="Official",
        channel="sms",
        language="en",
    )
    assert res.analyzer_type == "rule_based_deterministic"
    assert res.detected_tone == "Overly Aggressive / Alarmist"
    assert len(res.issues) >= 2
    assert res.original_text.startswith("ACT NOW!!!")
    assert "!!!" not in res.optimized_text


def test_quality_checks_return_heuristic_disclaimer_and_facts_status():
    res = evaluate_quality_checks(
        text="Health Fair on 2026-12-15 at Patna. Free. Visit https://fake-unverified.test",
        channel="sms",
        language="en",
        key_facts={
            "event": "Health Fair",
            "date": "2026-12-15",
            "venue": "Patna",
            "cost": "Free",
            "contact": "1075",
        },
    )
    assert "not legal certification" in res.disclaimer.lower()
    assert any("1075" in w for w in res.warnings)
    assert any("fake-unverified.test" in w for w in res.warnings)
