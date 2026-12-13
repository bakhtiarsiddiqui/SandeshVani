import { useEffect, useState } from "react";
import { listCampaigns } from "../../api/endpoints/governance";
import { compareExecutionAnalytics, getExecutionAnalytics } from "../../api/endpoints/distribution";
import Overview from "./Overview";

async function latestAnalytics() {
  const { items } = await compareExecutionAnalytics(8);
  return items.length ? { ...await getExecutionAnalytics(items[0].execution_id), recent: items } : null;
}

function usePanel(load, allowed) {
  const [state, setState] = useState({ loading: allowed });
  useEffect(() => {
    if (!allowed) return;
    let active = true;
    load().then(
      data => { if (active) setState({ data }); },
      () => { if (active) setState({ failed: true }); },
    );
    return () => { active = false; };
  }, [load, allowed]);
  return state;
}

export default function OrganizationOverview({ canOpenStudio, permissions, onNavigateWorkspace }) {
  const [revision, refresh] = useState(0);
  const canRead = permissions.includes("campaigns:read");
  const canAnalyze = permissions.includes("campaigns.analytics.view");
  return <OverviewPanels key={`${revision}:${canRead}:${canAnalyze}`}
    canOpenStudio={canOpenStudio} canRead={canRead} canAnalyze={canAnalyze} permissions={permissions}
    onNavigateWorkspace={onNavigateWorkspace} retry={() => refresh(v => v + 1)} />;
}

function OverviewPanels({ canOpenStudio, canRead, canAnalyze, permissions, onNavigateWorkspace, retry }) {
  const campaignPanel = usePanel(listCampaigns, canRead);
  const analytics = usePanel(latestAnalytics, canAnalyze);
  const campaigns = campaignPanel.data ?? [];
  const metrics = analytics.data;
  const canRepair = !canAnalyze && permissions.includes("organization:update")
    && permissions.includes("roles:assign") && permissions.includes("analytics:read");
  const campaignError = !canRead ? "Campaign access is required."
    : campaignPanel.failed ? "Could not load campaigns and approvals." : null;
  const dispatchNotice = !canAnalyze ? (
    <div className="glow p-5">
      <p>Delivery metrics require distribution analytics access.</p>
      {canRepair && <button className="btn btn-sm mt-3" onClick={() => onNavigateWorkspace("org-settings")}>
        Open Settings to repair distribution permissions
      </button>}
    </div>
  ) : analytics.failed ? (
    <div className="glow p-5" role="alert">Could not load delivery metrics. <button className="btn btn-sm" onClick={retry}>Retry</button></div>
  ) : analytics.loading ? <p role="status">Loading delivery metrics…</p> : null;
  const approvals = campaigns.filter(c => c.status === "submitted").map(c => ({
    id: c.id, title: c.name, requestedBy: c.latest_version ? "Version " + c.latest_version.version_number : "Submitted",
    requestedAt: c.latest_version?.submitted_at ? new Date(c.latest_version.submitted_at).toLocaleString() : "",
  }));
  const result = {
    stats: {
      campaigns: campaignPanel.data?.length, awaiting: campaignPanel.data && approvals.length,
      recipients: metrics === null ? 0 : metrics?.total_messages, deliveryRate: metrics?.delivery_rate,
    },
    dispatch: metrics && {
      title: metrics.campaign_title || "Latest execution",
      subtitle: "Latest simulated execution · " + metrics.execution_status,
      channels: metrics.channel_breakdown.map(c => ({
        id: c.channel, label: c.channel, total: c.total_messages, delivered: c.delivered,
      })),
    },
    recent: metrics?.recent,
    approvals,
    campaigns: campaigns.map(c => ({
      ...c, channels: c.latest_version?.channels || [],
      recipients: metrics?.campaign_id === c.id ? metrics.target_audience_size : "—",
      updated: new Date(c.created_at).toLocaleString(),
    })),
  };
  return <Overview {...result} isSample={false} live dispatchNotice={dispatchNotice}
    campaignsLoading={campaignPanel.loading} error={campaignError} onRetry={campaignPanel.failed ? retry : undefined}
    actions={<div className="flex gap-2 flex-wrap">
      {canOpenStudio &&
        <button className="btn btn-primary" onClick={() => onNavigateWorkspace("ai-campaigns")}>Open AI studio ↗</button>}
      {permissions.includes("campaigns:read") &&
        <button className="btn btn-primary" onClick={() => onNavigateWorkspace("campaigns")}>Open campaigns</button>}
      <button className="btn btn-sm" onClick={retry}>Refresh overview</button></div>}
    onReview={permissions.includes("approvals:read") ? () => onNavigateWorkspace("approvals") : null}
  />;
}
