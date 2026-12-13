"""Explicit tenant-scoped profile, baseline repair and retained closure workflows."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai.job_models import AIGenerationJob
from app.api.deps import (
    AuthContext,
    TenantContext,
    get_current_user,
    require_permissions,
    verify_csrf,
    verify_origin,
)
from app.db.session import get_db
from app.models.audience_import_job import AudienceImportJob
from app.models.distribution import CampaignSchedule, DistributionJob
from app.models.gmail import GmailGrant
from app.models.governance import AuditEvent, CampaignExecution
from app.models.organization import Organization
from app.models.role import Permission, Role, RolePermission
from app.repositories.role_repo import ROLE_PERMISSIONS_MAP, RoleRepository
from app.schemas.organization import OrganizationResponse

router = APIRouter(
    prefix="/organizations/{organization_id}",
    tags=["Organization settings"],
    dependencies=[Depends(verify_origin), Depends(verify_csrf)],
)
Editor = Annotated[TenantContext, Depends(require_permissions("organization:update"))]
Actor = Annotated[AuthContext, Depends(get_current_user)]
DB = Annotated[AsyncSession, Depends(get_db)]
M3 = {
    "campaigns.distribution.manage",
    "campaigns.simulation.manage",
    "campaigns.analytics.view",
}


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=100, pattern="^[a-z0-9-]+$")


class Close(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["archive", "delete"]
    confirmation: str
    reason: str = Field(min_length=5, max_length=300)


async def _locked(db, org):
    row = await db.scalar(
        select(Organization)
        .where(Organization.id == org, Organization.status == "active")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise HTTPException(409, "Organization inactive")
    return row


async def _admin(db, ctx):
    role = await db.scalar(
        select(Role.id).where(
            Role.organization_id == ctx.organization.id,
            Role.id.in_([m.role_id for m in ctx.membership.membership_roles]),
            Role.scope == "organization",
            Role.is_system_role.is_(True),
            Role.name == "Organization Administrator",
        )
    )
    if not role:
        raise HTTPException(403, "Organization administrator required")


def _audit(db, actor, org, action, **fields):
    db.add(
        AuditEvent(
            organization_id=org,
            actor_id=actor.user.id,
            action="organization." + action,
            entity_type="organization",
            entity_id=org,
            event_data=fields,
        )
    )


@router.patch("/profile", response_model=OrganizationResponse)
async def profile(
    organization_id: uuid.UUID, data: Profile, ctx: Editor, actor: Actor, db: DB
):
    row = await _locked(db, organization_id)
    changed = [
        field
        for field in ("name", "slug")
        if getattr(row, field) != getattr(data, field)
    ]
    row.name, row.slug = data.name, data.slug
    if changed:
        _audit(db, actor, row.id, "profile_updated", fields=changed)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Organization slug already in use.") from exc
    return OrganizationResponse.model_validate(row)


@router.post(
    "/reconcile-distribution",
    dependencies=[Depends(require_permissions("roles:assign"))],
)
async def reconcile(organization_id: uuid.UUID, ctx: Editor, actor: Actor, db: DB):
    await _locked(db, organization_id)
    await _admin(db, ctx)
    catalog = {
        p.code: p.id
        for p in await db.scalars(select(Permission).where(Permission.code.in_(M3)))
    }
    if set(catalog) != M3:
        raise HTTPException(
            409, "Milestone 3 permission catalog is incomplete. Check revision 0017."
        )
    roles = await db.scalars(
        select(Role)
        .where(
            Role.organization_id == organization_id,
            Role.scope == "organization",
            Role.is_system_role.is_(True),
        )
        .with_for_update()
    )
    added = {}
    repo = RoleRepository(db)
    for role in roles:
        required = M3.intersection(ROLE_PERMISSIONS_MAP.get(role.name, []))
        current = set(
            await db.scalars(
                select(RolePermission.permission_id).where(
                    RolePermission.organization_id == organization_id,
                    RolePermission.role_id == role.id,
                )
            )
        )
        for code in sorted(required):
            if catalog[code] not in current:
                await repo.assign_permission_to_role(role, catalog[code])
                added.setdefault(role.name, []).append(code)
    if added:
        _audit(db, actor, organization_id, "distribution_grants_repaired", added=added)
    await db.commit()
    return {"added": added}


@router.post("/closure")
async def close(
    organization_id: uuid.UUID, data: Close, ctx: Editor, actor: Actor, db: DB
):
    row = await _locked(db, organization_id)
    await _admin(db, ctx)
    if data.confirmation != f"{data.action.upper()} {row.slug}":
        raise HTTPException(
            409, "Enter the exact action and current organization slug."
        )
    for model, states in (
        (
            AIGenerationJob,
            ["queued", "preparing", "generating", "validating", "saving"],
        ),
        (AudienceImportJob, ["queued", "processing"]),
        (DistributionJob, ["queued", "processing", "paused"]),
        (CampaignExecution, ["queued", "scheduled", "processing", "paused"]),
        (CampaignSchedule, ["active", "paused"]),
    ):
        if await db.scalar(
            select(model.id)
            .where(model.organization_id == organization_id, model.status.in_(states))
            .limit(1)
        ):
            raise HTTPException(
                409, "Finish or cancel pending jobs and schedules first."
            )
    conn = await db.connection()
    if await conn.run_sync(lambda sync: inspect(sync).has_table("gmail_grants")):
        if await db.get(GmailGrant, organization_id):
            raise HTTPException(
                409, "Disconnect Gmail or cancel pending authorization first."
            )
    # Deliberately retain the organization and all foreign keys. No cascading DELETE.
    row.status = "archived" if data.action == "archive" else "deletion_pending"
    _audit(db, actor, row.id, row.status, reason=data.reason, retained=True)
    await db.commit()
    return {"status": row.status, "retained": True}
