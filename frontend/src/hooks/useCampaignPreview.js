import { useEffect, useState } from "react";
import api from "../api/client";

export default function useCampaignPreview(texts, values) {
  const request = JSON.stringify({ texts, values });
  const needed = Object.values(texts).some(text => /[{}]/.test(text));
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!needed) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.post("/ai/render", JSON.parse(request), {signal: controller.signal});
        if (!controller.signal.aborted) setResult({ request, data });
      } catch {
        if (!controller.signal.aborted) setResult({ request, error: true });
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [request, needed]);
  if (!needed) return null;
  if (result?.request !== request) return { pending: true, blocked: true };
  if (result.error) return { error: true, blocked: true };
  const missing = Object.assign({}, ...Object.values(result.data).map(v => v.missing));
  return { data: result.data, missing, blocked: Object.values(missing).some(scope => scope !== "recipient") };
}
