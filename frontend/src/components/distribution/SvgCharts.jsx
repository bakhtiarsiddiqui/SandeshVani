/**
 * Native accessible SVG data visualization primitives for Milestone 3 analytics.
 * Avoids heavy third-party chart bundles while delivering responsive, crisp visuals.
 */

export function ChannelRatesSvgChart({ channels = [] }) {
  if (!channels.length) {
    return (
      <p className="py-6 text-center text-xs text-base-content/60">
        No persisted channel events available for charting yet.
      </p>
    );
  }

  const width = 560;
  const barHeight = 20;
  const rowGap = 32;
  const height = channels.length * (barHeight * 2 + rowGap) + 28;
  const labelWidth = 112;
  const plotWidth = width - labelWidth - 56;

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full max-w-2xl"
        role="img"
        aria-label="Channel delivery and engagement rates bar chart"
      >
        <g transform="translate(0, 6)">
          <rect x={labelWidth} y={0} width={10} height={10} rx={2} className="fill-primary" />
          <text x={labelWidth + 14} y={9} className="fill-current text-[11px] opacity-75">
            Delivery %
          </text>
          <rect x={labelWidth + 94} y={0} width={10} height={10} rx={2} className="fill-secondary" />
          <text x={labelWidth + 108} y={9} className="fill-current text-[11px] opacity-75">
            Engagement %
          </text>
        </g>

        {channels.map((item, idx) => {
          const y = 26 + idx * (barHeight * 2 + rowGap);
          const delW = Math.max(2, (Math.min(100, item.delivery_rate || 0) / 100) * plotWidth);
          const engW = Math.max(2, (Math.min(100, item.engagement_rate || 0) / 100) * plotWidth);
          const label = String(item.channel || "").replace("_", " ").toUpperCase();

          return (
            <g key={item.channel} transform={`translate(0, ${y})`}>
              <text
                x={0}
                y={16}
                className="fill-current text-[11px] font-semibold"
              >
                {label}
              </text>

              <rect
                x={labelWidth}
                y={2}
                width={plotWidth}
                height={barHeight - 4}
                rx={4}
                className="fill-base-300"
              />
              <rect
                x={labelWidth}
                y={2}
                width={delW}
                height={barHeight - 4}
                rx={4}
                className="fill-primary"
              />
              <text
                x={labelWidth + plotWidth + 8}
                y={14}
                className="fill-current text-[11px] tabular-nums"
              >
                {Number(item.delivery_rate || 0).toFixed(1)}%
              </text>

              <rect
                x={labelWidth}
                y={barHeight + 4}
                width={plotWidth}
                height={barHeight - 6}
                rx={4}
                className="fill-base-300"
              />
              <rect
                x={labelWidth}
                y={barHeight + 4}
                width={engW}
                height={barHeight - 6}
                rx={4}
                className="fill-secondary"
              />
              <text
                x={labelWidth + plotWidth + 8}
                y={barHeight + 15}
                className="fill-current text-[11px] tabular-nums opacity-80"
              >
                {Number(item.engagement_rate || 0).toFixed(1)}%
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function SentimentDistributionBar({ positive = 0, neutral = 0, negative = 0 }) {
  const total = positive + neutral + negative;
  if (!total) {
    return (
      <p className="text-xs text-base-content/60">
        No feedback sentiment records yet.
      </p>
    );
  }
  const posPct = (positive / total) * 100;
  const neuPct = (neutral / total) * 100;
  const negPct = (negative / total) * 100;

  return (
    <div className="space-y-2">
      <div
        className="flex h-3 w-full overflow-hidden rounded-full bg-base-300"
        role="img"
        aria-label={`Sentiment split: ${posPct.toFixed(0)}% positive, ${neuPct.toFixed(0)}% neutral, ${negPct.toFixed(0)}% negative`}
      >
        {posPct > 0 && <div className="bg-success" style={{ width: `${posPct}%` }} />}
        {neuPct > 0 && <div className="bg-info" style={{ width: `${neuPct}%` }} />}
        {negPct > 0 && <div className="bg-error" style={{ width: `${negPct}%` }} />}
      </div>
      <div className="flex flex-wrap gap-4 text-xs text-base-content/75">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-success" />
          Positive: {positive} ({posPct.toFixed(1)}%)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-info" />
          Neutral: {neutral} ({neuPct.toFixed(1)}%)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-error" />
          Negative: {negative} ({negPct.toFixed(1)}%)
        </span>
      </div>
    </div>
  );
}
