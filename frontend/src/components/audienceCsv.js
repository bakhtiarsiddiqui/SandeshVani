import { getActiveOrgId, getAccessToken } from "../api/client";
import { listAudienceMembers } from "../api/endpoints/audiences";

function quote(value) {
  const text = String(value ?? "");
  const safe = /^[\s]*[=+@-]/.test(text) && !/^\+[1-9]\d{7,14}$/.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

export async function exportContacts(filters, demographics) {
  const org = getActiveOrgId();
  const session = getAccessToken();
  const columns = ["full_name","email","phone","preferred_language","state_code","district","city"];
  if (demographics) columns.push("age","gender","occupation");
  const params = Object.fromEntries(Object.entries(filters).filter(([,v]) => v !== ""));
  const lines = [columns.join(",")];
  let cursor;
  do {
    const page = await listAudienceMembers({ ...params, limit:100, cursor });
    if (org !== getActiveOrgId() || session !== getAccessToken() ||
        page.data.some(row => row.organization_id && row.organization_id !== org)) {
      throw new Error("Workspace changed during export");
    }
    for (const row of page.data) lines.push(columns.map(k => quote(row[k])).join(","));
    cursor = page.pagination?.next_cursor;
  } while (cursor);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([lines.join("\r\n")], {type:"text/csv;charset=utf-8"}));
  link.download = "audience.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
