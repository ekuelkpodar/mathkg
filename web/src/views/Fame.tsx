import { useMemo, useRef, useState } from "react";
import { ErrorState, Loading } from "../components/States";
import { useData } from "../lib/data";
import { compact, fmtInt } from "../lib/format";
import { href } from "../lib/router";

// points: [qid, name, influence 0..1, pageviews, residual, birth]
interface FameData { fit: [number, number]; points: [string, string, number, number, number, number | null][] }
interface Row { qid: string; display_name: string; description?: string; pageviews: number; influence: number; residual: number; descendants: number }
interface FameFindings { spearman_rho: number; people: number; overlooked: Row[]; peripheral: Row[]; attention_window?: string }

const W = 900, H = 520, M = { l: 64, r: 16, t: 16, b: 44 };
const x = (v: number) => M.l + v * (W - M.l - M.r);
const LMIN = 0, LMAX = 7;
const y = (pv: number) => H - M.b - ((Math.log10(Math.max(1, pv)) - LMIN) / (LMAX - LMIN)) * (H - M.t - M.b);
const yInv = (py: number) => 10 ** (LMIN + ((H - M.b - py) / (H - M.t - M.b)) * (LMAX - LMIN));
const xInv = (px: number) => (px - M.l) / (W - M.l - M.r);

export default function Fame() {
  const { data, error } = useData<FameData>("fame.json");
  const { data: f } = useData<FameFindings>("findings/fame.json");
  const svg = useRef<SVGSVGElement>(null);
  const [brush, setBrush] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const [hover, setHover] = useState<number | null>(null);

  const kinds = useMemo(() => {
    const o = new Set(f?.overlooked.map((r) => r.qid)), p = new Set(f?.peripheral.map((r) => r.qid));
    return { o, p };
  }, [f]);

  const selected = useMemo(() => {
    if (!data || !brush) return [];
    const [ix0, ix1] = [xInv(Math.min(brush.x0, brush.x1)), xInv(Math.max(brush.x0, brush.x1))];
    const [pv1, pv0] = [yInv(Math.min(brush.y0, brush.y1)), yInv(Math.max(brush.y0, brush.y1))];
    return data.points.filter((p) => p[2] >= ix0 && p[2] <= ix1 && p[3] >= pv0 && p[3] <= pv1).sort((a, b) => a[4] - b[4]);
  }, [data, brush]);

  const local = (e: React.PointerEvent) => {
    const r = svg.current!.getBoundingClientRect();
    return { px: ((e.clientX - r.left) / r.width) * W, py: ((e.clientY - r.top) / r.height) * H };
  };

  if (error) return <ErrorState error={error} />;
  if (!data) return <Loading label="Loading scatter" />;
  const [slope, icpt] = data.fit;

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 py-10">
      <header className="max-w-3xl mb-8">
        <p className="eyebrow mb-2">Fame vs. influence</p>
        <h1 className="serif text-4xl sm:text-5xl leading-tight mb-3">Who history overlooked</h1>
        <p className="text-lg text-ink-2">
          Horizontal: how central someone is in the knowledge graph (mean percentile of PageRank, betweenness and academic descendants).
          Vertical: how many people read their Wikipedia article in the last {f?.attention_window ?? "12 months"}.
          {f && <> Across {fmtInt(f.people)} mathematicians the two agree only loosely (Spearman ρ = {f.spearman_rho.toFixed(2)}).</>} Drag to select a region.
        </p>
      </header>
      <div className="grid lg:grid-cols-[1fr_22rem] gap-8">
        <figure>
          <svg
            ref={svg}
            viewBox={`0 0 ${W} ${H}`}
            className="w-full h-auto touch-none select-none card"
            role="img"
            aria-label={`Scatter of ${data.points.length} mathematicians: structural influence against Wikipedia pageviews. Overlooked people are blue, famous but peripheral are orange. Lists of both are beside the chart.`}
            onPointerDown={(e) => { const { px, py } = local(e); setBrush({ x0: px, y0: py, x1: px, y1: py }); setDrag(true); (e.target as Element).setPointerCapture?.(e.pointerId); }}
            onPointerMove={(e) => { if (drag) { const { px, py } = local(e); setBrush((b) => b && { ...b, x1: px, y1: py }); } }}
            onPointerUp={() => { setDrag(false); setBrush((b) => (b && Math.abs(b.x1 - b.x0) < 4 && Math.abs(b.y1 - b.y0) < 4 ? null : b)); }}
          >
            {[0, 1, 2, 3, 4, 5, 6, 7].map((k) => (
              <g key={k}><line x1={M.l} x2={W - M.r} y1={y(10 ** k)} y2={y(10 ** k)} stroke="var(--rule)" /><text x={M.l - 8} y={y(10 ** k)} dy="0.32em" textAnchor="end" fontSize={11} fill="var(--ink-3)">{compact(10 ** k)}</text></g>
            ))}
            {[0, 0.25, 0.5, 0.75, 1].map((v) => <text key={v} x={x(v)} y={H - M.b + 18} textAnchor={v === 0 ? "start" : v === 1 ? "end" : "middle"} fontSize={11} fill="var(--ink-3)">{v === 0 ? "least" : v === 1 ? "most central" : `${v * 100}th pct`}</text>)}
            <text x={M.l} y={H - 6} fontSize={11} fill="var(--ink-2)">structural influence →</text>
            <text transform={`translate(14 ${M.t + 90}) rotate(-90)`} fontSize={11} fill="var(--ink-2)" textAnchor="middle">pageviews →</text>
            <line x1={x(0)} x2={x(1)} y1={y(10 ** icpt)} y2={y(10 ** (icpt + slope))} stroke="var(--ink-3)" strokeDasharray="4 4" />
            <g>
              {data.points.map((p, i) => {
                const k = kinds.o.has(p[0]) ? "o" : kinds.p.has(p[0]) ? "p" : "";
                return k ? null : <circle key={p[0]} cx={x(p[2])} cy={y(p[3])} r={1.8} fill="var(--muted-mark)" opacity={0.8} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} />;
              })}
              {data.points.map((p, i) => {
                const k = kinds.o.has(p[0]) ? "var(--series-2)" : kinds.p.has(p[0]) ? "var(--accent)" : null;
                return k && <a key={p[0]} href={href(`person/${p[0]}`)} aria-label={`${p[1]}: ${fmtInt(p[3])} views`}><circle cx={x(p[2])} cy={y(p[3])} r={5} fill={k} stroke="var(--paper)" strokeWidth={2} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} /></a>;
              })}
            </g>
            {brush && <rect x={Math.min(brush.x0, brush.x1)} y={Math.min(brush.y0, brush.y1)} width={Math.abs(brush.x1 - brush.x0)} height={Math.abs(brush.y1 - brush.y0)} fill="var(--accent)" fillOpacity={0.08} stroke="var(--accent)" strokeDasharray="3 3" />}
            {hover != null && (
              <g pointerEvents="none" transform={`translate(${Math.min(x(data.points[hover][2]) + 10, W - 230)} ${Math.max(y(data.points[hover][3]) - 40, 10)})`}>
                <rect width={220} height={38} rx={6} fill="var(--paper)" stroke="var(--rule)" />
                <text x={10} y={16} fontSize={12} fill="var(--ink)" fontWeight={600}>{data.points[hover][1].slice(0, 30)}</text>
                <text x={10} y={31} fontSize={11} fill="var(--ink-2)">{fmtInt(data.points[hover][3])} views · b. {data.points[hover][5] ?? "?"}</text>
              </g>
            )}
          </svg>
          <figcaption className="mt-2 text-xs text-ink-3 flex flex-wrap gap-4">
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[var(--series-2)]" aria-hidden="true" /> overlooked: top-5% influence, far below expected attention</span>
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-accent" aria-hidden="true" /> famous, peripheral: most-read among the less central half</span>
            <span>dashed: expected attention for a given influence</span>
          </figcaption>
          {selected.length > 0 && (
            <section className="mt-6" aria-live="polite">
              <div className="flex items-baseline gap-3 mb-2"><h2 className="serif text-xl">{selected.length.toLocaleString()} selected</h2><button type="button" className="text-sm underline text-ink-3" onClick={() => setBrush(null)}>clear</button></div>
              <ol className="columns-1 sm:columns-2 text-sm gap-8">
                {selected.slice(0, 60).map((p) => <li key={p[0]} className="break-inside-avoid py-0.5"><a href={href(`person/${p[0]}`)}>{p[1]}</a> <span className="text-ink-3 num">{compact(p[3])}</span></li>)}
              </ol>
            </section>
          )}
        </figure>
        <aside className="grid gap-8 content-start">
          {f ? (
            <>
              <section>
                <h2 className="serif text-2xl mb-1">Most overlooked</h2>
                <p className="text-xs text-ink-3 mb-3">Highly central, but read far less than their position predicts.</p>
                <ol className="grid gap-2.5 text-sm">
                  {f.overlooked.slice(0, 12).map((r, i) => (
                    <li key={r.qid} className="grid grid-cols-[1.5rem_1fr_auto] gap-2 items-baseline">
                      <span className="text-ink-3 num">{i + 1}</span>
                      <span><a href={href(`person/${r.qid}`)}>{r.display_name}</a>{r.description && <span className="block text-xs text-ink-3 truncate">{r.description}</span>}</span>
                      <span className="num text-ink-3 text-xs">{compact(r.pageviews)}</span>
                    </li>
                  ))}
                </ol>
              </section>
              <section>
                <h2 className="serif text-2xl mb-1">Famous, but peripheral</h2>
                <p className="text-xs text-ink-3 mb-3">Widely read, yet at the edge of the mathematical graph.</p>
                <ol className="grid gap-1.5 text-sm">
                  {f.peripheral.slice(0, 10).map((r) => <li key={r.qid} className="flex justify-between gap-3"><a href={href(`person/${r.qid}`)}>{r.display_name}</a><span className="num text-ink-3 text-xs">{compact(r.pageviews)}</span></li>)}
                </ol>
              </section>
            </>
          ) : <Loading />}
        </aside>
      </div>
    </div>
  );
}
