import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


def set_sync_scope_context(
    session: Session,
    *,
    organization_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Set transaction-local PostgreSQL ownership GUCs on a sync SQLAlchemy session."""
    if (organization_id is None) == (user_id is None):
        raise ValueError("Exactly one of organization_id or user_id must be provided")
    session.info["current_org"] = organization_id
    session.info["current_user"] = user_id
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        session.execute(
            text(
                "SELECT set_config('app.current_org', :org_id, true), "
                "set_config('app.current_user', :user_id, true)"
            ),
            {
                "org_id": str(organization_id) if organization_id else "",
                "user_id": str(user_id) if user_id else "",
            },
        )


def create_sync_session_factory(
    database_url: str,
) -> tuple[Any, Callable[[], Session]]:
    """Create a synchronous SQLAlchemy engine/session factory for Celery workers.

    The API continues to use its async driver. Celery tasks use psycopg2 so a
    worker does not reuse asyncpg connections across per-task event loops.
    """
    url = make_url(database_url)
    if url.drivername == "postgresql+asyncpg":
        url = url.set(drivername="postgresql+psycopg2")
    elif url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg2")

    engine = create_engine(
        url,
        pool_pre_ping=True,
        future=True,
    )
    factory = sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, factory
