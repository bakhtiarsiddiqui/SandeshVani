"""PostgreSQL RLS, concurrency, and worker-discovery tests for AI generation jobs.

Runs the full Alembic history (0001 -> 0016) on a disposable PostgreSQL database
using a non-owner, NOBYPASSRLS runtime role. Skipped when SANDESHVANI_PG_TEST_URL
is not configured.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai.config import AISettings
from ai.job_models import AIGenerationJob
from ai.job_service import AIGenerationJobService
from ai.job_worker import discover_and_process_next_job
from ai.providers.base import LLMProvider
from app.db.session import set_tenant_context
from app.models.organization import Organization
from app.models.user import User

PG_TEST_URL = os.environ.get("SANDESHVANI_PG_TEST_URL", "")
if not PG_TEST_URL:
    pytest.skip(
        "SANDESHVANI_PG_TEST_URL not set; PostgreSQL AI RLS tests are skipped",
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


class _PgFakeProvider(LLMProvider):
    name = "fake-pg"
    model = "fake-pg-v1"

    async def generate(self, prompt: str, system: str = "") -> str:  # noqa: ARG002
        return json.dumps(
            {
                "text": "PG Verified Drive on 2026-12-15 at "
                "District HQ. Free. Helpline 1075.",
                "variations": [
                    {
                        "label": "Direct & Concise",
                        "text": "PG Verified Drive on 2026-12-15 at "
                        "District HQ. Free. Helpline 1075.",
                    }
                ],
            }
        )

    async def health_check(self) -> bool:
        return True


@pytest.fixture
async def pg_ai_runtime(request):
    database = f"sv_ai_rls_{uuid.uuid4().hex[:12]}"
    role = f"sv_ai_app_{uuid.uuid4().hex[:10]}"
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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "pg_ai_runtime", ["0017_milestone3_distribution", "head"], indirect=True
)
async def test_postgres_ai_rls_isolation_idempotency_and_worker_discovery(
    pg_ai_runtime,
):
    factory = pg_ai_runtime
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()
    user_id = uuid.uuid4()

    async with factory() as s:
        async with s.begin():
            s.add(
                Organization(id=org_a, name="Org A", slug="org-a-rls", status="active")
            )
            s.add(
                Organization(id=org_b, name="Org B", slug="org-b-rls", status="active")
            )
            s.add(
                User(
                    id=user_id,
                    email="rls-ai@example.com",
                    normalized_email="rls-ai@example.com",
                    password_hash="hashed",
                    full_name="RLS Tester",
                    status="active",
                )
            )

    instructions = {
        "channel": "sms",
        "language": "en",
        "tone": "official",
        "content_type": "public_announcement",
        "key_facts": {
            "event": "PG Verified Drive",
            "date": "2026-12-15",
            "venue": "District HQ",
            "cost": "Free",
            "contact": "1075",
        },
    }

    # Concurrent idempotent job creation in PostgreSQL under RLS
    async def create_concurrent(key: str):
        async with factory() as session:
            async with session.begin():
                await set_tenant_context(session, org_a)
                job = await AIGenerationJobService(session, org_a).create(
                    user_id, key, instructions
                )
                return job.id

    ids = await asyncio.gather(
        create_concurrent("pg-idem-key-1"),
        create_concurrent("pg-idem-key-1"),
    )
    assert ids[0] == ids[1]
    job_id = ids[0]

    # Without tenant context, NOBYPASSRLS cannot read Org A's job
    async with factory() as no_ctx_session:
        rows = list((await no_ctx_session.scalars(select(AIGenerationJob))).all())
        assert rows == []

    # Under Org B tenant context, Org A's job is invisible
    async with factory() as org_b_session:
        async with org_b_session.begin():
            await set_tenant_context(org_b_session, org_b)
            visible_b = list(
                (await org_b_session.scalars(select(AIGenerationJob))).all()
            )
            assert visible_b == []

    # RLS-safe worker discovers and processes Org A's job without bypassing RLS
    processed_id = await discover_and_process_next_job(
        factory,
        AISettings(_env_file=None, ai_provider="ollama"),
        provider=_PgFakeProvider(),
        heartbeat_interval=10,
    )
    assert processed_id == job_id

    async with factory() as verify_session:
        async with verify_session.begin():
            await set_tenant_context(verify_session, org_a)
            done_job = await AIGenerationJobService(verify_session, org_a).get(job_id)
            assert done_job.status == "completed"
            assert done_job.result is not None
            assert len(done_job.result["variations"]) == 1
