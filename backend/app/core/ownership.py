"""Shared ownership scope and individual-mode capability helpers."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_

# Select ORM compatibility at startup, independent of login authorization.
DUAL_OWNER_SCHEMA = os.getenv("SANDESHVANI_DUAL_OWNER_SCHEMA") == "1"

# Capabilities granted to an authenticated user operating in their personal
# (individual) workspace. Organization/team/role/audit management capabilities
# remain strictly restricted to organization contexts.
INDIVIDUAL_PERMISSIONS: tuple[str, ...] = (
    "audiences:read",
    "audiences:create",
    "audiences:update",
    "audiences:import",
    "segments:read",
    "segments:create",
    "segments:update",
    "consent:read",
    "consent:update",
    "suppression:read",
    "suppression:update",
    "campaigns:read",
    "campaigns:create",
    "campaigns:update",
    "campaigns:content:update",
    "campaigns:submit",
    "campaigns:cancel",
    "approvals:read",
    "approvals:approve",
    "approvals:reject",
    "templates:read",
    "templates:create",
    "templates:update",
    "localization:read",
    "localization:update",
    "distribution:mock_execute",
    "analytics:read",
    "campaigns.distribution.manage",
    "campaigns.analytics.view",
    "campaigns.simulation.manage",
)


@dataclass(frozen=True)
class OwnerScope:
    """Explicit ownership context: either organization-owned or user-owned."""

    organization_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if (self.organization_id is None) == (self.user_id is None):
            raise ValueError(
                "OwnerScope requires exactly one of organization_id or user_id"
            )

    @property
    def is_individual(self) -> bool:
        return self.user_id is not None

    @property
    def is_organization(self) -> bool:
        return self.organization_id is not None

    def columns(self) -> dict[str, uuid.UUID | None]:
        if not DUAL_OWNER_SCHEMA:
            if self.is_individual:
                raise ValueError("Personal ownership requires migration 0018")
            return {"organization_id": self.organization_id}
        return {
            "organization_id": self.organization_id,
            "user_id": self.user_id,
        }

    def filter_for(self, model: Any):
        if not DUAL_OWNER_SCHEMA:
            if self.is_individual:
                raise ValueError("Personal ownership requires migration 0018")
            return model.organization_id == self.organization_id
        if self.organization_id is not None:
            return and_(
                model.organization_id == self.organization_id,
                model.user_id.is_(None),
            )
        return and_(
            model.organization_id.is_(None),
            model.user_id == self.user_id,
        )

    @classmethod
    def from_ids(
        cls,
        organization_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
    ) -> OwnerScope:
        return cls(organization_id=organization_id, user_id=user_id)
