"""Individual ownership RLS checks; only run against an explicit disposable DB."""

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_individual_audience_rls_context_isolation_and_transaction_reset():
    url = os.environ.get("SANDESHVANI_INDIVIDUAL_TEST_URL")
    if not url:
        pytest.skip(
            "SANDESHVANI_INDIVIDUAL_TEST_URL must name a disposable 0018 database"
        )
    engine = create_async_engine(url, pool_size=1, max_overflow=0)
    user_a, user_b, member_id = (uuid.uuid4() for _ in range(3))
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            await conn.execute(
                text(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON audience_members "
                    "TO sandeshvani_app"
                )
            )
            for user_id in (user_a, user_b):
                email = f"{user_id}@example.org"
                await conn.execute(
                    text(
                        "INSERT INTO users (id, email, normalized_email, "
                        "password_hash, full_name, status, created_at, updated_at) "
                        "VALUES "
                        "(:id, :email, :email, 'test', 'Test', 'active', now(), now())"
                    ),
                    {"id": user_id, "email": email},
                )
            await conn.execute(text("SET LOCAL ROLE sandeshvani_app"))
            await conn.execute(
                text("SELECT set_config('app.current_user', :owner, true)"),
                {"owner": str(user_a)},
            )
            await conn.execute(
                text(
                    "INSERT INTO audience_members (id, user_id, full_name, email, "
                    "preferred_language, status, created_at, updated_at) VALUES "
                    "(:id, :owner, 'Test', 'contact@example.org', 'en', "
                    "'active', now(), now())"
                ),
                {"id": member_id, "owner": user_a},
            )
            assert (
                await conn.scalar(
                    text("SELECT count(*) FROM audience_members WHERE id = :id"),
                    {"id": member_id},
                )
                == 1
            )
            await conn.execute(
                text("SELECT set_config('app.current_user', :owner, true)"),
                {"owner": str(user_b)},
            )
            assert (
                await conn.scalar(
                    text("SELECT count(*) FROM audience_members WHERE id = :id"),
                    {"id": member_id},
                )
                == 0
            )
            await conn.execute(
                text(
                    "SELECT set_config('app.current_user', '', true), "
                    "set_config('app.current_org', :org, true)"
                ),
                {"org": str(uuid.uuid4())},
            )
            assert (
                await conn.scalar(
                    text("SELECT count(*) FROM audience_members WHERE id = :id"),
                    {"id": member_id},
                )
                == 0
            )
            await transaction.rollback()
        async with engine.connect() as conn:
            assert (
                await conn.scalar(
                    text("SELECT NULLIF(current_setting('app.current_user', true), '')")
                )
                is None
            )
            assert (
                await conn.scalar(
                    text("SELECT NULLIF(current_setting('app.current_org', true), '')")
                )
                is None
            )
    finally:
        await engine.dispose()
