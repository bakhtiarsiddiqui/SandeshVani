import { useState } from "react";
import { useAuth } from "../../context";
import api from "../../api/client";

export default function OrganizationProfile() {
  const { activeOrg, permissions = [], roles = [], fetchMe, selectOrg } = useAuth();
  const [action, setAction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  if (!activeOrg || !permissions.includes("organization:update")) return null;
  const admin = roles.some(r => r.name === "Organization Administrator" && r.is_system_role);
  const base = "/organizations/" + activeOrg.id;
  async function run(task) {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const message = await task();
      setNote(message);
      await fetchMe();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : detail?.[0]?.msg || "Could not refresh organization settings. Reload to verify the current state.");
    } finally { setBusy(false); }
  }
  function update(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    run(async () => {
      await api.patch(base + "/profile", data);
      return "Organization profile saved.";
    });
  }
  function repair() {
    if (!window.confirm("Restore missing distribution, analytics and simulation permissions on this organization's standard roles? Custom roles will be unchanged.")) return;
    run(async () => {
      const { data } = await api.post(base + "/reconcile-distribution");
      const count = Object.values(data.added).flat().length;
      return count ? "Restored " + count + " missing permissions." : "Standard distribution permissions are up to date.";
    });
  }
  function close(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    if (!window.confirm("Deactivate " + activeOrg.name + " for all members? This takes effect immediately.")) return;
    run(async () => {
      await api.post(base + "/closure", { ...data, action });
      const next = await fetchMe();
      if (next.organizations?.length) await selectOrg(next.organizations[0].id);
      return "Organization deactivated. All historical records have been retained.";
    });
  }
  return <fieldset disabled={busy} className="bg-base-100 border border-base-300 rounded-xl p-5 space-y-4">
    <h2 className="text-lg font-semibold">Organization profile</h2>
    <form key={activeOrg.slug + activeOrg.name} onSubmit={update} className="flex flex-wrap gap-3 items-end">
      <label>Organization name<input className="input input-bordered block" name="name" required maxLength={255} defaultValue={activeOrg.name}/></label>
      <label>Organization slug<input className="input input-bordered block" name="slug" required maxLength={100} pattern="[a-z0-9\-]+" defaultValue={activeOrg.slug}/></label>
      <button className="btn btn-primary">Save profile</button>
    </form>
    {admin && permissions.includes("roles:assign") && <div className="space-y-2">
      <h3 className="font-semibold">Distribution access</h3>
      <p className="text-sm">Restore missing Milestone 3 permissions for standard organization roles. Each change is recorded in the audit log.</p>
      <button className="btn btn-outline btn-sm" onClick={repair}>Repair distribution permissions</button>
    </div>}
    {admin && <details className="border-t pt-3">
      <summary className="cursor-pointer font-semibold">Archive or request deletion</summary>
      <p className="my-3 text-sm">Both actions immediately deactivate access for everyone. Delete requests await retention review. No historical data is erased. Cancel outstanding work and disconnect Gmail first.</p>
      <select aria-label="Organization action" className="select select-bordered" value={action} onChange={e => setAction(e.target.value)}>
        <option value="">Select action</option><option value="archive">Archive</option><option value="delete">Request deletion</option>
      </select>
      {action && <form key={action} className="space-y-3 mt-3" onSubmit={close}>
        <label className="block">Reason for the audit log<input name="reason" className="input input-bordered block" required minLength={5} maxLength={300}/></label>
        <label className="block">Type {action.toUpperCase()} {activeOrg.slug}<input name="confirmation" className="input input-bordered block" required autoComplete="off"/></label>
        <button className="btn btn-error">Confirm deactivation</button>
      </form>}
    </details>}
    {busy && <p role="status">Saving…</p>}
    {note && <p role="status">{note}</p>}
    {error && <p role="alert" className="text-error">{error}</p>}
  </fieldset>;
}
