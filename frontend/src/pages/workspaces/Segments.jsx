import { useEffect, useState } from "react";
import api from "../../api/client";

const fields = {
  status: "Audience status", preferred_language: "Language", state_code: "State / UT",
  district: "District", city: "City", has_email: "Has email", has_phone: "Has phone",
  has_engagement: "Recorded engagement (includes simulations)",
};
const options = { status: ["active", "inactive"], preferred_language: ["en", "hi"] };
const initial = () => ({ field: "status", operator: "eq", value: "active" });
const group = () => ({ op: "and", children: [initial(), { field: "city", operator: "eq", value: "" }] });
const blank = () => ({ name: "", description: "", filter_ast: initial() });
const root = "/governance/segments";

function Rules({ node, change, depth = 1, demographics }) {
  if (node.children) {
    const update = children => change(children.length === 1 ? children[0] : { ...node, children });
    return <fieldset className="space-y-3 border border-base-300 p-3 rounded-xl">
      <legend><select className="select select-sm" aria-label="Combine rules" value={node.op}
        onChange={e => change({ ...node, op: e.target.value })}>
        <option value="and">Match all (AND)</option><option value="or">Match any (OR)</option>
      </select></legend>
      {node.children.map((child, i) => <div className="flex gap-2 items-start" key={i}>
        <div className="flex-1 min-w-0"><Rules demographics={demographics} node={child} depth={depth+1}
          change={next => update(node.children.map((item,j) => i === j ? next : item))} /></div>
        <button type="button" className="btn btn-sm" onClick={() => update(node.children.filter((_,j) => j !== i))}>Remove</button>
      </div>)}
      {node.children.length < 10 && <div className="flex gap-2">
        <button type="button" className="btn btn-sm" onClick={() => update([...node.children, initial()])}>Add rule</button>
        {depth < 4 && <button type="button" className="btn btn-sm" onClick={() => update([...node.children, group()])}>Add group</button>}
      </div>}
    </fieldset>;
  }
  const bool = node.field.startsWith("has_");
  const values = bool ? ["true","false"] : options[node.field];
  return <div className="flex items-center flex-wrap gap-2">
    <select className="select select-sm" aria-label="Filter field" value={node.field} onChange={e => {
      const field = e.target.value;
      change({ field, operator:"eq", value:field.startsWith("has_") ? true : options[field]?.[0] || "" });
    }}>{Object.entries(demographics ? {...fields,age:"Age",gender:"Gender",occupation:"Occupation"} : fields).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select>
    {node.field === "age" ? <>
      <select className="select select-sm" aria-label="Age operator" value={node.operator} onChange={e=>change({...node,operator:e.target.value})}>
        <option value="eq">equals</option><option value="gte">at least</option><option value="lte">at most</option>
      </select>
      <input type="number" aria-label="Age value" className="input input-sm" min={0} max={120} required value={node.value}
        onChange={e=>change({...node,value:e.target.value === "" ? "" : Number(e.target.value)})} />
    </> : <>
    {!bool && <select className="select select-sm" aria-label="Operator" value={node.operator}
      onChange={e => change({ ...node, operator:e.target.value, value:e.target.value === "in" ? [node.value] : node.value[0] })}>
      <option value="eq">equals</option><option value="in">is one of</option>
    </select>}
    {values && node.operator === "eq" ? <select aria-label="Filter value" className="select select-sm" value={String(node.value)}
      onChange={e => change({ ...node, value:bool ? e.target.value === "true" : e.target.value })}>
      {values.map(v => <option key={v} value={v}>{{ en:"English",hi:"Hindi",true:"Yes",false:"No" }[v] || v}</option>)}
    </select> : <input className="input input-sm" aria-label="Filter value" required
      placeholder={node.operator === "in" ? "Comma-separated values" : node.field === "state_code" ? "IN-UP" : fields[node.field]}
      value={Array.isArray(node.value) ? node.value.join(",") : node.value}
      onChange={e => change({ ...node, value:node.operator === "in" ? e.target.value.split(",").map(v => v.trim()) : e.target.value })} />}
    </>}
    {depth === 1 && <button type="button" className="btn btn-sm" onClick={() => change({ op:"and",children:[node,initial()] })}>Add rule</button>}
  </div>;
}

export default function Segments({ permissions, onCreated }) {
  const [demographics, setDemographics] = useState(false);
  const [rows, setRows] = useState([]);
  const [draft, setDraft] = useState(blank);
  const [matches, setMatches] = useState(null);
  const [busy, setBusy] = useState(!onCreated);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const canEdit = permissions.includes("segments:update");
  const canCreate = canEdit && permissions.includes("segments:create");
  const canPreview = permissions.includes("audiences:read");
  function edit(next) { setDraft(next); setMatches(null); setError(""); setNotice(""); }
  async function load() { const {data}=await api.get(root); setRows(data.data); setDemographics(Boolean(data.demographics_enabled)); }
  async function run(action) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : detail?.[0]?.msg || "Could not complete the segment request. Please retry.");
    } finally { setBusy(false); }
  }
  useEffect(() => {

    const timer = setTimeout(() => run(load), 0);
    return () => clearTimeout(timer);
  }, []);
  function open(row, copy = false) {
    edit({ id:copy ? undefined : row.id, name:copy ? row.name.slice(0,143)+" (copy)" : row.name,
      description:row.description || "", previous_version_id:copy ? null : row.latest_version_id,
      filter_ast:row.versions[0]?.filter_ast || initial(), archived:!copy && row.status === "archived" });
  }
  async function save() {
    const { name, description, filter_ast, previous_version_id } = draft;
    const payload = { name, description, filter_ast, previous_version_id };
    if (draft.id) await api.put(root+"/"+draft.id, payload);
    else {
      const { data } = await api.post(root+"/save",payload);
      if (onCreated) return onCreated(data);
    }
    edit(blank());
    setNotice("Segment saved.");
    await load();
  }
  function retire(row) {
    const archived = row.status === "archived";
    if (!window.confirm((archived ? "Delete" : "Archive")+" "+row.name+"? Historical versions are retained.")) return;
    run(async () => {
      if (archived) await api.delete(root+"/"+row.id);
      else await api.post(root+"/"+row.id+"/archive");
      edit(blank());
      setNotice(archived ? "Segment deleted." : "Segment archived.");
      await load();
    });
  }
  return <div className="space-y-4">
    {!onCreated && <>
    <header><h1 className="font-bold">Audience Segmentation</h1>
    <p className="text-secondary mt-2">Combine contact filters and preview matches before saving a reusable audience.</p></header>
    <div className="flex flex-wrap gap-2">
      {canCreate && <button disabled={busy} className="btn btn-sm" onClick={() => edit(blank())}>New segment</button>}
      <button className="btn btn-sm" disabled={busy} onClick={() => run(load)}>Refresh segments</button>
      <button className="btn btn-sm btn-outline" disabled={busy} onClick={() => edit({
        ...blank(), name:"Demo · Meerut Hindi speakers", filter_ast:{ op:"and", children:[
          initial(), { field:"city",operator:"eq",value:"Meerut" }, { field:"preferred_language",operator:"eq",value:"hi" }
        ] }
      })}>Load demo segment (unsaved)</button>
    </div>
    </>}
    {busy && <p role="status">Loading segments…</p>}
    {error && <p role="alert" className="text-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <form onSubmit={e => { e.preventDefault(); if (!busy && !draft.archived && (draft.id ? canEdit : canCreate)) run(save); }}>
      <fieldset disabled={busy} className="space-y-3 bg-base-100 p-5 rounded-xl border border-base-300">
        <label className="block">Segment name<input className="input block w-full" required maxLength={150} value={draft.name} onChange={e => edit({ ...draft,name:e.target.value })}/></label>
        <label className="block">Description<textarea className="textarea block w-full" maxLength={500} value={draft.description} onChange={e => edit({ ...draft,description:e.target.value })}/></label>
        <h2 className="font-semibold">Matching rules</h2>
        <Rules demographics={demographics} node={draft.filter_ast} change={filter_ast => edit({ ...draft, filter_ast })}/>
        <p className="text-xs">Defaults to active contacts unless status is specified. Delivery always excludes inactive contacts. {!demographics && "Age, gender and occupation require the demographics migration and server setting."}</p>
        <div className="flex gap-2">
          {canPreview && <button type="button" className="btn btn-outline" onClick={() => run(async () => {
            setMatches(null);
            setMatches((await api.post(root+"/preview",{ filter_ast:draft.filter_ast })).data);
          })}>Preview matches</button>}
          {!draft.archived && (draft.id ? canEdit : canCreate) && <button className="btn btn-primary" type="submit">{draft.id ? "Save new version" : "Save segment"}</button>}
        </div>
        {matches && <div><h3>{matches.matched_count} matches · showing first 25</h3>
          {matches.items.map(m => <p key={m.id}>{m.full_name} · {m.city} · {m.preferred_language} · {m.status}</p>)}</div>}
      </fieldset>
    </form>
    {!onCreated && <>
    <h2 className="font-semibold">Saved segments</h2>
    {!busy && !rows.length && !error && <p>No saved segments yet.</p>}
    {rows.map(row => <article key={row.id} className="bg-base-100 border border-base-300 rounded-xl p-4 space-y-2">
      <h3 className="font-semibold">{row.name} · {row.status} · v{row.latest_version_number || 0}</h3>
      <p>{row.description}</p><p>{row.matched_count} matching recipients</p>
      <div className="flex flex-wrap gap-2">
        <button disabled={busy} className="btn btn-sm" onClick={() => open(row)}>{canEdit && row.status === "active" ? "View / edit" : "View"}</button>
        {canCreate && <button disabled={busy} className="btn btn-sm" onClick={() => open(row,true)}>Duplicate</button>}
        {canEdit && <button disabled={busy} className="btn btn-sm" onClick={() => retire(row)}>{row.status === "archived" ? "Delete" : "Archive"}</button>}
      </div>
    </article>)}
    </>}
  </div>;
}
