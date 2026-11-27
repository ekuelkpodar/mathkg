/** Tiny inline SVG sparkline (no library) with an accessible summary. */
export default function Sparkline({ values, labels, width = 180, height = 36 }: { values: number[]; labels: string[]; width?: number; height?: number }) {
  if (!values.length) return null;
  const max = Math.max(...values, 1);
  const pad = 3;
  const x = (i: number) => pad + (i * (width - 2 * pad)) / Math.max(1, values.length - 1);
  const y = (v: number) => height - pad - (v / max) * (height - 2 * pad);
  const d = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const total = values.reduce((a, b) => a + b, 0);
  const fmt = (m: string) => `${m.slice(0, 4)}-${m.slice(4, 6)}`;
  return (
    <svg width={width} height={height} role="img" aria-label={`Monthly Wikipedia pageviews ${fmt(labels[0])} to ${fmt(labels.at(-1)!)}: ${total.toLocaleString()} in total, peak ${max.toLocaleString()}`}>
      <path d={`${d}L${x(values.length - 1)},${height - pad}L${x(0)},${height - pad}Z`} fill="var(--accent)" opacity="0.12" />
      <path d={d} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      {values.map((v, i) => (
        <circle key={i} cx={x(i)} cy={y(v)} r="6" fill="transparent">
          <title>{`${fmt(labels[i])}: ${v.toLocaleString()} views`}</title>
        </circle>
      ))}
    </svg>
  );
}
