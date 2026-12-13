import { useCallback, useEffect, useState } from "react";
import api from "../../api/client";

function failure(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

export function GmailSettings() {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      const { data } = await api.get("/gmail/status");
      setStatus(data);
    } catch {
      setStatus(null);
      setError("Cannot check Gmail. Verify your access and server configuration.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(refresh, 0);
    window.addEventListener("focus", refresh);
    return () => { window.clearTimeout(timer); window.removeEventListener("focus", refresh); };
  }, [refresh]);

  async function connect() {
    const tab = window.open("about:blank", "_blank");
    if (!tab) return setError("Allow pop-ups to open Google authorization.");
    tab.opener = null;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post("/gmail/connect");
      const url = new URL(data.authorization_url);
      if (url.origin !== "https://accounts.google.com" || url.pathname !== "/o/oauth2/v2/auth") {
        throw new Error("Unexpected authorization URL");
      }
      tab.location.replace(url.href);
      await refresh();
    } catch (err) {
      tab.close();
      setError(failure(err, "Cannot start Gmail authorization."));
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    if (!window.confirm("Disable Gmail sending for this organization and revoke the Google grant?")) return;
    setBusy(true);
    setError("");
    try {
      await api.post("/gmail/disconnect");
    } catch (err) {
      setError(failure(err, "Unable to disconnect. Check connection status."));
    } finally {
      await refresh();
      setBusy(false);
    }
  }

  return <div className="space-y-3 text-sm">
    <p>Choose the organization’s sending mailbox in Google. Send-only access does not reveal its email address. Use the connection ID to match your selection at send time.</p>
    <p role="status">{!status ? "Status unavailable" : !status.configured ? "Gmail is not configured on the server."
      : status.connected ? "Connected · " + status.connection_id
      : status.status === "disconnecting" ? "Sending disabled. Retry disconnect to revoke Google access."
      : status.status === "pending" ? "Authorization pending. Complete the Google prompt and refresh status."
      : status.status === "revoked" ? "Access revoked. Reconnect Gmail." : "Disconnected"}</p>
    {status && !status.configured && <p>Ask the server administrator to install the optional Gmail schema, configure the Google web client, callback URL and encryption key, then restart the API. See docs/implementation/GMAIL.md. Simulation remains available.</p>}
    {status?.configured && <p>Live sending is {status.live_enabled ? "enabled for confirmed sends" : "disabled on the server"}. Simulation remains the default.</p>}
    <div className="flex flex-wrap gap-2">
      {status?.configured && (status.connected || ["pending", "disconnecting", "revoked"].includes(status.status)
        ? <button className="btn btn-sm btn-outline" disabled={busy} onClick={disconnect}>{status.status === "pending" ? "Cancel authorization" : "Disconnect Gmail"}</button>
        : <button className="btn btn-sm btn-primary" disabled={busy} onClick={connect}>Connect Gmail</button>)}
      <button className="btn btn-sm" disabled={busy} onClick={() => { setError(""); refresh(); }}>Refresh status</button>
    </div>
    {error && <p className="text-error" role="alert">{error}</p>}
  </div>;
}

export function GmailAvailability({ campaigns }) {
  const [status, setStatus] = useState(null);
  useEffect(() => {
    let active = true;
    api.get("/gmail/status").then(({ data }) => {
      if (active) setStatus(data);
    }).catch(() => {
      if (active) setStatus({ unavailable: true });
    });
    return () => { active = false; };
  }, []);
  if (!status) return <p role="status">Checking optional Gmail delivery…</p>;
  if (status.connected && status.live_enabled) return <GmailDelivery campaigns={campaigns} />;
  return <p className="text-sm">
    {status.unavailable ? "Gmail status unavailable." : !status.configured ? "Gmail is not configured."
      : !status.connected ? "No Gmail mailbox connected." : "Live Gmail sending is disabled."}
    {" "}Open Organization Settings for setup. The simulator does not require Gmail.
  </p>;
}

export function GmailDelivery({ campaigns }) {
  const [live, setLive] = useState(false);
  const [campaign, setCampaign] = useState("");
  const [preview, setPreview] = useState(null);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const path = "/gmail/campaigns/" + campaign;

  function reset() {
    setPreview(null);
    setConfirmation("");
    setError("");
    setNotice("");
  }

  async function review() {
    reset();
    setBusy(true);
    try {
      const { data } = await api.post(path + "/preview");
      setPreview(data);
    } catch (err) {
      setError(failure(err, "Unable to preview Gmail recipients."));
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (busy || !live || !preview || confirmation !== "SEND REAL EMAIL") return;
    setBusy(true);
    try {
      const { data } = await api.post(path + "/send", {
        mode: "live_gmail", confirmation, digest: preview.digest, expires: preview.expires,
      });
      setNotice(`Gmail accepted ${data.accepted}. Rejected ${data.rejected}. Unknown ${data.unknown}. Blocked ${data.blocked}. Acceptance does not confirm inbox delivery.`);
    } catch (err) {
      setError(failure(err, "Result uncertain. Check the audit log before taking any further action."));
    } finally {
      setBusy(false);
      setPreview(null);
      setConfirmation("");
      setLive(false);
      setCampaign("");
    }
  }

  return <section aria-label="Gmail delivery" className="rounded-xl border border-base-300 bg-base-100 p-5 space-y-3 text-sm">
    <h2 className="font-bold">Optional live email</h2>
    <label className="flex items-center gap-2">
      <input type="checkbox" className="checkbox checkbox-sm" checked={live} disabled={busy}
        onChange={e => { reset(); setCampaign(""); setLive(e.target.checked); }} />
      Select live Gmail delivery for a separate, immediate send
    </label>
    {live && <>
      <p className="font-semibold text-warning">Real email to up to 10 eligible contacts. Simulation and scheduling controls do not apply.</p>
      <div className="flex flex-wrap gap-2">
        <select aria-label="Live email campaign" className="select select-bordered select-sm" disabled={busy}
          value={campaign} onChange={e => { reset(); setCampaign(e.target.value); }}>
          <option value="">Select an approved email campaign</option>
          {campaigns.filter(c => c.status === "approved").map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <button className="btn btn-sm" disabled={!campaign || busy} onClick={review}>Review real recipients</button>
      </div>
      {preview && <>
        <p>Connection {preview.connection_id} · Approved version {preview.version} · {preview.recipients.length} recipients</p>
        {preview.recipients.map(r => <article key={r.id} className="rounded-lg border border-base-300 p-3 break-words">
          <strong>{r.address} · {r.language}</strong>
          <p>{r.subject}</p><p className="whitespace-pre-wrap">{r.body}</p>
        </article>)}
        <label className="block">Type SEND REAL EMAIL to confirm within five minutes
          <input className="input input-bordered block mt-2" value={confirmation} autoComplete="off"
            disabled={busy} onChange={e => setConfirmation(e.target.value)} />
        </label>
        <button className="btn btn-error btn-sm" disabled={busy || confirmation !== "SEND REAL EMAIL"} onClick={send}>
          Send real email now
        </button>
      </>}
    </>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="text-error">{error}</p>}
  </section>;
}
