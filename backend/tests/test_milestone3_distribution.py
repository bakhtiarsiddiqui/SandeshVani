"""Comprehensive Milestone 3 tests for distribution, scheduling, hybrid
simulation, engagement, feedback, and analytics."""

from __future__ import annotations

import random
import time
import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from app.distribution.adapters import (
    DEFAULT_RETRY_BACKOFF_SECONDS,
    deterministic_int_seed,
    get_channel_adapter,
)
from app.distribution.service import compute_next_occurrence
from app.distribution.simulator import classify_feedback_sentiment

PASSWORD = "Milestone3Password123!"


async def _register_and_verify(
    client: AsyncClient, email: str, sink, full_name: str = "M3 User"
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": full_name},
    )
    assert reg.status_code == 201, reg.text
    msg = sink.consume_latest(email, "email-verification")
    assert msg is not None and msg.token
    ver = await client.post("/api/v1/auth/verify-email", json={"token": msg.token})
    assert ver.status_code == 200, ver.text


async def _login(client: AsyncClient, email: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_channel_adapters_deterministic_and_retries():
    """Adapters validate all 5 channels deterministically and produce structured
    retry/failure attempts."""
    channels = ["email", "sms", "whatsapp", "push", "web_broadcast"]
    for ch in channels:
        adapter = get_channel_adapter(ch)
        assert adapter.simulated is True
        warnings = adapter.validate_payload(
            {"subject": "Notice", "body": "Public notice text"}, {}
        )
        assert isinstance(warnings, list)

    # Identical seed yields identical delivery & engagement sequence
    seed_val = deterministic_int_seed("exec-1:sms:sim-0001")
    sms = get_channel_adapter("sms")
    out1 = sms.simulate_delivery(
        rng=random.Random(seed_val),
        delivery_prob=0.50,
        reachability_score=0.90,
        retry_backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
        max_retries=3,
    )
    out2 = sms.simulate_delivery(
        rng=random.Random(seed_val),
        delivery_prob=0.50,
        reachability_score=0.90,
        retry_backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
        max_retries=3,
    )
    assert out1 == out2

    # Stress retry exhaustion across seeds to confirm both retrying recovery and
    # permanently_failed occur
    statuses = set()
    retry_counts = set()
    for idx in range(120):
        out = sms.simulate_delivery(
            rng=random.Random(deterministic_int_seed(f"retry-probe:{idx}")),
            delivery_prob=0.30,
            reachability_score=0.80,
            retry_backoff_seconds=[30, 60, 120],
            max_retries=3,
        )
        statuses.add(out.final_status)
        retry_counts.add(out.retry_count)
    assert "delivered" in statuses
    assert "permanently_failed" in statuses
    assert any(r > 0 for r in retry_counts)


def test_recurrence_preserves_wall_clock_time_and_sentiment_categories():
    """Recurring schedule calculation handles daily/weekly/monthly + DST without
    losing wall-clock hour."""
    # DST transition day in America/New_York: 2026-03-08 02:00 jumps forward
    before_dst = datetime(2026, 3, 7, 14, 0, tzinfo=UTC)  # 09:00 EST
    after_dst = compute_next_occurrence(
        current_utc=before_dst,
        schedule_type="daily",
        timezone_name="America/New_York",
    )
    assert after_dst is not None
    # On 2026-03-08 (EDT UTC-4), 09:00 EDT is 13:00 UTC!
    assert after_dst.hour == 13 and after_dst.day == 8

    # Monthly clamping (Jan 31 -> Feb 28 in non-leap year)
    jan31 = datetime(2026, 1, 31, 4, 30, tzinfo=UTC)  # 10:00 IST
    feb = compute_next_occurrence(
        current_utc=jan31,
        schedule_type="monthly",
        timezone_name="Asia/Kolkata",
    )
    assert feb is not None
    assert feb.month == 2 and feb.day == 28

    pos_cat, pos_sc = classify_feedback_sentiment(
        feedback_text="Thank you! Very helpful and clear instructions for families.",
        channel="whatsapp",
        language="en",
    )
    neg_cat, neg_sc = classify_feedback_sentiment(
        feedback_text="This message was confusing, delayed and felt like spam.",
        channel="sms",
        language="en",
    )
    assert pos_cat == "positive" and pos_sc >= 70
    assert neg_cat == "negative" and neg_sc <= 45


@pytest.mark.asyncio
async def test_milestone3_end_to_end_governance_distribution_analytics_and_rbac(
    async_client: AsyncClient,
    development_mail_sink,
):
    """Covers approval enforcement, consent/suppression on existing members,
    schedule, duplicate,
    pause/resume/cancel, hybrid 10,000-recipient simulation, feedback, analytics,
    export, and RBAC."""
    suffix = uuid.uuid4().hex[:8]
    owner_email = f"m3-owner-{suffix}@example.com"
    approver_email = f"m3-approver-{suffix}@example.com"
    comms_email = f"m3-comms-{suffix}@example.com"

    await _register_and_verify(
        async_client, owner_email, development_mail_sink, "M3 Owner"
    )
    await _register_and_verify(
        async_client, approver_email, development_mail_sink, "M3 Approver"
    )
    await _register_and_verify(
        async_client, comms_email, development_mail_sink, "M3 Comms"
    )

    owner = await _login(async_client, owner_email)
    org_resp = await async_client.post(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"name": f"M3 Municipal Org {suffix}", "slug": f"m3-org-{suffix}"},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_id = org_resp.json()["id"]
    owner_headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "X-Organization-ID": org_id,
        "X-CSRF-Token": owner["csrf_token"],
    }

    # Lookup roles & add approver + communication team user
    roles = (
        await async_client.get(
            f"/api/v1/organizations/{org_id}/roles", headers=owner_headers
        )
    ).json()
    approver_role = next(r for r in roles if r["name"] == "Approver")
    comms_role = next(r for r in roles if r["name"] == "Communication Team")

    assert (
        await async_client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=owner_headers,
            json={"email": approver_email, "role_ids": [approver_role["id"]]},
        )
    ).status_code == 201
    assert (
        await async_client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=owner_headers,
            json={"email": comms_email, "role_ids": [comms_role["id"]]},
        )
    ).status_code == 201

    approver = await _login(async_client, approver_email)
    approver_headers = {
        "Authorization": f"Bearer {approver['access_token']}",
        "X-Organization-ID": org_id,
        "X-CSRF-Token": approver["csrf_token"],
    }
    comms = await _login(async_client, comms_email)
    comms_headers = {
        "Authorization": f"Bearer {comms['access_token']}",
        "X-Organization-ID": org_id,
        "X-CSRF-Token": comms["csrf_token"],
    }

    # Create two existing audience members: m1 opted in on whatsapp/sms, m2
    # suppressed on whatsapp
    m1 = (
        await async_client.post(
            "/api/v1/audiences",
            headers=owner_headers,
            json={
                "full_name": "Eligible Citizen",
                "email": f"m1-{suffix}@example.com",
                "preferred_language": "hi",
                "state_code": "UP",
                "city": "Lucknow",
            },
        )
    ).json()
    m2 = (
        await async_client.post(
            "/api/v1/audiences",
            headers=owner_headers,
            json={
                "full_name": "Suppressed Citizen",
                "email": f"m2-{suffix}@example.com",
                "preferred_language": "en",
                "state_code": "UP",
                "city": "Lucknow",
            },
        )
    ).json()

    for m_id in (m1["id"], m2["id"]):
        await async_client.post(
            "/api/v1/governance/consent/processing-basis",
            headers=owner_headers,
            json={
                "audience_member_id": m_id,
                "purpose_code": "monsoon_health",
                "event_type": "established",
                "basis_code": "consent",
                "evidence_source": "web_form",
                "evidence_reference": "M3-FORM-001",
            },
        )
        for ch in ("whatsapp", "sms"):
            await async_client.post(
                "/api/v1/governance/consent/channel-events",
                headers=owner_headers,
                json={
                    "audience_member_id": m_id,
                    "purpose_code": "monsoon_health",
                    "channel": ch,
                    "decision": "granted",
                    "evidence_source": "web_form",
                    "evidence_reference": f"M3-{ch}-OPTIN",
                },
            )

    # Suppress m2 on whatsapp
    supp_resp = await async_client.post(
        "/api/v1/governance/consent/suppressions",
        headers=owner_headers,
        json={
            "audience_member_id": m2["id"],
            "channel": "whatsapp",
            "event_type": "suppressed",
            "reason_code": "user_opt_out",
            "source_code": "preference_center",
        },
    )
    assert supp_resp.status_code == 201, supp_resp.text

    seg_resp = await async_client.post(
        "/api/v1/governance/segments",
        headers=owner_headers,
        json={"name": "Lucknow Segment"},
    )
    assert seg_resp.status_code == 201, seg_resp.text
    seg = seg_resp.json()
    seg_ver_resp = await async_client.post(
        f"/api/v1/governance/segments/{seg['id']}/versions",
        headers=owner_headers,
        json={
            "filter_ast": {
                "op": "and",
                "children": [
                    {"field": "state_code", "operator": "eq", "value": "IN-UP"},
                    {"field": "city", "operator": "eq", "value": "Lucknow"},
                ],
            }
        },
    )
    assert seg_ver_resp.status_code == 201, seg_ver_resp.text
    seg_ver = seg_ver_resp.json()

    tpl_resp = await async_client.post(
        "/api/v1/governance/templates",
        headers=owner_headers,
        json={"name": "Monsoon Health Template"},
    )
    assert tpl_resp.status_code == 201, tpl_resp.text
    tpl = tpl_resp.json()
    tpl_ver_resp = await async_client.post(
        f"/api/v1/governance/templates/{tpl['id']}/versions",
        headers=owner_headers,
        json={
            "variants": {
                "whatsapp": {
                    "en": {"body": "Boil drinking water and clear stagnant drains."},
                    "hi": {"body": "पीने का पानी उबालें और जमा पानी साफ रखें।"},
                },
                "sms": {
                    "en": {"body": "Advisory: Keep water clean. Helpline 1075."},
                    "hi": {"body": "सूचना: साफ पानी पिएं। हेल्पलाइन 1075।"},
                },
            }
        },
    )
    assert tpl_ver_resp.status_code == 201, tpl_ver_resp.text
    tpl_ver = tpl_ver_resp.json()

    camp_resp = await async_client.post(
        "/api/v1/governance/campaigns",
        headers=owner_headers,
        json={
            "name": "Monsoon Prevention Drive",
            "objective": "Public awareness on clean water",
            "purpose_code": "monsoon_health",
        },
    )
    assert camp_resp.status_code == 201, camp_resp.text
    camp = camp_resp.json()
    camp_id = camp["id"]
    camp_ver_resp = await async_client.post(
        f"/api/v1/governance/campaigns/{camp_id}/versions",
        headers=owner_headers,
        json={
            "channels": ["whatsapp", "sms"],
            "languages": ["en", "hi"],
            "segment_version_id": seg_ver["id"],
            "template_version_id": tpl_ver["id"],
            "rendered_variants": {
                "whatsapp": {
                    "en": {"body": "Boil drinking water and clear stagnant drains."},
                    "hi": {"body": "पीने का पानी उबालें और जमा पानी साफ रखें।"},
                },
                "sms": {
                    "en": {"body": "Advisory: Keep water clean. Helpline 1075."},
                    "hi": {"body": "सूचना: साफ पानी पिएं। हेल्पलाइन 1075।"},
                },
            },
        },
    )
    assert camp_ver_resp.status_code == 201, camp_ver_resp.text
    camp_ver = camp_ver_resp.json()
    camp_ver_id = camp_ver["id"]

    # Unapproved campaign must fail scheduling and execution
    unapproved_exec = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=owner_headers,
        json={
            "channels": ["whatsapp"],
            "languages": ["en"],
            "target_audience_size": 100,
        },
    )
    assert unapproved_exec.status_code == 409

    unapproved_sched = await async_client.post(
        "/api/v1/distribution/schedules",
        headers=owner_headers,
        json={
            "campaign_id": camp_id,
            "schedule_type": "immediate",
            "channels": ["whatsapp"],
            "languages": ["en"],
            "target_audience_size": 100,
        },
    )
    assert unapproved_sched.status_code == 409

    # Submit and independently approve
    assert (
        await async_client.post(
            f"/api/v1/governance/campaigns/{camp_id}/versions/{camp_ver_id}/submit",
            headers=owner_headers,
        )
    ).status_code == 200
    assert (
        await async_client.post(
            f"/api/v1/governance/campaigns/{camp_id}/versions/{camp_ver_id}/approval",
            headers=approver_headers,
            json={
                "decision": "approved",
                "rationale": "Approved for Milestone 3 test.",
            },
        )
    ).status_code == 201

    # Duplicate campaign creates editable draft copy without altering approved source
    dup_resp = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/duplicate",
        headers=owner_headers,
        json={"title": "Monsoon Prevention Drive (Ward 2)"},
    )
    assert dup_resp.status_code == 201, dup_resp.text
    assert dup_resp.json()["status"] == "draft"
    assert dup_resp.json()["campaign_id"] != camp_id

    # Create a simulation profile & config
    prof_resp = await async_client.post(
        "/api/v1/distribution/simulation-profiles",
        headers=owner_headers,
        json={
            "name": "Urban Mobile Responder",
            "preferred_language": "hi",
            "preferred_channel": "whatsapp",
            "engagement_propensity": 1.3,
            "reachability_score": 0.96,
            "read_probability": 0.78,
            "response_probability": 0.25,
        },
    )
    assert prof_resp.status_code == 201, prof_resp.text

    cfg_resp = await async_client.post(
        "/api/v1/distribution/simulation-configs",
        headers=owner_headers,
        json={
            "name": "Fast M3 Bench Config",
            "default_audience_size": 10000,
            "audience_mode": "hybrid",
            "simulation_speed": "accelerated",
            "max_retries": 3,
            "retry_backoff_seconds": [30, 60, 120],
        },
    )
    assert cfg_resp.status_code == 201, cfg_resp.text
    cfg_id = cfg_resp.json()["id"]

    # Test existing-only suppression check: execute existing mode across whatsapp + sms
    existing_exec = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=owner_headers,
        json={
            "campaign_version_id": camp_ver_id,
            "simulation_config_id": cfg_id,
            "channels": ["whatsapp", "sms"],
            "languages": ["en", "hi"],
            "audience_mode": "existing",
            "target_audience_size": 50,
            "simulation_speed": "instant",
            "deterministic_seed": "seed-existing-check",
            "run_immediately": True,
        },
    )
    assert existing_exec.status_code == 201, existing_exec.text
    ex_existing_id = existing_exec.json()["id"]
    msgs_existing = (
        await async_client.get(
            f"/api/v1/distribution/messages?execution_id={ex_existing_id}&limit=50",
            headers=owner_headers,
        )
    ).json()
    # m1 gets whatsapp + sms (2), m2 gets sms ONLY (suppressed on whatsapp -> 1) =
    # 3 messages total!
    assert msgs_existing["total"] == 3
    whatsapp_recipients = {
        m["audience_member_id"]
        for m in msgs_existing["items"]
        if m["channel"] == "whatsapp"
    }
    assert whatsapp_recipients == {m1["id"]}

    # Test Queued -> Pause -> Resume -> Cancel state machine & idempotency key
    queued_payload = {
        "campaign_version_id": camp_ver_id,
        "channels": ["sms"],
        "languages": ["en"],
        "audience_mode": "synthetic",
        "target_audience_size": 25,
        "simulation_speed": "accelerated",
        "idempotency_key": f"idem-{suffix}",
        "run_immediately": False,
    }
    q1 = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=owner_headers,
        json=queued_payload,
    )
    q2 = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=owner_headers,
        json=queued_payload,
    )
    assert q1.status_code == 201 and q2.status_code == 201
    assert q1.json()["id"] == q2.json()["id"]
    qid = q1.json()["id"]

    paused = await async_client.post(
        f"/api/v1/distribution/executions/{qid}/pause", headers=owner_headers
    )
    assert paused.status_code == 200 and paused.json()["status"] == "paused"
    resumed = await async_client.post(
        f"/api/v1/distribution/executions/{qid}/resume", headers=owner_headers
    )
    assert resumed.status_code == 200 and resumed.json()["status"] == "queued"
    cancelled = await async_client.delete(
        f"/api/v1/distribution/executions/{qid}", headers=owner_headers
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"

    # Full 10,000-recipient hybrid scale benchmark (< 10 seconds)
    t_start = time.monotonic()
    scale_exec = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=owner_headers,
        json={
            "campaign_version_id": camp_ver_id,
            "simulation_config_id": cfg_id,
            "channels": ["whatsapp"],
            "languages": ["en", "hi"],
            "audience_mode": "hybrid",
            "target_audience_size": 10000,
            "simulation_speed": "accelerated",
            "deterministic_seed": "seed-10k-scale",
            "run_immediately": True,
        },
    )
    elapsed_s = time.monotonic() - t_start
    assert scale_exec.status_code == 201, scale_exec.text
    assert elapsed_s < 10.0, (
        f"10,000-recipient simulation took too long: {elapsed_s:.2f}s"
    )
    scale_exec_id = scale_exec.json()["id"]

    # Check analytics strictly calculated from persisted events
    analytics = (
        await async_client.get(
            f"/api/v1/distribution/analytics/{scale_exec_id}",
            headers=owner_headers,
        )
    ).json()
    assert analytics["total_messages"] == 10000
    assert analytics["delivered_count"] + analytics["permanently_failed_count"] == 10000
    assert analytics["simulated"] is True
    assert analytics["total_engagement_events"] > 0
    assert analytics["feedback_summary"]["synthetic_count"] > 0

    # Inspect per-message delivery & engagement timeline
    sample_msgs = (
        await async_client.get(
            f"/api/v1/distribution/messages?execution_id={scale_exec_id}&limit=5",
            headers=owner_headers,
        )
    ).json()["items"]
    assert len(sample_msgs) == 5
    ev_detail = (
        await async_client.get(
            f"/api/v1/distribution/messages/{sample_msgs[0]['id']}/events",
            headers=owner_headers,
        )
    ).json()
    assert len(ev_detail["delivery_events"]) >= 3

    # Submit REAL feedback alongside synthetic feedback
    fb_real = await async_client.post(
        "/api/v1/distribution/feedback",
        headers=comms_headers,
        json={
            "execution_id": scale_exec_id,
            "channel": "whatsapp",
            "language": "hi",
            "source": "real",
            "feedback_text": "Thank you, the Hindi helpline "
            "and water guidance were very helpful!",
        },
    )
    assert fb_real.status_code == 201, fb_real.text
    assert fb_real.json()["source"] == "real"
    assert fb_real.json()["simulated"] is False
    assert fb_real.json()["sentiment_category"] == "positive"

    # CSV & JSON report export + comparison
    csv_resp = await async_client.get(
        f"/api/v1/distribution/analytics/{scale_exec_id}/export?format=csv",
        headers=comms_headers,
    )
    assert csv_resp.status_code == 200
    assert "overall," in csv_resp.text
    cmp_resp = await async_client.get(
        "/api/v1/distribution/analytics/compare?limit=5",
        headers=comms_headers,
    )
    assert cmp_resp.status_code == 200
    assert len(cmp_resp.json()["items"]) >= 2

    # RBAC check: Communication Team has analytics.view (200 above), MUST receive
    # 403 on distribution.manage & simulation.manage
    forbidden_exec = await async_client.post(
        f"/api/v1/distribution/campaigns/{camp_id}/execute",
        headers=comms_headers,
        json={"channels": ["sms"], "languages": ["en"], "target_audience_size": 10},
    )
    assert forbidden_exec.status_code == 403
    forbidden_sim = await async_client.get(
        "/api/v1/distribution/simulation-configs", headers=comms_headers
    )
    assert forbidden_sim.status_code == 403
