import RunChart from "../../components/dashboard/RunChart";
import { useState } from 'react';
import { useAuth } from '../../context';
import PageHeader from '../../components/layout/PageHeader';
import DataTable from '../../components/ui/DataTable';
import StatusBadge from '../../components/ui/StatusBadge';
import StatTile from '../../components/dashboard/StatTile';
import DispatchPanel from '../../components/dashboard/DispatchPanel';
import ApprovalQueue from '../../components/dashboard/ApprovalQueue';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import FormField from '../../components/ui/FormField';
import Alert from '../../components/ui/Alert';

// Illustrative setup data only. Active organizations receive API records.
const SAMPLE = {
  stats: { campaigns: 128, recipients: 1240500, deliveryRate: 96.4, awaiting: 3 },
  dispatch: {
    title: 'Dengue prevention advisory',
    subtitle: 'Meerut district, sent to 132,600 recipients',
    channels: [
      { id: 'sms', label: 'SMS', total: 48200, delivered: 47310 },
      { id: 'email', label: 'Email', total: 31500, delivered: 30140 },
      { id: 'whatsapp', label: 'WhatsApp', total: 40100, delivered: 39620 },
      { id: 'push', label: 'Push', total: 12800, delivered: 11890 },
    ],
  },
  approvals: [
    { id: 'a1', title: 'Polio drive reminder, Block 4', requestedBy: 'Anita Rao', requestedAt: '2 hours ago' },
    { id: 'a2', title: 'Vaccination camp schedule', requestedBy: 'Imran Qureshi', requestedAt: 'yesterday' },
    { id: 'a3', title: 'Heatwave safety notice', requestedBy: 'Anita Rao', requestedAt: 'yesterday' },
  ],
  campaigns: [
    { id: 'c1', name: 'Dengue prevention advisory', channels: ['SMS', 'Email', 'WhatsApp', 'Push'], recipients: 132600, status: 'delivered', updated: '12 Nov, 10:40' },
    { id: 'c2', name: 'Polio drive reminder, Block 4', channels: ['SMS', 'WhatsApp'], recipients: 48200, status: 'pending', updated: '12 Nov, 09:15' },
    { id: 'c3', name: 'Vaccination camp schedule', channels: ['SMS'], recipients: 21900, status: 'pending', updated: '11 Nov, 17:02' },
    { id: 'c4', name: 'Water quality bulletin', channels: ['Email', 'Push'], recipients: 9400, status: 'approved', updated: '11 Nov, 12:30' },
    { id: 'c5', name: 'Flu season guidance', channels: ['SMS', 'Email'], recipients: 60300, status: 'draft', updated: '10 Nov, 16:48' },
    { id: 'c6', name: 'Clinic timing change', channels: ['SMS'], recipients: 3100, status: 'rejected', updated: '9 Nov, 11:05' },
  ],
};

const COLUMNS = [
  { key: 'name', header: 'Campaign', render: (r) => <span className="font-semibold text-base-content">{r.name}</span> },
  { key: 'channels', header: 'Channels', render: (r) => r.channels.join(', ') },
  { key: 'recipients', header: 'Recipients', render: (r) => <span className="tabular-nums">{r.recipients.toLocaleString('en-IN')}</span> },
  { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'updated', header: 'Updated' },
];

export default function Overview({
  recent,
  stats,
  dispatch,
  approvals,
  campaigns,
  isLoading = false,
  error = null,
  onRetry,
  actions,
  isSample = true,
  live = false,
  dispatchNotice,
  campaignsLoading = false,
  onReview,
  onApprove,
  onReject,
}) {
  const { activeOrg, organizations = [], selectOrg, createOrg } = useAuth();
  const [newOrgName, setNewOrgName] = useState('');
  const [newOrgSlug, setNewOrgSlug] = useState('');
  const [slugManuallyEdited, setSlugManuallyEdited] = useState(false);
  const [isProvisioning, setIsProvisioning] = useState(false);
  const [switchingId, setSwitchingId] = useState(null);
  const [setupError, setSetupError] = useState('');
  const [showNewOrgForm, setShowNewOrgForm] = useState(organizations.length === 0);

  const handleProvision = async (e) => {
    e.preventDefault();
    setIsProvisioning(true);
    setSetupError('');
    try {
      await createOrg(newOrgName, newOrgSlug);
      setNewOrgName('');
      setNewOrgSlug('');
      setSlugManuallyEdited(false);
    } catch (err) {
      setSetupError(err.message || 'Failed to provision organization.');
    } finally {
      setIsProvisioning(false);
    }
  };

  const handleActivateOrg = async (orgId) => {
    setSwitchingId(orgId);
    setSetupError('');
    try {
      await selectOrg(orgId);
    } catch (err) {
      setSetupError(err.message || 'Failed to activate organization.');
    } finally {
      setSwitchingId(null);
    }
  };

  // Never fall back to demonstration data when a caller has switched to live mode.
  const resolvedStats = stats ?? (isSample ? SAMPLE.stats : { campaigns: 0, recipients: 0, deliveryRate: 0, awaiting: 0 });
  const resolvedDispatch = dispatch ?? (isSample ? SAMPLE.dispatch : { title: 'No dispatch activity', subtitle: 'No dispatch data is available yet.', channels: [] });
  const resolvedApprovals = approvals ?? (isSample ? SAMPLE.approvals : []);
  const resolvedCampaigns = campaigns ?? (isSample ? SAMPLE.campaigns : []);

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="What has gone out, what is on its way, and what needs your decision."
        breadcrumbs={['Platform', 'Overview']}
        actions={actions}
        badge={isSample ? <StatusBadge status="mock_sandbox" label="Sample data" /> : null}
      />

      {/* First-Run Institutional Organization Setup Card */}
      {!activeOrg && (
        <section aria-label="Organization setup" className="glow rounded-xl border border-primary/30 bg-base-100 p-6 shadow-sm space-y-4">
          <div className="border-b border-base-200 pb-3">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-warning animate-pulse" aria-hidden="true" />
              <h2 className="text-base font-bold text-base-content">Institutional Organization Setup</h2>
            </div>
            <p className="text-xs text-base-content/70 mt-1">
              SandeshVani operates on an institutional tenant model. Set up or select your organization to manage public awareness campaigns, audience contacts, and delivery channels.
            </p>
          </div>

          {setupError && (
            <Alert variant="error" title="Setup Error">
              {setupError}
            </Alert>
          )}

          {organizations.length > 0 && (
            <div className="space-y-3">
              <p className="text-xs font-semibold text-base-content/80">Available Organizations:</p>
              <div className="grid gap-2">
                {organizations.map((org) => (
                  <div key={org.id} className="flex items-center justify-between p-3 border border-base-300 rounded-lg bg-base-200/50">
                    <div>
                      <span className="font-semibold text-sm text-base-content">{org.name}</span>
                      <span className="ml-2 font-mono text-xs text-base-content/60">({org.slug})</span>
                    </div>
                    <Button
                      size="sm"
                      variant="primary"
                      isLoading={switchingId === org.id}
                      onClick={() => handleActivateOrg(org.id)}
                    >
                      Select & Activate
                    </Button>
                  </div>
                ))}
              </div>
              <div className="pt-2">
                <Button size="sm" variant="outline" onClick={() => setShowNewOrgForm((prev) => !prev)}>
                  {showNewOrgForm ? 'Cancel Provisioning' : '+ Provision Another Organization'}
                </Button>
              </div>
            </div>
          )}

          {(organizations.length === 0 || showNewOrgForm) && (
            <form onSubmit={handleProvision} className="space-y-3 pt-2">
              <h3 className="text-sm font-semibold text-base-content">
                {organizations.length > 0 ? 'Provision Additional Organization' : 'Provision Your First Organization'}
              </h3>
              <FormField label="Department / Institution Name" required>
                <Input
                  placeholder="e.g. Department of Public Health"
                  value={newOrgName}
                  onChange={(e) => {
                    setNewOrgName(e.target.value);
                    if (!slugManuallyEdited) {
                      setNewOrgSlug(e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''));
                    }
                  }}
                  disabled={isProvisioning}
                  required
                />
              </FormField>
              <FormField label="Tenant Identifier / Slug" required helperText="Lowercase letters, numbers, and hyphens (unique tenant namespace)">
                <Input
                  placeholder="e.g. dept-public-health"
                  value={newOrgSlug}
                  onChange={(e) => {
                    setSlugManuallyEdited(true);
                    setNewOrgSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]+/g, ''));
                  }}
                  disabled={isProvisioning}
                  required
                />
              </FormField>
              <div className="flex justify-end pt-2">
                <Button type="submit" variant="primary" size="sm" isLoading={isProvisioning}>
                  Provision Organization & Activate
                </Button>
              </div>
            </form>
          )}
        </section>
      )}

      {/* One panel, four numbers: the dividers are the cell gaps */}
      {isLoading ? (
        <div role="status" aria-live="polite" className="rounded-xl border border-base-300 bg-base-100 p-6 text-sm text-base-content/70">
          Loading workspace metrics…
        </div>
      ) : (
        <section aria-label="Key numbers" className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-base-300 bg-base-300 lg:grid-cols-4">
          <StatTile label={live ? "Campaigns" : "Campaigns sent"} value={resolvedStats.campaigns} hint="Since the workspace was created" />
          <StatTile label={live ? "Simulated messages" : "Recipients reached"} value={resolvedStats.recipients} hint={live ? "Latest simulation" : "Across all channels"} />
          <StatTile label="Delivery rate" value={resolvedStats.deliveryRate} decimals={1} suffix="%" hint={live ? "Latest simulation" : "Last 30 days"} />
          <StatTile label="Awaiting approval" value={resolvedStats.awaiting} needsAction={resolvedStats.awaiting > 0} hint="Needs a reviewer" />
        </section>
      )}

      {isLoading ? (
        <div role="status" aria-live="polite" className="rounded-xl border border-base-300 bg-base-100 p-6 text-sm text-base-content/70">
          Loading dispatch and approval data…
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            {dispatchNotice ?? <DispatchPanel
              live={live}
              key={resolvedDispatch.channels.map((channel) => `${channel.id}:${channel.total}:${channel.delivered}`).join('|')}
              title={resolvedDispatch.title}
              subtitle={resolvedDispatch.subtitle}
              channels={resolvedDispatch.channels}
            />}
          </div>
          {campaignsLoading ? <p role="status">Loading campaigns and approvals…</p> : error ? <p role="alert">{error}</p> : <ApprovalQueue live={live} onReview={onReview} items={resolvedApprovals} onApprove={onApprove} onReject={onReject} />}
        </div>
      )}

      {recent && <RunChart items={recent} />}
      <section aria-labelledby="recent-title" className="space-y-3">
        <h2 id="recent-title" className="text-base font-bold">Recent campaigns</h2>
        <DataTable
          columns={live ? COLUMNS.map(c => c.key === "updated" ? { ...c, header: "Created" } : c.key === "recipients" ? { ...c, header: "Latest run target" } : c) : COLUMNS}
          data={resolvedCampaigns}
          isLoading={isLoading || campaignsLoading}
          error={error}
          onRetry={onRetry}
          emptyTitle="No campaigns yet"
          emptyDescription="Create your first campaign to start reaching your audience."
        />
      </section>
    </>
  );
}
