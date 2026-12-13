import Segments from "./Segments";
import SegmentSelector from "../../components/SegmentSelector";
import useCampaignPreview from "../../hooks/useCampaignPreview";
import CampaignPreview from "../../components/CampaignPreview";
import { useEffect, useState } from "react";
import api from "../../api/client";
import * as governance from "../../api/endpoints/governance";

const labels = { segments: "Audience Segments", templates: "Template Library", campaigns: "Campaign Management", approvals: "Approvals & Governance" };
const languages = ["en", "hi", "mr", "pa", "ta", "te", "bn", "gu", "kn"];
const channels = ["email", "sms", "whatsapp", "push", "web_broadcast"];
const templates = async () => (await api.get("/governance/templates")).data.data;

function Choices({ name, options, initial }) {
  return <select name={name} aria-label={name} defaultValue={initial} className="select select-bordered">
    {options.map(value => <option key={value}>{value}</option>)}
  </select>;
}

function TemplateEditor({ variants }) {
  const [channel, setChannel] = useState(Object.keys(variants)[0] || "sms");
  const [language, setLanguage] = useState(Object.keys(variants[channel] || {})[0] || "en");
  const content = variants[channel]?.[language];
  const [edits, setEdits] = useState({});
  const key = channel + "-" + language;
  const body = edits[key] ?? (typeof content === "string" ? content : content?.body || "");
  return <>
    <select aria-label="Channel" className="select" name="channel" value={channel} onChange={e => setChannel(e.target.value)}>{channels.map(c => <option key={c}>{c}</option>)}</select>
    <select aria-label="Language" className="select" name="language" value={language} onChange={e => setLanguage(e.target.value)}>{languages.map(l => <option key={l}>{l}</option>)}</select>
    <input className="input input-bordered" key={channel + language} name="subject" placeholder="Subject" defaultValue={content?.subject || ""} />
    <textarea className="textarea textarea-bordered w-full" required name="body" placeholder="Message body" value={body} onChange={e => setEdits({ ...edits, [key]: e.target.value })} />
    <p>Sample preview · Use {"{{recipient_name}}"}, {"{{district}}"}, {"{{date}}"} or {"{{location}}"}. Confirm values in Campaign Management.</p>
    <p className="whitespace-pre-wrap break-words">{body.replaceAll("{{full_name}}", "Asha").replaceAll("{{organization}}", "Example Council")}</p>
    <p>Saving updates this channel and language and retains the other variants.</p>
  </>;
}

export default function GovernancePanel(props) {
  if (props.kind === "segments") return <Segments permissions={props.permissions} />;
  return <CampaignRecords {...props} />;
}

function CampaignRecords({ kind, permissions, onNavigateWorkspace }) {
  const [records, setRecords] = useState([]);
  const [segments, setSegments] = useState([]);
  const [versions, setVersions] = useState([]);
  const [selected, select] = useState("");
  const [revision, reload] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [history, setHistory] = useState(null);
  const [notice, setNotice] = useState("");
  const can = permission => permissions.includes(permission);
  const campaigns = kind === "campaigns";
  const reviews = kind === "approvals";
  const canTarget = campaigns && can("segments:read") && can("templates:read");
  const row = records.find(item => item.id === selected);
  const latest = row?.latest_version;
  const variants = row?.versions?.[0]?.variants || {};
  const [templateId,setTemplateId] = useState("");
  const [channelChoice,setChannelChoice] = useState("sms");
  const [values,setValues] = useState({});
  const chosen = versions.find(v=>v.id===templateId)?.variants[channelChoice] || {};
  const texts = Object.fromEntries(Object.entries(chosen).flatMap(([lang,v]) =>
    typeof v === "string" ? [[lang,v]] : [[lang,v.body || ""],[lang+" subject",v.subject || ""]]));
  const preview = useCampaignPreview(texts,values);
  const resource = reviews ? "campaigns" : kind;

  useEffect(() => {
    let active = true;
    const loaders = { campaigns: governance.listCampaigns, segments: governance.listSegments, templates };
    Promise.all([loaders[resource](), canTarget ? governance.listSegments() : [], canTarget ? templates() : []])
      .then(([items, targets, library]) => {
        if (!active) return;
        setRecords(items);
        setSegments(targets);
        setVersions(library.flatMap(t => t.versions.map(v => ({ ...v, name: t.name }))));
      })
      .catch(() => { if (active) { setRecords([]); setError("Unable to load organization records. Check access and refresh."); } })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [resource, revision, canTarget]);

  async function run(action) {
    setHistory(null);
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const result = await action();
      setNotice(result);
      reload(v => v + 1);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map(d => d.msg).join(" ") : String(detail || err.message));
      setBusy(false);
    }
  }

  function save(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const decision = event.nativeEvent.submitter?.value;
    run(async () => {
      if (!row) {
        const payload = { name: data.get("name").trim() };
        if (campaigns) Object.assign(payload, { objective: data.get("objective").trim(), purpose_code: data.get("category") });
        if (kind === "templates") payload.description = data.get("category");
        const { data: created } = await api.post("/governance/" + kind, payload);
        select(created.id);
        return "Record created. Save a version below to use it.";
      }
      if (reviews) {
        await governance.decideCampaignApproval(row.id, latest.id, { decision, rationale: data.get("rationale").trim() });
        return "Decision recorded.";
      }
      if (kind === "templates") {
        const channel = data.get("channel");
        const body = data.get("body").trim();
        const subject = data.get("subject").trim();
        if (!body) throw Error("Enter a message.");
        const updated = { ...variants, [channel]: { ...variants[channel], [data.get("language")]: { subject, body } } };
        await api.post("/governance/templates/" + row.id + "/versions", { variants: updated });
      }
      if (campaigns) {
        const template = versions.find(v => v.id === data.get("template"));
        const channel = data.get("channel");
        const content = template.variants[channel];
        if (!content) throw Error("Choose a channel available in this template.");
        await governance.createCampaignVersion(row.id, {
          name: data.get("name").trim(), objective: data.get("objective").trim(),
          description: data.get("description") || null,
          start_date: data.get("start_date") || null, end_date: data.get("end_date") || null,
          channels: [channel], languages: Object.keys(content), template_version_id: template.id,
          campaign_values: Object.fromEntries(Object.entries(values).filter(([k,v])=> v.trim() && Object.values(texts).some(t=>t.includes("{{"+k+"}}")))),
          segment_version_id: data.get("segment"), rendered_variants: { [channel]: content },
        });
      }
      return "Version saved.";
    });
  }

  return <section className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-4">
    <h1 className="text-xl font-bold">{labels[kind]}</h1>
    <button className="btn btn-sm" disabled={busy} onClick={() => { setBusy(true); setError(""); reload(v => v + 1); }}>Refresh records</button>
    {busy && <p role="status">Working…</p>}
    {error && <p role="alert" className="text-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <fieldset disabled={busy} className="space-y-4">
      <select className="select select-bordered w-full" aria-label="Organization records" value={selected} onChange={e => { select(e.target.value); setValues({}); setTemplateId(""); setChannelChoice("sms"); setHistory(null); setNotice(""); setError(""); }}>
        <option value="">{!reviews && can(kind + ":create") ? "New record" : "Select record"}</option>
        {records.map(r => <option key={r.id} value={r.id}>{r.name} · {r.status}</option>)}
      </select>
      {row && <div><h2 className="font-bold">{row.name} · {row.status}</h2>{row.objective || row.description}
        {latest && <section className="my-3 space-y-2">
          <p>Version {latest.version_number} · {latest.status} · {latest.channels.join(", ")} · {latest.languages.join(", ")}</p>
          {Object.entries(latest.content_snapshot?.rendered_variants || {}).flatMap(([channel, texts]) =>
            Object.entries(texts).map(([lang, text]) => <blockquote key={channel + lang} className="border-l-4 border-primary pl-3 whitespace-pre-wrap">
              <strong>{channel} · {lang} {text?.subject}</strong>
              <p>{typeof text === "string" ? text : text?.body || JSON.stringify(text)}</p>
            </blockquote>))}
          {latest.content_snapshot?.brief_facts && <p>Brief for review · {Object.values(latest.content_snapshot.brief_facts).join(" · ")}</p>}
          {Object.entries(latest.content_snapshot?.fact_warnings || {}).map(([key,warnings])=>
            <p role="alert" key={key} className="text-warning">{key} · {warnings.join(" ")}</p>)}
          {Object.entries(latest.content_snapshot?.campaign_values || {}).map(([key,value])=><p key={key}>{key} · {value}</p>)}
          {latest.approval && <p>Review · {latest.approval.decision} · {latest.approval.rationale}</p>}
        </section>}
        {(latest || row.versions?.length > 0) && <details>
          <summary className="cursor-pointer">Inspect version data</summary>
          <pre className="whitespace-pre-wrap break-words text-sm">{JSON.stringify(latest || row.versions, null, 2)}</pre>
        </details>}
      </div>}
      {row && (campaigns || reviews) && <>
        <button className="btn btn-sm" onClick={() => run(async () => {
          setHistory((await governance.getCampaignDetail(row.id)).versions);
          return "Campaign history loaded.";
        })}>Version and approval history</button>
        {history && <pre className="whitespace-pre-wrap break-words">{JSON.stringify(history, null, 2)}</pre>}
        {campaigns && row.status !== "cancelled" && can("campaigns:cancel") &&
          <button className="btn btn-sm" onClick={() => {
            if (window.confirm("Cancel this campaign permanently? Its history will remain available.")) run(async () => {
              await api.post("/governance/campaigns/" + row.id + "/cancel");
              return "Campaign cancelled.";
            });
          }}>Cancel campaign</button>}
      </>}
      {row?.status !== "cancelled" && <form key={selected + revision} className="grid gap-3" onSubmit={save}>
        {!row && !reviews && can(kind + ":create") && <>
          <input name="name" placeholder="Record name" className="input input-bordered" required />
          {campaigns && <input name="objective" placeholder="Objective" className="input input-bordered" required />}
          <Choices name="category" options={["public_awareness", "health", "emergency", "education", "organization"]} />
          <button className="btn btn-primary">Create record</button>
        </>}
        {row && !reviews && can(kind + ":update") && <>
          {kind === "templates" && <TemplateEditor variants={variants} />}
          {canTarget && <>
            <label>Campaign name <input name="name" className="input input-bordered" maxLength={200} defaultValue={row.name} required /></label>
            <label>Objective <input name="objective" className="input input-bordered" maxLength={500} defaultValue={row.objective} required /></label>
            <input name="description" className="input input-bordered" placeholder="Campaign description" defaultValue={latest?.content_snapshot?.campaign?.description} />
            <label>Start date <input name="start_date" type="date" className="input input-bordered" defaultValue={latest?.content_snapshot?.campaign?.start_date} /></label>
            <label>End date <input name="end_date" type="date" className="input input-bordered" defaultValue={latest?.content_snapshot?.campaign?.end_date} /></label>
            <p>Dates describe this version. Schedule execution separately in distribution.</p>
            <SegmentSelector segments={segments} onNavigateWorkspace={onNavigateWorkspace} aria-label="Segment version" className="select" name="segment" required />
            <select className="select" name="template" value={templateId} onChange={e=>{setTemplateId(e.target.value);setValues({});}} required><option value="">Select template</option>{versions.map(v => <option key={v.id} value={v.id}>{v.name} v{v.version_number} · {Object.keys(v.variants).join(", ")}</option>)}</select>
            <select className="select" name="channel" aria-label="channel" value={channelChoice} onChange={e=>setChannelChoice(e.target.value)}>
              {channels.map(c=><option key={c}>{c}</option>)}
            </select>
            <CampaignPreview preview={preview} values={values} change={setValues} />
          </>}
          {(!campaigns || canTarget) && <button disabled={campaigns && (!segments.some(s=>s.latest_version_id) || preview?.blocked)} className="btn btn-primary">Save version</button>}
        </>}
        {reviews && latest?.status === "submitted" && can("approvals:approve") && <>
          <textarea className="textarea" name="rationale" placeholder="Review rationale" required />
          <button className="btn btn-primary" value="approved">Approve version</button>
          <button className="btn" value="changes_requested">Request changes</button>
        </>}
      </form>}
      {campaigns && latest?.status === "approved" && row.status === "approved" && can("campaigns.distribution.manage") && onNavigateWorkspace &&
        <button className="btn btn-primary" onClick={() => onNavigateWorkspace("distribution",row.id)}>Open hybrid simulation</button>}
      {row?.status !== "cancelled" && campaigns && latest?.status === "draft" && can("campaigns:submit") && <button className="btn" onClick={() => run(async () => {
        await governance.submitCampaignVersion(row.id, latest.id);
        return "Submitted for independent review.";
      })}>Submit for review</button>}
    </fieldset>
  </section>;
}
