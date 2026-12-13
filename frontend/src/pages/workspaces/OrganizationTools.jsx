import WorkspaceDialog from "../../components/ui/WorkspaceDialog";
import { useState } from "react";
import api from "../../api/client";
import { useAuth } from "../../context";

export function ProfileEditor() {
  const { user, fetchMe } = useAuth();
  const [open, toggle] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.patch("/auth/me", { full_name: new FormData(e.currentTarget).get("name") });
      await fetchMe();
      toggle(false);
    } catch {
      setError("Could not confirm your profile change. Check the name and refresh.");
    } finally {
      setBusy(false);
    }
  }
  return <>
    <button className="btn btn-ghost btn-sm" onClick={() => toggle(true)}>My profile</button>
    {open && <WorkspaceDialog aria-label="My profile" busy={busy} onDismiss={() => toggle(false)}>
      <form className="p-6 space-y-4 text-base-content" onSubmit={save}>
        <h2 className="font-bold">My profile · {user.email}</h2>
        <label className="grid gap-2">Display name<input className="input input-bordered w-full" aria-label="Display name" name="name" maxLength={255} defaultValue={user.full_name} required /></label>
        {error && <p role="alert">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>Save profile</button>
        <button className="btn" type="button" disabled={busy} onClick={() => toggle(false)}>Close</button>
      </form>
    </WorkspaceDialog>}
  </>;
}

export function AuditLog() {
  const [query, setQuery] = useState("");
  const [events, setEvents] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function load() {
    setBusy(true);
    setError("");
    try {
      setEvents((await api.get("/governance/audit")).data.data);
    } catch {
      setError("Unable to retrieve audit events. Check your access and retry.");
    } finally {
      setBusy(false);
    }
  }
  return <section className="space-y-3 rounded-xl border p-5">
    <button className="btn btn-primary" onClick={load} disabled={busy}>Load latest 50 audit events</button>
    {error && <p role="alert">{error}</p>}
    {events?.length === 0 && <p>No events found.</p>}
    {events?.length > 0 && <label className="grid gap-2">Filter by actor, action or resource
      <input type="search" className="input input-bordered" value={query} onChange={e=>setQuery(e.target.value)} /></label>}
    {events?.filter(event => [event.actor_id || "System",event.action,event.entity_type,event.entity_id].join(" ").toLowerCase().includes(query.trim().toLowerCase())).map(event => <details key={event.id}>
      <summary className="cursor-pointer">{new Date(event.created_at).toLocaleString()} · {event.action}</summary>
      <p>Actor {event.actor_id || "System"} · {event.entity_type} {event.entity_id}</p>
    </details>)}
  </section>;
}

export function ConsentForm({ permissions }) {
  const [contacts, setContacts] = useState([]);
  const [kind, choose] = useState(permissions.includes("consent:update") ? "channel-events" : "suppressions");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const suppress = kind === "suppressions";
  const basis = kind === "processing-basis";
  async function submit(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setMessage("");
    try {
      if ("search" in data) {
        setContacts([]);
        const result = await api.get("/audiences", { params: { search: data.search, limit: 25 } });
        setContacts(result.data.data);
        setMessage(result.data.data.length ? "Select a contact to record evidence." : "No matches.");
      } else {
        const { data: event } = await api.post("/governance/consent/" + kind, data);
        setMessage("Event saved · " + event.id);
        setContacts([]);
      }
    } catch (err) {
      const detail = err.response?.data?.detail;
      setMessage(typeof detail === "string" ? detail : "Request failed. Check the evidence and permissions.");
    } finally {
      setBusy(false);
    }
  }
  if (!permissions.includes("consent:update") && !permissions.includes("suppression:update")) return null;
  return <section className="rounded-xl border p-5 space-y-3">
    <h2 className="font-bold">Record an organization event</h2>
    <form onSubmit={submit}>
      <input className="input input-bordered" name="search" placeholder="Contact name or email" required />
      <button className="btn" disabled={busy}>Find contacts</button>
    </form>
    {message && <p role="status">{message}</p>}
    {contacts.length > 0 && <form className="grid gap-2" onSubmit={submit} key={kind}>
      <select className="select" name="audience_member_id" aria-label="Contact" required>
        <option value="">Select contact</option>
        {contacts.map(c => <option key={c.id} value={c.id}>{c.full_name} · {c.email || c.phone}</option>)}
      </select>
      <select className="select" aria-label="Event type" value={kind} onChange={e => choose(e.target.value)}>
        {permissions.includes("consent:update") && <><option value="channel-events">Channel consent</option><option value="processing-basis">Processing basis</option></>}
        {permissions.includes("suppression:update") && <option value="suppressions">Suppression</option>}
      </select>
      {!basis && <select className="select" name="channel" aria-label="Channel">{["sms","email","whatsapp","push","web_broadcast"].map(c => <option key={c}>{c}</option>)}</select>}
      {!suppress && <input className="input input-bordered" placeholder="Campaign purpose code" name="purpose_code" required />}
      {basis && <select className="select" name="basis_code" aria-label="Processing basis">{["consent","legitimate_use","contract","legal_obligation","vital_interest","public_task","other"].map(c => <option key={c}>{c}</option>)}</select>}
      <select className="select" name={basis || suppress ? "event_type" : "decision"} aria-label="Decision" required>
        <option value="">Select decision</option>
        {(basis ? ["established","withdrawn"] : suppress ? ["suppressed","unsuppressed"] : ["granted","withdrawn"]).map(d => <option key={d}>{d}</option>)}
      </select>
      <input className="input input-bordered" name={suppress ? "source_code" : "evidence_source"} placeholder="Evidence source" maxLength={64} required />
      <input className="input input-bordered" name={suppress ? "reason_code" : "evidence_reference"} placeholder={suppress ? "Reason code" : "Evidence reference"} maxLength={64} required />
      <button className="btn btn-primary" disabled={busy}>Record event</button>
    </form>}
  </section>;
}
