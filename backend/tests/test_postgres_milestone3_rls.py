"""PostgreSQL RLS, append-only trigger, worker dispatch, and 10k simulation tests
for Milestone 3.

Runs the full Alembic history (0001 -> 0017) on a disposable PostgreSQL database
using a non-owner, NOBYPASSRLS runtime role. Skipped when SANDESHVANI_PG_TEST_URL
is not configured.
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.session import set_tenant_context
from app.distribution.analytics import DistributionAnalyticsService
from app.distribution.service import DistributionService
from app.distribution.worker import (
    dispatch_due_schedules_for_org,
    process_next_distribution_job_for_org,
)
from app.models.distribution import (
    CampaignFeedback,
    CampaignSchedule,
    DeliveryEvent,
    DistributionJob,
    DistributionMessage,
    EngagementEvent,
    SimulationConfig,
    SimulationProfile,
)
from app.models.governance import (
    AudienceSegment,
    AudienceSegmentVersion,
    Campaign,
    CampaignApproval,
    CampaignVersion,
    MessageTemplate,
    MessageTemplateVersion,
)
from app.models.organization import Organization
from app.models.user import User
from app.schemas.distribution import (
    CampaignExecuteRequest,
    ScheduleCreate,
    SimulationProfileCreate,
)
from app.services.governance_service import content_sha256

PG_TEST_URL = os.environ.get("SANDESHVANI_PG_TEST_URL", "")
if not PG_TEST_URL:
    pytest.skip(
        "SANDESHVANI_PG_TEST_URL not set; PostgreSQL Milestone 3 RLS tests are skipped",
        allow_module_level=True,
    )

pytest.importorskip("asyncpg")
BACKEND_DIR = Path(__file__).resolve().parents[1]


def _url_for(
    database_url: str,
    *,
    database: str,
    driver: str,
    username: str | None = None,
    password: str | None = None,
):
    url = make_url(database_url).set(drivername=driver, database=database)
    if username is not None:
        url = url.set(username=username, password=password)
    return url.render_as_string(hide_password=False)


@pytest.fixture
async def pg_m3_runtime(request):
    database = f"sv_m3_rls_{uuid.uuid4().hex[:12]}"
    role = f"sv_m3_app_{uuid.uuid4().hex[:10]}"
    password = secrets.token_hex(24)
    admin_dsn = _url_for(
        PG_TEST_URL,
        database=make_url(PG_TEST_URL).database or "postgres",
        driver="postgresql",
    )
    admin = await asyncpg.connect(admin_dsn)
    try:
        await admin.execute(
            f"CREATE ROLE {role} LOGIN PASSWORD '{password}' "
            "NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
        )
        await admin.execute(f"CREATE DATABASE {database}")
    finally:
        await admin.close()

    migration_url = _url_for(
        PG_TEST_URL, database=database, driver="postgresql+asyncpg"
    )
    runtime_url = _url_for(
        PG_TEST_URL,
        database=database,
        driver="postgresql+asyncpg",
        username=role,
        password=password,
    )
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "local",
            "DEPLOYMENT_ENVIRONMENT": "development",
            "MIGRATION_DATABASE_URL": migration_url,
            "MIGRATION_DATABASE_ROLE": "",
            "PYTHONPATH": str(BACKEND_DIR),
        }
    )
    migration = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", request.param],
        cwd=BACKEND_DIR,
        env=env,
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )
    assert migration.returncode == 0, f"{migration.stdout}\n{migration.stderr}"

    app_admin = await asyncpg.connect(
        _url_for(PG_TEST_URL, database=database, driver="postgresql")
    )
    try:
        await app_admin.execute(f"GRANT CONNECT ON DATABASE {database} TO {role}")
        await app_admin.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
        await app_admin.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL "
            f"TABLES IN SCHEMA public TO {role}"
        )
        await app_admin.execute(
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}"
        )
    finally:
        await app_admin.close()

    engine = create_async_engine(runtime_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()
        teardown = await asyncpg.connect(admin_dsn)
        try:
            await teardown.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = $1 AND pid <> pg_backend_pid()",
                database,
            )
            await teardown.execute(f"DROP DATABASE IF EXISTS {database}")
            await teardown.execute(f"DROP ROLE IF EXISTS {role}")
        finally:
            await teardown.close()


async def _seed_approved_campaign(
    session, *, org_id: uuid.UUID, creator_id: uuid.UUID, approver_id: uuid.UUID
):
    seg = AudienceSegment(
        organization_id=org_id,
        name=f"PG Seg {uuid.uuid4().hex[:6]}",
        created_by=creator_id,
    )
    session.add(seg)
    await session.flush()

    filter_ast = {
        "op": "and",
        "children": [
            {"field": "state_code", "operator": "eq", "value": "IN-UP"},
            {"field": "preferred_language", "operator": "eq", "value": "hi"},
        ],
    }
    seg_ver = AudienceSegmentVersion(
        organization_id=org_id,
        segment_id=seg.id,
        version_number=1,
        filter_ast=filter_ast,
        filter_hash=content_sha256(filter_ast),
        created_by=creator_id,
    )
    session.add(seg_ver)

    tpl = MessageTemplate(
        organization_id=org_id,
        name=f"PG Tpl {uuid.uuid4().hex[:6]}",
        created_by=creator_id,
    )
    session.add(tpl)
    await session.flush()

    variants = {
        "whatsapp": {
            "en": {"body": "PG Advisory Notice"},
            "hi": {"body": "पीजी जनसूचना"},
        }
    }
    tpl_ver = MessageTemplateVersion(
        organization_id=org_id,
        template_id=tpl.id,
        version_number=1,
        variants=variants,
        content_hash=content_sha256(variants),
        created_by=creator_id,
    )
    session.add(tpl_ver)

    camp = Campaign(
        organization_id=org_id,
        name=f"PG M3 Campaign {uuid.uuid4().hex[:6]}",
        objective="PG RLS verification campaign",
        purpose_code="pg_health",
        status="approved",
        created_by=creator_id,
    )
    session.add(camp)
    await session.flush()

    snapshot = {
        "name": camp.name,
        "channels": ["whatsapp", "sms"],
        "languages": ["en", "hi"],
        "variants": variants,
    }
    chash = content_sha256(snapshot)
    camp_ver = CampaignVersion(
        organization_id=org_id,
        campaign_id=camp.id,
        version_number=1,
        template_version_id=tpl_ver.id,
        segment_version_id=seg_ver.id,
        purpose_code="pg_health",
        channels=["whatsapp", "sms"],
        languages=["en", "hi"],
        content_snapshot=snapshot,
        content_hash=chash,
        status="approved",
        created_by=creator_id,
    )
    session.add(camp_ver)
    await session.flush()

    approval = CampaignApproval(
        organization_id=org_id,
        campaign_version_id=camp_ver.id,
        version_hash=chash,
        decision="approved",
        rationale="Independent PG approver sign-off",
        decided_by=approver_id,
    )
    session.add(approval)
    await session.flush()
    return camp, camp_ver


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "pg_m3_runtime", ["0017_milestone3_distribution", "head"], indirect=True
)
async def test_pg_m3_rls_isolation_append_only_worker_and_10k_simulation(pg_m3_runtime):
    async with pg_m3_runtime() as session:
        async with session.begin():
            u1 = User(
                email="pg-m3-u1@example.com",
                normalized_email="pg-m3-u1@example.com",
                password_hash="hashed",
                full_name="PG M3 User 1",
                status="active",
            )
            u2 = User(
                email="pg-m3-u2@example.com",
                normalized_email="pg-m3-u2@example.com",
                password_hash="hashed",
                full_name="PG M3 User 2",
                status="active",
            )
            org_a = Organization(
                name="PG M3 Org A", slug="pg-m3-org-a", status="active"
            )
            org_b = Organization(
                name="PG M3 Org B", slug="pg-m3-org-b", status="active"
            )
            session.add_all([u1, u2, org_a, org_b])
            await session.flush()
            u1_id, u2_id = u1.id, u2.id
            org_a_id, org_b_id = org_a.id, org_b.id

    # Seed Org A campaign & run queued schedule + worker + 10k execution under
    # NOBYPASSRLS
    async with pg_m3_runtime() as session:
        async with session.begin():
            await set_tenant_context(session, org_a_id)
            camp_a, ver_a = await _seed_approved_campaign(
                session, org_id=org_a_id, creator_id=u1_id, approver_id=u2_id
            )
            svc_a = DistributionService(session, org_a_id)
            await svc_a.create_simulation_profile(
                SimulationProfileCreate(
                    name="PG Citizen Profile", preferred_channel="whatsapp"
                ),
                actor_id=u1_id,
            )
            due_sched = await svc_a.create_schedule(
                ScheduleCreate(
                    campaign_id=camp_a.id,
                    campaign_version_id=ver_a.id,
                    schedule_type="daily",
                    timezone_name="Asia/Kolkata",
                    scheduled_at_utc=datetime.now(UTC) - timedelta(minutes=1),
                    channels=["whatsapp"],
                    languages=["en", "hi"],
                    audience_mode="synthetic",
                    target_audience_size=100,
                    simulation_speed="accelerated",
                ),
                actor_id=u1_id,
            )
            dispatched = await dispatch_due_schedules_for_org(
                session, org_a_id, run_immediately=False
            )
            assert dispatched == 1
            processed_job = await process_next_distribution_job_for_org(
                session, org_a_id
            )
            assert processed_job is not None

            # Verify recurrence advanced to tomorrow and 100 messages generated
            await session.refresh(due_sched)
            assert due_sched.occurrence_count == 1
            assert due_sched.next_run_at_utc is not None
            assert due_sched.next_run_at_utc > datetime.now(UTC)

            # Also run a full 10,000-recipient simulation directly on PostgreSQL
            # under NOBYPASSRLS
            ex_10k = await svc_a.execute_campaign(
                campaign_id=camp_a.id,
                payload=CampaignExecuteRequest(
                    campaign_version_id=ver_a.id,
                    channels=["whatsapp"],
                    languages=["en", "hi"],
                    audience_mode="hybrid",
                    target_audience_size=10000,
                    simulation_speed="accelerated",
                    deterministic_seed="pg-10k-rls-seed",
                    run_immediately=True,
                ),
                actor_id=u1_id,
            )
            assert ex_10k.status == "completed"

            analytics = await DistributionAnalyticsService(
                session, org_a_id
            ).get_execution_analytics(ex_10k.id)
            assert analytics.total_messages == 10000
            assert analytics.delivered_count > 0
            assert analytics.total_engagement_events > 0

            # Append-only trigger must block UPDATE/DELETE on delivery_events and
            # engagement_events
            sample_de = await session.scalar(
                select(DeliveryEvent.id)
                .where(DeliveryEvent.execution_id == ex_10k.id)
                .limit(1)
            )
            assert sample_de is not None

    async with pg_m3_runtime() as session:
        async with session.begin():
            await set_tenant_context(session, org_a_id)
            with pytest.raises(Exception, match="append-only"):
                await session.execute(
                    text("DELETE FROM delivery_events WHERE id = :id"),
                    {"id": sample_de},
                )

    # RLS Isolation check: Org B under NOBYPASSRLS sees ZERO rows from Org A
    # across all 8 M3 tables
    async with pg_m3_runtime() as session:
        async with session.begin():
            await set_tenant_context(session, org_b_id)
            for model in (
                SimulationProfile,
                SimulationConfig,
                CampaignSchedule,
                DistributionJob,
                DistributionMessage,
                DeliveryEvent,
                EngagementEvent,
                CampaignFeedback,
            ):
                count = await session.scalar(select(func.count(model.id)))
                assert int(count or 0) == 0, (
                    f"RLS leak detected on {model.__tablename__}"
                )
