import useCountUp from '../../hooks/useCountUp';

export default function StatTile({ label, value, decimals = 0, suffix = '', hint, needsAction = false }) {
  const shown = useCountUp(Number.isFinite(value) ? value : 0, { decimals, duration: 200 });
  const text = Number(shown).toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

  return (
    <div className="metric glow bg-base-100 p-5">
      <p className="text-sm text-base-content/70">{label}</p>
      <p
        className={`mt-1 text-3xl font-extrabold tracking-tight tabular-nums ${
          needsAction ? 'text-primary' : 'text-base-content'
        }`}
      >
        {!Number.isFinite(value) ? '—' : text + suffix}
      </p>
      {hint && <p className="mt-1 text-xs text-base-content/60">{hint}</p>}
    </div>
  );
}
