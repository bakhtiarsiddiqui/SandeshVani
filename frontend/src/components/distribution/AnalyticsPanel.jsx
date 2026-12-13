import { useState } from "react";
import Button from "../ui/Button";
import DataTable from "../ui/DataTable";
import StatusBadge from "../ui/StatusBadge";
import StatTile from "../dashboard/StatTile";
import { ChannelRatesSvgChart, SentimentDistributionBar } from "./SvgCharts";

const CHANNELS = ["whatsapp", "sms", "email", "push", "web_broadcast"];
const LANGUAGES = ["en", "hi", "mr", "pa", "ta", "te", "bn", "gu", "kn"];

export default function AnalyticsPanel({
  mode = "analytics", // "analytics" | "engagement" | "feedback"
  executions = [],
  selectedExecutionId = "",
  onSelectExecution,
  analytics = null,
  comparison = [],
  feedbackRows = [],
  onSubmitFeedback,
  onExport,
  busy = false,
  loading = false,
}) {
  const [sourceFilter, setSourceFilter] = useState("all");
  const [fbChannel, setFbChannel] = useState("whatsapp");
  const [fbLanguage, setFbLanguage] = useState("en");
  const [fbText, setFbText] = useState("");

  const filteredFeedback = feedbackRows.filter((item) =>
    sourceFilter === "all" ? true : item.source === sourceFilter
  );

  async function handleFeedbackSubmit(event) {
    event.preventDefault();
    if (!selectedExecutionId || fbText.trim().length < 3 || !onSubmitFeedback) return;
    await onSubmitFeedback({
      execution_id: selectedExecutionId,
      channel: fbChannel,
      language: fbLanguage,
      source: "real",
      feedback_text: fbText.trim(),
    });
    setFbText("");
  }

  return (
    <div className="space-y-6">
      {/* Execution Selector + Export Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-base-300 bg-base-100 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-semibold uppercase tracking-wide text-base-content/60">
            Execution Run
          </label>
          <select
            className="select select-bordered select-sm bg-base-100 min-w-[260px]"
            aria-label="Select distribution execution"
            value={selectedExecutionId}
            onChange={(e) => onSelectExecution?.(e.target.value)}
          >
            <option value="">-- Select execution run --</option>
            {executions.map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.id.slice(0, 8)} · {ex.status.toUpperCase()} · {ex.target_audience_size.toLocaleString()} recipients ({(ex.channels || []).join(", ")})
              </option>
            ))}
          </select>
          {analytics && (
            <StatusBadge
              status="mock_sandbox"
              label={analytics.simulated ? "Simulated Metrics" : "Live Metrics"}
            />
          )}
        </div>

        {selectedExecutionId && onExport && (
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => onExport(selectedExecutionId, "csv")}
            >
              Export CSV
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => onExport(selectedExecutionId, "json")}
            >
              Export JSON
            </Button>
          </div>
        )}
      </div>

      {!analytics ? (
        <div className="rounded-xl border border-base-300 bg-base-100 p-6 text-center text-sm text-base-content/70">
          {loading ? "Loading saved results…" : executions.length === 0
            ? "No distribution runs yet. Run an approved campaign in Distribution to populate delivery, engagement and feedback reports."
            : "Select a completed run to see persisted results. Refresh if a report failed to load."}
        </div>
      ) : (
        <>
          <section
            aria-label="Execution KPI summary"
            className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-base-300 bg-base-300 lg:grid-cols-4"
          >
            <StatTile
              label="Total Messages"
              value={analytics.total_messages}
              hint={`${analytics.delivered_count.toLocaleString()} delivered`}
            />
            <StatTile
              label="Delivery Rate"
              value={analytics.delivery_rate}
              decimals={1}
              suffix="%"
              hint={`${analytics.permanently_failed_count} permanently failed`}
            />
            <StatTile
              label="Engagement Rate"
              value={analytics.engagement_rate}
              decimals={1}
              suffix="%"
              hint={`${analytics.total_engagement_events.toLocaleString()} engagement events`}
            />
            <StatTile
              label="Feedback Score"
              value={analytics.feedback_summary?.average_score || 0}
              decimals={1}
              hint={`${analytics.feedback_summary?.real_count || 0} real · ${analytics.feedback_summary?.synthetic_count || 0} synthetic`}
            />
          </section>

          {(mode === "analytics" || mode === "engagement") && (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold">Channel Delivery & Engagement Rates</h3>
                  <span className="text-xs text-base-content/60">Persisted events</span>
                </div>
                <ChannelRatesSvgChart channels={analytics.channel_breakdown || []} />
              </div>

              <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
                <h3 className="text-sm font-bold">Engagement Breakdown by Event Type</h3>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {Object.entries(analytics.engagement_by_type || {}).map(([evType, cnt]) => (
                    <div key={evType} className="rounded-lg border border-base-200 bg-base-200/40 p-3">
                      <p className="text-xs uppercase tracking-wide text-base-content/60">{evType}</p>
                      <p className="mt-1 text-lg font-bold tabular-nums">{Number(cnt).toLocaleString()}</p>
                    </div>
                  ))}
                  {Object.keys(analytics.engagement_by_type || {}).length === 0 && (
                    <p className="col-span-full text-xs text-base-content/60">
                      No engagement events logged for this run.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}

          {mode === "analytics" && (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
                  <h3 className="text-sm font-bold">Channel Performance Matrix</h3>
                  <DataTable
                    columns={[
                      { key: "channel", header: "Channel", render: (r) => <span className="font-semibold uppercase">{r.channel.replace("_", " ")}</span> },
                      { key: "total_messages", header: "Sent" },
                      { key: "delivered", header: "Delivered" },
                      { key: "permanently_failed", header: "Perm Failed" },
                      { key: "delivery_rate", header: "Del %", render: (r) => `${r.delivery_rate}%` },
                      { key: "engagement_rate", header: "Eng %", render: (r) => `${r.engagement_rate}%` },
                    ]}
                    data={(analytics.channel_breakdown || []).map((c) => ({ id: c.channel, ...c }))}
                  />
                </div>

                <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
                  <h3 className="text-sm font-bold">Multilingual Reach Breakdown</h3>
                  <DataTable
                    columns={[
                      { key: "language", header: "Language", render: (r) => <span className="font-semibold uppercase">{r.language}</span> },
                      { key: "total_messages", header: "Messages" },
                      { key: "delivered", header: "Delivered" },
                      { key: "delivery_rate", header: "Del %", render: (r) => `${r.delivery_rate}%` },
                      { key: "engagement_rate", header: "Eng %", render: (r) => `${r.engagement_rate}%` },
                    ]}
                    data={(analytics.language_breakdown || []).map((l) => ({ id: l.language, ...l }))}
                  />
                </div>
              </div>

              {comparison.length > 0 && (
                <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
                  <h3 className="text-sm font-bold">Campaign Run Comparison</h3>
                  <DataTable
                    columns={[
                      { key: "campaign_title", header: "Campaign", render: (r) => r.campaign_title || r.execution_id.slice(0, 8) },
                      { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                      { key: "total_messages", header: "Messages" },
                      { key: "delivery_rate", header: "Delivery %", render: (r) => `${r.delivery_rate}%` },
                      { key: "engagement_rate", header: "Engagement %", render: (r) => `${r.engagement_rate}%` },
                      { key: "positive_feedback_ratio", header: "Positive FB %", render: (r) => `${r.positive_feedback_ratio}%` },
                    ]}
                    data={comparison.map((item) => ({ id: item.execution_id, ...item }))}
                  />
                </div>
              )}
            </>
          )}

          {(mode === "feedback" || mode === "analytics") && (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold">Audience Feedback & Sentiment</h3>
                  <div className="join">
                    {["all", "real", "synthetic"].map((src) => (
                      <button
                        key={src}
                        type="button"
                        className={`btn btn-xs join-item ${sourceFilter === src ? "btn-primary" : "btn-ghost"}`}
                        onClick={() => setSourceFilter(src)}
                      >
                        {src.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <SentimentDistributionBar
                  positive={analytics.feedback_summary?.positive || 0}
                  neutral={analytics.feedback_summary?.neutral || 0}
                  negative={analytics.feedback_summary?.negative || 0}
                />

                <div role="region" aria-label="Audience feedback" tabIndex={0} className="max-h-72 overflow-y-auto space-y-2 pr-1">
                  {filteredFeedback.map((fb) => (
                    <div
                      key={fb.id}
                      className="rounded-lg border border-base-200 bg-base-200/30 p-3 text-xs space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span className="badge badge-xs badge-outline uppercase">{fb.channel}</span>
                          <span className="badge badge-xs badge-ghost uppercase">{fb.language}</span>
                          <span
                            className={`badge badge-xs ${fb.source === "real" ? "badge-info" : "badge-warning"}`}
                          >
                            {fb.source === "real" ? "REAL FEEDBACK" : "SYNTHETIC"}
                          </span>
                        </div>
                        <StatusBadge
                          status={
                            fb.sentiment_category === "positive"
                              ? "approved"
                              : fb.sentiment_category === "negative"
                              ? "rejected"
                              : "pending"
                          }
                          label={`${fb.sentiment_category} (${fb.sentiment_score})`}
                        />
                      </div>
                      <p className="text-base-content/90">{fb.feedback_text}</p>
                    </div>
                  ))}
                  {filteredFeedback.length === 0 && (
                    <p className="text-xs text-base-content/60">No feedback matching this source filter.</p>
                  )}
                </div>
              </div>

              {onSubmitFeedback && (
                <form
                  onSubmit={handleFeedbackSubmit}
                  className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3"
                >
                  <h3 className="text-sm font-bold">Submit Real Citizen / Operator Feedback</h3>
                  <p className="text-xs text-base-content/60">
                    Recorded with source=real (simulated=false) and automatically scored by deterministic sentiment analysis.
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <label className="form-control">
                      <span className="label-text text-xs mb-1">Channel</span>
                      <select
                        className="select select-bordered select-sm bg-base-100"
                        value={fbChannel}
                        onChange={(e) => setFbChannel(e.target.value)}
                      >
                        {CHANNELS.map((c) => (
                          <option key={c} value={c}>{c.replace("_", " ").toUpperCase()}</option>
                        ))}
                      </select>
                    </label>
                    <label className="form-control">
                      <span className="label-text text-xs mb-1">Language</span>
                      <select
                        className="select select-bordered select-sm bg-base-100"
                        value={fbLanguage}
                        onChange={(e) => setFbLanguage(e.target.value)}
                      >
                        {LANGUAGES.map((l) => (
                          <option key={l} value={l}>{l.toUpperCase()}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <label className="form-control">
                    <span className="label-text text-xs mb-1">Feedback Text</span>
                    <textarea
                      className="textarea textarea-bordered textarea-sm bg-base-100 min-h-[96px]"
                      placeholder="Enter verified citizen feedback or delivery clarity assessment..."
                      value={fbText}
                      onChange={(e) => setFbText(e.target.value)}
                      required
                      minLength={3}
                    />
                  </label>
                  <div className="flex justify-end">
                    <Button size="sm" type="submit" disabled={busy || fbText.trim().length < 3}>
                      Submit Real Feedback
                    </Button>
                  </div>
                </form>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
