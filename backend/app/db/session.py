import uuid
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        db_url = settings.get_database_url()
        _engine = create_async_engine(
            db_url,
            echo=False,
            future=True,
            pool_pre_ping=True,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        engine = get_engine()
        _session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
    return _session_factory


async def set_scope_context(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Set the transaction-local PostgreSQL ownership context.

    Uses `set_config(..., true)` so context is scoped strictly to the current
    transaction and never leaks across pooled connections. Exactly one of
    `organization_id` or `user_id` should be provided; the other GUC is cleared.
    """
    if (organization_id is None) == (user_id is None):
        raise ValueError("Exactly one of organization_id or user_id must be provided")

    bind = session.bind or get_engine()
    dialect_name = bind.dialect.name

    session.info["current_org"] = organization_id
    session.info["current_user"] = user_id
    if dialect_name == "postgresql":
        await session.execute(
            text(
                "SELECT set_config('app.current_org', :org_id, true), "
                "set_config('app.current_user', :user_id, true)"
            ),
            {
                "org_id": str(organization_id) if organization_id else "",
                "user_id": str(user_id) if user_id else "",
            },
        )


async def set_tenant_context(session: AsyncSession, organization_id: uuid.UUID) -> None:
    """Set the transaction-local PostgreSQL tenant context."""
    await set_scope_context(session, organization_id=organization_id)


async def set_individual_context(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Set the transaction-local PostgreSQL individual-owner context."""
    await set_scope_context(session, user_id=user_id)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that provides an async database session per request."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()
