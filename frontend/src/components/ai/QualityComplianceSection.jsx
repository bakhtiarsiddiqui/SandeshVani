import { SUPPORTED_LANGUAGES } from "./aiConstants";
import useCampaignPreview from "../../hooks/useCampaignPreview";
import CampaignPreview from "../CampaignPreview";
import SegmentSelector from "../SegmentSelector";
import { useEffect, useState } from "react";
import Button from "../ui/Button";
import Alert from "../ui/Alert";
import Input from "../ui/Input";
import FormField from "../ui/FormField";
import StatusBadge from "../ui/StatusBadge";
import { getAiErrorMessage, runQualityCheck } from "../../api/endpoints/ai";
import {
  createCampaign,
  createCampaignContentRevision,
  createCampaignVersion,
  decideCampaignApproval,
  executeMockCampaign,
  getCampaignDetail,
  getExecutionAnalytics,
  listCampaigns,
  listSegments,
  submitCampaignVersion,
} from "../../api/endpoints/governance";

import Segments from "../../pages/workspaces/Segments";

function useTargets(load, allowed, label) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    if (!allowed) return;
    let active = true;
    load().then(
      rows => { if (active) setState({ rows }); },
      () => { if (active) setState({ error: "Could not load " + label + ". Refresh targets to retry." }); },
    );
    return () => { active = false; };
  }, [load, allowed, label, revision]);
  function refresh() {
    setState({ loading: true });
    setRevision(n => n + 1);
  }
  if (!allowed) return { rows: [], error: "You need permission to read " + label + ".", refresh };
  return { rows: [], ...state, refresh };
}

export default function QualityComplianceSection({
  activeDraft,
  originalDraft,
  channel = "sms",
  language = "en",
  tone = "official",
  facts,
  campaignName,
  objective,
  purposeCode = "public_health",
  variantsByLang = { en: "", hi: "" },
  setVariantsByLang,
  translatedCopy,
  selectedSegment,
  permissions = [],
  currentUser = null, onNavigateWorkspace,
}) {
  const [qcResult, setQcResult] = useState(null);
  const [qcLoading, setQcLoading] = useState(false);
  const [qcError, setQcError] = useState("");

  const campaignList = useTargets(listCampaigns, permissions.includes("campaigns:read"), "campaigns");
  const segmentList = useTargets(listSegments, permissions.includes("segments:read"), "segments");
  const campaigns = campaignList.rows;
  const segments = segmentList.rows.filter(s => s.latest_version_id && s.status !== "archived");
  const [campaignId, setSelectedCampaignId] = useState(null);
  const [segmentId, setSelectedSegmentVersionId] = useState(null);
  const targetCampaign = campaignId ?? (campaigns.length === 1 ? campaigns[0].id : "");
  const selectedCampaignId = campaigns.some(c => c.id === targetCampaign) ? targetCampaign : "";
  const targetVersion = segmentId ?? selectedSegment?.latest_version_id;
  const selectedSegmentVersionId = segments.some(s => s.latest_version_id === targetVersion) ? targetVersion : "";
  const [campaignDetail, setCampaignDetail] = useState(null);
  const [showNewSegment, setShowNewSegment] = useState(false);
  const canCreateSegment = ["segments:read", "segments:create", "segments:update"].every(p => permissions.includes(p));
  const [showNewCampaign, setShowNewCampaign] = useState(false);
  const [newCampaignTitle, setNewCampaignTitle] = useState(campaignName || "");
  const [newCampaignObjective, setNewCampaignObjective] = useState(objective || "");
  const [newCampaignPurpose, setNewCampaignPurpose] = useState(purposeCode || "public_health");

  const [copies, setCopies] = useState(() => {
    const initial = { en:"", hi:"", ...variantsByLang };
    if (activeDraft && !initial[language]) initial[language] = activeDraft;
    if (translatedCopy?.status === "accepted") {
      initial[translatedCopy.language] ||= translatedCopy.text;
      initial[translatedCopy.sourceLanguage] ||= translatedCopy.sourceText || originalDraft;
    }
    return initial;
  });
  const displayed = SUPPORTED_LANGUAGES.filter(lang => lang.code in copies);

  const [govLoading, setGovLoading] = useState(false);
  const [govNotice, setGovNotice] = useState(null);
  const [rationale, setRationale] = useState("");
  const [analytics, setAnalytics] = useState(null);

  const canCreateCampaign = permissions.includes("campaigns:create");
  const canUpdateContent =
    permissions.includes("campaigns:content:update") || permissions.includes("campaigns:update");
  const canSubmit = permissions.includes("campaigns:submit");
  const canApprove = permissions.includes("approvals:approve");
  const canReject = permissions.includes("approvals:reject");
  const canMockExecute = permissions.includes("distribution:mock_execute");

  const [values, setValues] = useState({});
  const pending = !Object.values(copies).some(Boolean) && translatedCopy?.status === "pending" ? translatedCopy : null;
  const [reviewLang, setReviewLang] = useState(pending?.language || (copies[language] ? language : Object.keys(copies).find(k=>copies[k]) || "en"));
  const rawSource = translatedCopy?.language === reviewLang ? translatedCopy.sourceText : null;
  const preview = useCampaignPreview(copies, values);
  const sourcePreview = useCampaignPreview({source:rawSource || ""},values);
  const source = sourcePreview?.data?.source.text ?? rawSource;
  const reviewText = pending?.text ?? preview?.data?.[reviewLang]?.text ?? copies[reviewLang];
  function editVariant(lang,text) {
    const next = {...copies,[lang]:text};
    setCopies(next);
    setVariantsByLang?.(next);
    setReviewLang(lang);
  }
  const [checkRevision, recheck] = useState(0);
  const factsJson = JSON.stringify(facts);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      setQcError("");
      setQcResult(null);
      if (!reviewText?.trim()) { setQcLoading(false); return; }
      setQcLoading(true);
      try {
        const brief = factsJson && JSON.parse(factsJson);
        const result = await runQualityCheck({
          text: reviewText, channel, language: reviewLang, tone,
          key_facts: brief?.event ? brief : null, source_text: source || null,
          source_language: source ? translatedCopy.sourceLanguage : null,
        });
        if (active) setQcResult(result);
      } catch (err) {
        if (active) setQcError(getAiErrorMessage(err,"Quality check failed."));
      } finally { if (active) setQcLoading(false); }
    },150);
    return () => { active=false; clearTimeout(timer); };
  }, [reviewText, reviewLang, source, channel, tone, factsJson, translatedCopy, checkRevision]);

  useEffect(() => {
    if (!selectedCampaignId) return undefined;
    let cancelled = false;
    getCampaignDetail(selectedCampaignId)
      .then((detail) => {
        if (cancelled) return;
        setCampaignDetail(detail);
        const latest = detail.versions?.[0];
        if (latest?.execution?.id) {
          getExecutionAnalytics(latest.execution.id)
            .then((stats) => {
              if (!cancelled) setAnalytics(stats);
            })
            .catch(() => {});
        } else {
          setAnalytics(null);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [selectedCampaignId]);

  const handleCreateCampaign = async (e) => {
    e.preventDefault();
    setGovLoading(true);
    setGovNotice(null);
    try {
      const created = await createCampaign({
        name: newCampaignTitle.trim(),
        objective: newCampaignObjective.trim(),
        purpose_code: newCampaignPurpose.trim() || "public_health",
      });
      setShowNewCampaign(false);
      campaignList.refresh();
      setSelectedCampaignId(created.id);
      setGovNotice({ type: "success", message: `Created campaign "${created.name}".` });
    } catch (err) {
      setGovNotice({ type: "error", message: getAiErrorMessage(err, "Could not create campaign.") });
    } finally {
      setGovLoading(false);
    }
  };

  const buildRenderedVariants = () => {
    const langMap = Object.fromEntries(Object.entries(copies).filter(([,text])=>text?.trim()).map(([lang,text])=>[lang,text.trim()]));
    return {
      variants: { [channel]: langMap },
      languages: Object.keys(langMap),
    };
  };

  const handleSaveToGovernance = async (asRevision = false) => {
    if (!selectedCampaignId) {
      setGovNotice({ type: "error", message: "Select or create a campaign first." });
      return;
    }
    if (preview?.blocked) return;
    const { variants, languages } = buildRenderedVariants();
    for (const lang of languages) {
      if (preview?.data) variants[channel][lang] = preview.data[lang].text.trim();
    }
    if (languages.length === 0) {
      setGovNotice({ type: "error", message: "Provide at least one message variant." });
      return;
    }
    if (!asRevision && !selectedSegmentVersionId) {
      setGovNotice({ type: "error", message: "Select a target audience segment version first." });
      return;
    }
    setGovLoading(true);
    setGovNotice(null);
    try {
      setVariantsByLang?.(copies);
      const latestVer = campaignDetail?.versions?.[0];
      if (asRevision && latestVer) {
        const rev = await createCampaignContentRevision(selectedCampaignId, latestVer.id, variants);
        setGovNotice({
          type: "success",
          message: `Saved immutable content revision v${rev.version_number} (hash ${rev.content_hash.slice(0, 10)}…).`,
        });
      } else {
        const ver = await createCampaignVersion(selectedCampaignId, {
          channels: [channel],
          languages,
          segment_version_id: selectedSegmentVersionId,
          brief_facts: facts?.event ? facts : undefined,
          campaign_values: Object.fromEntries(Object.entries(values).filter(([key,value]) => value.trim() && Object.values(copies).some(text=>text.includes("{{"+key+"}}")))),
          rendered_variants: variants,
        });
        setGovNotice({
          type: "success",
          message: `Created campaign version v${ver.version_number} in draft status.`,
        });
      }
      const refreshed = await getCampaignDetail(selectedCampaignId);
      setCampaignDetail(refreshed);
      campaignList.refresh();
    } catch (err) {
      setGovNotice({ type: "error", message: getAiErrorMessage(err, "Failed to save campaign version.") });
    } finally {
      setGovLoading(false);
    }
  };

  const handleSubmitVersion = async (versionId) => {
    setGovLoading(true);
    setGovNotice(null);
    try {
      const sub = await submitCampaignVersion(selectedCampaignId, versionId);
      setGovNotice({
        type: "success",
        message: `Version submitted for independent human approval (status: ${sub.status}).`,
      });
      setCampaignDetail(await getCampaignDetail(selectedCampaignId));
      campaignList.refresh();
    } catch (err) {
      setGovNotice({ type: "error", message: getAiErrorMessage(err, "Submission failed.") });
    } finally {
      setGovLoading(false);
    }
  };

  const handleApprovalDecision = async (versionId, decision) => {
    if (!rationale.trim()) {
      setGovNotice({ type: "error", message: "Reviewer rationale is required for institutional audit." });
      return;
    }
    setGovLoading(true);
    setGovNotice(null);
    try {
      const res = await decideCampaignApproval(selectedCampaignId, versionId, {
        decision,
        rationale: rationale.trim(),
      });
      setGovNotice({
        type: "success",
        message: `Approval decision recorded: ${res.decision.toUpperCase()} (hash ${res.version_hash.slice(0, 10)}…).`,
      });
      setCampaignDetail(await getCampaignDetail(selectedCampaignId));
      campaignList.refresh();
    } catch (err) {
      setGovNotice({
        type: "error",
        message: getAiErrorMessage(err, "Approval decision rejected by governance guard."),
      });
    } finally {
      setGovLoading(false);
    }
  };

  const handleMockExecute = async (versionId) => {
    setGovLoading(true);
    setGovNotice(null);
    try {
      const exec = await executeMockCampaign(selectedCampaignId, versionId);
      setGovNotice({
        type: "info",
        message: `Mock execution enqueued (${exec.status}). Start the local worker to process delivery metrics.`,
      });
      const stats = await getExecutionAnalytics(exec.id).catch(() => null);
      if (stats) setAnalytics(stats);
      setCampaignDetail(await getCampaignDetail(selectedCampaignId));
    } catch (err) {
      setGovNotice({ type: "error", message: getAiErrorMessage(err, "Failed to enqueue mock execution.") });
    } finally {
      setGovLoading(false);
    }
  };

  const activeCampaignDetail = selectedCampaignId && campaignDetail?.id === selectedCampaignId ? campaignDetail : null;
  const latestVersion = activeCampaignDetail?.versions?.[0] || null;
  const isSelfCreatorOrSubmitter =
    currentUser?.id &&
    latestVersion &&
    (latestVersion.created_by === currentUser.id || latestVersion.submitted_by === currentUser.id);

  return (
    <div className="space-y-6">
      {/* Heuristic Quality Checks Section */}
      <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Quality & Compliance Pre-Review</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              Automated heuristic checks for facts, PII, length, placeholders, and numeric translation anchors.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select aria-label="Review language" className="select select-sm" value={reviewLang} onChange={e => setReviewLang(e.target.value)}>
              {displayed.map(lang=><option key={lang.code} value={lang.code}>{lang.name}</option>)}
            </select>
            {qcResult && (
              <StatusBadge
                status={qcResult.passed ? "approved" : "rejected"}
                label={`Score: ${qcResult.score}%`}
              />
            )}
            <Button size="sm" variant="outline" isLoading={qcLoading} onClick={() => recheck(n => n+1)}>
              Run Quality Check
            </Button>
          </div>
        </div>

        {pending && <p>Checking the pending translation. Accept it in Multilingual Translation to include it in a campaign.</p>}
        {facts && <p className="text-sm">Brief included with new versions for independent verification · {Object.values(facts).join(" · ")}</p>}
        <Alert variant="info" title="Heuristic Verification Notice">
          {qcResult?.disclaimer ||
            "Automated heuristic pre-review checks only. Not legal certification or regulatory approval."}
        </Alert>

        {qcError && (
          <Alert variant="error" title="Quality Check Error">
            {qcError}
          </Alert>
        )}

        {qcResult?.checks && (
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 text-xs">
            {qcResult.checks.map((item) => (
              <div key={item.id} className="flex items-start gap-2.5 p-3 rounded-lg bg-base-200 border border-base-300">
                <span className={item.passed ? "text-success font-bold" : item.severity === "error" ? "text-error font-bold" : "text-warning font-bold"}>
                  {item.passed ? "✓" : "!"}
                </span>
                <div>
                  <p className="font-semibold text-base-content">{item.label}</p>
                  <p className="text-[11px] text-base-content/70 mt-0.5">{item.detail}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Mandatory Campaign Governance Integration */}
      <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Campaign Governance, Approval & Mock Execution</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              Save finalized AI content into immutable campaign versions, submit for four-eyes human approval, and run simulated execution.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={govLoading || campaignList.loading || segmentList.loading}
            onClick={() => { campaignList.refresh(); segmentList.refresh(); }}>Refresh targets</Button>
          {canCreateSegment && <Button size="sm" variant="outline" onClick={() => setShowNewSegment(v => !v)}>
            {showNewSegment ? "Cancel segment" : "+ New Segment"}
          </Button>}
          {canCreateCampaign && (
            <Button size="sm" variant="outline" onClick={() => setShowNewCampaign((p) => !p)}>
              {showNewCampaign ? "Cancel" : "+ New Campaign"}
            </Button>
          )}
          </div>
        </div>

        {showNewSegment && <Segments permissions={permissions} onCreated={created => {
          setSelectedSegmentVersionId(created.latest_version_id);
          setShowNewSegment(false);
          segmentList.refresh();
          setGovNotice({ type: "success", message: "Segment saved." });
        }} />}

        {showNewCampaign && (
          <form onSubmit={handleCreateCampaign} className="rounded-xl border border-base-300 bg-base-200/50 p-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <FormField label="Campaign Name" required>
                <Input value={newCampaignTitle} onChange={(e) => setNewCampaignTitle(e.target.value)} required />
              </FormField>
              <FormField label="Objective" required>
                <Input value={newCampaignObjective} onChange={(e) => setNewCampaignObjective(e.target.value)} required />
              </FormField>
              <FormField label="Purpose Code" required>
                <Input value={newCampaignPurpose} onChange={(e) => setNewCampaignPurpose(e.target.value)} required />
              </FormField>
            </div>
            <div className="flex justify-end">
              <Button type="submit" size="sm" variant="primary" isLoading={govLoading}>
                Create Campaign
              </Button>
            </div>
          </form>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Target Governance Campaign" error={campaignList.error}
            helperText={!campaignList.loading && !campaignList.error && !campaigns.length
              ? canCreateCampaign ? "No campaigns yet. Choose + New Campaign above." : "Ask a campaign creator to create a campaign." : null}>
            <select
              aria-label="Target Campaign"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              disabled={!campaigns.length || govLoading} value={selectedCampaignId}
              onChange={(e) => setSelectedCampaignId(e.target.value)}
            >
              <option value="">{campaignList.loading ? "Loading campaigns…" : campaigns.length ? "Select a campaign" : "No campaigns available"}</option>
              {campaigns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.status})
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Target Audience Segment Version" error={segmentList.error}
            helperText={!segmentList.loading && !segmentList.error && !segments.length
              ? canCreateSegment ? "No saved segment versions. Choose + New Segment above." : "Ask a segment editor to save an active segment version." : null}>
            <SegmentSelector segments={segments} loading={segmentList.loading} onNavigateWorkspace={permissions.includes("segments:read") ? onNavigateWorkspace : null}
              aria-label="Target Audience Segment Version" className="select select-bordered select-sm w-full bg-base-200"
              disabled={govLoading} value={selectedSegmentVersionId} onChange={e => setSelectedSegmentVersionId(e.target.value)} />
          </FormField>
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          {displayed.map(({code,name}) => <FormField key={code} label={name+" Variant ("+channel.toUpperCase()+")"} helperText="Leave empty to omit this language">
            <textarea lang={code} aria-label={name+" Governance Variant"}
              className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs min-h-[100px]"
              value={copies[code] || ""} onChange={e => editVariant(code,e.target.value)} />
          </FormField>)}
        </div>
        <CampaignPreview preview={preview} values={values} change={setValues} />
        <div className="flex flex-wrap gap-2">
          {canUpdateContent && (
            <>
              <Button
                variant="primary"
                size="sm"
                isLoading={govLoading}
                disabled={!selectedCampaignId || !selectedSegmentVersionId || preview?.blocked}
                onClick={() => handleSaveToGovernance(false)}
              >
                Save as New Campaign Version
              </Button>
              {latestVersion && (
                <Button
                  variant="outline"
                  size="sm"
                  isLoading={govLoading}
                  disabled={Boolean(preview?.blocked || Object.keys(values).length)}
                  onClick={() => handleSaveToGovernance(true)}
                >
                  Save as Content Revision (v{latestVersion.version_number + 1})
                </Button>
              )}
            </>
          )}
        </div>

        {govNotice && (
          <Alert variant={govNotice.type} title="Governance Status">
            {govNotice.message}
          </Alert>
        )}

        {/* Latest Version Lifecycle & Human Approval Controls */}
        {latestVersion && (
          <div className="rounded-xl border border-base-300 bg-base-200/40 p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-base-300 pb-2">
              <div className="space-y-0.5">
                <p className="font-bold text-sm">
                  Latest Version: v{latestVersion.version_number}
                </p>
                <p className="text-[11px] font-mono text-base-content/60">
                  SHA-256: {latestVersion.content_hash.slice(0, 16)}… · Channels: {latestVersion.channels.join(", ")} · Languages: {latestVersion.languages.join(", ")}
                </p>
              </div>
              <StatusBadge
                status={
                  latestVersion.status === "approved"
                    ? "approved"
                    : latestVersion.status === "changes_requested"
                    ? "rejected"
                    : "pending"
                }
                label={latestVersion.status}
              />
            </div>

            {latestVersion.status === "draft" && canSubmit && (
              <div className="flex justify-end">
                <Button
                  size="sm"
                  variant="primary"
                  isLoading={govLoading}
                  onClick={() => handleSubmitVersion(latestVersion.id)}
                >
                  Submit v{latestVersion.version_number} for Human Approval
                </Button>
              </div>
            )}

            {latestVersion.status === "submitted" && (canApprove || canReject) && (
              <div className="space-y-3">
                {isSelfCreatorOrSubmitter && (
                  <Alert variant="warning" title="Four-Eyes Separation Enforced">
                    Backend governance prohibits the version creator or submitter from approving their own submission. Sign in as an independent Approver user to record approval.
                  </Alert>
                )}
                <FormField label="Human Reviewer Rationale (Required for Audit)">
                  <Input
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                    placeholder="Document review verification details..."
                  />
                </FormField>
                <div className="flex justify-end gap-2">
                  {canReject && (
                    <Button
                      size="sm"
                      variant="danger"
                      isLoading={govLoading}
                      onClick={() => handleApprovalDecision(latestVersion.id, "changes_requested")}
                    >
                      Request Changes
                    </Button>
                  )}
                  {canApprove && (
                    <Button
                      size="sm"
                      variant="primary"
                      isLoading={govLoading}
                      onClick={() => handleApprovalDecision(latestVersion.id, "approved")}
                    >
                      Approve Campaign Version
                    </Button>
                  )}
                </div>
              </div>
            )}

            {latestVersion.approval && (
              <div className="text-xs rounded-lg border border-base-300 bg-base-100 p-3">
                <p className="font-semibold">
                  Decision: {latestVersion.approval.decision.toUpperCase()}
                </p>
                <p className="text-base-content/70 mt-0.5">
                  Rationale: {latestVersion.approval.rationale}
                </p>
              </div>
            )}

            {/* Mock Execution & Analytics (Only after Approval) */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-base-300">
              <span className="text-xs text-base-content/70">
                Mock execution requires independent approval (`status === approved`).
              </span>
              <div className="flex gap-2">
                {latestVersion.execution?.id && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={async () => {
                      const stats = await getExecutionAnalytics(latestVersion.execution.id);
                      setAnalytics(stats);
                    }}
                  >
                    Refresh Mock Analytics
                  </Button>
                )}
                {canMockExecute && (
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={latestVersion.status !== "approved" || Boolean(latestVersion.execution)}
                    isLoading={govLoading}
                    onClick={() => handleMockExecute(latestVersion.id)}
                  >
                    {latestVersion.execution ? `Execution: ${latestVersion.execution.status}` : "Run Mock Campaign Execution"}
                  </Button>
                )}
              </div>
            </div>

            {analytics && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-2 text-xs">
                {[
                  ["Mode", analytics.simulated ? "SIMULATED" : "LIVE"],
                  ["Target", analytics.target_recipients],
                  ["Eligible", analytics.eligible_recipients],
                  ["Excluded", analytics.excluded_recipients],
                  ["Accepted", analytics.accepted],
                ].map(([lbl, val]) => (
                  <div key={lbl} className="rounded-lg bg-base-100 border border-base-300 p-2.5">
                    <p className="text-[10px] uppercase text-base-content/60">{lbl}</p>
                    <p className="font-bold text-sm">{val}</p>
                  </div>
                ))}
              </div>
            )}

            {/* Immutable Version History Table */}
            {activeCampaignDetail?.versions?.length > 1 && (
              <div className="pt-2 border-t border-base-300 space-y-1.5">
                <p className="text-xs font-bold text-base-content/80">Immutable Version History</p>
                <div className="space-y-1 text-xs">
                  {activeCampaignDetail.versions.map((v) => (
                    <div key={v.id} className="flex justify-between items-center p-2 rounded bg-base-100 border border-base-300">
                      <span className="font-mono">
                        v{v.version_number} · {v.content_hash.slice(0, 10)}…
                      </span>
                      <StatusBadge
                        status={v.status === "approved" ? "approved" : v.status === "changes_requested" ? "rejected" : "pending"}
                        label={v.status}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
