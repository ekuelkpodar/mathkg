import { Loading } from "../components/States";
import { useData } from "../lib/data";
import { fmtInt } from "../lib/format";
import { href } from "../lib/router";

interface Disc {
  disciplines: string[];
  counts: Record<string, number>;
  overlaps: { sets: string[]; size: number }[];
  polymaths: { qid: string; name: string; disciplines: string[]; pageviews: number }[];
  connectors: { qid: string; name: string; disciplines: string[]; students_by_discipline: Record<string, number> }[];
}

/** Phase 6 view: exists only when sibling discipline datasets were configured. */
export default function Disciplines() {
  const { data, error } = useData<Disc>("disciplines.json");
  if (error) return (
    <div className="mx-auto max-w-3xl px-6 py-20">
      <h1 className="serif text-4xl mb-3">Disciplines</h1>
      <p className="text-ink-2">This build has no combined science graph. Set the sibling dataset paths in <code>config.yaml</code> and run <code>make disciplines</code>.</p>
    </div>
  );
  if (!data) return <Loading label="Loading disciplines" />;
  const max = Math.max(...data.overlaps.map((o) => o.size));
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6 py-10">
      <header className="max-w-3xl mb-10">
        <p className="eyebrow mb-2">Disciplines</p>
        <h1 className="serif text-4xl sm:text-5xl leading-tight mb-3">Where mathematics meets physics, chemistry and biology</h1>
        <p className="text-lg text-ink-2">The same pipeline run over four Wikidata occupations, merged on QID. {data.disciplines.map((d) => `${fmtInt(data.counts[d])} ${d}`).join(" · ")}.</p>
      </header>
      <section className="mb-12" aria-labelledby="ov">
        <h2 id="ov" className="serif text-2xl mb-4">Overlaps</h2>
        <ul className="grid gap-2">
          {data.overlaps.map((o) => (
            <li key={o.sets.join("+")} className="grid grid-cols-[14rem_1fr_4rem] items-center gap-3 text-sm">
              <span>{o.sets.join(" + ")}</span>
              <span className="h-3 rounded-r bg-accent" style={{ width: `${Math.max(1, (100 * o.size) / max)}%` }} aria-hidden="true" />
              <span className="num text-right">{fmtInt(o.size)}</span>
            </li>
          ))}
        </ul>
        <p className="text-xs text-ink-3 mt-2">Exact intersections (people in exactly these sets), so the bars do not double count.</p>
      </section>
      <div className="grid md:grid-cols-2 gap-10">
        <section aria-labelledby="pm"><h2 id="pm" className="serif text-2xl mb-3">Polymaths</h2>
          <ol className="grid gap-1.5 text-sm">{data.polymaths.slice(0, 25).map((p) => <li key={p.qid} className="flex justify-between gap-3"><a href={href(`person/${p.qid}`)}>{p.name}</a><span className="text-ink-3 text-xs">{p.disciplines.join(" · ")}</span></li>)}</ol>
        </section>
        <section aria-labelledby="cn"><h2 id="cn" className="serif text-2xl mb-3">People who connect the fields</h2>
          <p className="text-xs text-ink-3 mb-3">Advisors whose doctoral students span the most disciplines.</p>
          <ol className="grid gap-1.5 text-sm">{data.connectors.slice(0, 20).map((p) => <li key={p.qid}><a href={href(`person/${p.qid}`)}>{p.name}</a> <span className="text-ink-3 text-xs">{Object.entries(p.students_by_discipline).map(([d, n]) => `${n} ${d}`).join(", ")}</span></li>)}</ol>
        </section>
      </div>
    </div>
  );
}
