import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.demographics import ENABLED
from app.db.session import get_db
from app.main import create_app
from tests.test_org_workflow_repairs import exercise
from tests.test_postgres_api_rls import isolated_pg_runtime  # noqa: F401


@pytest.mark.parametrize(
    "pg_api_runtime",
    ["0019_audience_demographics" if ENABLED else "0017_milestone3_distribution"],
    indirect=True,
)
@pytest.mark.asyncio
async def test_postgres_repairs(pg_api_runtime, monkeypatch):
    runtime = pg_api_runtime
    monkeypatch.setattr("app.api.deps.get_settings", lambda: runtime["settings"])
    app = create_app(runtime["settings"])

    async def override():
        async with runtime["factory"]() as db:
            yield db

    app.dependency_overrides[get_db] = override
    app.dependency_overrides[get_settings] = lambda: runtime["settings"]
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "http://localhost:5173"},
    ) as client:
        from tests.test_campaign_text import exercise as check_fields

        await check_fields(client, app.state.development_mail_sink, monkeypatch)
        await exercise(client, app.state.development_mail_sink, runtime["factory"])
