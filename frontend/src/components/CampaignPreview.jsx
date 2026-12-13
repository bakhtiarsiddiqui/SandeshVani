export default function CampaignPreview({ preview, values, change }) {
  if (!preview) return null;
  const keys = new Set([...Object.keys(values), ...Object.keys(preview.missing || {}).filter(k => preview.missing[k] === "campaign")]);
  return <section className="space-y-3 rounded-xl border border-base-300 p-4">
    <h4 className="font-bold">Delivery preview</h4>
    <p>Enter verified campaign values only. Recipient fields come from each contact at delivery. Missing values block live delivery.</p>
    {[...keys].map(key => <label className="block" key={key}>{`{{${key}}}`} · campaign value
      <input className="input block w-full" maxLength={500} value={values[key] ?? ""} onChange={e => change({...values, [key]:e.target.value})} />
    </label>)}
    {preview.pending && <p role="status">Rendering preview…</p>}
    {preview.error && <p role="alert">Unable to verify placeholders. Check values and retry.</p>}
    {Object.entries(preview.data || {}).map(([lang, item]) => <div key={lang}>
      <strong>{lang}</strong><p className="whitespace-pre-wrap">{item.text}</p>
      {Object.entries(item.missing).map(([key,scope]) => <p key={key} className="text-warning">{key} · {scope === "recipient" ? "pending recipient record" : scope === "campaign" ? "campaign value required" : "unsupported placeholder"}</p>)}
    </div>)}
  </section>;
}
