"""Optional test against a freshly provisioned, socket-only disposable cluster."""

import os
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.session import get_db, set_tenant_context
from app.models.gmail import GmailDelivery, GmailGrant
from app.models.organization import Organization
from tests import test_gmail

socket = os.getenv("GMAIL_DISPOSABLE_SOCKET")
pytestmark = pytest.mark.skipif(
    not socket, reason="No disposable Gmail PostgreSQL socket"
)


@pytest.fixture
async def runtime():
    url = URL.create(
        "postgresql+asyncpg",
        username="sandeshvani_app",
        database="postgres",
        query={"host": socket, "port": "55892"},
    )
    engine = create_async_engine(url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as db:
            assert await db.scalar(
                text(
                    "select not rolsuper and not rolbypassrls "
                    "from pg_roles where rolname=current_user"
                )
            )
            assert await db.scalar(text("select inet_server_addr() is null"))
        yield factory
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_rls(runtime):
    from datetime import UTC, datetime

    a, b = uuid.uuid4(), uuid.uuid4()
    async with runtime() as db:
        for org in (a, b):
            await set_tenant_context(db, org)
            db.add(
                Organization(id=org, name="Gmail test", slug=org.hex, status="active")
            )
            await db.flush()
            db.add(
                GmailGrant(
                    organization_id=org,
                    connection_id=uuid.uuid4(),
                    status="pending",
                    ciphertext="opaque",
                    updated=datetime.now(UTC),
                )
            )
            await db.commit()
        assert not (await db.scalars(select(GmailGrant))).all()
        await set_tenant_context(db, b)
        assert (await db.scalars(select(GmailGrant.organization_id))).all() == [b]
        assert not (await db.scalars(select(GmailDelivery))).all()
        with pytest.raises(DBAPIError):
            await db.execute(
                text("UPDATE gmail_grants SET organization_id=:org"),
                {"org": uuid.uuid4()},
            )
        await db.rollback()


@pytest.mark.asyncio
async def test_pg_grant_send_revoke(
    runtime, test_app, async_client, development_mail_sink, monkeypatch, caplog
):
    async def override():
        async with runtime() as db:
            yield db

    test_app.dependency_overrides[get_db] = override
    cfg = test_gmail.configure(test_app, monkeypatch)
    async with runtime() as db:
        await test_gmail.test_grant_send_revoke(
            async_client, development_mail_sink, db, cfg, monkeypatch, caplog
        )
