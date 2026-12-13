export default function SegmentSelector({ segments, loading, onNavigateWorkspace, hasError = false, ...props }) {
  const available = segments.filter(s => s.latest_version_id && s.status !== "archived" && s.status !== "deleted");
  return <>
    <select {...props} aria-invalid={hasError} disabled={props.disabled || loading || !available.length}>
      <option value="">{loading ? "Loading segments…" : available.length ? "Select segment version" : "No segment versions available"}</option>
      {available.map(s => <option key={s.latest_version_id} value={s.latest_version_id}>
        {s.name} (v{s.latest_version_number} · {s.matched_count} matched)
      </option>)}
    </select>
    {onNavigateWorkspace && <button type="button" className="link text-sm" onClick={() => onNavigateWorkspace("segments")}>Manage in Audience Segmentation</button>}
  </>;
}
