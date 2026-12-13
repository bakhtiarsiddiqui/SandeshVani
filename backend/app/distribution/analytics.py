"""Analytics aggregation and report export service strictly derived from persisted
Milestone 3 events."""

from __future__ import annotations

import csv
import io
import uuid
from collections import defaultdict
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import (
    CampaignFeedback,
    DistributionMessage,
    EngagementEvent,
)
from app.models.governance import Campaign, CampaignExecution
from app.schemas.distribution import (
    AnalyticsComparisonResponse,
    AnalyticsSummaryResponse,
    ChannelMetricBreakdown,
    ExecutionComparisonItem,
    FeedbackSummary,
    LanguageMetricBreakdown,
    TimelineBucket,
)


class DistributionAnalyticsService:
    """Computes delivery, engagement, feedback, timeline, and comparison metrics
    directly from persisted rows."""

    def __init__(self, session: AsyncSession, organization_id: uuid.UUID):
        self.session = session
        self.organization_id = organization_id

    async def get_execution_analytics(
        self, execution_id: uuid.UUID
    ) -> AnalyticsSummaryResponse:
        execution = await self.session.scalar(
            select(CampaignExecution).where(
                CampaignExecution.organization_id == self.organization_id,
                CampaignExecution.id == execution_id,
            )
        )
        if execution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Campaign execution not found",
            )

        campaign_title: str | None = None
        if execution.campaign_id is not None:
            campaign_title = await self.session.scalar(
                select(Campaign.name).where(
                    Campaign.organization_id == self.organization_id,
                    Campaign.id == execution.campaign_id,
                )
            )

        # 1. Message status aggregates grouped by (channel, language, status)
        msg_rows = (
            await self.session.execute(
                select(
                    DistributionMessage.channel,
                    DistributionMessage.language,
                    DistributionMessage.status,
                    func.count(DistributionMessage.id),
                )
                .where(
                    DistributionMessage.organization_id == self.organization_id,
                    DistributionMessage.execution_id == execution_id,
                )
                .group_by(
                    DistributionMessage.channel,
                    DistributionMessage.language,
                    DistributionMessage.status,
                )
            )
        ).all()

        total_messages = 0
        status_totals: dict[str, int] = defaultdict(int)
        by_channel_status: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        by_lang_status: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )

        for ch, lang, st, cnt in msg_rows:
            c = int(cnt)
            total_messages += c
            status_totals[st] += c
            by_channel_status[ch][st] += c
            by_lang_status[lang][st] += c

        delivered_count = status_totals["delivered"]
        retrying_count = status_totals["retrying"]
        perm_failed_count = status_totals["permanently_failed"]
        failed_count = status_totals["failed"] + perm_failed_count
        queued_count = (
            status_totals["queued"]
            + status_totals["pending"]
            + status_totals["processing"]
        )
        cancelled_count = status_totals["cancelled"]

        delivery_rate = (
            round((delivered_count / total_messages) * 100.0, 2)
            if total_messages
            else 0.0
        )
        failure_rate = (
            round((failed_count / total_messages) * 100.0, 2) if total_messages else 0.0
        )

        # 2. Engagement aggregates grouped by (channel, language, event_type)
        eng_rows = (
            await self.session.execute(
                select(
                    EngagementEvent.channel,
                    EngagementEvent.language,
                    EngagementEvent.event_type,
                    func.count(EngagementEvent.id),
                )
                .where(
                    EngagementEvent.organization_id == self.organization_id,
                    EngagementEvent.execution_id == execution_id,
                )
                .group_by(
                    EngagementEvent.channel,
                    EngagementEvent.language,
                    EngagementEvent.event_type,
                )
            )
        ).all()

        total_engagement_events = 0
        engagement_by_type: dict[str, int] = defaultdict(int)
        eng_by_channel_type: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        eng_by_channel_total: dict[str, int] = defaultdict(int)
        eng_by_lang_total: dict[str, int] = defaultdict(int)

        for ch, lang, ev_type, cnt in eng_rows:
            c = int(cnt)
            total_engagement_events += c
            engagement_by_type[ev_type] += c
            eng_by_channel_type[ch][ev_type] += c
            eng_by_channel_total[ch] += c
            eng_by_lang_total[lang] += c

        unique_engaged_messages = int(
            await self.session.scalar(
                select(func.count(func.distinct(EngagementEvent.message_id))).where(
                    EngagementEvent.organization_id == self.organization_id,
                    EngagementEvent.execution_id == execution_id,
                )
            )
            or 0
        )
        engagement_rate = (
            round((unique_engaged_messages / delivered_count) * 100.0, 2)
            if delivered_count > 0
            else 0.0
        )

        # Unique engaged messages per channel/lang for accurate <= 100% engagement rates
        unique_ch_rows = (
            await self.session.execute(
                select(
                    EngagementEvent.channel,
                    func.count(func.distinct(EngagementEvent.message_id)),
                )
                .where(
                    EngagementEvent.organization_id == self.organization_id,
                    EngagementEvent.execution_id == execution_id,
                )
                .group_by(EngagementEvent.channel)
            )
        ).all()
        unique_engaged_by_ch = {ch: int(cnt) for ch, cnt in unique_ch_rows}

        unique_lang_rows = (
            await self.session.execute(
                select(
                    EngagementEvent.language,
                    func.count(func.distinct(EngagementEvent.message_id)),
                )
                .where(
                    EngagementEvent.organization_id == self.organization_id,
                    EngagementEvent.execution_id == execution_id,
                )
                .group_by(EngagementEvent.language)
            )
        ).all()
        unique_engaged_by_lang = {lg: int(cnt) for lg, cnt in unique_lang_rows}

        channel_breakdown: list[ChannelMetricBreakdown] = []
        for ch in sorted(set(by_channel_status.keys()) | set(execution.channels or [])):
            st_map = by_channel_status[ch]
            ch_total = sum(st_map.values())
            ch_del = st_map["delivered"]
            ch_perm = st_map["permanently_failed"]
            ch_fail = st_map["failed"] + ch_perm
            ch_retry = st_map["retrying"]
            ch_queued = st_map["queued"] + st_map["pending"] + st_map["processing"]
            ch_canc = st_map["cancelled"]
            ch_eng_unique = unique_engaged_by_ch.get(ch, 0)
            channel_breakdown.append(
                ChannelMetricBreakdown(
                    channel=ch,
                    total_messages=ch_total,
                    delivered=ch_del,
                    failed=ch_fail,
                    retrying=ch_retry,
                    permanently_failed=ch_perm,
                    queued=ch_queued,
                    cancelled=ch_canc,
                    delivery_rate=round((ch_del / ch_total) * 100.0, 2)
                    if ch_total
                    else 0.0,
                    engagement_count=eng_by_channel_total.get(ch, 0),
                    engagement_rate=round((ch_eng_unique / ch_del) * 100.0, 2)
                    if ch_del
                    else 0.0,
                    events_by_type=dict(eng_by_channel_type[ch]),
                )
            )

        language_breakdown: list[LanguageMetricBreakdown] = []
        for lang in sorted(by_lang_status.keys()):
            st_map = by_lang_status[lang]
            lg_total = sum(st_map.values())
            lg_del = st_map["delivered"]
            lg_perm = st_map["permanently_failed"]
            lg_fail = st_map["failed"] + lg_perm
            lg_eng_unique = unique_engaged_by_lang.get(lang, 0)
            language_breakdown.append(
                LanguageMetricBreakdown(
                    language=lang,
                    total_messages=lg_total,
                    delivered=lg_del,
                    failed=lg_fail,
                    permanently_failed=lg_perm,
                    delivery_rate=round((lg_del / lg_total) * 100.0, 2)
                    if lg_total
                    else 0.0,
                    engagement_count=eng_by_lang_total.get(lang, 0),
                    engagement_rate=round((lg_eng_unique / lg_del) * 100.0, 2)
                    if lg_del
                    else 0.0,
                )
            )

        # 3. Timeline buckets ordered by minute/channel offset (works cleanly
        # across SQLite & PG)
        timeline = [
            TimelineBucket(
                bucket_label=ch.replace("_", " ").title(),
                delivered=by_channel_status[ch]["delivered"],
                failed=by_channel_status[ch]["failed"]
                + by_channel_status[ch]["permanently_failed"],
                engagement=eng_by_channel_total.get(ch, 0),
            )
            for ch in (execution.channels or sorted(by_channel_status.keys()))
        ]

        # 4. Feedback summary
        fb_rows = (
            await self.session.execute(
                select(
                    CampaignFeedback.source,
                    CampaignFeedback.sentiment_category,
                    func.count(CampaignFeedback.id),
                    func.avg(CampaignFeedback.sentiment_score),
                )
                .where(
                    CampaignFeedback.organization_id == self.organization_id,
                    CampaignFeedback.execution_id == execution_id,
                )
                .group_by(CampaignFeedback.source, CampaignFeedback.sentiment_category)
            )
        ).all()

        fb_total = 0
        syn_cnt = 0
        real_cnt = 0
        pos_cnt = 0
        neu_cnt = 0
        neg_cnt = 0
        weighted_score = 0.0
        for src, sent_cat, cnt, avg_sc in fb_rows:
            c = int(cnt)
            fb_total += c
            if src == "synthetic":
                syn_cnt += c
            else:
                real_cnt += c
            if sent_cat == "positive":
                pos_cnt += c
            elif sent_cat == "neutral":
                neu_cnt += c
            else:
                neg_cnt += c
            weighted_score += c * float(avg_sc or 0.0)

        feedback_summary = FeedbackSummary(
            total=fb_total,
            synthetic_count=syn_cnt,
            real_count=real_cnt,
            positive=pos_cnt,
            neutral=neu_cnt,
            negative=neg_cnt,
            average_score=round(weighted_score / fb_total, 2) if fb_total > 0 else 0.0,
        )

        return AnalyticsSummaryResponse(
            execution_id=execution.id,
            campaign_id=execution.campaign_id,
            campaign_title=campaign_title,
            execution_status=execution.status,
            execution_mode=execution.execution_mode,
            execution_speed=execution.execution_speed,
            audience_mode=execution.audience_mode,
            target_audience_size=int(execution.target_audience_size),
            simulated=True,
            total_messages=total_messages,
            delivered_count=delivered_count,
            failed_count=failed_count,
            retrying_count=retrying_count,
            permanently_failed_count=perm_failed_count,
            queued_count=queued_count,
            cancelled_count=cancelled_count,
            delivery_rate=delivery_rate,
            failure_rate=failure_rate,
            total_engagement_events=total_engagement_events,
            unique_engaged_messages=unique_engaged_messages,
            engagement_rate=engagement_rate,
            engagement_by_type=dict(engagement_by_type),
            channel_breakdown=channel_breakdown,
            language_breakdown=language_breakdown,
            timeline=timeline,
            feedback_summary=feedback_summary,
        )

    async def compare_executions(
        self, *, limit: int = 10
    ) -> AnalyticsComparisonResponse:
        executions = (
            await self.session.scalars(
                select(CampaignExecution)
                .where(CampaignExecution.organization_id == self.organization_id)
                .order_by(CampaignExecution.created_at.desc())
                .limit(limit)
            )
        ).all()

        items: list[ExecutionComparisonItem] = []
        for ex in executions:
            summary = await self.get_execution_analytics(ex.id)
            fb_total = summary.feedback_summary.total
            pos_ratio = (
                round((summary.feedback_summary.positive / fb_total) * 100.0, 2)
                if fb_total > 0
                else 0.0
            )
            items.append(
                ExecutionComparisonItem(
                    execution_id=ex.id,
                    campaign_id=ex.campaign_id,
                    campaign_title=summary.campaign_title,
                    status=ex.status,
                    created_at=ex.created_at,
                    total_messages=summary.total_messages,
                    delivered_count=summary.delivered_count,
                    delivery_rate=summary.delivery_rate,
                    failure_rate=summary.failure_rate,
                    engagement_rate=summary.engagement_rate,
                    positive_feedback_ratio=pos_ratio,
                    simulated=True,
                )
            )
        return AnalyticsComparisonResponse(items=items)

    async def export_csv(self, execution_id: uuid.UUID) -> tuple[str, dict[str, Any]]:
        summary = await self.get_execution_analytics(execution_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "scope",
                "key",
                "total_messages",
                "delivered",
                "failed",
                "permanently_failed",
                "delivery_rate_pct",
                "engagement_events",
                "engagement_rate_pct",
                "simulated",
            ]
        )
        writer.writerow(
            [
                "overall",
                str(summary.execution_id),
                summary.total_messages,
                summary.delivered_count,
                summary.failed_count,
                summary.permanently_failed_count,
                summary.delivery_rate,
                summary.total_engagement_events,
                summary.engagement_rate,
                summary.simulated,
            ]
        )
        for ch in summary.channel_breakdown:
            writer.writerow(
                [
                    "channel",
                    ch.channel,
                    ch.total_messages,
                    ch.delivered,
                    ch.failed,
                    ch.permanently_failed,
                    ch.delivery_rate,
                    ch.engagement_count,
                    ch.engagement_rate,
                    summary.simulated,
                ]
            )
        for lg in summary.language_breakdown:
            writer.writerow(
                [
                    "language",
                    lg.language,
                    lg.total_messages,
                    lg.delivered,
                    lg.failed,
                    lg.permanently_failed,
                    lg.delivery_rate,
                    lg.engagement_count,
                    lg.engagement_rate,
                    summary.simulated,
                ]
            )
        return buf.getvalue(), summary.model_dump(mode="json")
