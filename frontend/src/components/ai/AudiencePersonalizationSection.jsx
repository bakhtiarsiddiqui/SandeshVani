import { useEffect, useState } from "react";
import Button from "../ui/Button";
import Alert from "../ui/Alert";
import Segments from "../../pages/workspaces/Segments";

import StatusBadge from "../ui/StatusBadge";
import { getAiErrorMessage, personalizeContent } from "../../api/endpoints/ai";
import {

  listSegments,
} from "../../api/endpoints/governance";
import { PERSONALIZATION_VARS } from "./aiConstants";

export default function AudiencePersonalizationSection({
  activeDraft,
  channel = "sms",
  language = "hi",
  tone = "official",
  purposeCode = "public_health",
  selectedSegment,
  setSelectedSegment,
  setActiveDraft,
  permissions = [],
  onNavigateTab,
}) {
  const [segments, setSegments] = useState([]);
  const [loadingSegments, setLoadingSegments] = useState(true);
  const [segmentError, setSegmentError] = useState("");

  const [baseText, setBaseText] = useState(activeDraft || "");
  const [personalizedText, setPersonalizedText] = useState("");
  const [variations, setVariations] = useState([]);
  const [resultMeta, setResultMeta] = useState(null);
  const [isPersonalizing, setIsPersonalizing] = useState(false);
  const [actionError, setActionError] = useState("");
  const [copied, setCopied] = useState(false);

  const [showCreateSegment, setShowCreateSegment] = useState(false);
  const canCreateSegment = ["segments:read","segments:create","segments:update"].every(p => permissions.includes(p));
  const loadSegments = async (created) => {
    setShowCreateSegment(false);
    setLoadingSegments(true);
    setSegmentError("");
    try {
      const rows = await listSegments();
      setSegments(rows);
      setSelectedSegment(rows.find(row => row.id === created.id) || null);
    } catch (err) {
      setSegmentError(getAiErrorMessage(err, "Unable to fetch organization audience segments."));
    } finally {
      setLoadingSegments(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    listSegments()
      .then((rows) => {
        if (cancelled) return;
        setSegments(rows);
        if (!selectedSegment && rows.length > 0) {
          setSelectedSegment(rows[0]);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setSegmentError(getAiErrorMessage(err, "Unable to fetch organization audience segments."));
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingSegments(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handlePersonalize = async () => {
    if (!baseText.trim()) {
      setActionError("Provide a base campaign message before personalizing.");
      return;
    }
    setIsPersonalizing(true);
    setActionError("");
    try {
      const res = await personalizeContent({
        text: baseText,
        channel,
        language,
        tone,
        segment_id: selectedSegment?.id || null,
        segment_version_id: selectedSegment?.latest_version_id || null,
        purpose_code: purposeCode || "public_awareness",
      });
      setPersonalizedText(res.personalized_text);
      setVariations(res.variations || []);
      setResultMeta(res);
    } catch (err) {
      setActionError(getAiErrorMessage(err, "Failed to personalize draft."));
    } finally {
      setIsPersonalizing(false);
    }
  };

  const handleInsertToken = (token) => {
    setPersonalizedText((prev) => (prev ? `${prev} ${token}` : token));
  };

  const foundTokens = (personalizedText || baseText).match(/\{\{[^}]+\}\}/g) || [];
  const validTokenStrings = PERSONALIZATION_VARS.map((v) => v.token);
  const invalidTokens = foundTokens.filter((t) => !validTokenStrings.includes(t));

  const handleCopy = () => {
    if (!personalizedText) return;
    navigator.clipboard?.writeText(personalizedText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Audience-Specific Personalization</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              Select a real tenant audience segment. Only aggregate metadata & consent counts are evaluated — zero audience member PII reaches the AI provider.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge status="approved" label="Zero-PII Segment Metadata" />
            {canCreateSegment && (
              <Button size="sm" variant="outline" onClick={() => setShowCreateSegment((p) => !p)}>
                {showCreateSegment ? "Cancel" : "+ New Segment"}
              </Button>
            )}
          </div>
        </div>

        {showCreateSegment && <Segments permissions={permissions} onCreated={loadSegments} />}
        {segmentError && (
          <Alert variant="error" title="Segment Loading Error">
            {segmentError}
          </Alert>
        )}

        {loadingSegments ? (
          <p className="text-xs text-base-content/60">Loading live organization segments…</p>
        ) : segments.length === 0 ? (
          <Alert variant="info" title="No Audience Segments Found">
            Create an audience segment above or in Audience Segmentation to generate segment-specific variations.
          </Alert>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {segments.map((seg) => {
              const isSelected = selectedSegment?.id === seg.id;
              return (
                <button
                  key={seg.id}
                  type="button"
                  onClick={() => setSelectedSegment(seg)}
                  className={`p-3 rounded-xl border text-left transition-all ${
                    isSelected
                      ? "border-primary bg-primary/10 shadow-xs"
                      : "border-base-300 bg-base-200 hover:bg-base-300/70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-bold text-xs text-base-content">{seg.name}</p>
                    <span className="badge badge-xs badge-outline font-mono">
                      {seg.matched_count ?? 0} matched
                    </span>
                  </div>
                  <p className="text-[11px] text-base-content/60 mt-1 line-clamp-2">
                    {seg.description || "Active organization segment"}
                  </p>
                </button>
              );
            })}
          </div>
        )}

        {/* Clickable Whitelisted Personalization Variables */}
        <div className="p-3 bg-base-200 rounded-lg border border-base-300 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-base-content">
              Whitelisted Personalization Variables (Click to insert):
            </span>
            <span className="text-[10px] text-base-content/60 font-mono">5 Verified Tokens</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {PERSONALIZATION_VARS.map((v) => (
              <button
                key={v.token}
                type="button"
                onClick={() => handleInsertToken(v.token)}
                className="btn btn-xs btn-outline btn-primary rounded-md font-mono text-xs"
              >
                + {v.token}
              </button>
            ))}
          </div>
        </div>

        {actionError && (
          <Alert variant="error" title="Personalization Error">
            {actionError}
          </Alert>
        )}

        <div className="flex justify-end">
          <Button
            variant="primary"
            isLoading={isPersonalizing}
            disabled={isPersonalizing}
            onClick={handlePersonalize}
          >
            Generate Segment-Personalized Variant
          </Button>
        </div>
      </div>

      {/* Base vs Personalized Output */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-base-300 pb-2">
            <span className="font-bold text-sm text-base-content">Base Message</span>
            <button
              type="button"
              onClick={() => activeDraft && setBaseText(activeDraft)}
              className="text-primary hover:underline text-xs font-medium"
            >
              ↺ Load Active Draft
            </button>
          </div>
          <textarea
            aria-label="Base message for personalization"
            className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs font-mono min-h-[190px]"
            value={baseText}
            onChange={(e) => setBaseText(e.target.value)}
            placeholder="Load or enter campaign draft..."
          />
        </div>

        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3 flex flex-col justify-between">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-base-300 pb-2">
              <span className="font-bold text-sm text-base-content">Personalized Template Editor</span>
              <span className="text-xs text-base-content/60">{personalizedText.length} chars</span>
            </div>

            <textarea
              aria-label="Personalized Template Editor"
              className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs font-mono min-h-[190px]"
              value={personalizedText}
              onChange={(e) => setPersonalizedText(e.target.value)}
              placeholder="Click Generate Segment-Personalized Variant or insert {{tokens}}..."
            />

            {invalidTokens.length > 0 && (
              <Alert variant="error" title="Invalid Personalization Tokens">
                Unrecognized placeholders: {invalidTokens.join(", ")}.
              </Alert>
            )}

            {resultMeta?.segment_summary && (
              <div className="rounded-lg border border-base-300 bg-base-200/60 p-3 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-base-content/70">Segment:</span>
                  <span className="font-semibold">{resultMeta.segment_summary.name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-base-content/70">Consent & Suppression Eligible:</span>
                  <span className="font-semibold text-success">
                    {resultMeta.segment_summary.consent_eligible_count} / {resultMeta.segment_summary.matched_count}
                  </span>
                </div>
                <p className="text-[11px] text-base-content/60 pt-1">{resultMeta.privacy_notice}</p>
              </div>
            )}

            {variations.length > 1 && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold uppercase text-base-content/60">Alternative Variations:</span>
                {variations.map((v, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setPersonalizedText(v.text)}
                    className="block w-full text-left p-2 rounded border border-base-300 bg-base-200/50 hover:bg-base-200 text-xs font-mono"
                  >
                    <strong>{v.label}:</strong> {v.text}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-base-300 flex flex-wrap items-center justify-between gap-2">
            <Button variant="ghost" size="sm" disabled={!personalizedText} onClick={handleCopy}>
              {copied ? "✓ Copied" : "Copy"}
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!personalizedText}
              onClick={() => {
                setActiveDraft(personalizedText);
                onNavigateTab("sentiment");
              }}
            >
              Apply & Analyze Sentiment →
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
