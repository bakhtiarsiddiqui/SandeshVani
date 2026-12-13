"""Recompute live recipients from approved data only. No arbitrary address input."""

import hashlib
import hmac
import json
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select

from app.distribution.gmail import GmailAdapter
from app.distribution.service import DistributionService
from app.distribution.simulator import HybridSimulationEngine
from app.models.audience_member import AudienceMember
from app.models.governance import AudienceSegmentVersion, CampaignVersion
from app.models.organization import Organization
from app.services.campaign_text import render
from app.services.governance_service import content_sha256

MAX_BATCH = 10


@dataclass
class Plan:
    version: CampaignVersion
    messages: dict
    recipients: list

    def digest(self, cfg, connection, session, expires):
        data = [
            str(connection),
            str(session),
            expires,
            str(self.version.id),
            self.version.content_hash,
            self.recipients,
        ]
        return hmac.new(
            cfg.gmail_token_key.encode(),
            json.dumps(data, sort_keys=True).encode(),
            hashlib.sha256,
        ).hexdigest()


async def plan(db, org, campaign_id):
    campaign, version = await DistributionService(
        db, org
    )._require_approved_campaign_version(campaign_id=campaign_id, version_id=None)
    snap = version.content_snapshot
    latest = await db.scalar(
        select(CampaignVersion.id)
        .where(
            CampaignVersion.organization_id == org,
            CampaignVersion.campaign_id == campaign_id,
        )
        .order_by(CampaignVersion.version_number.desc())
        .limit(1)
    )
    if (
        campaign.status != "approved"
        or latest != version.id
        or "email" not in snap["channels"]
        or "email" not in version.channels
        or snap["purpose_code"] != version.purpose_code
        or snap["segment_version_id"] != str(version.segment_version_id)
    ):
        raise HTTPException(409, "The latest version must be approved for email.")
    segment = await db.scalar(
        select(AudienceSegmentVersion).where(
            AudienceSegmentVersion.organization_id == org,
            AudienceSegmentVersion.id == version.segment_version_id,
        )
    )
    if not segment or content_sha256(segment.filter_ast) != snap["segment_filter_hash"]:
        raise HTTPException(409, "Approved segment mismatch.")
    _, eligible = await HybridSimulationEngine(db, org)._eligible_members_by_channel(
        version=version, channels=["email"], limit_per_channel=MAX_BATCH + 1
    )
    if len(eligible["email"]) > MAX_BATCH:
        raise HTTPException(
            409, "Live Gmail is limited to 10 recipients. Approve a smaller segment."
        )
    members = (
        await db.scalars(
            select(AudienceMember)
            .where(
                AudienceMember.organization_id == org,
                AudienceMember.id.in_([key for key, _ in eligible["email"]]),
            )
            .order_by(AudienceMember.id)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
    ).all()
    org_name = await db.scalar(select(Organization.name).where(Organization.id == org))
    messages = {}
    recipients = []
    seen = set()
    for member in members:
        lang = member.preferred_language
        if not member.email:
            continue
        if member.email.casefold() in seen:
            raise HTTPException(409, "Duplicate recipient address in segment.")
        seen.add(member.email.casefold())
        variant = snap["rendered_variants"]["email"].get(lang)
        if not variant or lang not in snap["languages"]:
            raise HTTPException(
                409, "Missing approved email language for an eligible recipient."
            )
        if isinstance(variant, str):
            variant = {"body": variant}
        subject = variant.get("subject") or snap["campaign"]["name"]
        content = {"subject": subject, "body": variant.get("body")}
        for key, value in content.items():
            if isinstance(value, str):
                resolved = render(
                    value, snap.get("campaign_values", {}), member, org_name
                )
                if resolved["missing"]:
                    raise HTTPException(
                        409,
                        "Unresolved campaign or recipient placeholders. "
                        "Review the approved version.",
                    )
                content[key] = resolved["text"]
        messages[member.id] = GmailAdapter().message(member.email, content)
        recipients.append(
            dict(id=str(member.id), address=member.email, language=lang, **content)
        )
    if not messages:
        raise HTTPException(
            409, "No eligible contacts with email, processing basis and consent."
        )
    return Plan(version, messages, recipients)
