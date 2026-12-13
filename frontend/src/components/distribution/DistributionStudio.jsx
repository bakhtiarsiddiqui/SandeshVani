import { GmailAvailability } from "./GmailControls";
import { useCallback, useEffect, useRef, useState } from "react";
import { getApiErrorMessage } from "../../api/audiences";
import { listCampaigns } from "../../api/endpoints/governance";
import {
  cancelExecution,
  cancelSchedule,
  compareExecutionAnalytics,
  createSchedule,
  createSimulationConfig,
  createSimulationProfile,
  duplicateCampaign,
  executeCampaignDistribution,
  exportExecutionAnalytics,
  getExecutionAnalytics,
  getMessageEvents,
  listDistributionMessages,
  listExecutions,
  listFeedback,
  listSchedules,
  listSimulationConfigs,
  listSimulationProfiles,
  pauseExecution,
  resumeExecution,
  runSimulation,
  submitFeedback,
  updateSchedule,
} from "../../api/endpoints/distribution";
import Alert from "../ui/Alert";
import Button from "../ui/Button";
import DataTable from "../ui/DataTable";
import PageHeader from "../layout/PageHeader";
import StatusBadge from "../ui/StatusBadge";
import StatTile from "../dashboard/StatTile";
import AnalyticsPanel from "./AnalyticsPanel";

const ALL_CHANNELS = ["email", "sms", "whatsapp", "push", "web_broadcast"];
const ALL_LANGUAGES = ["en", "hi", "mr", "pa", "ta", "te", "bn", "gu", "kn"];
const TIMEZONES = ["Asia/Kolkata", "UTC", "America/New_York", "Europe/London", "Asia/Singapore"];

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "campaigns", label: "Campaigns" },
  { id: "scheduler", label: "Scheduler" },
  { id: "distribution", label: "Distribution" },
  { id: "tracking", label: "Delivery Tracking" },
  { id: "engagement", label: "Engagement" },
  { id: "feedback", label: "Feedback" },
  { id: "analytics", label: "Analytics" },
  { id: "simulation", label: "Simulation Settings" },
];

function hasAnyPermission(permissions, candidates) {
  if (!permissions || permissions.length === 0) return false;
  const set = new Set(permissions);
  return candidates.some((c) => set.has(c));
}

export default function DistributionStudio({ permissions = [], initialCampaignId, initialTab = "overview" }) {
  const canManageDist = hasAnyPermission(permissions, [
    "campaigns.distribution.manage",
  ]);
  const canViewAnalytics = hasAnyPermission(permissions, [
    "campaigns.analytics.view",
  ]);
  const canManageSim = hasAnyPermission(permissions, [
    "campaigns.simulation.manage",
  ]);

  const [tab, setTab] = useState(initialTab);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  // Live backend state
  const [campaigns, setCampaigns] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [executions, setExecutions] = useState([]);
  const [selectedExecutionId, setSelectedExecutionId] = useState("");
  const [analytics, setAnalytics] = useState(null);
  const [comparison, setComparison] = useState([]);
  const [feedbackRows, setFeedbackRows] = useState([]);
  const [simConfigs, setSimConfigs] = useState([]);
  const [simProfiles, setSimProfiles] = useState([]);

  // Delivery message tracking state
  const [messagesData, setMessagesData] = useState({ items: [], total: 0 });
  const [msgChannelFilter, setMsgChannelFilter] = useState("");
  const [msgStatusFilter, setMsgStatusFilter] = useState("");
  const [inspectedMsgEvents, setInspectedMsgEvents] = useState(null);

  // Quick Launch / Schedule Form state
  const [selectedCampaignId, setSelectedCampaignId] = useState(initialCampaignId || "");
  const [selectedChannels, setSelectedChannels] = useState(["whatsapp", "sms"]);
  const [selectedLanguages, setSelectedLanguages] = useState(["en", "hi"]);
  const [audienceMode, setAudienceMode] = useState("hybrid");
  const [targetAudienceSize, setTargetAudienceSize] = useState(10000);
  const [simulationSpeed, setSimulationSpeed] = useState("accelerated");
  const [scheduleType, setScheduleType] = useState("once");
  const [timezoneName, setTimezoneName] = useState("Asia/Kolkata");
  const [scheduledAtLocal, setScheduledAtLocal] = useState("");
  const [duplicateTitle, setDuplicateTitle] = useState("");

  // Simulation settings form state
  const [cfgName, setCfgName] = useState("Municipal Scale Profile v2");
  const [cfgAudienceSize, setCfgAudienceSize] = useState(10000);
  const [cfgSpeed, setCfgSpeed] = useState("accelerated");
  const [cfgMaxRetries, setCfgMaxRetries] = useState(3);
  const [profName, setProfName] = useState("");
  const [profChannel, setProfChannel] = useState("whatsapp");
  const [profLang, setProfLang] = useState("hi");

  const latestDetail = useRef(0);
  const latestList = useRef(0);
  const [loadingRuns, setLoadingRuns] = useState(true);
  const [loadingReport, setLoadingReport] = useState(false);
  const loadExecutionDetails = useCallback(
    async (execId) => {
      const request = ++latestDetail.current;
      setAnalytics(null);
      setFeedbackRows([]);
      setMessagesData({ items: [], total: 0 });
      setLoadingReport(Boolean(execId));
      if (!execId) return;
      const results = await Promise.allSettled([
        canViewAnalytics ? getExecutionAnalytics(execId) : null,
        canViewAnalytics ? listFeedback({ execution_id: execId, limit: 100 }) : [],
        canManageDist ? listDistributionMessages({
          execution_id: execId, channel: msgChannelFilter || undefined,
          status: msgStatusFilter || undefined, limit: 50,
        }) : { items: [], total: 0 },
      ]);
      if (request !== latestDetail.current) return;
      const [report, feedback, messages] = results;
      if (report.status === "fulfilled") setAnalytics(report.value);
      if (feedback.status === "fulfilled") setFeedbackRows(feedback.value);
      if (messages.status === "fulfilled") setMessagesData(messages.value);
      const failure = results.find(r => r.status === "rejected");
      if (failure) setErrorMsg(getApiErrorMessage(failure.reason, "Unable to load all execution details. Refresh to retry."));
      setLoadingReport(false);
    },
    [canManageDist, canViewAnalytics, msgChannelFilter, msgStatusFilter]
  );

  const refreshAll = useCallback(async () => {
    const request = ++latestList.current;
    setLoadingRuns(true);
    setErrorMsg("");
    try {
      const results = await Promise.allSettled([
        canManageDist ? listCampaigns() : [],
        canManageDist ? listExecutions(50) : Promise.resolve([]),
        canViewAnalytics ? compareExecutionAnalytics(10) : Promise.resolve({ items: [] }),
        canManageDist ? listSchedules() : Promise.resolve([]),
        canManageSim ? listSimulationConfigs() : Promise.resolve([]),
        canManageSim ? listSimulationProfiles() : Promise.resolve([]),
      ]);

      if (request !== latestList.current) return;
      const failure = results.find(r => r.status === "rejected");
      if (failure) setErrorMsg(getApiErrorMessage(failure.reason, "Some workspace data could not load. Refresh to retry."));
      const [campList, execList, cmpRes, schedList, cfgList, profList] = results.map(r => r.value || []);
      const resolvedExecutions =
        execList.length > 0
          ? execList
          : (cmpRes.items || []).map((item) => ({
              id: item.execution_id,
              status: item.status,
              target_audience_size: item.total_messages,
              channels: [],
            }));

      setCampaigns(campList);
      setExecutions(resolvedExecutions);
      setComparison(cmpRes.items || []);
      setSchedules(schedList);
      setSimConfigs(cfgList);
      setSimProfiles(profList);

      const firstApproved = campList.find((c) => c.status === "approved") || campList[0];
      setSelectedCampaignId(previous => campList.some(c => c.id === previous) ? previous : initialCampaignId ? "" : firstApproved?.id || "");
      setSelectedExecutionId(previous => resolvedExecutions.some(run => run.id === previous)
        ? previous : resolvedExecutions.find(run => run.status === "completed")?.id || resolvedExecutions[0]?.id || "");
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to load distribution workspace"));
    } finally {
      if (request === latestList.current) setLoadingRuns(false);
    }
  }, [canManageDist, canManageSim, canViewAnalytics, initialCampaignId]);

  useEffect(() => {
    let active = true;
    const counter = latestDetail;
    Promise.resolve().then(() => { if (active) loadExecutionDetails(selectedExecutionId); });
    return () => { active = false; counter.current++; };
  }, [loadExecutionDetails, selectedExecutionId, executions]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) {
        refreshAll();
      }
    });
    return () => {
      active = false;
    };
  }, [refreshAll]);

  function toggleItem(list, setter, item) {
    if (list.includes(item)) {
      if (list.length > 1) setter(list.filter((x) => x !== item));
    } else {
      setter([...list, item]);
    }
  }

  async function handleExecuteNow(campaignId = selectedCampaignId, runImmediately = true) {
    if (!campaignId) return;
    setBusy(true);
    setErrorMsg("");
    setBanner(null);
    try {
      const exec = await executeCampaignDistribution(campaignId, {
        channels: selectedChannels,
        languages: selectedLanguages,
        audience_mode: audienceMode,
        target_audience_size: Number(targetAudienceSize),
        simulation_speed: simulationSpeed,
        run_immediately: runImmediately,
      });
      setSelectedExecutionId(exec.id);
      setBanner({
        tone: "success",
        text: `Execution ${exec.id.slice(0, 8)} (${exec.status}) created for ${exec.target_audience_size.toLocaleString()} recipients.`,
      });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Could not start distribution"));
    } finally {
      setBusy(false);
    }
  }

  async function changeSchedule(id, status) {
    if (busy || (status === "cancelled" && !window.confirm("Cancel this simulation schedule?"))) return;
    setBusy(true);
    setErrorMsg("");
    setBanner(null);
    try {
      if (status === "cancelled") await cancelSchedule(id);
      else await updateSchedule(id, { status });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Could not update the schedule."));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateSchedule(event) {
    event.preventDefault();
    if (!selectedCampaignId) return;
    setBusy(true);
    setErrorMsg("");
    setBanner(null);
    try {
      const sched = await createSchedule({
        campaign_id: selectedCampaignId,
        schedule_type: scheduleType,
        timezone_name: timezoneName,
        scheduled_at_utc: scheduleType !== "immediate" && scheduledAtLocal ? new Date(scheduledAtLocal).toISOString() : undefined,
        channels: selectedChannels,
        languages: selectedLanguages,
        audience_mode: audienceMode,
        target_audience_size: Number(targetAudienceSize),
        simulation_speed: simulationSpeed,
      });
      setBanner({
        tone: "success",
        text: `Schedule ${sched.id.slice(0, 8)} (${sched.schedule_type}) saved cleanly.`,
      });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to create schedule"));
    } finally {
      setBusy(false);
    }
  }

  async function handleDuplicateCampaign(campId) {
    setBusy(true);
    setErrorMsg("");
    try {
      const dup = await duplicateCampaign(campId, duplicateTitle.trim() || undefined);
      setDuplicateTitle("");
      setBanner({
        tone: "success",
        text: `Duplicated campaign as draft "${dup.title}" (requires independent approval before distribution).`,
      });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to duplicate campaign"));
    } finally {
      setBusy(false);
    }
  }

  async function handleExecutionControl(execId, action) {
    setBusy(true);
    setErrorMsg("");
    try {
      if (action === "pause") await pauseExecution(execId);
      if (action === "resume") await resumeExecution(execId, true);
      if (action === "cancel") await cancelExecution(execId);
      if (action === "simulate") await runSimulation(execId, {});
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, `Failed to ${action} execution`));
    } finally {
      setBusy(false);
    }
  }

  async function handleInspectMessage(msgId) {
    setBusy(true);
    try {
      const detail = await getMessageEvents(msgId);
      setInspectedMsgEvents(detail);
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to load message event timeline"));
    } finally {
      setBusy(false);
    }
  }

  async function handleExportReport(execId, format) {
    setBusy(true);
    try {
      const payload = await exportExecutionAnalytics(execId, format);
      const blob =
        format === "csv"
          ? new Blob([payload], { type: "text/csv;charset=utf-8" })
          : new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `sandeshvani-analytics-${execId.slice(0, 8)}.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Report export failed"));
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitFeedback(payload) {
    setBusy(true);
    setErrorMsg("");
    try {
      await submitFeedback(payload);
      await loadExecutionDetails(payload.execution_id);
      setBanner({ tone: "success", text: "Real feedback recorded and classified via sentiment analyzer." });
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to record feedback"));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateConfig(event) {
    event.preventDefault();
    setBusy(true);
    setErrorMsg("");
    try {
      await createSimulationConfig({
        name: cfgName.trim(),
        default_audience_size: Number(cfgAudienceSize),
        simulation_speed: cfgSpeed,
        max_retries: Number(cfgMaxRetries),
        is_active: true,
      });
      setBanner({ tone: "success", text: `Simulation config "${cfgName}" activated.` });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to save simulation config"));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateProfile(event) {
    event.preventDefault();
    if (!profName.trim()) return;
    setBusy(true);
    setErrorMsg("");
    try {
      await createSimulationProfile({
        name: profName.trim(),
        preferred_channel: profChannel,
        preferred_language: profLang,
      });
      setProfName("");
      setBanner({ tone: "success", text: `Non-PII synthetic persona profile "${profName}" created.` });
      await refreshAll();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Failed to create simulation profile"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={tab === "analytics" ? "Delivery analytics" : "Campaign distribution"}
        subtitle="Schedule simulations, track delivery and compare results across channels."
        breadcrumbs={["Operations", tab === "analytics" ? "Analytics" : "Distribution"]}
        badge={<StatusBadge status="mock_sandbox" label="Hybrid Simulation Engine" />}
        actions={
          <Button size="sm" variant="outline" disabled={busy} onClick={refreshAll}>
            Refresh Live Data
          </Button>
        }
      />

      <div className="rounded-xl border border-primary/40 bg-primary/10 px-4 py-3 text-xs text-base-content/85">
        <span className="font-bold">HYBRID SIMULATION MODE:</span> Existing consented/unsuppressed segment
        members are combined with non-PII synthetic recipient profiles up to the target audience scale
        (default 10,000). External telecom providers are never called; all delivery, retry, and engagement
        records are persisted with <code className="badge badge-xs">simulated=true</code>.
      </div>

      {(!canManageDist && permissions.includes("distribution:mock_execute") || !canViewAnalytics && permissions.includes("analytics:read")) &&
        <p role="alert" className="alert alert-warning">This role is missing Milestone 3 permissions. Ask an organization administrator to open Settings and choose Repair distribution permissions, then reload.</p>}
      {(loadingRuns || loadingReport) && <p role="status">Loading distribution data…</p>}
      {errorMsg && <Alert variant="error" message={errorMsg} />}
      {banner && <Alert variant={banner.tone === "success" ? "success" : "info"} message={banner.text} />}

      {/* Workspace Section Navigation */}
      <nav aria-label="Milestone 3 sections" className="flex flex-wrap gap-1.5 border-b border-base-300 pb-3">
        {TABS.filter(item => {
          if (item.id === "overview") return true;
          if (["analytics","feedback","engagement"].includes(item.id)) return canViewAnalytics;
          return item.id === "simulation" ? canManageSim : canManageDist;
        }).map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`btn btn-sm ${tab === item.id ? "btn-primary" : "btn-ghost"}`}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {/* OVERVIEW */}
      {tab === "overview" && (
        <div className="space-y-6">
          <section className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-base-300 bg-base-300 lg:grid-cols-4">
            <StatTile label="Active Schedules" value={schedules.filter((s) => s.status === "active").length} hint="PostgreSQL durable scheduler" />
            <StatTile label="Executions Logged" value={executions.length} hint="Persisted simulation runs" />
            <StatTile
              label="Latest Delivery Rate"
              value={analytics?.delivery_rate || 0}
              decimals={1}
              suffix="%"
              hint={analytics ? `${analytics.total_messages.toLocaleString()} messages` : "Run a simulation"}
            />
            <StatTile
              label="Latest Engagement"
              value={analytics?.engagement_rate || 0}
              decimals={1}
              suffix="%"
              hint={analytics ? `${analytics.total_engagement_events.toLocaleString()} events` : "No events yet"}
            />
          </section>

          {["organization:update", "campaigns.distribution.manage", "audiences:read"].every(p => permissions.includes(p)) && (
            <GmailAvailability campaigns={campaigns} />
          )}

          {canManageDist && (
            <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold">Quick Hybrid Distribution Launcher</h2>
                  <p className="text-xs text-base-content/60">
                    Select an approved campaign, target channels, languages, and synthetic scale (default 10,000 recipients).
                  </p>
                </div>
                <Button
                  size="sm"
                  disabled={busy || !selectedCampaignId}
                  onClick={() => handleExecuteNow(selectedCampaignId, true)}
                >
                  Run Hybrid Simulation Now
                </Button>
              </div>

              <div className="grid gap-4 md:grid-cols-3">
                <label className="form-control">
                  <span className="label-text text-xs font-semibold mb-1">Approved Campaign</span>
                  <select
                    className="select select-bordered select-sm bg-base-100"
                    value={selectedCampaignId}
                    onChange={(e) => setSelectedCampaignId(e.target.value)}
                  >
                    <option value="">-- Select campaign --</option>
                    {campaigns.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.status})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="form-control">
                  <span className="label-text text-xs font-semibold mb-1">Audience Mode</span>
                  <select
                    className="select select-bordered select-sm bg-base-100"
                    value={audienceMode}
                    onChange={(e) => setAudienceMode(e.target.value)}
                  >
                    <option value="hybrid">Hybrid (Existing + Synthetic)</option>
                    <option value="synthetic">Synthetic Only</option>
                    <option value="existing">Existing Consented Segment Only</option>
                  </select>
                </label>

                <div className="grid grid-cols-2 gap-2">
                  <label className="form-control">
                    <span className="label-text text-xs font-semibold mb-1">Target Scale</span>
                    <input
                      type="number"
                      min={1}
                      max={250000}
                      className="input input-bordered input-sm bg-base-100"
                      value={targetAudienceSize}
                      onChange={(e) => setTargetAudienceSize(e.target.value)}
                    />
                  </label>
                  <label className="form-control">
                    <span className="label-text text-xs font-semibold mb-1">Speed</span>
                    <select
                      className="select select-bordered select-sm bg-base-100"
                      value={simulationSpeed}
                      onChange={(e) => setSimulationSpeed(e.target.value)}
                    >
                      <option value="accelerated">Accelerated</option>
                      <option value="instant">Instant</option>
                      <option value="real_time">Real-Time</option>
                    </select>
                  </label>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <span className="text-xs font-semibold text-base-content/70 block mb-1.5">Channels</span>
                  <div className="flex flex-wrap gap-1.5">
                    {ALL_CHANNELS.map((ch) => (
                      <button
                        key={ch}
                        type="button"
                        onClick={() => toggleItem(selectedChannels, setSelectedChannels, ch)}
                        className={`btn btn-xs ${selectedChannels.includes(ch) ? "btn-primary" : "btn-outline"}`}
                      >
                        {ch.replace("_", " ").toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <span className="text-xs font-semibold text-base-content/70 block mb-1.5">Languages</span>
                  <div className="flex flex-wrap gap-1.5">
                    {ALL_LANGUAGES.map((lg) => (
                      <button
                        key={lg}
                        type="button"
                        onClick={() => toggleItem(selectedLanguages, setSelectedLanguages, lg)}
                        className={`btn btn-xs ${selectedLanguages.includes(lg) ? "btn-primary" : "btn-outline"}`}
                      >
                        {lg.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {canViewAnalytics && (
            <AnalyticsPanel
              mode="analytics"
              executions={executions}
              selectedExecutionId={selectedExecutionId}
              onSelectExecution={(id) => {
                setSelectedExecutionId(id);
              }}
              loading={loadingRuns || loadingReport}
          analytics={analytics}
              comparison={comparison}
              feedbackRows={feedbackRows}
              onSubmitFeedback={handleSubmitFeedback}
              onExport={handleExportReport}
              busy={busy}
            />
          )}
        </div>
      )}

      {/* CAMPAIGNS & DUPLICATION */}
      {tab === "campaigns" && (
        <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold">Campaign Directory & Duplication</h2>
              <p className="text-xs text-base-content/60">
                Only independently approved campaigns can be scheduled or executed. Duplicate any campaign into an editable draft.
              </p>
            </div>
            <input
              type="text"
              placeholder="Optional title for next copy..."
              className="input input-bordered input-sm w-64 bg-base-100"
              value={duplicateTitle}
              onChange={(e) => setDuplicateTitle(e.target.value)}
            />
          </div>
          <DataTable
            columns={[
              { key: "name", header: "Campaign", render: (r) => <span className="font-semibold">{r.name}</span> },
              { key: "purpose_code", header: "Purpose" },
              { key: "status", header: "Approval Status", render: (r) => <StatusBadge status={r.status} /> },
              {
                key: "actions",
                header: "Actions",
                render: (r) => (
                  <div className="flex flex-wrap gap-1.5">
                    {canManageDist && (
                      <>
                        <Button
                          size="xs"
                          variant="outline"
                          disabled={busy}
                          onClick={() => handleDuplicateCampaign(r.id)}
                        >
                          Duplicate Draft
                        </Button>
                        <Button
                          size="xs"
                          disabled={busy || r.status !== "approved"}
                          onClick={() => handleExecuteNow(r.id, true)}
                        >
                          Execute
                        </Button>
                      </>
                    )}
                  </div>
                ),
              },
            ]}
            data={campaigns}
          />
        </div>
      )}

      {/* SCHEDULER */}
      {tab === "scheduler" && (
        <div className="space-y-4">
          {canManageDist && (
            <form
              onSubmit={handleCreateSchedule}
              className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4"
            >
              <h2 className="text-base font-bold">Schedule a simulation</h2>
              <p className="text-secondary">Enter the time on this device. Schedules are stored in UTC.</p>
              {scheduledAtLocal && scheduleType !== "immediate" && (
                <output className="block font-semibold" aria-live="polite">
                  {new Date(scheduledAtLocal).toLocaleString(undefined, {timeZone:timezoneName})} · {timezoneName}
                </output>
              )}
              <div className="grid gap-3 md:grid-cols-4">
                <label className="form-control">
                  <span className="label-text text-xs mb-1">Approved Campaign</span>
                  <select
                    className="select select-bordered select-sm bg-base-100"
                    value={selectedCampaignId}
                    onChange={(e) => setSelectedCampaignId(e.target.value)}
                    required
                  >
                    <option value="">-- Select --</option>
                    {campaigns.map((c) => (
                      <option key={c.id} value={c.id}>{c.name} ({c.status})</option>
                    ))}
                  </select>
                </label>

                <label className="form-control">
                  <span className="label-text text-xs mb-1">Recurrence</span>
                  <select
                    className="select select-bordered select-sm bg-base-100"
                    value={scheduleType}
                    onChange={(e) => setScheduleType(e.target.value)}
                  >
                    <option value="immediate">Immediate</option>
                    <option value="once">One-Time</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                  </select>
                </label>

                <label className="form-control">
                  <span className="label-text text-xs mb-1">Display Timezone</span>
                  <select
                    className="select select-bordered select-sm bg-base-100"
                    value={timezoneName}
                    onChange={(e) => setTimezoneName(e.target.value)}
                  >
                    {TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>{tz}</option>
                    ))}
                  </select>
                </label>

                <label className="form-control">
                  <span className="label-text text-xs mb-1">Local time ({Intl.DateTimeFormat().resolvedOptions().timeZone}, optional)</span>
                  <input
                    type="datetime-local"
                    className="input input-bordered input-sm bg-base-100"
                    value={scheduledAtLocal}
                    onChange={(e) => setScheduledAtLocal(e.target.value)}
                    disabled={scheduleType === "immediate"}
                  />
                </label>
              </div>
              <div className="flex justify-end">
                <Button size="sm" type="submit" disabled={busy || !selectedCampaignId}>
                  Save Schedule
                </Button>
              </div>
            </form>
          )}

          <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
            <h3 className="text-sm font-bold">Configured Schedules</h3>
            <DataTable
              columns={[
                { key: "schedule_type", header: "Frequency", render: (r) => <span className="uppercase font-semibold">{r.schedule_type}</span> },
                { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                { key: "timezone_name", header: "Timezone" },
                { key: "next_run_at_utc", header: "Next Run (UTC)", render: (r) => r.next_run_at_utc ? new Date(r.next_run_at_utc).toLocaleString(undefined, {timeZone:"UTC"}) : "—" },
                { key: "occurrence_count", header: "Runs" },
                {
                  key: "actions",
                  header: "Controls",
                  render: (r) => (
                    <div className="flex gap-1.5">
                      {r.status === "active" && (
                        <Button size="xs" variant="outline" disabled={busy} onClick={() => changeSchedule(r.id, "paused")}>
                          Pause
                        </Button>
                      )}
                      {r.status === "paused" && (
                        <Button size="xs" variant="outline" disabled={busy} onClick={() => changeSchedule(r.id, "active")}>
                          Resume
                        </Button>
                      )}
                      {r.status !== "cancelled" && r.status !== "completed" && (
                        <Button size="xs" variant="ghost" disabled={busy} onClick={() => changeSchedule(r.id, "cancelled")}>
                          Cancel
                        </Button>
                      )}
                    </div>
                  ),
                },
              ]}
              data={schedules}
            />
          </div>
        </div>
      )}

      {/* DISTRIBUTION QUEUE & EXECUTION CONTROLS */}
      {tab === "distribution" && (
        <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold">Distribution Execution Queue & Controls</h2>
              <p className="text-xs text-base-content/60">
                Inspect live status, queue queued runs, or pause, resume, and cancel in-progress executions cleanly.
              </p>
            </div>
            {canManageDist && selectedCampaignId && (
              <div className="flex gap-2">
                <Button size="xs" variant="outline" disabled={busy} onClick={() => handleExecuteNow(selectedCampaignId, false)}>
                  Enqueue Queued Job
                </Button>
                <Button size="xs" disabled={busy} onClick={() => handleExecuteNow(selectedCampaignId, true)}>
                  Execute Immediately
                </Button>
              </div>
            )}
          </div>
          <DataTable
            columns={[
              { key: "id", header: "Run ID", render: (r) => <span className="font-mono text-xs">{r.id.slice(0, 8)}</span> },
              { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
              { key: "channels", header: "Channels", render: (r) => (r.channels || []).join(", ") },
              { key: "target_audience_size", header: "Target Scale" },
              { key: "delivered_count", header: "Delivered", render: (r) => r.summary?.delivered ?? r.delivered_count ?? 0 },
              {
                key: "controls",
                header: "Controls",
                render: (r) => (
                  <div className="flex flex-wrap gap-1.5">
                    {canManageDist && (r.status === "queued" || r.status === "processing") && (
                      <Button size="xs" variant="outline" disabled={busy} onClick={() => handleExecutionControl(r.id, "pause")}>
                        Pause
                      </Button>
                    )}
                    {canManageDist && r.status === "paused" && (
                      <Button size="xs" variant="outline" disabled={busy} onClick={() => handleExecutionControl(r.id, "resume")}>
                        Resume
                      </Button>
                    )}
                    {canManageSim && r.status === "queued" && (
                      <Button size="xs" disabled={busy} onClick={() => handleExecutionControl(r.id, "simulate")}>
                        Run Sim
                      </Button>
                    )}
                    {canManageDist && r.status !== "completed" && r.status !== "cancelled" && (
                      <Button size="xs" variant="ghost" disabled={busy} onClick={() => handleExecutionControl(r.id, "cancel")}>
                        Cancel
                      </Button>
                    )}
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() => {
                        setSelectedExecutionId(r.id);
                        setTab("tracking");
                      }}
                    >
                      Inspect
                    </Button>
                  </div>
                ),
              },
            ]}
            data={executions}
          />
        </div>
      )}

      {/* DELIVERY TRACKING & RETRY EVENT LOG */}
      {tab === "tracking" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-base-300 bg-base-100 p-4">
            <select
              className="select select-bordered select-sm bg-base-100"
              value={selectedExecutionId}
              onChange={(e) => {
                setSelectedExecutionId(e.target.value);
              }}
            >
              <option value="">-- Select execution --</option>
              {executions.map((ex) => (
                <option key={ex.id} value={ex.id}>{ex.id.slice(0, 8)} · {ex.status}</option>
              ))}
            </select>
            <select
              className="select select-bordered select-sm bg-base-100"
              value={msgChannelFilter}
              onChange={(e) => setMsgChannelFilter(e.target.value)}
            >
              <option value="">All Channels</option>
              {ALL_CHANNELS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select
              className="select select-bordered select-sm bg-base-100"
              value={msgStatusFilter}
              onChange={(e) => setMsgStatusFilter(e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="delivered">delivered</option>
              <option value="permanently_failed">permanently_failed</option>
              <option value="retrying">retrying</option>
              <option value="cancelled">cancelled</option>
              <option value="queued">queued</option>
            </select>
            <Button size="xs" variant="outline" disabled={busy || !selectedExecutionId} onClick={() => loadExecutionDetails(selectedExecutionId)}>
              Apply Filter
            </Button>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2 rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold">Persisted Message Deliveries ({messagesData.total.toLocaleString()} total)</h3>
                <span className="text-xs text-base-content/60">Showing top 50</span>
              </div>
              <DataTable
                columns={[
                  { key: "recipient_key", header: "Recipient Ref", render: (r) => <span className="font-mono text-xs">{r.recipient_key}</span> },
                  { key: "channel", header: "Channel" },
                  { key: "language", header: "Lang" },
                  { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                  { key: "retry_count", header: "Retries" },
                  {
                    key: "inspect",
                    header: "Timeline",
                    render: (r) => (
                      <Button size="xs" variant="ghost" onClick={() => handleInspectMessage(r.id)}>
                        Events
                      </Button>
                    ),
                  },
                ]}
                data={messagesData.items || []}
              />
            </div>

            <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3">
              <h3 className="text-sm font-bold">Append-Only Event History</h3>
              {!inspectedMsgEvents ? (
                <p className="text-xs text-base-content/60">
                  Click &quot;Events&quot; on any message row to inspect state transitions, retry backoff attempts, and engagement logs.
                </p>
              ) : (
                <div className="space-y-3 text-xs">
                  <p className="font-mono text-base-content/75">
                    Message {inspectedMsgEvents.message.id.slice(0, 8)} · {inspectedMsgEvents.message.adapter_name || inspectedMsgEvents.message.channel}
                  </p>
                  <div className="space-y-1.5">
                    <p className="font-semibold">Delivery Attempts:</p>
                    {inspectedMsgEvents.delivery_events.map((ev) => (
                      <div key={ev.id} className="rounded border border-base-200 p-2 bg-base-200/30">
                        <div className="flex justify-between font-semibold">
                          <span>#{ev.attempt_number} · {ev.status}</span>
                          <span>{ev.adapter_name}</span>
                        </div>
                        {ev.failure_reason && <p className="text-error mt-0.5">{ev.failure_reason}</p>}
                      </div>
                    ))}
                  </div>
                  <div className="space-y-1.5">
                    <p className="font-semibold">Engagement Events:</p>
                    {inspectedMsgEvents.engagement_events.map((ev) => (
                      <div key={ev.id} className="rounded border border-base-200 p-2 bg-base-200/30 flex justify-between">
                        <span className="font-semibold uppercase">{ev.event_type}</span>
                        <span className="text-base-content/60">{new Date(ev.occurred_at).toLocaleTimeString()}</span>
                      </div>
                    ))}
                    {inspectedMsgEvents.engagement_events.length === 0 && (
                      <p className="text-base-content/60">No engagement events recorded for this message.</p>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ENGAGEMENT / FEEDBACK / ANALYTICS TABS */}
      {canViewAnalytics && (tab === "engagement" || tab === "feedback" || tab === "analytics") && (
        <AnalyticsPanel
          mode={tab}
          executions={executions}
          selectedExecutionId={selectedExecutionId}
          onSelectExecution={(id) => {
            setSelectedExecutionId(id);
          }}
          loading={loadingRuns || loadingReport}
          analytics={analytics}
          comparison={comparison}
          feedbackRows={feedbackRows}
          onSubmitFeedback={canViewAnalytics ? handleSubmitFeedback : undefined}
          onExport={canViewAnalytics ? handleExportReport : undefined}
          busy={busy}
        />
      )}

      {/* SIMULATION SETTINGS */}
      {tab === "simulation" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
            <h3 className="text-sm font-bold">Versioned Hybrid Simulation Configurations</h3>
            {canManageSim && (
              <form onSubmit={handleCreateConfig} className="grid gap-2 sm:grid-cols-2 border-b border-base-200 pb-4">
                <input
                  type="text"
                  className="input input-bordered input-sm bg-base-100 sm:col-span-2"
                  placeholder="Config name"
                  value={cfgName}
                  onChange={(e) => setCfgName(e.target.value)}
                  required
                />
                <input
                  type="number"
                  min={1}
                  max={250000}
                  className="input input-bordered input-sm bg-base-100"
                  value={cfgAudienceSize}
                  onChange={(e) => setCfgAudienceSize(e.target.value)}
                />
                <select
                  className="select select-bordered select-sm bg-base-100"
                  value={cfgSpeed}
                  onChange={(e) => setCfgSpeed(e.target.value)}
                >
                  <option value="accelerated">Accelerated</option>
                  <option value="instant">Instant</option>
                  <option value="real_time">Real-Time</option>
                </select>
                <input
                  type="number"
                  min={0}
                  max={10}
                  className="input input-bordered input-sm bg-base-100"
                  value={cfgMaxRetries}
                  onChange={(e) => setCfgMaxRetries(e.target.value)}
                />
                <Button size="sm" type="submit" disabled={busy}>
                  Save & Activate Version
                </Button>
              </form>
            )}
            <DataTable
              columns={[
                { key: "version_number", header: "Ver", render: (r) => `v${r.version_number}` },
                { key: "name", header: "Name" },
                { key: "default_audience_size", header: "Default Scale" },
                { key: "simulation_speed", header: "Speed" },
                { key: "is_active", header: "Active", render: (r) => <StatusBadge status={r.is_active ? "approved" : "draft"} label={r.is_active ? "Active" : "Archived"} /> },
              ]}
              data={simConfigs}
            />
          </div>

          <div className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
            <h3 className="text-sm font-bold">Non-PII Synthetic Audience Persona Profiles</h3>
            {canManageSim && (
              <form onSubmit={handleCreateProfile} className="grid gap-2 sm:grid-cols-3 border-b border-base-200 pb-4">
                <input
                  type="text"
                  className="input input-bordered input-sm bg-base-100 sm:col-span-3"
                  placeholder="Persona profile name (e.g. Rural Hindi Feature-Phone)"
                  value={profName}
                  onChange={(e) => setProfName(e.target.value)}
                  required
                />
                <select
                  className="select select-bordered select-sm bg-base-100"
                  value={profChannel}
                  onChange={(e) => setProfChannel(e.target.value)}
                >
                  {ALL_CHANNELS.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <select
                  className="select select-bordered select-sm bg-base-100"
                  value={profLang}
                  onChange={(e) => setProfLang(e.target.value)}
                >
                  {ALL_LANGUAGES.map((l) => <option key={l} value={l}>{l.toUpperCase()}</option>)}
                </select>
                <Button size="sm" type="submit" disabled={busy || !profName.trim()}>
                  Add Profile
                </Button>
              </form>
            )}
            <DataTable
              columns={[
                { key: "name", header: "Profile" },
                { key: "preferred_channel", header: "Channel" },
                { key: "preferred_language", header: "Language" },
                { key: "engagement_propensity", header: "Propensity" },
                { key: "reachability_score", header: "Reach" },
              ]}
              data={simProfiles}
            />
          </div>
        </div>
      )}
    </div>
  );
}
