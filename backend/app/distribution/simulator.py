"""Hybrid simulation engine for Milestone 3 multichannel distribution, delivery,
engagement, and synthetic feedback."""

from __future__ import annotations

import logging
import random
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai.sentiment import analyze_and_optimize_tone
from app.distribution.adapters import (
    DEFAULT_CHANNEL_DELIVERY_PROBS,
    DEFAULT_CHANNEL_ENGAGEMENT_RATES,
    DEFAULT_RETRY_BACKOFF_SECONDS,
    SUPPORTED_CHANNELS,
    deterministic_int_seed,
    get_channel_adapter,
)
from app.models.audience_member import AudienceMember
from app.models.distribution import (
    CampaignFeedback,
    DeliveryEvent,
    DistributionJob,
    DistributionMessage,
    EngagementEvent,
    SimulationConfig,
    SimulationProfile,
)
from app.models.governance import (
    AudienceSegmentVersion,
    CampaignExecution,
    CampaignVersion,
    ChannelConsentEvent,
    ProcessingBasisEvent,
    SuppressionEvent,
)
from app.services.segment_filters import compile_segment_filter

logger = logging.getLogger(__name__)

BULK_INSERT_CHUNK_SIZE = 500

_POSITIVE_FEEDBACK_RE = re.compile(
    r"\b(?:helpful|thank|thanks|clear|useful|informative|timely|good|great|appreciate|easy|beneficial|supportive|well)\b"
    r"|धन्यवाद|स्पष्ट|मददगार|उपयोगी|अच्छा",
    re.I,
)
_NEGATIVE_FEEDBACK_RE = re.compile(
    r"\b(?:confusing|unclear|spam|late|delay|delayed|broken|bad|wrong|error|irrelevant|unhelpful|unreachable|failed|annoying)\b"
    r"|भ्रामक|गलत|देर|स्पैम|खराब",
    re.I,
)

_SYNTHETIC_FEEDBACK_TEMPLATES: dict[str, list[str]] = {
    "positive": [
        "Clear and helpful public advisory; helpline details worked promptly.",
        "Timely update in our preferred local language, easy to understand.",
        "Thank you for sharing verified dates and clinic locations clearly.",
    ],
    "neutral": [
        "Received the notice. Could include nearest ward office landmarks next time.",
        "Message received on schedule; sharing link with household members.",
    ],
    "negative": [
        "Alert arrived late and link took time to open on low bandwidth.",
        "Message felt unclear about exact registration deadline and location.",
    ],
}


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def classify_feedback_sentiment(
    *,
    feedback_text: str,
    channel: str,
    language: str,
) -> tuple[str, int]:
    """Deterministic sentiment categorization ('positive'|'neutral'|'negative',
    score 0..100)."""
    ai_res = analyze_and_optimize_tone(
        text=feedback_text,
        target_tone="Official",
        channel=channel if channel in {"email", "sms", "whatsapp", "push"} else "email",
        language=language,
    )
    pos_hits = len(_POSITIVE_FEEDBACK_RE.findall(feedback_text))
    neg_hits = len(_NEGATIVE_FEEDBACK_RE.findall(feedback_text))

    polarity = ai_res.sentiment_polarity.lower()
    if neg_hits > pos_hits or "negative" in polarity:
        category = "negative"
        score = max(12, min(42, 40 - neg_hits * 8))
    elif pos_hits > neg_hits or "positive" in polarity:
        category = "positive"
        score = min(98, max(72, 74 + pos_hits * 7))
    else:
        category = "neutral"
        score = min(69, max(46, int(round(ai_res.clarity_score * 0.65))))
    return category, score


@dataclass
class SimulationRunResult:
    execution: CampaignExecution
    processed_messages: int
    delivered_count: int
    retrying_recovered_count: int
    permanently_failed_count: int
    engagement_events_created: int
    feedback_created: int
    duration_ms: int


def _latest_event_subquery(
    model: type[ProcessingBasisEvent]
    | type[ChannelConsentEvent]
    | type[SuppressionEvent],
    *,
    organization_id: uuid.UUID,
    purpose_code: str | None = None,
    channel: str | None = None,
):
    if model is ProcessingBasisEvent:
        value_col = model.event_type
    elif model is ChannelConsentEvent:
        value_col = model.decision
    else:
        value_col = model.event_type

    stmt = select(value_col).where(
        model.organization_id == organization_id,
        model.audience_member_id == AudienceMember.id,
    )
    if purpose_code is not None and hasattr(model, "purpose_code"):
        stmt = stmt.where(model.purpose_code == purpose_code)
    if channel is not None:
        stmt = stmt.where(model.channel == channel)
    return (
        stmt.order_by(model.created_at.desc(), model.id.desc())
        .limit(1)
        .scalar_subquery()
    )


async def _chunked_insert(
    session: AsyncSession, model: Any, rows: list[dict[str, Any]]
) -> None:
    if not rows:
        return
    for i in range(0, len(rows), BULK_INSERT_CHUNK_SIZE):
        chunk = rows[i : i + BULK_INSERT_CHUNK_SIZE]
        # Pass mappings separately so SQLAlchemy uses the driver's executemany
        # path.  Building a distinct multi-row VALUES statement for every
        # chunk dominated the 10k-recipient accelerated simulation.
        await session.execute(insert(model), chunk)


class HybridSimulationEngine:
    """Executes deterministic hybrid distribution simulations with persisted
    events and bulk batching."""

    def __init__(self, session: AsyncSession, organization_id: uuid.UUID):
        self.session = session
        self.organization_id = organization_id

    async def _resolve_config(
        self,
        execution: CampaignExecution,
    ) -> tuple[dict[str, float], dict[str, dict[str, float]], int, list[int]]:
        cfg: SimulationConfig | None = None
        if execution.simulation_config_id is not None:
            cfg = await self.session.scalar(
                select(SimulationConfig).where(
                    SimulationConfig.organization_id == self.organization_id,
                    SimulationConfig.id == execution.simulation_config_id,
                )
            )
        if cfg is None:
            cfg = await self.session.scalar(
                select(SimulationConfig)
                .where(
                    SimulationConfig.organization_id == self.organization_id,
                    SimulationConfig.is_active.is_(True),
                )
                .order_by(SimulationConfig.version_number.desc())
                .limit(1)
            )
        if cfg is None:
            return (
                dict(DEFAULT_CHANNEL_DELIVERY_PROBS),
                {k: dict(v) for k, v in DEFAULT_CHANNEL_ENGAGEMENT_RATES.items()},
                3,
                list(DEFAULT_RETRY_BACKOFF_SECONDS),
            )
        delivery_probs = dict(DEFAULT_CHANNEL_DELIVERY_PROBS)
        delivery_probs.update(cfg.channel_delivery_probs or {})
        eng_rates = {k: dict(v) for k, v in DEFAULT_CHANNEL_ENGAGEMENT_RATES.items()}
        for ch, rates in (cfg.channel_engagement_rates or {}).items():
            if ch in eng_rates and isinstance(rates, dict):
                eng_rates[ch].update(rates)
        return (
            delivery_probs,
            eng_rates,
            int(cfg.max_retries),
            list(cfg.retry_backoff_seconds or DEFAULT_RETRY_BACKOFF_SECONDS),
        )

    async def _load_profiles(self) -> list[SimulationProfile]:
        result = await self.session.scalars(
            select(SimulationProfile)
            .where(SimulationProfile.organization_id == self.organization_id)
            .order_by(SimulationProfile.created_at.asc())
        )
        return list(result.all())

    async def _eligible_members_by_channel(
        self,
        *,
        version: CampaignVersion,
        channels: list[str],
        limit_per_channel: int,
    ) -> tuple[int, dict[str, list[tuple[uuid.UUID, str]]]]:
        segment = await self.session.scalar(
            select(AudienceSegmentVersion).where(
                AudienceSegmentVersion.organization_id == self.organization_id,
                AudienceSegmentVersion.id == version.segment_version_id,
            )
        )
        if segment is None:
            return 0, {ch: [] for ch in channels}

        filter_expr = compile_segment_filter(segment.filter_ast)
        total_segment_count = int(
            await self.session.scalar(
                select(func.count(AudienceMember.id)).where(
                    AudienceMember.organization_id == self.organization_id,
                    AudienceMember.status == "active",
                    filter_expr,
                )
            )
            or 0
        )

        basis_latest = _latest_event_subquery(
            ProcessingBasisEvent,
            organization_id=self.organization_id,
            purpose_code=version.purpose_code,
        )

        by_channel: dict[str, list[tuple[uuid.UUID, str]]] = {}
        for ch in channels:
            consent_latest = _latest_event_subquery(
                ChannelConsentEvent,
                organization_id=self.organization_id,
                purpose_code=version.purpose_code,
                channel=ch,
            )
            suppression_latest = _latest_event_subquery(
                SuppressionEvent,
                organization_id=self.organization_id,
                channel=ch,
            )
            rows = (
                await self.session.execute(
                    select(AudienceMember.id, AudienceMember.preferred_language)
                    .where(
                        AudienceMember.organization_id == self.organization_id,
                        AudienceMember.status == "active",
                        filter_expr,
                        basis_latest == "established",
                        consent_latest == "granted",
                        func.coalesce(suppression_latest, "") != "suppressed",
                    )
                    .order_by(AudienceMember.created_at.asc(), AudienceMember.id.asc())
                    .limit(limit_per_channel)
                )
            ).all()
            by_channel[ch] = [(r[0], r[1] or "en") for r in rows]

        return total_segment_count, by_channel

    async def run_execution(
        self,
        *,
        execution: CampaignExecution,
        job: DistributionJob | None = None,
        include_engagement: bool = True,
        include_feedback: bool = True,
    ) -> SimulationRunResult:
        t0 = time.monotonic()
        if execution.status == "cancelled":
            return SimulationRunResult(
                execution=execution,
                processed_messages=0,
                delivered_count=0,
                retrying_recovered_count=0,
                permanently_failed_count=0,
                engagement_events_created=0,
                feedback_created=0,
                duration_ms=0,
            )

        # Idempotent guard: if already completed with existing messages, summarize
        # without duplicating
        existing_msg_count = int(
            await self.session.scalar(
                select(func.count(DistributionMessage.id)).where(
                    DistributionMessage.organization_id == self.organization_id,
                    DistributionMessage.execution_id == execution.id,
                )
            )
            or 0
        )
        if execution.status == "completed" and existing_msg_count > 0:
            delivered_existing = int(
                await self.session.scalar(
                    select(func.count(DistributionMessage.id)).where(
                        DistributionMessage.organization_id == self.organization_id,
                        DistributionMessage.execution_id == execution.id,
                        DistributionMessage.status == "delivered",
                    )
                )
                or 0
            )
            perm_existing = int(
                await self.session.scalar(
                    select(func.count(DistributionMessage.id)).where(
                        DistributionMessage.organization_id == self.organization_id,
                        DistributionMessage.execution_id == execution.id,
                        DistributionMessage.status == "permanently_failed",
                    )
                )
                or 0
            )
            return SimulationRunResult(
                execution=execution,
                processed_messages=existing_msg_count,
                delivered_count=delivered_existing,
                retrying_recovered_count=0,
                permanently_failed_count=perm_existing,
                engagement_events_created=0,
                feedback_created=0,
                duration_ms=0,
            )

        version = await self.session.scalar(
            select(CampaignVersion).where(
                CampaignVersion.organization_id == self.organization_id,
                CampaignVersion.id == execution.campaign_version_id,
            )
        )
        if version is None:
            raise ValueError("Campaign version not found for execution")

        now_utc = datetime.now(UTC)
        execution.status = "processing"
        if execution.started_at is None:
            execution.started_at = now_utc
        if job is not None:
            job.status = "processing"
            job.attempt_count = int(job.attempt_count or 0) + 1
        await self.session.flush()

        channels = [
            c
            for c in (execution.channels or list(version.channels))
            if c in SUPPORTED_CHANNELS
        ]
        if not channels:
            channels = ["sms"]
        languages = list(execution.languages or list(version.languages) or ["en"])
        target_size = max(1, int(execution.target_audience_size or 10_000))
        audience_mode = execution.audience_mode or "hybrid"
        seed_base = (
            execution.deterministic_seed or f"{self.organization_id}:{execution.id}"
        )

        (
            delivery_probs,
            eng_rates,
            max_retries,
            retry_backoff,
        ) = await self._resolve_config(execution)
        profiles = await self._load_profiles()

        execution.config_snapshot = {
            "delivery_probs": {ch: delivery_probs.get(ch, 0.92) for ch in channels},
            "engagement_rates": {ch: eng_rates.get(ch, {}) for ch in channels},
            "max_retries": max_retries,
            "retry_backoff_seconds": retry_backoff,
            "audience_mode": audience_mode,
            "target_audience_size": target_size,
            "simulation_speed": execution.execution_speed,
        }

        segment_total, eligible_by_channel = await self._eligible_members_by_channel(
            version=version,
            channels=channels,
            limit_per_channel=target_size,
        )

        existing_member_union: set[uuid.UUID] = set()
        for m_list in eligible_by_channel.values():
            for m_id, _ in m_list:
                existing_member_union.add(m_id)

        msg_rows: list[dict[str, Any]] = []
        del_event_rows: list[dict[str, Any]] = []
        eng_event_rows: list[dict[str, Any]] = []
        feedback_candidates: list[tuple[uuid.UUID, str, str, int]] = []

        delivered_count = 0
        retrying_recovered_count = 0
        permanently_failed_count = 0
        unique_recipients: set[str] = set()

        master_rng = random.Random(deterministic_int_seed(seed_base))

        # Distribute target_size synthetic/hybrid recipients across selected
        # channels evenly or per-recipient
        # Using 1 recipient = N selected channels capped efficiently?
        # Wait: target_size = recipient count (10,000 recipients). Creating 1
        # message per (recipient, primary-or-selected channels)
        # If multiple channels selected, let's ensure every selected channel
        # receives balanced representation
        # or if target_size <= 2500, send across ALL selected channels; otherwise
        # still distribute per-recipient across all selected channels up to 5
        # channels cleanly with bulk inserts!
        # Actually with chunked INSERT size=500, 10,000 recipients * 1..5 channels
        # = 10k..50k rows inserts in <1.5s!
        for ch_idx, ch in enumerate(channels):
            adapter = get_channel_adapter(ch)
            ch_prob = float(delivery_probs.get(ch, 0.92))
            ch_rates = eng_rates.get(ch, {})
            recipients_for_ch: list[
                tuple[
                    uuid.UUID | None,
                    str | None,
                    str,
                    str,
                    bool,
                    SimulationProfile | None,
                ]
            ] = []

            if audience_mode in {"existing", "hybrid"}:
                for member_id, pref_lang in eligible_by_channel.get(ch, []):
                    lang = pref_lang if pref_lang in languages else languages[0]
                    recipients_for_ch.append(
                        (member_id, None, f"member:{member_id}", lang, False, None)
                    )

            remaining_for_ch = max(0, target_size - len(recipients_for_ch))
            if audience_mode in {"synthetic", "hybrid"} and remaining_for_ch > 0:
                exec_tag = str(execution.id).split("-")[0]
                for syn_idx in range(remaining_for_ch):
                    profile = (
                        profiles[(syn_idx + ch_idx) % len(profiles)]
                        if profiles
                        else None
                    )
                    lang = (
                        profile.preferred_language
                        if profile is not None
                        and profile.preferred_language in languages
                        else languages[(syn_idx + ch_idx) % len(languages)]
                    )
                    syn_ref = f"sim-{exec_tag}-{syn_idx:06d}"
                    recipients_for_ch.append(
                        (None, syn_ref, syn_ref, lang, True, profile)
                    )

            for r_idx, (
                member_id,
                syn_ref,
                recip_key,
                lang,
                is_syn,
                profile,
            ) in enumerate(recipients_for_ch):
                unique_recipients.add(recip_key)
                msg_seed = f"{seed_base}:{ch}:{recip_key}"
                msg_rng = random.Random(deterministic_int_seed(msg_seed))

                reachability = (
                    float(profile.reachability_score) if profile is not None else 0.95
                )
                eng_prop = (
                    float(profile.engagement_propensity) if profile is not None else 1.0
                )
                read_prob = (
                    float(profile.read_probability) if profile is not None else 0.60
                )
                resp_prob = (
                    float(profile.response_probability) if profile is not None else 0.15
                )

                outcome = adapter.simulate_delivery(
                    rng=msg_rng,
                    delivery_prob=ch_prob,
                    reachability_score=reachability,
                    retry_backoff_seconds=retry_backoff,
                    max_retries=max_retries,
                )

                msg_id = uuid.uuid4()
                delivered_at = None
                if outcome.final_status == "delivered":
                    delivered_count += 1
                    if outcome.retry_count > 0:
                        retrying_recovered_count += 1
                    delivered_at = now_utc + timedelta(
                        milliseconds=outcome.attempts[-1].offset_ms
                    )
                else:
                    permanently_failed_count += 1

                msg_rows.append(
                    {
                        "id": msg_id,
                        "organization_id": self.organization_id,
                        "execution_id": execution.id,
                        "job_id": job.id if job is not None else None,
                        "audience_member_id": member_id,
                        "synthetic_recipient_ref": syn_ref,
                        "recipient_key": recip_key,
                        "simulation_profile_id": profile.id
                        if profile is not None
                        else None,
                        "is_synthetic": is_syn,
                        "channel": ch,
                        "language": lang,
                        "status": outcome.final_status,
                        "retry_count": outcome.retry_count,
                        "next_retry_at": None,
                        "failure_reason": outcome.failure_reason,
                        "deterministic_seed": msg_seed[:64],
                        "simulated": True,
                        "delivered_at": delivered_at,
                        "created_at": now_utc,
                        "updated_at": now_utc,
                    }
                )

                for att in outcome.attempts:
                    del_event_rows.append(
                        {
                            "id": uuid.uuid4(),
                            "organization_id": self.organization_id,
                            "execution_id": execution.id,
                            "message_id": msg_id,
                            "status": att.status,
                            "attempt_number": att.attempt_number,
                            "failure_reason": att.failure_reason,
                            "adapter_name": outcome.adapter_name,
                            "metadata_json": {
                                "channel": ch,
                                "simulated": True,
                                "retry_count": outcome.retry_count,
                            },
                            "simulated": True,
                            "occurred_at": now_utc
                            + timedelta(milliseconds=att.offset_ms),
                        }
                    )

                if include_engagement and outcome.final_status == "delivered":
                    eng_outcomes = adapter.simulate_engagement(
                        rng=msg_rng,
                        channel_rates=ch_rates,
                        engagement_propensity=eng_prop,
                        read_probability=read_prob,
                        response_probability=resp_prob,
                    )
                    for eng in eng_outcomes:
                        eng_event_rows.append(
                            {
                                "id": uuid.uuid4(),
                                "organization_id": self.organization_id,
                                "execution_id": execution.id,
                                "message_id": msg_id,
                                "recipient_key": recip_key,
                                "channel": ch,
                                "language": lang,
                                "event_type": eng.event_type,
                                "metadata_json": eng.metadata_json,
                                "simulated": True,
                                "occurred_at": (delivered_at or now_utc)
                                + timedelta(milliseconds=eng.offset_ms),
                            }
                        )
                        if (
                            eng.event_type in {"response", "participation"}
                            and len(feedback_candidates) < 25
                        ):
                            feedback_candidates.append((msg_id, ch, lang, r_idx))

        await _chunked_insert(self.session, DistributionMessage, msg_rows)
        await _chunked_insert(self.session, DeliveryEvent, del_event_rows)
        await _chunked_insert(self.session, EngagementEvent, eng_event_rows)

        feedback_rows: list[dict[str, Any]] = []
        if include_feedback:
            # Ensure at least a small deterministic sample (3-15 items) even for
            # small test runs
            if not feedback_candidates and msg_rows:
                for row in msg_rows[: min(3, len(msg_rows))]:
                    if row["status"] == "delivered":
                        feedback_candidates.append(
                            (row["id"], row["channel"], row["language"], 0)
                        )
            for idx, (msg_id, ch, lang, _) in enumerate(feedback_candidates[:15]):
                roll = master_rng.random()
                if roll < 0.62:
                    bucket = "positive"
                elif roll < 0.85:
                    bucket = "neutral"
                else:
                    bucket = "negative"
                text_tpl = _SYNTHETIC_FEEDBACK_TEMPLATES[bucket][
                    idx % len(_SYNTHETIC_FEEDBACK_TEMPLATES[bucket])
                ]
                sentiment_cat, sentiment_score = classify_feedback_sentiment(
                    feedback_text=text_tpl,
                    channel=ch,
                    language=lang,
                )
                feedback_rows.append(
                    {
                        "id": uuid.uuid4(),
                        "organization_id": self.organization_id,
                        "execution_id": execution.id,
                        "message_id": msg_id,
                        "channel": ch,
                        "language": lang,
                        "source": "synthetic",
                        "feedback_text": text_tpl,
                        "sentiment_category": sentiment_cat,
                        "sentiment_score": sentiment_score,
                        "simulated": True,
                        "submitted_by_user_id": None,
                        "created_at": now_utc,
                    }
                )
            await _chunked_insert(self.session, CampaignFeedback, feedback_rows)

        execution.target_recipients = max(segment_total, len(unique_recipients))
        execution.eligible_recipients = len(unique_recipients)
        execution.excluded_recipients = max(
            0, segment_total - len(existing_member_union)
        )
        execution.delivery_intents = len(msg_rows)
        execution.delivered_count = delivered_count
        execution.failed_count = permanently_failed_count
        execution.status = "completed"
        execution.completed_at = datetime.now(UTC)

        if job is not None:
            job.status = "completed"
            job.completed_at = execution.completed_at

        await self.session.flush()
        duration_ms = int((time.monotonic() - t0) * 1000)

        return SimulationRunResult(
            execution=execution,
            processed_messages=len(msg_rows),
            delivered_count=delivered_count,
            retrying_recovered_count=retrying_recovered_count,
            permanently_failed_count=permanently_failed_count,
            engagement_events_created=len(eng_event_rows),
            feedback_created=len(feedback_rows),
            duration_ms=duration_ms,
        )
