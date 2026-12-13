"""Organization-only Gmail grants and durable, at-most-once delivery reservations."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class GmailGrant(Base):
    __tablename__ = "gmail_grants"
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    connection_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    ciphertext: Mapped[str] = mapped_column(Text)
    updated: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GmailDelivery(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "gmail_deliveries"
    __table_args__ = (UniqueConstraint("organization_id", "version_id", "member_id"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    connection_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]
    member_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
