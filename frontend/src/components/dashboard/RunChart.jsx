export default function RunChart({ items }) {
  const runs = items.filter(run => run.simulated && Number.isFinite(run.total_messages)).reverse();
  if (!runs.length) return null;
  const max = Math.max(1, ...runs.map(run => run.total_messages));
  return <section className="rounded-xl border border-base-300 p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">Recent simulations</h2>
      <span className="text-secondary">Delivered / total messages</span>
    </div>
    <ol className="space-y-3">
      {runs.map(run => <li key={run.execution_id} className="run-row">
        <time dateTime={run.created_at}>{new Date(run.created_at).toLocaleDateString(undefined,{day:"numeric",month:"short"})}</time>
        <span className="truncate" title={run.campaign_title}>{run.campaign_title || run.status}</span>
        <div className="rounded-full bg-base-300 overflow-hidden h-3" aria-hidden="true" style={{width:100*run.total_messages/max+"%"}}>
          <div className="h-full bg-primary" style={{width:100*run.delivered_count/Math.max(1,run.total_messages)+"%"}}/>
        </div>
        <span className="tabular-nums">{run.delivered_count.toLocaleString()} / {run.total_messages.toLocaleString()}</span>
      </li>)}
    </ol>
  </section>;
}
