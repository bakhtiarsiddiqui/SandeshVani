import { useState } from "react";
import Button from "../ui/Button";
import FormField from "../ui/FormField";
import Alert from "../ui/Alert";
import StatusBadge from "../ui/StatusBadge";
import { analyzeTone, getAiErrorMessage } from "../../api/endpoints/ai";

export default function SentimentToneSection({
  activeDraft,
  channel = "sms",
  language = "en",
  setActiveDraft,
  onNavigateTab,
}) {
  const [targetTone, setTargetTone] = useState("Official");
  const [originalMessage, setOriginalMessage] = useState(activeDraft || "");
  const [analysis, setAnalysis] = useState(null);
  const [optimizedMessage, setOptimizedMessage] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [copied, setCopied] = useState(false);

  const handleAnalyze = async () => {
    if (!originalMessage.trim()) {
      setErrorMsg("Enter or sync a campaign message before analyzing tone.");
      return;
    }
    setIsAnalyzing(true);
    setErrorMsg("");
    try {
      const res = await analyzeTone({
        text: originalMessage,
        target_tone: targetTone,
        channel,
        language,
      });
      setAnalysis(res);
      setOptimizedMessage(res.optimized_text);
    } catch (err) {
      setErrorMsg(getAiErrorMessage(err, "Failed to run tone analysis."));
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleCopy = () => {
    if (!optimizedMessage) return;
    navigator.clipboard?.writeText(optimizedMessage);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-base-300 pb-3">
          <div>
            <h3 className="font-bold text-base text-base-content">Sentiment & Tone Optimization Suite</h3>
            <p className="text-xs text-base-content/70 mt-0.5">
              Deterministic rule-based linguistic check for tone suitability, aggressive phrasing, clarity, and actionable suggestions.
            </p>
          </div>
          <StatusBadge status="approved" label="Rule-Based Deterministic Analyzer" />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          <div className="sm:col-span-2">
            <FormField label="Target Emotional Register / Tone">
              <select
                aria-label="Target Tone"
                className="select select-bordered select-sm w-full bg-base-200 text-base-content"
                value={targetTone}
                onChange={(e) => setTargetTone(e.target.value)}
              >
                <option value="Official">Official & Authoritative</option>
                <option value="Urgent Advisory">Urgent Advisory (Actionable, Non-Alarmist)</option>
                <option value="Empathetic">Empathetic & Supportive</option>
                <option value="Informative">Informative Community Guidance</option>
              </select>
            </FormField>
          </div>

          <Button
            variant="primary"
            className="w-full"
            isLoading={isAnalyzing}
            disabled={isAnalyzing}
            onClick={handleAnalyze}
          >
            Analyze & Optimize Tone
          </Button>
        </div>

        {errorMsg && (
          <Alert variant="error" title="Analysis Error">
            {errorMsg}
          </Alert>
        )}
      </div>

      {analysis && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rounded-xl border border-base-300 bg-base-100 p-4 space-y-1">
            <p className="text-[11px] font-semibold text-base-content/60 uppercase">Detected Tone</p>
            <p className="font-bold text-sm text-primary">{analysis.detected_tone}</p>
            <p className="text-[10px] text-base-content/50">Rule-based signal</p>
          </div>

          <div className="rounded-xl border border-base-300 bg-base-100 p-4 space-y-1">
            <p className="text-[11px] font-semibold text-base-content/60 uppercase">Sentiment Profile</p>
            <p className="font-bold text-sm text-success">{analysis.sentiment_polarity}</p>
            <p className="text-[10px] text-base-content/50">Deterministic heuristic</p>
          </div>

          <div className="rounded-xl border border-base-300 bg-base-100 p-4 space-y-1">
            <p className="text-[11px] font-semibold text-base-content/60 uppercase">Clarity Score</p>
            <p className="font-bold text-sm text-info">{analysis.clarity_score} / 100</p>
            <p className="text-[10px] text-base-content/50">Readability & length</p>
          </div>

          <div className="rounded-xl border border-base-300 bg-base-100 p-4 space-y-1">
            <p className="text-[11px] font-semibold text-base-content/60 uppercase">Urgency Level</p>
            <p className="font-bold text-sm text-warning">{analysis.urgency_level}</p>
            <p className="text-[10px] text-base-content/50">Punctuation & phrasing</p>
          </div>
        </div>
      )}

      {/* Side-by-Side Original vs Optimized */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-base-300 pb-2">
            <span className="font-bold text-sm text-base-content">Original Message (Preserved)</span>
            <span className="text-xs text-base-content/60">{originalMessage.length} chars</span>
          </div>
          <textarea
            aria-label="Original message for tone analysis"
            className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs font-mono min-h-[190px]"
            value={originalMessage}
            onChange={(e) => setOriginalMessage(e.target.value)}
            placeholder="Load or enter draft message to analyze..."
          />
          <button
            type="button"
            onClick={() => activeDraft && setOriginalMessage(activeDraft)}
            className="text-primary hover:underline text-xs font-medium"
          >
            ↺ Sync with Active Campaign Draft
          </button>
        </div>

        <div className="rounded-xl border border-base-300 bg-base-100 p-5 shadow-xs space-y-3 flex flex-col justify-between">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-base-300 pb-2">
              <span className="font-bold text-sm text-base-content">Optimized Comparison ({targetTone})</span>
              <span className="text-xs text-base-content/60">{optimizedMessage.length} chars</span>
            </div>

            <textarea
              aria-label="Optimized message"
              className="textarea textarea-bordered w-full bg-base-200 text-base-content text-xs font-mono min-h-[190px]"
              value={optimizedMessage}
              onChange={(e) => setOptimizedMessage(e.target.value)}
              placeholder="Run Analyze & Optimize Tone to inspect calibrated comparison..."
            />

            {analysis?.suggestions?.length > 0 && (
              <div className="p-3 bg-base-200/60 rounded-lg border border-base-300 text-xs space-y-1.5">
                <span className="font-bold text-base-content">Actionable Improvement Suggestions:</span>
                <ul className="text-[11px] text-base-content/75 space-y-1 list-disc list-inside">
                  {analysis.suggestions.map((s, idx) => (
                    <li key={idx}>{s}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-base-300 flex flex-wrap items-center justify-between gap-2">
            <Button variant="ghost" size="sm" disabled={!optimizedMessage} onClick={handleCopy}>
              {copied ? "✓ Copied" : "Copy Optimized"}
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!optimizedMessage}
              onClick={() => {
                setActiveDraft(optimizedMessage);
                onNavigateTab("compliance");
              }}
            >
              Apply Optimized & Review →
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
