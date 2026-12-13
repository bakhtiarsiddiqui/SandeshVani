"""Exercise the real ASGI, authentication, governance and MIME code, never Google."""

import base64
import hashlib
import secrets
import uuid
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.distribution import gmail
from app.models.gmail import GmailGrant
from app.models.governance import AuditEvent
from tests.test_milestone3_distribution import _login, _register_and_verify


@pytest.fixture
def configured(test_app, async_client, monkeypatch):
    return configure(test_app, monkeypatch)


def configure(test_app, monkeypatch):
    cfg = test_app.dependency_overrides[get_settings]().model_copy(
        update={
            "gmail_client_id": "test",
            "gmail_client_secret": "private-secret",
            "gmail_redirect_uri": "http://localhost:8000/api/v1/gmail/callback",
            "gmail_token_key": gmail.encode(secrets.token_bytes(32)),
            "gmail_live_enabled": False,
        }
    )
    test_app.dependency_overrides[get_settings] = lambda: cfg

    async def forbid(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(gmail, "post", forbid)
    return cfg


async def admin(client, sink):
    suffix = uuid.uuid4().hex[:10]
    email = f"admin-{suffix}@example.com"
    await _register_and_verify(client, email, sink)
    login = await _login(client, email)
    headers = {
        "Authorization": "Bearer " + login["access_token"],
        "X-CSRF-Token": login["csrf_token"],
    }
    result = await client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Test Council", "slug": "org-" + suffix},
    )
    assert result.status_code == 201, result.text
    headers["X-Organization-ID"] = result.json()["id"]
    return headers


@pytest.mark.asyncio
async def test_grant_send_revoke(
    async_client,
    development_mail_sink,
    test_db_session,
    configured,
    monkeypatch,
    caplog,
):
    client = async_client
    db = test_db_session
    root = "/api/v1/gmail"
    headers = await admin(client, development_mail_sink)
    org = headers["X-Organization-ID"]
    other = await admin(client, development_mail_sink)
    assert (await client.get(root + "/status")).status_code == 401
    assert (
        await client.post(
            root + "/connect", headers={**headers, "X-CSRF-Token": "wrong"}
        )
    ).status_code == 403
    assert (
        await client.get(root + "/status", headers={**other, "X-Organization-ID": org})
    ).status_code == 403

    start = await client.post(root + "/connect", headers=headers)
    assert start.status_code == 200, start.text
    assert "HttpOnly" in start.headers["set-cookie"]
    query = parse_qs(urlsplit(start.json()["authorization_url"]).query)
    assert query["scope"] == [gmail.SCOPE] and query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]
    callback = root + "/callback"
    params = {"state": query["state"][0], "code": "test-code"}
    assert (
        await client.get(callback, params={**params, "state": "wrong"})
    ).status_code == 400
    cookie = client.cookies.get("sv_gmail_link")
    client.cookies.clear()
    assert (await client.get(callback, params=params)).status_code == 400
    client.cookies.set("sv_gmail_link", cookie, domain="test.local", path=callback)
    calls = []

    async def google(url, **kwargs):
        calls.append(url)
        if url == gmail.TOKEN:
            form = kwargs["data"]
            if "code" in form:
                assert (
                    gmail.encode(
                        hashlib.sha256(form["code_verifier"].encode()).digest()
                    ).rstrip("=")
                    == query["code_challenge"][0]
                )
                return httpx.Response(
                    200,
                    json={
                        "token_type": "Bearer",
                        "scope": gmail.SCOPE,
                        "access_token": "old-access",
                        "refresh_token": "secret-refresh",
                        "expires_in": 1,
                    },
                )
            assert form["refresh_token"] == "secret-refresh"
            return httpx.Response(
                200,
                json={
                    "token_type": "Bearer",
                    "access_token": "new-access",
                    "expires_in": 3600,
                },
            )
        if url == gmail.SEND:
            assert kwargs["headers"]["Authorization"] == "Bearer new-access"
            msg = BytesParser(policy=policy.default).parsebytes(
                base64.urlsafe_b64decode(kwargs["json"]["raw"])
            )
            assert str(msg["To"]) == "reader@example.com" and msg.get_all("Bcc") is None
            assert msg["Subject"] == "Library" and "Hello Reader" in msg.get_content()
            return httpx.Response(200, json={"id": "accepted-1"})
        assert url == gmail.REVOKE and kwargs["data"]["token"] == "secret-refresh"
        return httpx.Response(200)

    monkeypatch.setattr(gmail, "post", google)
    result = await client.get(callback, params=params)
    assert result.status_code == 200, result.text
    client.cookies.set("sv_gmail_link", cookie, domain="test.local", path=callback)
    assert (await client.get(callback, params=params)).status_code == 400
    from app.db.session import set_tenant_context

    await set_tenant_context(db, uuid.UUID(org))
    grant = await db.get(GmailGrant, uuid.UUID(org))
    status = await client.get(root + "/status", headers=headers)
    assert status.json()["connected"]
    assert not (await client.get(root + "/status", headers=other)).json()["connected"]
    await client.post(root + "/disconnect", headers=other)
    assert calls == [gmail.TOKEN]
    for value in ("old-access", "secret-refresh", "private-secret"):
        assert (
            value
            not in grant.ciphertext
            + status.text
            + start.text
            + result.text
            + caplog.text
        )

    async def create(path, **data):
        response = await client.post("/api/v1/" + path, headers=headers, json=data)
        assert response.status_code == 201, response.text
        return response.json()

    reviewer = f"approver-{org}@example.com"
    await _register_and_verify(client, reviewer, development_mail_sink)
    roles = (
        await client.get(f"/api/v1/organizations/{org}/roles", headers=headers)
    ).json()
    role = next(r["id"] for r in roles if r["name"] == "Approver")
    await create(f"organizations/{org}/members", email=reviewer, role_ids=[role])
    login = await _login(client, reviewer)
    limited = {
        **headers,
        "Authorization": "Bearer " + login["access_token"],
        "X-CSRF-Token": login["csrf_token"],
    }
    assert (await client.post(root + "/disconnect", headers=limited)).status_code == 403
    purpose = "library"
    member = await create(
        "audiences",
        full_name="Reader",
        email="reader@example.com",
        city="Lucknow",
        preferred_language="en",
    )
    segment = await create("governance/segments", name="Local")
    seg = await create(
        f"governance/segments/{segment['id']}/versions",
        filter_ast={"field": "city", "operator": "eq", "value": "Lucknow"},
    )
    camp = await create(
        "governance/campaigns",
        name="Library",
        objective="Reopening notice",
        purpose_code=purpose,
    )
    path = "governance/campaigns/" + camp["id"] + "/versions"
    version = await create(
        path,
        channels=["email"],
        languages=["en"],
        segment_version_id=seg["id"],
        campaign_values={"date": "2026-12-15"},
        rendered_variants={
            "email": {"en": "Hello {{full_name}} · {{recipient_district}} · {{date}}"}
        },
    )
    target = root + "/campaigns/" + camp["id"]

    async def preview():
        return await client.post(target + "/preview", headers=headers)

    assert (await preview()).status_code == 403
    configured.gmail_live_enabled = True
    assert (await preview()).status_code == 409
    workflow = "/api/v1/" + path + "/" + version["id"]
    assert (await client.post(workflow + "/submit", headers=headers)).status_code == 200
    decision = await client.post(
        workflow + "/approval",
        headers=limited,
        json={"decision": "approved", "rationale": "Approved exact message."},
    )
    assert decision.status_code == 201, decision.text
    assert (await preview()).status_code == 409
    evidence = {
        "audience_member_id": member["id"],
        "purpose_code": purpose,
        "evidence_source": "web_form",
        "evidence_reference": "proof",
    }
    await create(
        "governance/consent/processing-basis",
        **evidence,
        event_type="established",
        basis_code="consent",
    )
    await create(
        "governance/consent/channel-events",
        **evidence,
        channel="email",
        decision="granted",
    )
    unresolved = await preview()
    assert unresolved.status_code == 409 and "Unresolved" in unresolved.text
    assert calls == [gmail.TOKEN]
    supplied = await client.patch(
        "/api/v1/audiences/" + member["id"],
        headers=headers,
        json={"district": "Lucknow"},
    )
    assert supplied.status_code == 200
    before = await preview()
    assert before.status_code == 200, before.text
    data = before.json()
    confirm = {
        "mode": "live_gmail",
        "confirmation": "SEND REAL EMAIL",
        "digest": data["digest"],
        "expires": data["expires"],
    }

    async def send(who, **changes):
        return await client.post(
            target + "/send", headers=who, json={**confirm, **changes}
        )

    assert (await send(limited)).status_code == 403
    assert (await send(other)).status_code == 409
    assert (await send(headers, confirmation="")).status_code == 422
    assert (await send(headers, digest="tampered")).status_code == 409
    assert calls == [gmail.TOKEN]
    from datetime import timedelta

    from app.api.v1 import gmail as endpoints

    with monkeypatch.context() as limited_rate:
        limited_rate.setattr(endpoints, "RATE_LIMITS", ((timedelta(minutes=1), 0),))
        assert (await send(headers)).status_code == 429

    async def rename(name):
        update = await client.patch(
            "/api/v1/audiences/" + member["id"],
            headers=headers,
            json={"full_name": name},
        )
        assert update.status_code == 200, update.text

    await rename("Changed")
    assert (await send(headers)).status_code == 409
    await rename("Reader")
    assert calls == [gmail.TOKEN]
    sent = await send(headers)
    assert sent.status_code == 200 and sent.json()["accepted"] == 1, sent.text
    assert (await send(headers)).status_code == 409
    assert (await client.post(root + "/disconnect", headers=headers)).status_code == 200
    assert calls == [gmail.TOKEN, gmail.TOKEN, gmail.SEND, gmail.REVOKE]
    assert not (await client.get(root + "/status", headers=headers)).json()["connected"]
    logs = (
        await db.scalars(select(AuditEvent).where(AuditEvent.action.like("gmail.%")))
    ).all()
    assert "gmail.accepted" in [event.action for event in logs]
    assert (
        "secret-refresh" not in str([event.event_data for event in logs]) + caplog.text
    )


def test_binding_and_headers(configured):
    grant = GmailGrant(
        organization_id=uuid.uuid4(), connection_id=uuid.uuid4(), status="active"
    )
    gmail.seal(configured, grant, {"access": "token"})
    grant.organization_id = uuid.uuid4()
    with pytest.raises(HTTPException):
        gmail.unseal(configured, grant)
    for address in (
        "bad@example.com\nBcc: victim@example.com",
        "two@example.com,three@example.com",
    ):
        with pytest.raises(HTTPException):
            gmail.GmailAdapter().message(address, {"subject": "Subject", "body": "hi"})


@pytest.mark.asyncio
async def test_retry_only_explicit_throttle(monkeypatch):
    attempts = []

    async def google(url, **kwargs):
        attempts.append(url)
        return httpx.Response(429 if len(attempts) == 1 else 503)

    monkeypatch.setattr(gmail, "post", google)
    assert await gmail.GmailAdapter().send("dummy", "dummy") == "unknown"
    assert len(attempts) == 2


@pytest.mark.asyncio
async def test_revocation_clears_credentials(configured, monkeypatch):
    from app.api.v1.gmail import deliver

    grant = GmailGrant(
        organization_id=uuid.uuid4(), connection_id=uuid.uuid4(), status="active"
    )
    gmail.seal(
        configured, grant, {"access": "unused", "refresh": "invalid", "expires": 1}
    )

    async def revoked(url, **kwargs):
        assert url == gmail.TOKEN
        return httpx.Response(400, json={"error": "invalid_grant"})

    monkeypatch.setattr(gmail, "post", revoked)
    assert await deliver(configured, grant, "not sent") == "rejected"
    assert grant.status == "revoked" and not grant.ciphertext


@pytest.mark.asyncio
async def test_unexpected_scopes_rejected(configured, monkeypatch):
    async def extra(url, **kwargs):
        return httpx.Response(
            200,
            json={
                "scope": gmail.SCOPE + " openid",
                "token_type": "Bearer",
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": 100,
            },
        )

    monkeypatch.setattr(gmail, "post", extra)
    with pytest.raises(gmail.GoogleError):
        await gmail.tokens(configured, code="test", verifier="test")
