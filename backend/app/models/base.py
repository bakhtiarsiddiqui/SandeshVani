import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Uuid, orm
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.ownership import DUAL_OWNER_SCHEMA


def personal_owner_column(*args, **kwargs):
    """Keep 0018 metadata for migrations without reading or writing it on 0017."""
    factory = (
        mapped_column
        if DUAL_OWNER_SCHEMA
        else getattr(orm, "unmapped_column", mapped_column)
    )
    return factory(Uuid, *args, **kwargs)


class Base(DeclarativeBase):
    def __init_subclass__(cls, **kwargs):
        # SQLAlchemy 2.0 predates unmapped_column.
        if (
            not DUAL_OWNER_SCHEMA
            and not hasattr(orm, "unmapped_column")
            and cls.__dict__.get("__dual_owner__")
        ):
            cls.__mapper_args__ = {"exclude_properties": ["user_id"]}
        super().__init_subclass__(**kwargs)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )
