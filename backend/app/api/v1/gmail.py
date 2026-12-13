"""Explicit organization-admin Gmail consent and live delivery. No simulator routes."""

import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    TenantContext,
    _resolve_organization_context,
    get_current_user,
    require_permissions,
    verify_csrf,
    verify_origin,
)
from app.core.config import Settings, get_settings
from app.core.security import ensure_utc
from app.db.session import get_db, set_tenant_context
from app.distribution import gmail
from app.distribution.gmail_plan import plan
from app.models.gmail import GmailDelivery, GmailGrant
from app.models.governance import AuditEvent
from app.models.role import Role
from app.repositories.session_repo import SessionRepository
from app.repositories.user_repo import UserRepository

router = APIRouter(prefix="/gmail", tags=["Gmail"])
DB = Annotated[AsyncSession, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]


async def check_admin(ctx: TenantContext, db: AsyncSession):
    role_ids = [r.role_id for r in ctx.membership.membership_roles]
    admin = await db.scalar(
        select(Role.id).where(
            Role.id.in_(role_ids),
            Role.organization_id == ctx.organization.id,
            Role.scope == "organization",
            Role.is_system_role.is_(True),
            Role.name == "Organization Administrator",
        )
    )
    if not admin or "organization:update" not in ctx.permissions:
        raise HTTPException(403, "Organization Administrator required.")
    return ctx


async def administrator(
    ctx: Annotated[TenantContext, Depends(require_permissions("organization:update"))],
    db: DB,
):
    return await check_admin(ctx, db)


Admin = Annotated[TenantContext, Depends(administrator)]
SEND_PERMISSIONS = {"campaigns.distribution.manage", "audiences:read"}


async def sender(ctx: Admin):
    if not SEND_PERMISSIONS.issubset(ctx.permissions):
        raise HTTPException(403, "Distribution and audience access required.")
    return ctx


Sender = Annotated[TenantContext, Depends(sender)]
Auth = Annotated[AuthContext, Depends(get_current_user)]
write = [Depends(verify_origin), Depends(verify_csrf)]
COOKIE = "sv_gmail_link"
RATE_LIMITS = ((timedelta(minutes=1), 10), (timedelta(days=1), 100))


def now():
    return datetime.now(UTC)


def audit(db, org, actor, action, connection, **details):
    db.add(
        AuditEvent(
            organization_id=org,
            actor_id=actor,
            action="gmail." + action,
            entity_type="gmail_connection",
            entity_id=connection,
            event_data=details,
        )
    )


async def locked(db, org):
    return await db.scalar(
        select(GmailGrant)
        .where(GmailGrant.organization_id == org)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


@router.get("/status")
async def status(ctx: Admin, db: DB, cfg: Config):
    try:
        gmail.cipher(cfg)
    except HTTPException:
        return {"configured": False, "connected": False, "live_enabled": False}
    grant = await db.get(GmailGrant, ctx.organization.id)
    connected = bool(grant and grant.status == "active")
    return {
        "configured": True,
        "connected": connected,
        "live_enabled": cfg.gmail_live_enabled,
        "connection_id": grant.connection_id if connected else None,
        "status": grant.status if grant else "disconnected",
    }


@router.post("/connect", dependencies=write)
async def connect(response: Response, ctx: Admin, auth: Auth, db: DB, cfg: Config):
    gmail.cipher(cfg)
    org = ctx.organization.id
    grant = await locked(db, org)
    if grant and grant.status in ("active", "disconnecting"):
        raise HTTPException(409, "Disconnect the current Gmail account first.")
    if (
        grant
        and grant.status == "pending"
        and ensure_utc(grant.updated) > now() - timedelta(seconds=15)
    ):
        raise HTTPException(429, "Wait before starting another Gmail connection.")
    if not grant:
        grant = GmailGrant(organization_id=org)
        db.add(grant)
    grant.connection_id = uuid.uuid4()
    grant.updated = now()
    grant.status = "pending"
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    gmail.seal(
        cfg,
        grant,
        {
            "state": state,
            "nonce": nonce,
            "verifier": verifier,
            "session": str(auth.session_id),
            "actor": str(auth.user.id),
        },
    )
    audit(db, org, auth.user.id, "started", grant.connection_id)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        f"{org}.{nonce}",
        max_age=600,
        httponly=True,
        secure=cfg.gmail_redirect_uri.startswith("https:"),
        samesite="lax",
        path=cfg.api_v1_prefix + "/gmail/callback",
    )
    return {"authorization_url": gmail.authorization_url(cfg, state, verifier)}


async def reauthorize(db, org, session_id, actor):
    session = await SessionRepository(db).get_session(session_id)
    user = await UserRepository(db).get_by_id(actor)
    if (
        not session
        or not user
        or user.status != "active"
        or session.user_id != actor
        or session.revoked_at
        or ensure_utc(session.expires_at) <= now()
        or session.context_mode == "individual"
    ):
        raise HTTPException(403, "Active organization login required.")
    ctx = await _resolve_organization_context(
        AuthContext(user, session_id, org), db, org
    )
    return await check_admin(ctx, db)


@router.get("/callback", include_in_schema=False)
async def callback(request: Request, db: DB, cfg: Config):
    # No bearer or frontend callback: a one-use browser cookie binds the
    # initiating authenticated session to Google's top-level navigation.
    params = request.query_params
    request.scope["query_string"] = b""
    gmail.cipher(cfg)
    try:
        org_text, nonce = request.cookies.get(COOKIE, "").split(".", 1)
        org = uuid.UUID(org_text)
    except ValueError:
        raise HTTPException(400, "Invalid connection request.") from None
    await set_tenant_context(db, org)
    grant = await locked(db, org)
    if (
        not grant
        or grant.status != "pending"
        or ensure_utc(grant.updated) < now() - timedelta(minutes=10)
    ):
        raise HTTPException(400, "Expired or used connection request.")
    pending = gmail.unseal(cfg, grant)
    if (
        len(params.getlist("state")) != 1
        or not secrets.compare_digest(
            params["state"].encode(), pending["state"].encode()
        )
        or not secrets.compare_digest(nonce.encode(), pending["nonce"].encode())
    ):
        raise HTTPException(400, "Invalid connection request.")
    actor = uuid.UUID(pending["actor"])
    await reauthorize(db, org, uuid.UUID(pending["session"]), actor)
    try:
        if "error" in params or len(params.getlist("code")) != 1 or not params["code"]:
            raise gmail.GoogleError("denied")
        credentials = await gmail.tokens(
            cfg, code=params["code"], verifier=pending["verifier"]
        )
        grant.status = "active"
        grant.updated = now()
        gmail.seal(cfg, grant, credentials)
        audit(db, org, actor, "connected", grant.connection_id)
        result = PlainTextResponse(
            "Gmail connected. Close this tab and return to Organization Settings."
        )
    except gmail.GoogleError:
        audit(db, org, actor, "denied", grant.connection_id)
        await db.delete(grant)
        result = PlainTextResponse(
            "Gmail authorization failed. Close this tab and reconnect.", 400
        )
    await db.commit()
    result.delete_cookie(COOKIE, path=cfg.api_v1_prefix + "/gmail/callback")
    result.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'",
        }
    )
    return result


@router.post("/disconnect", dependencies=write)
async def disconnect(ctx: Admin, auth: Auth, db: DB, cfg: Config):
    gmail.cipher(cfg)
    org = ctx.organization.id
    grant = await locked(db, org)
    if grant:
        if grant.status in ("active", "disconnecting"):
            creds = gmail.unseal(cfg, grant)
            try:
                await gmail.revoke(creds["refresh"])
            except gmail.GoogleError:
                grant.status = "disconnecting"
                gmail.seal(cfg, grant, creds)
                audit(db, org, auth.user.id, "revocation_pending", grant.connection_id)
                await db.commit()
                raise HTTPException(
                    503,
                    "Sending disabled. Retry disconnect to revoke access at Google.",
                ) from None
        audit(db, org, auth.user.id, "disconnected", grant.connection_id)
        await db.delete(grant)
        await db.commit()
    return {"connected": False}


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["live_gmail"]
    confirmation: Literal["SEND REAL EMAIL"]
    digest: str
    expires: int


async def active(db, cfg, org):
    gmail.cipher(cfg)
    if not cfg.gmail_live_enabled:
        raise HTTPException(403, "Live Gmail delivery is disabled.")
    grant = await locked(db, org)
    if not grant or grant.status != "active":
        raise HTTPException(409, "Connect Gmail in Organization Settings.")
    return grant


@router.post("/campaigns/{campaign_id}/preview", dependencies=write)
async def preview(
    campaign_id: uuid.UUID,
    response: Response,
    ctx: Sender,
    auth: Auth,
    db: DB,
    cfg: Config,
):
    org = ctx.organization.id
    grant = await active(db, cfg, org)
    batch = await plan(db, org, campaign_id)
    expires = int(time.time()) + 300
    response.headers["Cache-Control"] = "no-store"
    return {
        "connection_id": grant.connection_id,
        "version": batch.version.version_number,
        "recipients": batch.recipients,
        "expires": expires,
        "digest": batch.digest(cfg, grant.connection_id, auth.session_id, expires),
    }


async def deliver(cfg, grant, raw):
    creds = gmail.unseal(cfg, grant)
    adapter = gmail.GmailAdapter()
    try:
        for attempt in range(2):
            if attempt or creds["expires"] <= time.time() + 60:
                creds = await gmail.tokens(cfg, refresh=creds["refresh"])
                gmail.seal(cfg, grant, creds)
            try:
                return await adapter.send(creds["access"], raw)
            except gmail.GoogleError as exc:
                if str(exc) != "unauthorized":
                    raise
        raise gmail.GoogleError("revoked")
    except gmail.GoogleError as exc:
        if str(exc) == "revoked":
            grant.status = "revoked"
            grant.ciphertext = ""
        return "unknown" if str(exc) == "unknown" else "rejected"


@router.post("/campaigns/{campaign_id}/send", dependencies=write)
async def send(
    campaign_id: uuid.UUID, body: Confirm, ctx: Sender, auth: Auth, db: DB, cfg: Config
):
    org = ctx.organization.id
    actor = auth.user.id
    grant = await active(db, cfg, org)
    connection = grant.connection_id
    batch = await plan(db, org, campaign_id)
    if body.expires <= time.time() or not secrets.compare_digest(
        body.digest.encode(),
        batch.digest(cfg, connection, auth.session_id, body.expires).encode(),
    ):
        raise HTTPException(409, "Preview expired or changed. Review again.")
    version = batch.version.id
    if await db.scalar(
        select(GmailDelivery.id)
        .where(
            GmailDelivery.organization_id == org, GmailDelivery.version_id == version
        )
        .limit(1)
    ):
        raise HTTPException(
            409, "This campaign version was already reserved. Check its audit history."
        )
    for window, limit in RATE_LIMITS:
        count = await db.scalar(
            select(func.count())
            .select_from(GmailDelivery)
            .where(
                GmailDelivery.organization_id == org,
                GmailDelivery.created >= now() - window,
            )
        )
        if count + len(batch.messages) > limit:
            raise HTTPException(429, "Organization Gmail delivery limit reached.")
    rows = [
        GmailDelivery(
            organization_id=org,
            version_id=version,
            connection_id=connection,
            member_id=member,
            status="reserved",
            created=now(),
        )
        for member in batch.messages
    ]
    db.add_all(rows)
    audit(db, org, actor, "reserved", connection, version=str(version), count=len(rows))
    # A crash after commit leaves a reservation, never an automatic replay.
    await db.commit()
    stopped = False
    results = []
    for delivery_id in [record.id for record in rows]:
        # Sessions use expire_on_commit=False. Drop cached identities so that
        # revoked membership, cancellation and changed recipients are re-read.
        db.expire_all()
        await set_tenant_context(db, org)
        row = await db.scalar(
            select(GmailDelivery)
            .where(
                GmailDelivery.organization_id == org,
                GmailDelivery.id == delivery_id,
                GmailDelivery.status == "reserved",
            )
            .with_for_update()
        )
        if not row:
            raise HTTPException(409, "Reservation unavailable. Check audit history.")
        row.status = "blocked"
        if not stopped:
            try:
                grant = await active(db, cfg, org)
                current = await reauthorize(db, org, auth.session_id, actor)
                if grant.connection_id != connection or not SEND_PERMISSIONS.issubset(
                    current.permissions
                ):
                    raise HTTPException(403, "Authorization changed.")
                checked = await plan(db, org, campaign_id)
                if (
                    checked.digest(cfg, connection, auth.session_id, body.expires)
                    != body.digest
                ):
                    raise HTTPException(409, "Recipients or content changed.")
                row.status = await deliver(cfg, grant, checked.messages[row.member_id])
                if grant.status == "revoked":
                    audit(db, org, actor, "revoked", connection)
            except HTTPException:
                row.status = "blocked"
            stopped = row.status != "accepted"
        audit(
            db,
            org,
            actor,
            row.status,
            connection,
            version=str(version),
            delivery=str(row.id),
            member=str(row.member_id),
        )
        results.append(row.status)
        await db.commit()
    return {
        key: results.count(key)
        for key in ("accepted", "rejected", "unknown", "blocked")
    }
