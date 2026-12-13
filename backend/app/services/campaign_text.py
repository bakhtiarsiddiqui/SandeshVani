"""Pure template operations. No provider, database or inferred fact values."""

import re
from collections import Counter

CAMPAIGN = frozenset(
    {
        "event",
        "date",
        "location",
        "venue",
        "district",
        "cost",
        "contact",
        "village_name",
        "time",
    }
)
RECIPIENT = {
    "name": "full_name",
    "recipient_name": "full_name",
    "full_name": "full_name",
    "city": "city",
    "recipient_district": "district",
    "state_code": "state_code",
}
REGISTRY = CAMPAIGN | RECIPIENT.keys() | {"organization"}
TOKEN = re.compile(r"{{([a-z][a-z0-9_]*)}}")
INVALID = re.compile(r"[{}]|\[(?:INSERT|FILL)\b|___", re.I)


def render(text, values, member=None, organization=None):
    missing = {}

    def replace(match):
        key = match[1]
        if key in CAMPAIGN:
            value, scope = values.get(key), "campaign"
        elif key in RECIPIENT:
            value, scope = getattr(member, RECIPIENT[key], None), "recipient"
        elif key == "organization":
            value, scope = organization, "organization"
        else:
            value, scope = None, "unsupported"
        if isinstance(value, str) and value.strip() and not INVALID.search(value):
            return value.strip()
        missing[key] = scope
        return match[0]

    result = TOKEN.sub(replace, text)
    if INVALID.search(TOKEN.sub("", text)):
        missing["invalid syntax"] = "unsupported"
    return {"text": result, "missing": missing}


def protect(text):
    """One opaque marker per occurrence. Reject substitutions and additions."""
    tokens = []

    def mask(m):
        tokens.append(m[0])
        return f"__SVPH{len(tokens)}__"

    if "__SVPH" in text or re.search(r"{{|}}", TOKEN.sub("", text)):
        raise ValueError("Invalid placeholder syntax")
    masked = TOKEN.sub(mask, text)

    def restore(reply):
        for index, token in enumerate(tokens, 1):
            reply = reply.replace(f"__SVPH{index}__", token)
        if (
            "__SVPH" in reply
            or Counter(m[0] for m in TOKEN.finditer(reply)) != Counter(tokens)
            or re.search(r"[{}]", TOKEN.sub("", reply))
        ):
            raise ValueError(
                "Translation changed placeholders. Retry or review the source."
            )
        return reply

    return masked, restore


def validate_submission(snapshot):
    """Recipient and tenant bindings stay late-bound. All other values need review."""
    for variants in snapshot["rendered_variants"].values():
        for variant in variants.values():
            fields = (variant,) if isinstance(variant, str) else variant.values()
            for text in fields:
                if isinstance(text, str):
                    pending = render(text, snapshot.get("campaign_values", {}))[
                        "missing"
                    ]
                    if set(pending.values()) - {"recipient", "organization"}:
                        raise ValueError(
                            "Resolve campaign and unsupported placeholders "
                            "before submitting for approval."
                        )


def record_fact_review(snapshot):
    """Bind checks to this immutable version, including after content revisions."""
    from ai.schemas import GeneratedDraft
    from ai.validators import check_key_facts_present, check_unverified_claims

    facts = snapshot.get("brief_facts")
    if not facts:
        return
    issues = {}
    for channel, variants in snapshot["rendered_variants"].items():
        for lang, variant in variants.items():
            if isinstance(variant, str):
                text = variant
            else:
                text = " ".join(v for v in variant.values() if isinstance(v, str))
            text = render(text, snapshot.get("campaign_values", {}))["text"]
            draft = GeneratedDraft.build(lang, channel, text, "review", "rules")
            warnings = check_key_facts_present(draft, facts) + check_unverified_claims(
                draft, facts
            )
            if warnings:
                issues[f"{channel} · {lang}"] = warnings
    snapshot["fact_warnings"] = issues
