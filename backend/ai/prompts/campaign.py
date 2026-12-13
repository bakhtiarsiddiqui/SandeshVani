"""Campaign message prompt builders with content-type specialization, variations,
and regeneration."""

from __future__ import annotations

from ai.schemas import CHANNEL_LIMITS, CONTENT_TYPE_LABELS, CampaignBrief

CONTENT_TYPE_GUIDANCE: dict[str, str] = {
    "public_announcement": (
        "Structure as an official public announcement: "
        "clear institutional attribution, "
        "direct headline statement, and essential public action details."
    ),
    "emergency_notice": (
        "Structure as an urgent safety/emergency public "
        "notice: lead with immediate priority, "
        "state exact protective action and verified "
        "helpline prominently without inducing panic."
    ),
    "event_invitation": (
        "Structure as a welcoming community event "
        "invitation: highlight the event purpose, "
        "exact date, venue, free/fee entry, and helpline for registration or queries."
    ),
    "public_service_reminder": (
        "Structure as a concise public service reminder: emphasize the deadline/date, "
        "service access point, and clear citizen checklist without bureaucracy."
    ),
    "awareness_campaign": (
        "Structure as an educational awareness campaign "
        "message: pair preventive public guidance "
        "with concrete benefit and exact verified helpline/venue details."
    ),
}

_SYSTEM = """\
You are SandeshVani's campaign copywriter for public institutions. Your sole \
job is to write \
accurate, citizen-ready draft messages grounded strictly in supplied \
institutional facts.
Follow these rules strictly:
1. Return exactly one JSON object:
   {"text":"primary draft","variations":[{"label":"Direct & Concise",\
"text":"..."},{"label":"Detailed & Structured","text":"..."},\
{"label":"Community-Friendly","text":"..."}]}
   with NO markdown code fences or commentary outside JSON.
2. Include ALL key facts verbatim as supplied (exact event, date, venue, cost, \
contact — do NOT alter numbers or paraphrase dates/contacts).
3. Keep every variation strictly within the character limit for the channel.
4. Match the requested content type, target language script, and tone.
5. Never invent dates, URLs, phone numbers, prices, venues, or institutional \
claims not given in the brief.
6. Drafts are prepared for human-in-the-loop review — never claim autonomous \
publication.\
"""


def build_campaign_system_prompt() -> str:
    """Return the system instruction string."""
    return _SYSTEM


def build_campaign_user_prompt(brief: CampaignBrief) -> str:
    """Build the user-facing prompt from a CampaignBrief."""
    limit = CHANNEL_LIMITS.get(brief.channel, 10_000)
    kf = brief.key_facts
    content_type_label = CONTENT_TYPE_LABELS.get(
        brief.content_type, "Public Announcement"
    )
    type_guidance = CONTENT_TYPE_GUIDANCE.get(
        brief.content_type, CONTENT_TYPE_GUIDANCE["public_announcement"]
    )

    lines = [
        f"Content Type: {content_type_label} ({brief.content_type})",
        f"Content Type Guidance: {type_guidance}",
        f"Channel: {brief.channel} (max {limit} characters per variation)",
        f"Language: {brief.language}",
        f"Tone: {brief.tone}",
    ]
    if brief.campaign_name:
        lines.append(f"Campaign: {brief.campaign_name}")
    if brief.objective:
        lines.append(f"Communication objective: {brief.objective}")
    if brief.audience_profile:
        lines.append(f"Audience Focus (non-PII metadata): {brief.audience_profile}")

    lines.extend(
        [
            "",
            "Key facts to include verbatim:",
            f"  Event: {kf.event}",
            f"  Date: {kf.date}",
            f"  Venue: {kf.venue}",
            f"  Cost: {kf.cost}",
            f"  Contact: {kf.contact}",
        ]
    )

    if brief.regeneration_instructions:
        lines.extend(
            [
                "",
                "Regeneration Instructions from Reviewer:",
                f"  {brief.regeneration_instructions}",
            ]
        )
        if brief.previous_text:
            lines.extend(
                [
                    "Previous Draft (preserve verified facts while "
                    "applying instructions):",
                    f"  {brief.previous_text}",
                ]
            )

    lines.extend(
        [
            "",
            "Use plain text, no HTML. Write natural, complete sentences.",
            "Copy these exact strings into EACH draft including the primary text:",
            f'Event "{kf.event}", date "{kf.date}", venue "{kf.venue}", '
            f'cost "{kf.cost}", contact "{kf.contact}".',
            "Use different opening sentences. Do not just list the fields.",
            "The primary text must be a full message identical to the first option.",
            "Keep the date in its original format. Do not translate or reformat it.",
            f"Generate 3 distinct {brief.channel} variations in {brief.language} now:",
        ]
    )
    return "\n".join(lines)
