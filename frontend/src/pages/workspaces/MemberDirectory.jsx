import { useEffect, useState } from "react";
import api from "../../api/client";

export default function MemberDirectory({ organization, permissions }) {
  const base = "/organizations/" + organization.id;
  const [members, setMembers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [revision, reload] = useState(0);
  const canReadRoles = permissions.includes("roles:read");
  useEffect(() => {
    let active = true;
    Promise.all([api.get(base + "/members"), canReadRoles ? api.get(base + "/roles") : { data: [] }])
      .then(([directory, catalog]) => {
        if (!active) return;
        if (!Array.isArray(directory.data) || !Array.isArray(catalog.data)) throw Error("Invalid membership response");
        setMembers(directory.data);
        setRoles(catalog.data);
        setError("");
      })
      .catch(() => { if (active) setError("Could not load members. Refresh to retry."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [base, revision, canReadRoles]);

  async function apply(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      reload(v => v + 1);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Could not update membership. Check email, role and permissions.");
      setBusy(false);
    }
  }

  return <section className="space-y-3 rounded-xl border border-base-300 p-5">
    <h2 className="text-lg font-bold">{organization.name} · Member directory</h2>
    <button className="btn btn-sm" disabled={busy} onClick={() => { setBusy(true); reload(v => v + 1); }}>Refresh members</button>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">Updating directory…</p>}
    {permissions.includes("members:create") && roles.length > 0 && <form key={revision} className="flex flex-wrap gap-2" onSubmit={e => {
      e.preventDefault();
      const values = new FormData(e.currentTarget);
      apply(() => api.post(base + "/members", { email: values.get("email").trim(), role_ids: [values.get("role")] }));
    }}>
      <input className="input input-bordered" name="email" type="email" placeholder="Registered account email" required />
      <select name="role" aria-label="Initial role" className="select select-bordered" required>
        <option value="">Choose a role</option>
        {roles.map(role => <option key={role.id} value={role.id}>{role.name}</option>)}
      </select>
      <button className="btn btn-primary" disabled={busy}>Add registered member</button>
    </form>}
    {members.map(m => <div className="border-t pt-3" key={m.id}>
      <p>{m.user?.email || m.user_id} · {m.status} · {m.roles.map(r => r.name).join(", ")}</p>
      {permissions.includes("roles:assign") && roles.map(role => {
        const assigned = m.roles.some(r => r.id === role.id);
        const path = base + "/members/" + m.id + "/roles";
        const label = (assigned ? "Revoke " : "Assign ") + role.name;
        return <button key={role.id} className="btn btn-sm btn-outline mr-2 mt-2" disabled={busy} onClick={() => {
          if (window.confirm(label + " for " + (m.user?.email || m.user_id) + "?")) {
            apply(() => assigned ? api.delete(path + "/" + role.id) : api.post(path, { role_id: role.id }));
          }
        }}>{label}</button>;
      })}
    </div>)}
  </section>;
}
