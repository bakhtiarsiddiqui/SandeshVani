import apiClient from "../../api/client";
import { useContext, useState } from "react";
import AuthContext from "../../context/authContextDefinition";
import PageHeader from "../layout/PageHeader";
import StatusBadge from "../ui/StatusBadge";
import ContentGenerationSection from "./ContentGenerationSection";
import MultilingualTranslationSection from "./MultilingualTranslationSection";
import AudiencePersonalizationSection from "./AudiencePersonalizationSection";
import SentimentToneSection from "./SentimentToneSection";
import QualityComplianceSection from "./QualityComplianceSection";
import { CHANNEL_CONFIGS, DEFAULT_BRIEF_STATE, SUPPORTED_LANGUAGES } from "./aiConstants";

export default function AIStudio({ permissions: propPermissions, onNavigateWorkspace }) {
  const auth = useContext(AuthContext);
  const permissions = propPermissions ?? auth?.permissions ?? [];
  const activeOrg = auth?.activeOrg ?? null;
  const user = auth?.user ?? null;

  const [jobs, setJobs] = useState(null);
  const [providers, setProviders] = useState("");
  async function checkProviders() {
    setProviders("Checking providers…");
    try {
      const { data } = await apiClient.get("/ai/providers/status");
      setProviders(data.providers.map(p => p.name + " (" + p.model + ") — " + p.status).join(" · "));
    } catch {
      setProviders("Provider check failed. Check your connection and permissions, then retry.");
    }
  }
  const [activeTab, setActiveTab] = useState("generation");
  const [campaignName, setCampaignName] = useState(DEFAULT_BRIEF_STATE.campaignName);
  const [objective, setObjective] = useState(DEFAULT_BRIEF_STATE.objective);
  const [purposeCode, setPurposeCode] = useState(DEFAULT_BRIEF_STATE.purposeCode);
  const [contentType, setContentType] = useState(DEFAULT_BRIEF_STATE.contentType);
  const [channel, setChannel] = useState(DEFAULT_BRIEF_STATE.channel);
  const [language, setLanguage] = useState(DEFAULT_BRIEF_STATE.language);
  const [tone, setTone] = useState(DEFAULT_BRIEF_STATE.tone);
  const [audienceProfile, setAudienceProfile] = useState(DEFAULT_BRIEF_STATE.audienceProfile);
  const [facts, setFacts] = useState(DEFAULT_BRIEF_STATE.facts);

  // Real generated workflow state shared across all 5 tabs
  const [activeDraft, setActiveDraft] = useState("");
  const [originalDraft, setOriginalDraft] = useState("");
  const [variations, setVariations] = useState([]);
  const [generationMeta, setGenerationMeta] = useState({
    jobId: null,
    status: "idle",
    stage: "idle",
    provider: null,
    model: null,
    warnings: [],
    sensitiveMasked: false,
    errorCode: null,
  });

  // Keep accepted variants by language until an immutable version is saved.
  const [variantsByLang, setVariantsByLang] = useState({ en: "", hi: "" });
  const [translatedCopy, setTranslatedCopy] = useState(null);
  const [selectedSegment, setSelectedSegment] = useState(null);

  const handleDraftUpdated = (newText, targetLang = language) => {
    setActiveDraft(newText);
    if (SUPPORTED_LANGUAGES.some(l => l.code === targetLang)) {
      setVariantsByLang((prev) => ({ ...prev, [targetLang]: newText }));
    }
  };

  const TABS = [
    { id: "generation", label: "Content Generation", step: "A", badge: "Durable Job" },
    { id: "translation", label: "Multilingual Translation", step: "B", badge: `${SUPPORTED_LANGUAGES.length} Languages` },
    { id: "personalization", label: "Audience Personalization", step: "C", badge: "Live Segments" },
    { id: "sentiment", label: "Sentiment & Tone", step: "D", badge: "Rule Engine" },
    { id: "compliance", label: "Quality & Compliance", step: "E", badge: "Governance" },
  ];

  const channelCfg = CHANNEL_CONFIGS[channel] || CHANNEL_CONFIGS.sms;

  return (
    <div className="space-y-6">
      {permissions.includes("campaigns:read") && <div className="flex flex-wrap items-center gap-3 text-sm">
        <button className="btn btn-outline btn-sm" onClick={checkProviders}>Check AI providers</button>
        <button className="btn btn-outline btn-sm" onClick={async () => {
          try {
            setJobs((await apiClient.get("/ai/jobs")).data.jobs);
          } catch {
            setJobs(null);
            setProviders("Unable to load job history. Check your connection and retry.");
          }
        }}>My recent AI jobs</button>
        <span role="status">{providers}</span>
        {jobs && <ul className="w-full">
          {!jobs.length && <li>No jobs in this organization.</li>}
          {jobs.map(job => <li key={job.id}>{new Date(job.created_at).toLocaleString()} · {job.id.slice(0, 8)} · {job.status} · {job.stage} {job.error_code}
            {job.status !== "cancelled" && <button className="btn btn-xs ml-2" onClick={() => {
              setActiveTab("generation");
              setGenerationMeta({ jobId: job.id, status: "queued", stage: "checking", warnings: [] });
            }}>Check job</button>}
          </li>)}
        </ul>}
      </div>}
      <PageHeader
        title="AI Campaign Assistant Studio"
        subtitle="Durable, privacy-screened multilingual campaign authoring integrated with human-in-the-loop governance."
        breadcrumbs={["Platform", "AI Campaign Assistant"]}
        badge={
          <StatusBadge
            status={activeOrg ? "approved" : "pending"}
            label={activeOrg ? `Tenant: ${activeOrg.name}` : "Live API Mode"}
          />
        }
        actions={
          <div className="flex items-center gap-2">
            <span className="badge badge-outline text-xs border-primary/50 text-primary font-mono">
              {generationMeta.provider && generationMeta.model
                ? `${generationMeta.provider} · ${generationMeta.model}`
                : "Provider: Configured Server Chain"}
            </span>
          </div>
        }
      />

      {/* Top Stat Summary Cards */}
      <section
        aria-label="AI Studio metrics"
        className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-base-300 bg-base-300 lg:grid-cols-4 shadow-xs"
      >
        <div className="bg-base-100 p-4 space-y-1">
          <p className="text-[11px] font-semibold text-base-content/60 uppercase tracking-wider">Channel Limit</p>
          <div className="flex items-baseline gap-1">
            <span className="text-xl font-bold text-base-content">{channelCfg.limit}</span>
            <span className="text-xs text-base-content/60">chars</span>
          </div>
          <p className="text-[11px] text-base-content/50">{channelCfg.label} transmission</p>
        </div>

        <div className="bg-base-100 p-4 space-y-1">
          <p className="text-[11px] font-semibold text-base-content/60 uppercase tracking-wider">Supported Languages</p>
          <div className="flex items-baseline gap-1">
            <span className="text-xl font-bold text-primary">{SUPPORTED_LANGUAGES.length}</span>
            <span className="text-xs text-base-content/60">languages</span>
          </div>
          <p className="text-[11px] text-base-content/50">English, Hindi & regional scripts</p>
        </div>

        <div className="bg-base-100 p-4 space-y-1">
          <p className="text-[11px] font-semibold text-base-content/60 uppercase tracking-wider">Human Governance</p>
          <div className="flex items-baseline gap-1">
            <span className="text-xl font-bold text-success">100%</span>
            <span className="text-xs text-base-content/60">enforced</span>
          </div>
          <p className="text-[11px] text-base-content/50">Zero autonomous publishing</p>
        </div>

        <div className="bg-base-100 p-4 space-y-1">
          <p className="text-[11px] font-semibold text-base-content/60 uppercase tracking-wider">Job Status</p>
          <div className="flex items-baseline gap-1">
            <span className="text-xl font-bold text-info capitalize">{generationMeta.status}</span>
          </div>
          <p className="text-[11px] text-base-content/50">
            {generationMeta.jobId ? `ID: ${generationMeta.jobId.slice(0, 8)}…` : "No active job"}
          </p>
        </div>
      </section>

      {/* Human-in-the-Loop Policy Notice */}
      <div className="rounded-xl border border-primary/40 bg-primary/10 p-4 text-sm flex items-start gap-3 shadow-xs">
        <span className="w-2.5 h-2.5 rounded-full bg-primary mt-1 shrink-0" aria-hidden="true" />
        <div className="space-y-0.5 text-xs text-base-content/90">
          <p className="font-bold text-primary">Human-in-the-Loop Governance Enforced</p>
          <p className="leading-relaxed">
            AI outputs are drafts only and cannot initiate delivery. Direct identifiers are masked prior to external provider calls.
            Save finalized bilingual copy into a Campaign Version in Section E to enter independent human review and simulated execution.
          </p>
        </div>
      </div>

      {/* Secondary 5-Section Navigation Bar */}
      <div className="border-b border-base-300 pb-px">
        <nav className="flex space-x-2 overflow-x-auto" aria-label="AI Studio Sections" role="tablist">
          {TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 py-3 px-4 text-xs font-semibold rounded-t-lg transition-all border-b-2 whitespace-nowrap ${
                  isActive
                    ? "border-primary text-primary bg-base-100 shadow-xs"
                    : "border-transparent text-base-content/70 hover:text-base-content hover:bg-base-200"
                }`}
              >
                <span
                  className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${
                    isActive ? "bg-primary text-primary-content" : "bg-base-300 text-base-content/80"
                  }`}
                >
                  {tab.step}
                </span>
                <span>{tab.label}</span>
                <span
                  className={`hidden sm:inline-block text-[10px] px-1.5 py-0.2 rounded font-normal ${
                    isActive ? "bg-primary text-primary-content" : "bg-base-300/80 text-base-content/60"
                  }`}
                >
                  {tab.badge}
                </span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Active Tab Content Area */}
      <div>
        {activeTab === "generation" && (
          <ContentGenerationSection
            campaignName={campaignName}
            setCampaignName={setCampaignName}
            objective={objective}
            setObjective={setObjective}
            purposeCode={purposeCode}
            setPurposeCode={setPurposeCode}
            contentType={contentType}
            setContentType={setContentType}
            channel={channel}
            setChannel={setChannel}
            language={language}
            setLanguage={setLanguage}
            tone={tone}
            setTone={setTone}
            audienceProfile={audienceProfile}
            setAudienceProfile={setAudienceProfile}
            facts={facts}
            setFacts={setFacts}
            activeDraft={activeDraft}
            setActiveDraft={(text) => handleDraftUpdated(text, language)}
            originalDraft={originalDraft}
            setOriginalDraft={setOriginalDraft}
            variations={variations}
            setVariations={setVariations}
            generationMeta={generationMeta}
            setGenerationMeta={setGenerationMeta}
            permissions={permissions}
            onNavigateTab={setActiveTab}
          />
        )}

        {activeTab === "translation" && (
          <MultilingualTranslationSection
            activeDraft={activeDraft}
            channel={channel}
            sourceLanguage={language}
            translatedCopy={translatedCopy}
            setTranslatedCopy={setTranslatedCopy}
            onAcceptTranslation={(text, targetLang) => {
              if (SUPPORTED_LANGUAGES.some(l => l.code === targetLang)) {
                setVariantsByLang((prev) => ({ ...prev, [targetLang]: text }));
              }
            }}
            onApplyToActive={(text, targetLang) => {
              setLanguage(targetLang);
              handleDraftUpdated(text, targetLang);
              setActiveTab("personalization");
            }}
          />
        )}

        {activeTab === "personalization" && (
          <AudiencePersonalizationSection
            activeDraft={activeDraft}
            channel={channel}
            language={language}
            tone={tone}
            purposeCode={purposeCode}
            selectedSegment={selectedSegment}
            setSelectedSegment={setSelectedSegment}
            setActiveDraft={(text) => handleDraftUpdated(text, language)}
            permissions={permissions}
            onNavigateTab={setActiveTab}
          />
        )}

        {activeTab === "sentiment" && (
          <SentimentToneSection
            activeDraft={activeDraft}
            channel={channel}
            language={language}
            setActiveDraft={(text) => handleDraftUpdated(text, language)}
            onNavigateTab={setActiveTab}
          />
        )}

        {activeTab === "compliance" && (
          <QualityComplianceSection onNavigateWorkspace={onNavigateWorkspace}
            activeDraft={activeDraft}
            originalDraft={originalDraft}
            channel={channel}
            language={language}
            tone={tone}
            facts={facts}
            campaignName={campaignName}
            objective={objective}
            purposeCode={purposeCode}
            variantsByLang={variantsByLang}
            setVariantsByLang={setVariantsByLang}
            translatedCopy={translatedCopy}
            selectedSegment={selectedSegment}
            generationMeta={generationMeta}
            permissions={permissions}
            currentUser={user}
          />
        )}
      </div>
    </div>
  );
}
