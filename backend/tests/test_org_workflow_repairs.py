"""Organization workspace regressions using isolated fixtures only."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, update

from ai.job_models import AIGenerationJob
from app.db.session import set_tenant_context
from app.models.governance import AuditEvent
from app.models.organization import Organization
from app.models.role import Permission, Role, RolePermission
from tests.test_gmail import admin
from tests.test_milestone3_distribution import _login, _register_and_verify


async def exercise(client, sink, factory):
    headers = await admin(client, sink)
    other = await admin(client, sink)
    org = uuid.UUID(headers["X-Organization-ID"])
    base = f"/api/v1/organizations/{org}"
    root = "/api/v1/governance/segments"

    async def post(path, body=None, who=None):
        return await client.post(path, headers=who or headers, json=body)

    email = f"reviewer-{org}@example.com"
    await _register_and_verify(client, email, sink)
    roles = (await client.get(base + "/roles", headers=headers)).json()
    reviewer = next(r for r in roles if r["name"] == "Approver")
    assert (
        await post(base + "/members", {"email": email, "role_ids": [reviewer["id"]]})
    ).status_code == 201
    auth = await _login(client, email)
    limited = {
        **headers,
        "Authorization": "Bearer " + auth["access_token"],
        "X-CSRF-Token": auth["csrf_token"],
    }
    profile = {"name": "New council", "slug": "demo-" + org.hex}
    for who in [limited, other]:
        assert (
            await client.patch(base + "/profile", headers=who, json=profile)
        ).status_code == 403
        assert (
            await post(base + "/reconcile-distribution", who=who)
        ).status_code == 403
        assert (
            await post(
                base + "/closure",
                {
                    "action": "delete",
                    "reason": "test closure",
                    "confirmation": "DELETE " + profile["slug"],
                },
                who,
            )
        ).status_code == 403
    assert (
        await client.patch(base + "/profile", headers=headers, json=profile)
    ).status_code == 200
    assert (await client.get(base, headers=headers)).json()["slug"] == profile["slug"]

    # Model an organization created before 0017. Only disposable fixtures are changed.
    async with factory() as db:
        await set_tenant_context(db, org)
        role = await db.scalar(
            select(Role.id).where(
                Role.organization_id == org, Role.name == "Organization Administrator"
            )
        )
        perm = await db.scalar(
            select(Permission.id).where(
                Permission.code == "campaigns.distribution.manage"
            )
        )
        await db.execute(
            delete(RolePermission).where(
                RolePermission.organization_id == org,
                RolePermission.role_id == role,
                RolePermission.permission_id == perm,
            )
        )
        await db.commit()
    schedules = "/api/v1/distribution/schedules"
    assert (await client.get(schedules, headers=headers)).status_code == 403
    result = await post(base + "/reconcile-distribution")
    assert result.status_code == 200, result.text
    assert result.json()["added"]["Organization Administrator"] == [
        "campaigns.distribution.manage"
    ]
    assert (await post(base + "/reconcile-distribution")).json() == {"added": {}}
    assert (await client.get(schedules, headers=headers)).status_code == 200
    assert (await client.get(schedules, headers=limited)).status_code == 403
    assert (
        await client.get("/api/v1/distribution/analytics/compare", headers=headers)
    ).json()["items"] == []

    person = {
        "full_name": "Audience Example",
        "email": org.hex + "@example.com",
        "city": "Meerut",
        "state_code": "UP",
        "preferred_language": "hi",
    }
    assert (await post("/api/v1/audiences", person)).status_code == 201
    assert (await post("/api/v1/audiences", person, other)).status_code == 201
    ast = {
        "op": "and",
        "children": [
            {"field": "state_code", "operator": "eq", "value": "IN-UP"},
            {
                "op": "or",
                "children": [
                    {"field": "city", "operator": "eq", "value": "meerut"},
                    {"field": "preferred_language", "operator": "eq", "value": "en"},
                ],
            },
            {"field": "has_engagement", "operator": "eq", "value": False},
        ],
    }
    draft = {"name": "Local", "description": "Local speakers", "filter_ast": ast}
    assert (await post(root + "/save", draft, limited)).status_code == 403
    preview = await post(root + "/preview", {"filter_ast": ast})
    assert preview.status_code == 200, preview.text
    assert preview.json()["matched_count"] == 1
    assert len(preview.json()["items"]) == 1
    bad = await post(
        root + "/save",
        {
            **draft,
            "filter_ast": {"field": "email", "operator": "eq", "value": "secret"},
        },
    )
    assert bad.status_code == 422
    saved = await post(root + "/save", draft)
    assert saved.status_code == 201, saved.text
    item = root + "/" + saved.json()["id"]
    assert (await post(item + "/archive", who=other)).status_code == 404
    assert (await client.delete(item, headers=headers)).status_code == 409
    change = {
        **draft,
        "name": "Revised",
        "previous_version_id": saved.json()["latest_version_id"],
    }
    assert (await client.put(item, headers=headers, json=change)).status_code == 200
    assert (await client.put(item, headers=headers, json=change)).status_code == 409
    fresh = (await client.get(root, headers=headers)).json()["data"][0]
    assert fresh["name"] == "Revised" and fresh["matched_count"] == 1
    assert len(fresh["versions"]) == 2 and fresh["versions"][0]["filter_ast"] == ast
    assert (
        await post(root + "/save", {**draft, "name": "Duplicate"})
    ).status_code == 201
    assert (await post(item + "/archive")).status_code == 200
    assert (await client.delete(item, headers=headers)).status_code == 200
    assert len((await client.get(root, headers=headers)).json()["data"]) == 1

    payload = {
        "idempotency_key": uuid.uuid4().hex,
        "brief": {
            "channel": "sms",
            "language": "en",
            "key_facts": {
                "event": "Open Clinic",
                "venue": "Town Hall",
                "date": "Monday",
                "cost": "Free",
                "contact": "1075",
            },
        },
    }
    jobs = "/api/v1/ai/jobs"
    created = await post(jobs, payload)
    assert created.status_code == 202, created.text
    job_id = created.json()["id"]
    path = jobs + "/" + job_id
    assert (await post(path + "/resume", who=other)).status_code == 404
    assert (await post(path + "/resume", who=limited)).status_code == 403
    close = {
        "action": "delete",
        "reason": "Disposable fixture closure",
        "confirmation": "DELETE " + profile["slug"],
    }
    assert (await post(base + "/closure", close)).status_code == 409
    async with factory() as db:
        await set_tenant_context(db, org)
        await db.execute(
            update(AIGenerationJob)
            .where(AIGenerationJob.id == uuid.UUID(job_id))
            .values(deadline_at=datetime.now(UTC) - timedelta(seconds=5))
        )
        await db.commit()
    assert (await post(path + "/resume")).json()["error_code"] == "DEADLINE_EXCEEDED"
    assert (await client.get(path, headers=headers)).json()["status"] == "failed"
    assert (
        await post(base + "/closure", {**close, "confirmation": "wrong"})
    ).status_code == 409
    result = await post(base + "/closure", close)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "deletion_pending"
    assert (await client.get(root, headers=headers)).status_code in (403, 404)
    assert (await client.get(root, headers=other)).status_code == 200
    async with factory() as db:
        await set_tenant_context(db, org)
        assert (await db.get(Organization, org)).status == "deletion_pending"
        actions = list(
            await db.scalars(
                select(AuditEvent.action).where(AuditEvent.organization_id == org)
            )
        )
        assert actions.count("organization.distribution_grants_repaired") == 1
        assert "organization.deletion_pending" in actions
        assert "segment.deleted" in actions
    other_id = other["X-Organization-ID"]
    org2 = (await client.get("/api/v1/organizations/" + other_id, headers=other)).json()
    result = await post(
        "/api/v1/organizations/" + other_id + "/closure",
        {
            "action": "archive",
            "reason": "Archive fixture",
            "confirmation": "ARCHIVE " + org2["slug"],
        },
        other,
    )
    assert result.json()["status"] == "archived"


@pytest.mark.asyncio
async def test_org_workflows(async_client, development_mail_sink, test_db_session):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def factory():
        yield test_db_session

    await exercise(async_client, development_mail_sink, factory)
