import { anchors } from "./anchors";
import { useState } from "react";
import Button from "../ui/Button";
import FormField from "../ui/FormField";
import Alert from "../ui/Alert";
import StatusBadge from "../ui/StatusBadge";
import { getAiErrorMessage, translateContent } from "../../api/endpoints/ai";
import { CHANNEL_CONFIGS, SUPPORTED_LANGUAGES } from "./aiConstants";

export default function MultilingualTranslationSection({
  activeDraft,
  channel = "sms",
  sourceLanguage = "en",
  translatedCopy,
  setTranslatedCopy,
  onAcceptTranslation,
  onApplyToActive,
}) {
  const [sourceLang, setSourceLang] = useState(sourceLanguage || "en");
  const [targetLang, setTargetLang] = useState(sourceLanguage === "hi" ? "en" : "hi");
  const [sourceText, setSourceText] = useState(activeDraft || "");
  const [translatedText, setTranslatedText] = useState(translatedCopy?.text || "");
  const [reviewStatus, setReviewStatus] = useState(translatedCopy?.status || "idle");
  const [meta, setMeta] = useState({
    provider: translatedCopy?.provider || null,
    model: translatedCopy?.model || null,
    warnings: translatedCopy?.preservationWarnings || [],
    sensitiveMasked: false,
  });
  const [isTranslating, setIsTranslating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [copied, setCopied] = useState(false);

  const sourceLangObj = SUPPORTED_LANGUAGES.find((l) => l.code === sourceLang) || SUPPORTED_LANGUAGES[0];
  const targetLangObj = SUPPORTED_LANGUAGES.find((l) => l.code === targetLang) || SUPPORTED_LANGUAGES[1];
  const limit = CHANNEL_CONFIGS[channel]?.limit || 10000;

  // Re-evaluate edited translations, including repeated dates and tokens.
  const changedFacts = JSON.stringify(anchors(sourceText)) !== JSON.stringify(anchors(translatedText));
  const canAccept = !isTranslating && sourceText.trim() && translatedText.trim() &&
    !changedFacts && translatedText.length <= limit;

  const handleTranslate = async (overrideTarget = targetLang) => {
    if (!sourceText.trim()) {
      setErrorMsg("Enter or load source content before translating.");
      return;
    }
    setIsTranslating(true);
    setErrorMsg("");
    try {
      const res = await translateContent({
        text: sourceText,
        source_language: sourceLang,
        target_language: overrideTarget,
        channel,
      });
      setTranslatedText(res.translated_text);
      setReviewStatus("pending");
      setMeta({
        provider: res.provider,
        model: res.model,
        warnings: res.preservation_warnings || [],
        sensitiveMasked: Boolean(res.sensitive_masked),
      });
      setTranslatedCopy({
        text: res.translated_text,
        language: overrideTarget,
        sourceText: res.original_text,
        sourceLanguage: sourceLang,
        status: "pending",
        preservationWarnings: res.preservation_warnings || [],
        provider: res.provider,
        model: res.model,
      });
    } catch (err) {
      setErrorMsg(getAiErrorMessage(err, "Translation failed. Check backend AI provider configuration."));
    } finally {
      setIsTranslating(false);
    }
  };

  const handleAccept = () => {
    if (!canAccept) return;
    setReviewStatus("accepted");
    setTranslatedCopy({
      text: translatedText,
      language: targetLang,
      sourceText,
      sourceLanguage: sourceLang,
      status: "accepted",
      preservationWarnings: meta.warnings,
      provider: meta.provider,
      model: meta.model,
    });
    onAcceptTranslation?.(translatedText, targetLang);
  };

  const handleReject = () => {
    setReviewStatus("rejected");
    setTranslatedCopy((prev) => (prev ? { ...prev, status: "rejected" } : null));
  };

  const handleCopy = () => {
    if (!translatedText) return;
    navigator.clipboard?.writeText(translatedText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Multilingual Translation Engine</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              Translate drafts between English, Hindi, and regional languages while preserving dates, numbers, and helpline anchors. Original copy is never overwritten.
            </p>
          </div>
          <StatusBadge
            status={
              reviewStatus === "accepted"
                ? "approved"
                : reviewStatus === "rejected"
                ? "rejected"
                : "pending"
            }
            label={
              reviewStatus === "accepted"
                ? "Translation Accepted"
                : reviewStatus === "rejected"
                ? "Translation Rejected"
                : reviewStatus === "pending"
                ? "Pending Review"
                : "Ready"
            }
          />
        </div>

        {/* Quick Language Buttons */}
        <div className="space-y-1.5">
          <span className="text-[11px] font-bold uppercase tracking-wider text-base-content/60">
            Quick Target Language Select:
          </span>
          <div className="flex flex-wrap gap-1.5">
            {SUPPORTED_LANGUAGES.map((lang) => (
              <button
                key={lang.code}
                type="button"
                onClick={() => {
                  setTargetLang(lang.code);
                  if (sourceText.trim()) handleTranslate(lang.code);
                }}
                className={`btn btn-xs rounded-full ${
                  targetLang === lang.code
                    ? "btn-primary font-bold shadow-xs"
                    : "btn-ghost bg-base-200 text-base-content/80 hover:bg-base-300"
                }`}
              >
                {lang.name} <span className="opacity-70 text-[10px]">({lang.native})</span>
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          <FormField label="Source Language">
            <select
              aria-label="Source Language"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={sourceLang}
              onChange={(e) => setSourceLang(e.target.value)}
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name} — {l.native} ({l.script})
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Target Language">
            <select
              aria-label="Target Language"
              className="select select-bordered select-sm w-full bg-base-200 text-base-content"
              value={targetLang}
              onChange={(e) => setTargetLang(e.target.value)}
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name} — {l.native} ({l.script})
                </option>
              ))}
            </select>
          </FormField>

          <Button
            variant="primary"
            className="w-full"
            isLoading={isTranslating}
            disabled={isTranslating}
            onClick={() => handleTranslate()}
          >
            Translate Content
          </Button>
        </div>

        {errorMsg && (
          <Alert variant="error" title="Translation Error">
            {errorMsg}
          </Alert>
        )}
      </div>

      {/* Side-by-Side Original & Translated */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-base-300 pb-2">
            <span className="font-bold text-sm text-base-content">
              Original Copy ({sourceLangObj.name}) — Preserved
            </span>
            <span className="text-xs text-base-content/60">{sourceText.length} chars</span>
          </div>
          <textarea
            aria-label="Source message to translate"
            className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs leading-relaxed font-mono min-h-[200px]"
            value={sourceText}
            onChange={(e) => setSourceText(e.target.value)}
            placeholder="Enter or load active draft from Content Generation..."
          />
          <div className="flex justify-between items-center text-xs text-base-content/60">
            <button
              type="button"
              onClick={() => activeDraft && setSourceText(activeDraft)}
              className="text-primary hover:underline font-medium"
            >
              ↺ Sync from Active Draft
            </button>
            <span>{sourceText.split(/\s+/).filter(Boolean).length} words</span>
          </div>
        </div>

        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3 flex flex-col justify-between">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-base-300 pb-2">
              <span className="font-bold text-sm text-base-content">
                Translated Output ({targetLangObj.name})
              </span>
              <span className={`text-xs font-mono ${translatedText.length <= limit ? "text-success" : "text-error"}`}>
                {translatedText.length} / {limit} chars
              </span>
            </div>

            <textarea
              aria-label="Translated message output"
              className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs leading-relaxed font-mono min-h-[200px]"
              value={translatedText}
              onChange={(e) => {
                setTranslatedText(e.target.value);
                setReviewStatus("pending");
              }}
              placeholder="Translated copy will appear here for manual editing and review..."
            />

            {translatedText && changedFacts && (
              <Alert variant="error" title="Check factual details">
                Restore the original numbers, dates, times and placeholders before accepting.
              </Alert>
            )}
            {meta.warnings?.length > 0 && (
              <Alert variant="warning" title="Provider output before manual edits">
                <ul className="list-disc list-inside space-y-0.5">
                  {meta.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </Alert>
            )}

            {meta.provider && (
              <div className="rounded-lg border border-base-300 bg-base-200/60 p-3 text-xs space-y-1">
                <div className="flex justify-between text-base-content/70">
                  <span>Provider / Model:</span>
                  <span className="font-mono font-semibold text-primary">
                    {meta.provider} / {meta.model}
                  </span>
                </div>
                <div className="flex justify-between text-base-content/70">
                  <span>Direct Identifier Masking:</span>
                  <span className="font-semibold text-base-content">
                    {meta.sensitiveMasked ? "PII Masked before translation" : "Clean input"}
                  </span>
                </div>
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-base-300 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <Button variant="ghost" size="sm" disabled={!translatedText} onClick={handleCopy}>
                {copied ? "✓ Copied" : "Copy"}
              </Button>
              <Button variant="outline" size="sm" disabled={!translatedText} onClick={handleReject}>
                Reject Translation
              </Button>
              <Button variant="secondary" size="sm" disabled={!canAccept} onClick={handleAccept}>
                Accept Translation
              </Button>
            </div>
            <Button
              variant="primary"
              size="sm"
              disabled={!canAccept}
              onClick={() => {
                handleAccept();
                onApplyToActive?.(translatedText, targetLang);
              }}
            >
              Use & Proceed →
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
