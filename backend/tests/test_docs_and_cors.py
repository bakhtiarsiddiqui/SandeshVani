import pytest
from httpx import AsyncClient
from starlette.testclient import TestClient

from app.main import create_app
from tests.test_production_security_config import _production_settings


def test_dev_docs_enabled():
    app = create_app()
    client = TestClient(app)

    # Root docs and openapi endpoints
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    assert "Swagger UI" in docs_resp.text or "swagger-ui" in docs_resp.text.lower()

    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    schema = openapi_resp.json()
    assert "openapi" in schema
    assert "paths" in schema

    # AI Campaign endpoints in schema
    paths = schema["paths"]
    assert "/api/v1/ai/campaigns/generate" in paths
    assert "/api/v1/ai/campaigns/{request_id}" in paths
    assert "/api/v1/ai/campaigns/{request_id}/approve" in paths

    # Redirect endpoints for backward compatibility
    r_docs = client.get("/api/v1/docs", follow_redirects=False)
    assert r_docs.status_code == 307
    assert r_docs.headers["location"] == "/docs"

    r_openapi = client.get("/api/v1/openapi.json", follow_redirects=False)
    assert r_openapi.status_code == 307
    assert r_openapi.headers["location"] == "/openapi.json"

    r_redoc = client.get("/api/v1/redoc", follow_redirects=False)
    assert r_redoc.status_code == 307
    assert r_redoc.headers["location"] == "/redoc"


def test_production_docs_disabled():
    settings = _production_settings()
    app = create_app(settings)
    client = TestClient(app)

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 404

    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 404

    redoc_resp = client.get("/redoc")
    assert redoc_resp.status_code == 404

    r_docs = client.get("/api/v1/docs")
    assert r_docs.status_code == 404


def test_cors_preflight():
    app = create_app()
    client = TestClient(app)

    # Preflight from dev origin
    options_resp = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert options_resp.status_code == 200
    assert (
        options_resp.headers.get("access-control-allow-origin")
        == "http://localhost:5173"
    )
    assert options_resp.headers.get("access-control-allow-credentials") == "true"

    # Preflight from 127.0.0.1:5173
    options_resp_ip = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert options_resp_ip.status_code == 200
    assert (
        options_resp_ip.headers.get("access-control-allow-origin")
        == "http://127.0.0.1:5173"
    )


@pytest.mark.asyncio
async def test_cors_headers_on_auth_login_error(async_client: AsyncClient):
    # Failed login with origin header returns CORS header
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:5173"},
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert login_resp.status_code == 401
    assert (
        login_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    )
