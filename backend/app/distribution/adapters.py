"""Simulated channel delivery adapters implementing a uniform interface for
Milestone 3."""

from __future__ import annotations

import hashlib
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

SUPPORTED_CHANNELS: tuple[str, ...] = (
    "email",
    "sms",
    "whatsapp",
    "push",
    "web_broadcast",
)

DEFAULT_CHANNEL_DELIVERY_PROBS: dict[str, float] = {
    "email": 0.94,
    "sms": 0.96,
    "whatsapp": 0.93,
    "push": 0.89,
    "web_broadcast": 0.98,
}

DEFAULT_CHANNEL_ENGAGEMENT_RATES: dict[str, dict[str, float]] = {
    "email": {"open": 0.34, "click": 0.11, "read": 0.30, "response": 0.03},
    "sms": {"open": 0.78, "click": 0.14, "read": 0.72, "response": 0.05},
    "whatsapp": {"open": 0.84, "click": 0.24, "read": 0.79, "response": 0.14},
    "push": {"open": 0.42, "click": 0.16, "read": 0.36, "response": 0.04},
    "web_broadcast": {
        "view": 0.65,
        "interaction": 0.22,
        "participation": 0.09,
        "read": 0.58,
    },
}

DEFAULT_RETRY_BACKOFF_SECONDS: list[int] = [30, 60, 120]

TRANSIENT_FAILURE_REASONS: dict[str, tuple[str, ...]] = {
    "email": ("smtp_temp_deferral", "mailbox_rate_limited", "mx_connection_timeout"),
    "sms": (
        "carrier_congestion",
        "smpp_gateway_timeout",
        "handset_temporarily_unreachable",
    ),
    "whatsapp": ("whatsapp_rate_throttle", "media_cdn_timeout", "recipient_offline"),
    "push": ("apns_fcm_throttle", "device_token_sync_delay", "push_gateway_timeout"),
    "web_broadcast": ("edge_cache_busy", "portal_sync_retry"),
}

PERMANENT_FAILURE_REASONS: dict[str, tuple[str, ...]] = {
    "email": ("hard_bounce_invalid_address", "domain_rejected"),
    "sms": ("invalid_msisdn", "dnd_carrier_permanent_block"),
    "whatsapp": ("not_registered_on_whatsapp", "template_policy_rejected"),
    "push": ("unregistered_device_token", "app_uninstalled"),
    "web_broadcast": ("portal_channel_disabled",),
}


def deterministic_int_seed(seed_material: str) -> int:
    digest = hashlib.sha256(seed_material.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


@dataclass(frozen=True)
class AttemptRecord:
    status: str
    attempt_number: int
    failure_reason: str | None
    offset_ms: int


@dataclass(frozen=True)
class AdapterDeliveryOutcome:
    final_status: str
    retry_count: int
    failure_reason: str | None
    attempts: list[AttemptRecord]
    adapter_name: str
    simulated: bool = True


@dataclass(frozen=True)
class AdapterEngagementOutcome:
    event_type: str
    offset_ms: int
    metadata_json: dict[str, Any]


class BaseChannelAdapter(ABC):
    """Common channel adapter interface shared across all 5 Milestone 3 simulated
    adapters."""

    channel: str
    adapter_name: str
    simulated: bool = True
    max_body_chars: int = 4000

    @abstractmethod
    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        """Return validation warnings/errors without mutating external systems."""

    def simulate_delivery(
        self,
        *,
        rng: random.Random,
        delivery_prob: float,
        reachability_score: float,
        retry_backoff_seconds: list[int],
        max_retries: int,
    ) -> AdapterDeliveryOutcome:
        """Simulate deterministic delivery with transient retry transitions [30,
        60, 120]."""
        effective_prob = min(
            0.995, max(0.05, delivery_prob * (0.85 + 0.15 * reachability_score))
        )
        attempts: list[AttemptRecord] = [
            AttemptRecord(
                status="queued", attempt_number=0, failure_reason=None, offset_ms=0
            ),
            AttemptRecord(
                status="processing", attempt_number=1, failure_reason=None, offset_ms=15
            ),
        ]

        if rng.random() <= effective_prob:
            attempts.append(
                AttemptRecord(
                    status="delivered",
                    attempt_number=1,
                    failure_reason=None,
                    offset_ms=120,
                )
            )
            return AdapterDeliveryOutcome(
                final_status="delivered",
                retry_count=0,
                failure_reason=None,
                attempts=attempts,
                adapter_name=self.adapter_name,
            )

        # Initial attempt failed: determine permanent vs transient failure
        perm_pool = PERMANENT_FAILURE_REASONS.get(
            self.channel, ("permanent_delivery_error",)
        )
        trans_pool = TRANSIENT_FAILURE_REASONS.get(
            self.channel, ("transient_delivery_timeout",)
        )

        # 25% of initial failures are immediate permanent failures; remaining 75%
        # undergo retries
        if max_retries <= 0 or rng.random() < 0.25:
            reason = rng.choice(perm_pool)
            attempts.append(
                AttemptRecord(
                    status="failed",
                    attempt_number=1,
                    failure_reason=reason,
                    offset_ms=140,
                )
            )
            attempts.append(
                AttemptRecord(
                    status="permanently_failed",
                    attempt_number=1,
                    failure_reason=reason,
                    offset_ms=150,
                )
            )
            return AdapterDeliveryOutcome(
                final_status="permanently_failed",
                retry_count=0,
                failure_reason=reason,
                attempts=attempts,
                adapter_name=self.adapter_name,
            )

        last_reason = rng.choice(trans_pool)
        attempts.append(
            AttemptRecord(
                status="failed",
                attempt_number=1,
                failure_reason=last_reason,
                offset_ms=140,
            )
        )

        cumulative_ms = 200
        retries_used = 0
        # Exponential/configured backoff retries up to max_retries
        recovery_prob = min(0.85, max(0.35, effective_prob * 0.72))
        for attempt_idx in range(1, max_retries + 1):
            backoff_idx = (
                min(attempt_idx - 1, len(retry_backoff_seconds) - 1)
                if retry_backoff_seconds
                else 0
            )
            backoff_s = (
                retry_backoff_seconds[backoff_idx]
                if retry_backoff_seconds
                else 30 * (2 ** (attempt_idx - 1))
            )
            retries_used = attempt_idx
            attempts.append(
                AttemptRecord(
                    status="retrying",
                    attempt_number=attempt_idx + 1,
                    failure_reason=last_reason,
                    offset_ms=cumulative_ms,
                )
            )
            cumulative_ms += backoff_s * 1000
            if rng.random() <= recovery_prob:
                attempts.append(
                    AttemptRecord(
                        status="delivered",
                        attempt_number=attempt_idx + 1,
                        failure_reason=None,
                        offset_ms=cumulative_ms + 80,
                    )
                )
                return AdapterDeliveryOutcome(
                    final_status="delivered",
                    retry_count=retries_used,
                    failure_reason=None,
                    attempts=attempts,
                    adapter_name=self.adapter_name,
                )
            last_reason = rng.choice(trans_pool)

        perm_reason = f"{last_reason}_exhausted"
        attempts.append(
            AttemptRecord(
                status="permanently_failed",
                attempt_number=max_retries + 1,
                failure_reason=perm_reason,
                offset_ms=cumulative_ms + 100,
            )
        )
        return AdapterDeliveryOutcome(
            final_status="permanently_failed",
            retry_count=retries_used,
            failure_reason=perm_reason,
            attempts=attempts,
            adapter_name=self.adapter_name,
        )

    def simulate_engagement(
        self,
        *,
        rng: random.Random,
        channel_rates: dict[str, float],
        engagement_propensity: float,
        read_probability: float,
        response_probability: float,
    ) -> list[AdapterEngagementOutcome]:
        """Simulate realistic ordered engagement events for delivered messages."""
        events: list[AdapterEngagementOutcome] = []
        primary_type = "view" if self.channel == "web_broadcast" else "open"
        primary_rate = min(
            0.95, channel_rates.get(primary_type, 0.4) * engagement_propensity
        )
        if rng.random() > primary_rate:
            return events

        offset = rng.randint(500, 12_000)
        events.append(
            AdapterEngagementOutcome(
                event_type=primary_type,
                offset_ms=offset,
                metadata_json={"simulated": True, "channel": self.channel},
            )
        )

        # Read correlates with primary view/open & profile read probability
        read_rate = min(
            0.95, channel_rates.get("read", 0.35) * (0.6 + 0.5 * read_probability)
        )
        if rng.random() <= read_rate:
            offset += rng.randint(2_000, 20_000)
            events.append(
                AdapterEngagementOutcome(
                    event_type="read",
                    offset_ms=offset,
                    metadata_json={
                        "simulated": True,
                        "dwell_seconds": rng.randint(6, 45),
                    },
                )
            )

        # Click or interaction
        action_type = "interaction" if self.channel == "web_broadcast" else "click"
        action_rate = min(
            0.85, channel_rates.get(action_type, 0.15) * engagement_propensity
        )
        if rng.random() <= action_rate:
            offset += rng.randint(1_000, 30_000)
            events.append(
                AdapterEngagementOutcome(
                    event_type=action_type,
                    offset_ms=offset,
                    metadata_json={
                        "simulated": True,
                        "cta_target": "public_advisory_portal",
                    },
                )
            )

        # Response or participation
        reply_type = "participation" if self.channel == "web_broadcast" else "response"
        reply_rate = min(
            0.65, channel_rates.get(reply_type, 0.05) * (0.5 + response_probability)
        )
        if rng.random() <= reply_rate:
            offset += rng.randint(5_000, 60_000)
            events.append(
                AdapterEngagementOutcome(
                    event_type=reply_type,
                    offset_ms=offset,
                    metadata_json={"simulated": True, "action_type": reply_type},
                )
            )

        return events


class EmailSimAdapter(BaseChannelAdapter):
    channel = "email"
    adapter_name = "EmailSimAdapter"
    max_body_chars = 25000

    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        subject = (content.get("subject") or "").strip()
        body = (content.get("body") or "").strip()
        if not subject:
            issues.append(
                "Email subject missing; fallback headline applied in simulation."
            )
        if not body:
            issues.append("Email body empty.")
        return issues


class SmsSimAdapter(BaseChannelAdapter):
    channel = "sms"
    adapter_name = "SmsSimAdapter"
    max_body_chars = 480

    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        body = (content.get("body") or "").strip()
        if len(body) > self.max_body_chars:
            issues.append(
                f"SMS text length {len(body)} exceeds "
                f"{self.max_body_chars} char multi-segment limit."
            )
        return issues


class WhatsAppSimAdapter(BaseChannelAdapter):
    channel = "whatsapp"
    adapter_name = "WhatsAppSimAdapter"
    max_body_chars = 4096

    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        body = (content.get("body") or "").strip()
        if not body:
            issues.append("WhatsApp message template body empty.")
        return issues


class PushSimAdapter(BaseChannelAdapter):
    channel = "push"
    adapter_name = "PushSimAdapter"
    max_body_chars = 512

    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        body = (content.get("body") or "").strip()
        if len(body) > self.max_body_chars:
            issues.append(
                "Push notification payload exceeds compact 512 character limit."
            )
        return issues


class WebBroadcastSimAdapter(BaseChannelAdapter):
    channel = "web_broadcast"
    adapter_name = "WebBroadcastSimAdapter"
    max_body_chars = 50000

    def validate_payload(
        self, content: dict[str, Any], recipient: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        body = (content.get("body") or "").strip()
        if not body:
            issues.append("Web broadcast announcement body missing.")
        return issues


_ADAPTER_REGISTRY: dict[str, BaseChannelAdapter] = {
    "email": EmailSimAdapter(),
    "sms": SmsSimAdapter(),
    "whatsapp": WhatsAppSimAdapter(),
    "push": PushSimAdapter(),
    "web_broadcast": WebBroadcastSimAdapter(),
}


def get_channel_adapter(channel: str) -> BaseChannelAdapter:
    adapter = _ADAPTER_REGISTRY.get(channel)
    if adapter is None:
        raise ValueError(f"Unsupported distribution channel: {channel}")
    return adapter
