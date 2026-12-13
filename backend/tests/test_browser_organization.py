"""Opt-in Chromium acceptance run on a newly migrated 0017 database."""

import asyncio
import os
import secrets
import socket

import pytest
import uvicorn
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from ai.config import AISettings, get_ai_settings
from ai.job_worker import discover_and_process_next_job
from app.core.config import get_settings
from app.core.demographics import ENABLED
from app.db.session import get_db, set_tenant_context
from app.main import create_app
from app.models.audience_member import AudienceMember
from app.models.distribution import DistributionMessage
from app.models.organization import Organization
from app.workers.local_outbox import process_once
from tests.test_postgres_api_rls import (
    BACKEND_DIR,
    _register_and_verify,
    isolated_pg_runtime,  # noqa: F401
)


@pytest.mark.skipif(
    os.getenv("SV_BROWSER") != "1", reason="Set SV_BROWSER=1 for Chromium"
)
@pytest.mark.parametrize(
    "pg_api_runtime",
    ["0019_audience_demographics" if ENABLED else "0017_milestone3_distribution"],
    indirect=True,
)
@pytest.mark.asyncio
async def test_browser_organization(pg_api_runtime, monkeypatch):
    runtime = pg_api_runtime
    monkeypatch.setattr("app.api.deps.get_settings", lambda: runtime["settings"])
    app = create_app(runtime["settings"])

    async def isolated_db():
        async with runtime["factory"]() as session:
            yield session

    app.dependency_overrides[get_db] = isolated_db
    app.dependency_overrides[get_settings] = lambda: runtime["settings"]
    local_ai = os.environ.get("SV_LOCAL_AI") == "1"
    ai_settings = AISettings(
        _env_file=None,
        gemini_api_key="",
        groq_api_key="",
        ollama_enabled=local_ai,
        ollama_base_url="http://127.0.0.1:11435",
        ollama_model="llama3.2:3b",
    )
    if os.environ.get("SV_GEMINI") == "1":
        ai_settings = AISettings(groq_api_key="", ollama_enabled=False)
        if not ai_settings.gemini_api_key:
            pytest.fail("GEMINI_API_KEY required for this opt-in check")
        app.state.ai_session_factory = runtime["factory"]
    app.dependency_overrides[get_ai_settings] = lambda: ai_settings

    async def generate():
        while not await discover_and_process_next_job(runtime["factory"], ai_settings):
            await asyncio.sleep(0.5)

    password = secrets.token_hex(16) + "Aa1!"
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "http://localhost:5173"},
    ) as client:
        await _register_and_verify(client, app, "demo@example.com", password=password)

        await _register_and_verify(client, app, "review@example.com", password=password)

    async def process_upload():
        while not await asyncio.to_thread(process_once, runtime["settings"]):
            await asyncio.sleep(0.5)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        importer = asyncio.create_task(process_upload())
        worker = asyncio.create_task(generate()) if local_ai else None
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    await task
                    pytest.fail("API startup failed")
                await asyncio.sleep(0.05)
            child = await asyncio.create_subprocess_exec(
                "node",
                "e2e/organization.mjs",
                cwd=BACKEND_DIR.parent / "frontend",
                env={**os.environ, "SV_PASSWORD": password, "SV_PORT": str(port)},
            )
            try:
                result = await asyncio.wait_for(child.wait(), 300)
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
            if importer.done():
                await importer
            assert result == 0
            async with runtime["factory"]() as session:
                org = await session.scalar(select(Organization.id))
                await set_tenant_context(session, org)
                imported = await session.scalar(
                    select(AudienceMember.id).where(
                        AudienceMember.email == "arun@example.com"
                    )
                )
                assert imported
                counts = dict(
                    (
                        await session.execute(
                            select(
                                DistributionMessage.is_synthetic, func.count()
                            ).group_by(DistributionMessage.is_synthetic)
                        )
                    ).all()
                )
                assert counts == {False: 1, True: 9999}
                assert (
                    await session.scalar(
                        select(DistributionMessage.audience_member_id).where(
                            DistributionMessage.is_synthetic.is_(False)
                        )
                    )
                    == imported
                )
        finally:
            if worker:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
            importer.cancel()
            await asyncio.gather(importer, return_exceptions=True)
            server.should_exit = True
            await task
