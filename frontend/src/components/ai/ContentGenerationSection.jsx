import apiClient from "../../api/client";
import { useEffect, useRef, useState } from "react";
import Button from "../ui/Button";
import FormField from "../ui/FormField";
import Input from "../ui/Input";
import Alert from "../ui/Alert";
import StatusBadge from "../ui/StatusBadge";
import {
  cancelGenerationJob,
  createGenerationJob,
  getAiErrorMessage,
  getGenerationJob,
} from "../../api/endpoints/ai";
import {
  CHANNEL_CONFIGS,
  CONTENT_TYPES,
  SUPPORTED_LANGUAGES,
  TONE_OPTIONS,
} from "./aiConstants";

export default function ContentGenerationSection({
  campaignName,
  setCampaignName,
  objective,
  setObjective,
  purposeCode,
  setPurposeCode,
  contentType,
  setContentType,
  channel,
  setChannel,
  language,
  setLanguage,
  tone,
  setTone,
  audienceProfile,
  setAudienceProfile,
  facts,
  setFacts,
  activeDraft,
  setActiveDraft,
  originalDraft,
  setOriginalDraft,
  variations,
  setVariations,
  generationMeta,
  setGenerationMeta,
  permissions = [],
  onNavigateTab,
}) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [copied, setCopied] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [selectedVariationIdx, setSelectedVariationIdx] = useState(0);
  const [regenInstructions, setRegenInstructions] = useState("");
  const [overrideConfirmed, setOverrideConfirmed] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const pollTimerRef = useRef(null);

  const canOverride = permissions.includes("ai.redaction.override");
  const channelConfig = CHANNEL_CONFIGS[channel] || CHANNEL_CONFIGS.sms;
  const charLimit = channelConfig.limit;
  const charCount = activeDraft.length;
  const isWithinLimit = charCount <= charLimit;
  const isRunning = ["queued", "preparing", "generating", "validating", "saving"].includes(
    generationMeta.status
  );

  const sequence = useRef(0);
  const [elapsed, setElapsed] = useState(0);
  const [needsWorker, setNeedsWorker] = useState(false);

  const pollJobStatus = (jobId) => {
    const request = ++sequence.current;
    const started = Date.now();
    let failures = 0;
    const tick = async () => {
      if (request !== sequence.current) return;
      try {
        let job = await getGenerationJob(jobId);
        if (request !== sequence.current) return;
        if (job.deadline_at && Date.parse(job.deadline_at) <= Date.now() && !["completed","failed","cancelled"].includes(job.status)) {
          job = (await apiClient.post(`/ai/jobs/${jobId}/resume`)).data;
          if (request !== sequence.current) return;
        }
        failures = 0;
        setErrorMsg("");
        const seconds = Math.max(0, Math.floor((Date.now() - (Date.parse(job.created_at) || started)) / 1000));
        setElapsed(seconds);
        setNeedsWorker((job.status === "queued" && seconds >= 10) || Boolean(job.lease_expires_at && Date.parse(job.lease_expires_at) < Date.now()));
        if (["queued", "preparing", "generating", "validating", "saving"].includes(job.status)) {
          setGenerationMeta((prev) => ({
            ...prev,
            jobId: job.id,
            status: job.status,
            stage: job.stage,
            attempt: job.attempt_count || 0,
            sensitiveMasked: Boolean(job.sensitive),
          }));
          if (Date.now() - started >= 210000) {
            setErrorMsg("Status checks timed out. The job may still be running. Check again or cancel before resubmitting.");
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 1200);
          return;
        }

        if (job.status === "completed" && job.result) {
          const nextVariations = job.result.variations || [];
          const primaryText = job.result.text || nextVariations[0]?.text || "";
          if (!originalDraft) {
            setOriginalDraft(primaryText);
          }
          setVariations(nextVariations);
          setSelectedVariationIdx(nextVariations.findIndex(v => v.text === primaryText));
          setActiveDraft(primaryText);
          if (job.result.channel) setChannel(job.result.channel);
          if (job.result.language) setLanguage(job.result.language);
          setGenerationMeta({
            jobId: job.id,
            status: job.status,
            stage: job.stage,
            provider: job.result.provider || null,
            model: job.result.model || null,
            warnings: job.result.validation_warnings || [],
            sensitiveMasked: Boolean(job.result.sensitive_masked || job.sensitive),
            errorCode: null,
          });
          setIsEditing(false);
        } else {
          setGenerationMeta((prev) => ({
            ...prev,
            jobId: job.id,
            status: job.status,
            stage: job.stage,
            errorCode: job.error_code || null,
          }));
          if (job.status === "failed") {
            const messages = {
              RATE_LIMITED: "Provider quota reached. Wait before retrying.",
              PROVIDER_AUTH: "The provider rejected its credentials. Check the backend configuration.",
              MODEL_UNAVAILABLE: "The configured model is unavailable.",
              PROVIDER_TIMEOUT: "The provider timed out. Retry generation.",
              DEADLINE_EXCEEDED: "The job expired. Check the worker and retry generation.",
              WORKER_RECOVERY_EXHAUSTED: "Worker recovery failed. Check the worker before retrying.",
            };
            setErrorMsg(messages[job.error_code] || `Generation failed (${job.error_code || "PROVIDER_ERROR"}). Check AI providers and retry.`);
          }
        }
      } catch (err) {
        if (request !== sequence.current) return;
        if (++failures < 3 && (!err.response || err.response.status >= 500)) {
          pollTimerRef.current = window.setTimeout(tick, 1200 * failures);
          return;
        }
        setErrorMsg(getAiErrorMessage(err, "Failed to poll generation job."));
      }
    };
    pollTimerRef.current = window.setTimeout(tick, 900);
  };

  useEffect(() => {
    const counter = sequence;
    if (generationMeta.jobId && isRunning) pollJobStatus(generationMeta.jobId);
    return () => {
      counter.current++;
      window.clearTimeout(pollTimerRef.current);
    };
    // Resubscribe when returning from another Studio tab, not on each stage update.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [generationMeta.jobId, isRunning]);

  const handleGenerate = async (isRegeneration = false) => {
    setErrorMsg("");
    if (overrideConfirmed && !overrideReason.trim()) {
      setErrorMsg("Redaction override requires a written justification.");
      return;
    }
    setIsSubmitting(true);
    try {
      const idempotencyKey = `ai-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      const payload = {
        idempotency_key: idempotencyKey,
        redaction_override_confirmed: overrideConfirmed,
        redaction_override_reason: overrideConfirmed ? overrideReason.trim() : null,
        brief: {
          campaign_name: campaignName.trim(),
          objective: objective.trim(),
          channel,
          language,
          tone,
          content_type: contentType,
          audience_profile: audienceProfile.trim() || null,
          regeneration_instructions: isRegeneration && regenInstructions.trim()
            ? regenInstructions.trim()
            : null,
          previous_text: isRegeneration && activeDraft ? activeDraft : null,
          key_facts: facts,
        },
      };
      const job = await createGenerationJob(payload);
      setGenerationMeta({
        jobId: job.id,
        status: job.status,
        stage: job.stage,
        provider: null,
        model: null,
        warnings: [],
        sensitiveMasked: Boolean(job.sensitive),
        errorCode: null,
      });
      setElapsed(0);
      setNeedsWorker(false);
    } catch (err) {
      setErrorMsg(getAiErrorMessage(err, "Failed to enqueue AI generation job."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelJob = async () => {
    if (!generationMeta.jobId) return;
    sequence.current++;
    if (pollTimerRef.current) {
      window.clearTimeout(pollTimerRef.current);
    }
    try {
      const job = await cancelGenerationJob(generationMeta.jobId);
      setErrorMsg("");
      setGenerationMeta((prev) => ({
        ...prev,
        status: job.status,
        stage: job.stage,
      }));
    } catch (err) {
      setErrorMsg(getAiErrorMessage(err, "Could not cancel job."));
    }
  };

  const handleSelectVariation = (idx) => {
    setSelectedVariationIdx(idx);
    const chosen = variations[idx];
    if (chosen) {
      setActiveDraft(chosen.text);
      setGenerationMeta((prev) => ({
        ...prev,
        warnings: chosen.validation_warnings || [],
      }));
    }
  };

  const handleCopy = async () => {
    if (!activeDraft) return;
    try {
      await navigator.clipboard.writeText(activeDraft);
    } catch {
      setErrorMsg("Copy failed. Select the draft and copy it manually.");
      return;
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="studio grid gap-4 lg:grid-cols-12">
      {/* Left Form: Brief & Parameters */}
      <div className="lg:col-span-6 space-y-4 rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs">
        <div className="flex items-center justify-between border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Campaign Brief & Parameters</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              The initial Pulse Polio brief is an example. Replace its facts with verified details before generating official copy.
            </p>
          </div>
          <StatusBadge status="approved" label="Backend Queue" />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <FormField label="Campaign Title" required>
            <Input
              value={campaignName}
              onChange={(e) => setCampaignName(e.target.value)}
              placeholder="e.g. Pulse Polio Immunization 2026"
            />
          </FormField>

          <FormField label="Content Type">
            <select
              aria-label="Content Type"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={contentType}
              onChange={(e) => setContentType(e.target.value)}
            >
              {CONTENT_TYPES.map((ct) => (
                <option key={ct.value} value={ct.value}>
                  {ct.label}
                </option>
              ))}
            </select>
          </FormField>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <FormField label="Campaign Objective">
            <Input
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              placeholder="e.g. Public health outreach"
            />
          </FormField>
          <FormField label="Purpose Code">
            <Input
              value={purposeCode}
              onChange={(e) => setPurposeCode(e.target.value)}
              placeholder="e.g. public_health"
            />
          </FormField>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <FormField label="Channel">
            <select
              aria-label="Channel"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
            >
              <option value="sms">SMS (160 chars)</option>
              <option value="whatsapp">WhatsApp (1,024 chars)</option>
              <option value="email">Email (10,000 chars)</option>
              <option value="push">Push (256 chars)</option>
            </select>
          </FormField>

          <FormField label="Target Language">
            <select
              aria-label="Target Language"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.name} ({lang.native})
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Tone & Register">
            <select
              aria-label="Tone"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={tone}
              onChange={(e) => setTone(e.target.value)}
            >
              {TONE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </FormField>
        </div>

        <FormField label="Audience Focus (Non-PII Metadata)" helperText="Optional non-PII description (e.g. Rural families with infants)">
          <Input
            value={audienceProfile}
            onChange={(e) => setAudienceProfile(e.target.value)}
            placeholder="e.g. Parents and caregivers across primary health centres"
          />
        </FormField>

        {/* Verbatim Facts */}
        <div className="pt-2 border-t border-base-300 space-y-2.5">
          <h4 className="text-xs font-bold uppercase tracking-wider text-base-content/80">
            Required Institutional Facts (Grounding Anchor)
          </h4>

          <FormField label="Event / Program Name" required>
            <Input
              value={facts.event}
              onChange={(e) => setFacts({ ...facts, event: e.target.value })}
              placeholder="e.g. Pulse Polio Drive"
            />
          </FormField>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <FormField label="Date / Deadline" required>
              <Input
                value={facts.date}
                onChange={(e) => setFacts({ ...facts, date: e.target.value })}
                placeholder="e.g. 2026-12-15"
              />
            </FormField>
            <FormField label="Cost / Fee" required>
              <Input
                value={facts.cost}
                onChange={(e) => setFacts({ ...facts, cost: e.target.value })}
                placeholder="e.g. Free"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <FormField label="Venue / Location" required>
              <Input
                value={facts.venue}
                onChange={(e) => setFacts({ ...facts, venue: e.target.value })}
                placeholder="e.g. District PHCs"
              />
            </FormField>
            <FormField label="Official Helpline / Contact" required>
              <Input
                value={facts.contact}
                onChange={(e) => setFacts({ ...facts, contact: e.target.value })}
                placeholder="e.g. 1075"
              />
            </FormField>
          </div>
        </div>

        {/* Regeneration Instructions */}
        <div className="pt-2 border-t border-base-300 space-y-2">
          <FormField
            label="Regeneration Instructions (Optional)"
            helperText="Provide guidance when refining an existing draft; original draft is preserved for comparison."
          >
            <textarea
              className="textarea textarea-bordered textarea-sm w-full bg-base-200 text-base-content text-xs"
              rows={2}
              value={regenInstructions}
              onChange={(e) => setRegenInstructions(e.target.value)}
              placeholder="e.g. Make wording shorter for SMS and place helpline at the end"
            />
          </FormField>

          {canOverride && (
            <div className="rounded-lg border border-warning/40 bg-warning/10 p-3 space-y-2 text-xs">
              <label className="flex items-center gap-2 font-semibold cursor-pointer">
                <input
                  type="checkbox"
                  className="checkbox checkbox-xs checkbox-warning"
                  checked={overrideConfirmed}
                  onChange={(e) => setOverrideConfirmed(e.target.checked)}
                />
                <span>Authorize Redaction Routing Override (ai.redaction.override)</span>
              </label>
              {overrideConfirmed && (
                <Input
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  placeholder="Mandatory audit justification for override..."
                />
              )}
            </div>
          )}
        </div>

        {errorMsg && (
          <Alert variant="error" title="Generation Error">
            {errorMsg}
          </Alert>
        )}

        <div className="flex flex-wrap gap-2 pt-1">
          <Button
            variant="primary"
            className="flex-1"
            isLoading={isSubmitting || (isRunning && !errorMsg)}
            disabled={isSubmitting || isRunning}
            onClick={() => handleGenerate(false)}
          >
            Generate AI Campaign Draft
          </Button>
          {activeDraft && (
            <Button
              variant="outline"
              disabled={isSubmitting || isRunning}
              onClick={() => handleGenerate(true)}
            >
              Regenerate with Instructions
            </Button>
          )}
          {isRunning && errorMsg && <Button variant="outline" onClick={() => {
            setErrorMsg("");
            window.clearTimeout(pollTimerRef.current);
            pollJobStatus(generationMeta.jobId);
          }}>Retry status check</Button>}
          {isRunning && (
            <Button variant="danger" size="sm" onClick={handleCancelJob}>
              Cancel Job
            </Button>
          )}
        </div>
      </div>

      {/* Right Output: Job Progress, 3 Variations & Channel Preview */}
      <div className="lg:col-span-6 space-y-4 rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs flex flex-col justify-between">
        <div className="space-y-4">
          <div className="flex items-center justify-between border-b border-base-300 pb-3">
            <div>
              <h3 className="font-bold text-base text-base-content">
                {channelConfig.label} Preview & Variations
              </h3>
              <p className="text-[11px] text-base-content/60">
                Job status: <strong className="uppercase">{generationMeta.status}</strong>
                {generationMeta.stage !== generationMeta.status ? ` (${generationMeta.stage})` : ""}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`text-xs font-semibold px-2 py-0.5 rounded ${
                  isWithinLimit ? "bg-success/15 text-success" : "bg-error/15 text-error"
                }`}
              >
                {charCount} / {charLimit} chars
              </span>
              <button
                type="button"
                onClick={() => setIsEditing(!isEditing)}
                className="btn btn-ghost btn-xs text-primary"
              >
                {isEditing ? "Done Editing" : "Edit Draft"}
              </button>
            </div>
          </div>

          {isRunning && (
            <div role="status" className="rounded-lg border border-primary/40 bg-primary/10 p-3 text-xs space-y-1">
              <p className="font-semibold text-primary">
                {errorMsg ? "Polling paused" : generationMeta.stage === "queued" ? "Waiting for a worker" : generationMeta.stage === "generating" ? "Generating and validating content" : generationMeta.stage} · {elapsed}s{generationMeta.attempt > 0 && ` · attempt ${generationMeta.attempt}`}
              </p>
              {!errorMsg && <progress className="progress progress-primary w-full" />}
              {needsWorker && <div>Worker has not claimed this job or the lease expired.
                <button className="btn btn-sm" onClick={async () => {
                  try {
                    await apiClient.post(`/ai/jobs/${generationMeta.jobId}/resume`);
                    window.clearTimeout(pollTimerRef.current);
                    pollJobStatus(generationMeta.jobId);
                  } catch (err) { setErrorMsg(getAiErrorMessage(err, "Cannot resume this job.")); }
                }}>Resume job</button>
              </div>}
            </div>
          )}

          {/* 3 Variations Picker */}
          {variations.length > 0 && (
            <div className="space-y-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-base-content/60">
                Generated Variations ({variations.length}):
              </span>
              <div className="grid gap-2">
                {variations.map((v, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => handleSelectVariation(idx)}
                    className={`text-left p-3 rounded-lg border transition-all text-xs space-y-1 ${
                      selectedVariationIdx === idx
                        ? "border-primary bg-primary/10 shadow-xs"
                        : "border-base-300 bg-base-200/60 hover:bg-base-200"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-base-content">
                        Option {idx + 1}: {v.label}
                      </span>
                      <span className={`text-[10px] font-mono ${v.within_limit ? "text-success" : "text-error"}`}>
                        {v.char_count} / {charLimit} chars
                      </span>
                    </div>
                    <p className="text-base-content/80 line-clamp-2 font-mono">{v.text}</p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Draft Editor or Empty/Preview State */}
          {isEditing ? (
            <div className="space-y-1">
              <span className="text-xs font-medium text-base-content/70">Edit Active Draft:</span>
              <textarea
                dir="auto" aria-label="Edit Active Draft"
                className="textarea textarea-bordered w-full bg-base-200 text-base-content font-mono text-xs leading-relaxed min-h-[160px]"
                value={activeDraft}
                onChange={(e) => setActiveDraft(e.target.value)}
                placeholder="Write or edit campaign message content..."
              />
            </div>
          ) : activeDraft ? (
            <div className="rounded-xl border border-base-300 bg-base-200 p-4 space-y-2">
              <div className="flex items-center justify-between text-[11px] text-base-content/60 border-b border-base-300 pb-1">
                <span>{channelConfig.label} Channel Preview</span>
                <span>{channelConfig.hint}</span>
              </div>
              <div dir="auto" className="bg-base-100 rounded-lg p-3.5 text-xs leading-relaxed font-mono whitespace-pre-wrap border border-base-300 shadow-xs">
                {activeDraft}
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-base-300 bg-base-200/40 p-8 text-center text-xs text-base-content/60 space-y-2">
              <p className="font-semibold text-base-content">No draft generated yet</p>
              <p>
                Fill in the campaign brief on the left and click <strong>Generate AI Campaign Draft</strong>, or click <strong>Edit Draft</strong> to compose manually.
              </p>
            </div>
          )}

          {/* Original vs Regenerated Comparison */}
          {originalDraft && activeDraft && originalDraft !== activeDraft && (
            <div className="rounded-lg border border-base-300 bg-base-200/50 p-3 space-y-1 text-xs">
              <span className="font-bold text-base-content">Original Baseline (Preserved for Comparison):</span>
              <p className="font-mono text-base-content/70 whitespace-pre-wrap">{originalDraft}</p>
            </div>
          )}

        </div>

        {/* Action Bar */}
        <div className="pt-3 border-t border-base-300 flex flex-wrap items-center justify-between gap-2">
          <Button variant="ghost" size="sm" disabled={!activeDraft} onClick={handleCopy}>
            {copied ? "✓ Copied" : "Copy Message"}
          </Button>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => onNavigateTab("translation")}>
              Translate Draft →
            </Button>
            <Button variant="primary" size="sm" onClick={() => onNavigateTab("compliance")}>
              Review & Governance →
            </Button>
          </div>
        </div>
      </div>
      <aside className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
        <h2 className="font-semibold">Draft checks</h2>
        <p>{channelConfig.label} · {charCount} / {charLimit} characters</p>
        <progress aria-label="Channel character limit" className={isWithinLimit ? "progress progress-primary" : "progress progress-error"} value={charCount} max={charLimit}/>
        <p className="text-sm text-secondary">{!activeDraft ? "Write a draft to check the channel limit." : isWithinLimit ? "Within the channel limit. Check facts and placeholders before submitting for review." : "Shorten the draft before review."}</p>
          {!isWithinLimit && activeDraft && (
            <Alert variant="error" title="Channel Limit Exceeded">
              Draft exceeds {channelConfig.label} limit by {charCount - charLimit} characters.
            </Alert>
          )}

          {generationMeta.warnings?.length > 0 && (
            <Alert variant="warning" title="Backend Validation Warnings">
              <ul className="list-disc list-inside space-y-0.5">
                {generationMeta.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </Alert>
          )}

          {generationMeta.provider && (
            <div className="rounded-lg border border-base-300 bg-base-200/50 p-3 space-y-1 text-xs">
              <div className="flex justify-between text-base-content/70">
                <span>Provider / Model:</span>
                <span className="font-mono font-semibold text-primary">
                  {generationMeta.provider} / {generationMeta.model}
                </span>
              </div>
              <div className="flex justify-between text-base-content/70">
                <span>Privacy Masking:</span>
                <span className="font-semibold text-base-content">
                  {generationMeta.sensitiveMasked ? "Sensitive identifiers masked" : "Standard masking active"}
                </span>
              </div>
            </div>
          )}
      </aside>
    </div>
  );
}
