"""Milestone 3 schemas for scheduling, multichannel distribution, hybrid
simulation, engagement, feedback, and analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

Channel = Literal["email", "sms", "whatsapp", "push", "web_broadcast"]
Language = Literal["en", "hi", "mr", "pa", "ta", "te", "bn", "gu", "kn"]
ScheduleType = Literal["immediate", "once", "daily", "weekly", "monthly"]
ScheduleStatus = Literal["active", "paused", "completed", "cancelled"]
SimulationSpeed = Literal["real_time", "accelerated", "instant"]
AudienceMode = Literal["existing", "synthetic", "hybrid"]
ExecutionMode = Literal["mock", "hybrid_sim"]
ExecutionStatus = Literal[
    "queued", "scheduled", "processing", "paused", "completed", "failed", "cancelled"
]
MessageStatus = Literal[
    "queued",
    "processing",
    "delivered",
    "failed",
    "pending",
    "retrying",
    "permanently_failed",
    "cancelled",
]
FeedbackSource = Literal["synthetic", "real"]
SentimentCategory = Literal["positive", "neutral", "negative"]


class SimulationProfileCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    preferred_language: Language = "hi"
    preferred_channel: Channel = "whatsapp"
    engagement_propensity: float = Field(default=1.0, ge=0.0, le=2.0)
    reachability_score: float = Field(default=0.95, ge=0.0, le=1.0)
    read_probability: float = Field(default=0.60, ge=0.0, le=1.0)
    response_probability: float = Field(default=0.15, ge=0.0, le=1.0)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class SimulationProfileUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    preferred_language: Language | None = None
    preferred_channel: Channel | None = None
    engagement_propensity: float | None = Field(default=None, ge=0.0, le=2.0)
    reachability_score: float | None = Field(default=None, ge=0.0, le=1.0)
    read_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    response_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata_json: dict[str, Any] | None = None


class SimulationProfileResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    description: str | None
    preferred_language: str
    preferred_channel: str
    engagement_propensity: float
    reachability_score: float
    read_probability: float
    response_probability: float
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SimulationConfigCreate(BaseModel):
    name: str = Field(default="Hybrid Simulation Config", min_length=2, max_length=150)
    default_audience_size: int = Field(default=10_000, ge=1, le=250_000)
    audience_mode: AudienceMode = "hybrid"
    simulation_speed: SimulationSpeed = "accelerated"
    channel_delivery_probs: dict[Channel, float] | None = None
    channel_engagement_rates: dict[Channel, dict[str, float]] | None = None
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_backoff_seconds: list[int] = Field(
        default_factory=lambda: [30, 60, 120], min_length=1, max_length=10
    )
    is_active: bool = True


class SimulationConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    default_audience_size: int | None = Field(default=None, ge=1, le=250_000)
    audience_mode: AudienceMode | None = None
    simulation_speed: SimulationSpeed | None = None
    channel_delivery_probs: dict[Channel, float] | None = None
    channel_engagement_rates: dict[Channel, dict[str, float]] | None = None
    max_retries: int | None = Field(default=None, ge=0, le=10)
    retry_backoff_seconds: list[int] | None = Field(
        default=None, min_length=1, max_length=10
    )
    is_active: bool | None = None


class SimulationConfigResponse(BaseModel):
    id: UUID
    organization_id: UUID
    version_number: int
    name: str
    default_audience_size: int
    audience_mode: str
    simulation_speed: str
    channel_delivery_probs: dict[str, Any]
    channel_engagement_rates: dict[str, Any]
    max_retries: int
    retry_backoff_seconds: list[int]
    is_active: bool
    created_by: UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ScheduleCreate(BaseModel):
    campaign_id: UUID
    campaign_version_id: UUID | None = None
    simulation_config_id: UUID | None = None
    schedule_type: ScheduleType = "once"
    timezone_name: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)
    scheduled_at_utc: datetime | None = None
    recurrence_rule: dict[str, Any] | None = None
    channels: list[Channel] = Field(min_length=1, max_length=5)
    languages: list[Language] = Field(min_length=1, max_length=9)
    audience_mode: AudienceMode = "hybrid"
    target_audience_size: int = Field(default=10_000, ge=1, le=250_000)
    simulation_speed: SimulationSpeed = "accelerated"
    deterministic_seed: str | None = Field(default=None, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=128)


class ScheduleUpdate(BaseModel):
    status: ScheduleStatus | None = None
    timezone_name: str | None = Field(default=None, min_length=2, max_length=64)
    scheduled_at_utc: datetime | None = None
    next_run_at_utc: datetime | None = None
    recurrence_rule: dict[str, Any] | None = None
    channels: list[Channel] | None = Field(default=None, min_length=1, max_length=5)
    languages: list[Language] | None = Field(default=None, min_length=1, max_length=9)
    audience_mode: AudienceMode | None = None
    target_audience_size: int | None = Field(default=None, ge=1, le=250_000)
    simulation_speed: SimulationSpeed | None = None


class ScheduleResponse(BaseModel):
    id: UUID
    organization_id: UUID
    campaign_id: UUID
    campaign_version_id: UUID
    simulation_config_id: UUID | None
    schedule_type: str
    status: str
    timezone_name: str
    scheduled_at_utc: datetime
    next_run_at_utc: datetime | None
    last_run_at_utc: datetime | None
    recurrence_rule: dict[str, Any] | None
    channels: list[str]
    languages: list[str]
    audience_mode: str
    target_audience_size: int
    simulation_speed: str
    deterministic_seed: str | None
    idempotency_key: str | None
    occurrence_count: int
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CampaignExecuteRequest(BaseModel):
    campaign_version_id: UUID | None = None
    simulation_config_id: UUID | None = None
    channels: list[Channel] | None = Field(default=None, min_length=1, max_length=5)
    languages: list[Language] | None = Field(default=None, min_length=1, max_length=9)
    audience_mode: AudienceMode = "hybrid"
    target_audience_size: int = Field(default=10_000, ge=1, le=250_000)
    simulation_speed: SimulationSpeed = "accelerated"
    deterministic_seed: str | None = Field(default=None, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=128)
    run_immediately: bool = True


class CampaignDuplicateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)


class CampaignDuplicateResponse(BaseModel):
    source_campaign_id: UUID
    campaign_id: UUID
    campaign_version_id: UUID
    title: str
    status: str


class DistributionExecutionResponse(BaseModel):
    id: UUID
    organization_id: UUID
    campaign_id: UUID | None
    campaign_version_id: UUID
    schedule_id: UUID | None
    simulation_config_id: UUID | None
    execution_mode: str
    execution_speed: str
    audience_mode: str
    target_audience_size: int
    channels: list[str]
    languages: list[str]
    deterministic_seed: str | None
    idempotency_key: str | None
    status: str
    simulated: bool = True
    initiated_by: UUID | None
    scheduled_for: datetime | None
    started_at: datetime | None
    paused_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None
    delivered_count: int = 0
    failed_count: int = 0
    summary: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class DistributionMessageResponse(BaseModel):
    id: UUID
    organization_id: UUID
    execution_id: UUID
    job_id: UUID | None
    audience_member_id: UUID | None
    synthetic_recipient_ref: str | None
    recipient_key: str
    simulation_profile_id: UUID | None
    is_synthetic: bool
    channel: str
    language: str
    status: str
    retry_count: int
    next_retry_at: datetime | None
    failure_reason: str | None
    deterministic_seed: str
    simulated: bool
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DeliveryEventResponse(BaseModel):
    id: UUID
    organization_id: UUID
    execution_id: UUID
    message_id: UUID
    status: str
    attempt_number: int
    failure_reason: str | None
    adapter_name: str
    metadata_json: dict[str, Any]
    simulated: bool
    occurred_at: datetime

    model_config = {"from_attributes": True}


class EngagementEventResponse(BaseModel):
    id: UUID
    organization_id: UUID
    execution_id: UUID
    message_id: UUID
    recipient_key: str
    channel: str
    language: str
    event_type: str
    metadata_json: dict[str, Any]
    simulated: bool
    occurred_at: datetime

    model_config = {"from_attributes": True}


class MessageEventsResponse(BaseModel):
    message: DistributionMessageResponse
    delivery_events: list[DeliveryEventResponse]
    engagement_events: list[EngagementEventResponse]


class MessageListResponse(BaseModel):
    items: list[DistributionMessageResponse]
    total: int
    limit: int
    offset: int


class FeedbackCreate(BaseModel):
    execution_id: UUID
    channel: Channel
    language: Language = "en"
    feedback_text: str = Field(min_length=3, max_length=2000)
    source: FeedbackSource = "real"
    message_id: UUID | None = None


class FeedbackResponse(BaseModel):
    id: UUID
    organization_id: UUID
    execution_id: UUID
    message_id: UUID | None
    channel: str
    language: str
    source: str
    feedback_text: str
    sentiment_category: str
    sentiment_score: int
    simulated: bool
    submitted_by_user_id: UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChannelMetricBreakdown(BaseModel):
    channel: str
    total_messages: int
    delivered: int
    failed: int
    retrying: int
    permanently_failed: int
    queued: int
    cancelled: int
    delivery_rate: float
    engagement_count: int
    engagement_rate: float
    events_by_type: dict[str, int]


class LanguageMetricBreakdown(BaseModel):
    language: str
    total_messages: int
    delivered: int
    failed: int
    permanently_failed: int
    delivery_rate: float
    engagement_count: int
    engagement_rate: float


class TimelineBucket(BaseModel):
    bucket_label: str
    delivered: int
    failed: int
    engagement: int


class FeedbackSummary(BaseModel):
    total: int
    synthetic_count: int
    real_count: int
    positive: int
    neutral: int
    negative: int
    average_score: float


class AnalyticsSummaryResponse(BaseModel):
    execution_id: UUID
    campaign_id: UUID | None
    campaign_title: str | None = None
    execution_status: str
    execution_mode: str
    execution_speed: str
    audience_mode: str
    target_audience_size: int
    simulated: bool = True
    total_messages: int
    delivered_count: int
    failed_count: int
    retrying_count: int
    permanently_failed_count: int
    queued_count: int
    cancelled_count: int
    delivery_rate: float
    failure_rate: float
    total_engagement_events: int
    unique_engaged_messages: int
    engagement_rate: float
    engagement_by_type: dict[str, int]
    channel_breakdown: list[ChannelMetricBreakdown]
    language_breakdown: list[LanguageMetricBreakdown]
    timeline: list[TimelineBucket]
    feedback_summary: FeedbackSummary


class ExecutionComparisonItem(BaseModel):
    execution_id: UUID
    campaign_id: UUID | None
    campaign_title: str | None
    status: str
    created_at: datetime
    total_messages: int
    delivered_count: int
    delivery_rate: float
    failure_rate: float
    engagement_rate: float
    positive_feedback_ratio: float
    simulated: bool = True


class AnalyticsComparisonResponse(BaseModel):
    items: list[ExecutionComparisonItem]


class RunSimulationRequest(BaseModel):
    target_audience_size: int | None = Field(default=None, ge=1, le=250_000)
    simulation_speed: SimulationSpeed | None = None
    include_engagement: bool = True
    include_feedback: bool = True
    deterministic_seed: str | None = Field(default=None, max_length=64)


class RunSimulationResponse(BaseModel):
    execution: DistributionExecutionResponse
    processed_messages: int
    delivered_count: int
    retrying_recovered_count: int
    permanently_failed_count: int
    engagement_events_created: int
    feedback_created: int
    duration_ms: int
    simulated: bool = True
