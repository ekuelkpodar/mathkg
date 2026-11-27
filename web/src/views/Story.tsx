import { useCallback } from "react";
import PersonSearch from "../components/PersonSearch";
import PlotFigure from "../components/PlotFigure";
import { useInView } from "../components/Reveal";
import { useData } from "../lib/data";
import { fmtInt } from "../lib/format";
import { href, navigate } from "../lib/router";
import { cssVar } from "../lib/theme";

type PlotLib = typeof import("@observablehq/plot");

interface Summary {
  counts: Record<string, number>;
  findings: {
    genealogy: { patriarchs: Record<string, { pct_of_roster: number; roster_descendants: number; descendants_all: number }>; pct_roster_any_patriarch: number; max_generation: number; longest_chain_length: number; pct_roster_in_graph: number; giant_component: number };
    migration: { us_first_leads: number | null; top_center_by_century: Record<string, string>; pct_worked_abroad: number; leader_by_decade: Record<string, string> };
    fame?: { spearman_rho: number; overlooked_top5: string[]; people: number };
    gender: { pct_women_born_before_1900: number; pct_women_born_1950_plus: number; gender_fill_pct: number };
    eponyms: { top_eponyms: { name: string; things: number }[]; named_items: number; prize_ages: Record<string, { "50%": number }> };
    institutions: { top_pagerank: string[]; top_bridges: string[]; communities: number };
  };
}

function Chapter({ n, kicker, title, children, chart, cta }: { n: number; kicker: string; title: React.ReactNode; children: React.ReactNode; chart: React.ReactNode; cta: React.ReactNode }) {
  const [ref, seen] = useInView<HTMLElement>(0.2);
  return (
    <section ref={ref} className={`reveal ${seen ? "is-visible draw-in" : ""} mx-auto max-w-7xl px-4 sm:px-6 py-16 sm:py-24 grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-10 lg:gap-16 items-center border-t border-rule`} aria-labelledby={`ch${n}`}>
      <div>
        <p className="eyebrow mb-3"><span className="num text-accent-ink">{String(n).padStart(2, "0")}</span> · {kicker}</p>
        <h2 id={`ch${n}`} className="serif text-3xl sm:text-[2.6rem] leading-[1.08] mb-5">{title}</h2>
        <div className="text-[1.06rem] leading-relaxed text-ink-2 grid gap-4">{children}</div>
        <p className="mt-6">{cta}</p>
      </div>
      <div className="min-w-0">{seen ? chart : <div className="h-80" aria-hidden="true" />}</div>
    </section>
  );
}

const base = (width: number) => ({ width, height: Math.min(420, Math.max(300, width * 0.6)), marginLeft: 44, marginRight: 90, style: { fontSize: "12px", background: "transparent" } });

export default function Story() {
  const { data } = useData<Summary>("summary.json");
  const { data: gen } = useData<{ share_by_decade: Record<string, number>[] }>("findings/genealogy.json");
  const { data: mig } = useData<{ share_by_decade: Record<string, number>[] }>("findings/migration.json");
  const { data: gnd } = useData<{ by_decade: { decade: number; pct: number; lo: number; hi: number; n: number }[] }>("findings/gender.json");
  const { data: fam } = useData<{ overlooked: { qid: string; display_name: string; description?: string; pageviews: number }[] }>("findings/fame.json");
  const { data: lp } = useData<{ linkpred: { hard_negatives: Record<string, { auc: number; ap: number }> } }>("findings/ml.json");
  const f = data?.findings;

  const genChart = useCallback((Plot: PlotLib, width: number) => {
    const rows = (gen?.share_by_decade ?? []).flatMap((r) => ["Gauss", "Euler", "Leibniz"].map((k) => ({ decade: r.decade, who: k, pct: r[k] })));
    const colors = [cssVar("--accent"), cssVar("--series-2"), cssVar("--series-3")];
    return Plot.plot({
      ...base(width), y: { label: "% of each birth cohort", grid: true }, x: { label: "birth decade", tickFormat: "d" },
      color: { domain: ["Gauss", "Euler", "Leibniz"], range: colors },
      marks: [
        Plot.lineY(rows, { x: "decade", y: "pct", stroke: "who", strokeWidth: 2.2, curve: "monotone-x" }),
        Plot.text(rows, Plot.selectLast({ x: "decade", y: "pct", z: "who", text: (d: { who: string; pct: number }) => `${d.who} ${d.pct.toFixed(0)}%`, dx: 6, textAnchor: "start", fill: "currentColor" })),
        Plot.tip(rows, Plot.pointerX({ x: "decade", y: "pct", title: (d: { who: string; decade: number; pct: number }) => `${d.who}: ${d.pct.toFixed(1)}% of those born in the ${d.decade}s` })),
      ],
    });
  }, [gen]);

  const migChart = useCallback((Plot: PlotLib, width: number) => {
    const keys = ["Germany", "France", "United States"];
    const rows = (mig?.share_by_decade ?? []).filter((r) => r.decade >= 1750).flatMap((r) => keys.map((k) => ({ decade: r.decade, country: k, pct: r[k] ?? 0 })));
    return Plot.plot({
      ...base(width), y: { label: "% of appointments that decade", grid: true }, x: { label: "decade", tickFormat: "d" },
      color: { domain: keys, range: [cssVar("--accent"), cssVar("--series-2"), cssVar("--series-3")] }, // same mapping as the static figure
      marks: [
        Plot.lineY(rows, Plot.windowY({ k: 3, x: "decade", y: "pct", stroke: "country", strokeWidth: 2.2, curve: "monotone-x" })),
        Plot.text(rows, Plot.selectLast(Plot.windowY({ k: 3, x: "decade", y: "pct", z: "country", text: "country", dx: 6, textAnchor: "start", fill: "currentColor" }))),
        Plot.tip(rows, Plot.pointerX({ x: "decade", y: "pct", title: (d: { country: string; decade: number; pct: number }) => `${d.country}, ${d.decade}s: ${d.pct.toFixed(1)}%` })),
      ],
    });
  }, [mig]);

  const gndChart = useCallback((Plot: PlotLib, width: number) => {
    const rows = gnd?.by_decade ?? [];
    return Plot.plot({
      ...base(width), marginRight: 30, y: { label: "% women", grid: true, domain: [0, Math.max(30, ...rows.map((r) => r.hi))] }, x: { label: "birth decade", tickFormat: "d" },
      marks: [
        Plot.areaY(rows, { x: "decade", y1: "lo", y2: "hi", fill: cssVar("--accent"), fillOpacity: 0.15, curve: "monotone-x" }),
        Plot.lineY(rows, { x: "decade", y: "pct", stroke: cssVar("--accent"), strokeWidth: 2.2, curve: "monotone-x" }),
        Plot.tip(rows, Plot.pointerX({ x: "decade", y: "pct", title: (d: { decade: number; pct: number; n: number }) => `Born ${d.decade}s: ${d.pct.toFixed(1)}% women (n = ${d.n})` })),
      ],
    });
  }, [gnd]);

  const pat = f ? Object.entries(f.genealogy.patriarchs).sort((a, b) => b[1].pct_of_roster - a[1].pct_of_roster) : [];
  const leader = pat[0];
  const lpBest = lp?.linkpred.hard_negatives;

  return (
    <div>
      <section className="mx-auto max-w-7xl px-4 sm:px-6 pt-16 sm:pt-28 pb-16" aria-labelledby="hero">
        <p className="eyebrow mb-5">A knowledge graph of mathematicians, built from Wikidata</p>
        <h1 id="hero" className="serif text-[2.8rem] sm:text-7xl leading-[0.98] max-w-4xl">
          The Mathematicians’ <span className="italic text-accent-ink">Atlas</span>
        </h1>
        <p className="mt-6 text-xl text-ink-2 max-w-2xl leading-relaxed">
          {data ? <>{fmtInt(data.counts.roster)} mathematicians, {fmtInt(data.counts.lineage_links)} doctoral links and {fmtInt(data.counts.institutions)} institutions. </> : "…"}
          Who trained whom, where mathematics moved, and who history overlooked.
        </p>
        <div className="mt-8 max-w-xl"><PersonSearch onSelect={(q) => navigate(href(`person/${q}`))} /></div>
        <p className="mt-4 text-sm text-ink-3">Try <a href={href("person/Q6722")}>Gauss</a>, <a href={href("person/Q7099")}>Emmy Noether</a>, <a href={href("tree", { focus: "Q41585" })}>Hilbert’s family tree</a> or <a href={href("network", { color: "gender" })}>the network by gender</a>.</p>
      </section>

      {f && (
        <>
          <Chapter n={1} kicker="Who trained whom" cta={<a className="btn no-underline" href={href("tree", { focus: leader?.[1] ? (leader[0] === "Gauss" ? "Q6722" : leader[0] === "Euler" ? "Q7604" : "Q9047") : "Q6722" })}>Explore the family tree →</a>}
            title={<>{leader?.[1].pct_of_roster.toFixed(0)}% of mathematicians on Wikipedia descend from {leader?.[0]}</>}
            chart={gen && <PlotFigure build={genChart} alt="Line chart: percentage of mathematicians born in each decade who are doctoral descendants of Gauss, Euler and Leibniz." caption="Share of each birth decade with a recorded doctoral line back to each ancestor. Wikidata doctoral links." table={{ columns: ["decade", "Gauss %", "Euler %", "Leibniz %"], rows: (gen.share_by_decade ?? []).map((r) => [r.decade, r.Gauss?.toFixed(1), r.Euler?.toFixed(1), r.Leibniz?.toFixed(1)]) }} />}>
            <p>Following doctoral-advisor links through Wikidata, {fmtInt(leader?.[1].roster_descendants)} of the {fmtInt(data!.counts.roster)} mathematicians in this dataset have an unbroken line of advisors back to {leader?.[0]}, and {f.genealogy.pct_roster_any_patriarch.toFixed(0)}% descend from at least one of Gauss, Euler or Leibniz.</p>
            <p>The longest recorded chain runs {f.genealogy.longest_chain_length} people deep. Only {f.genealogy.pct_roster_in_graph.toFixed(0)}% of mathematicians have any doctoral link at all, so these shares are a floor, not a ceiling.</p>
          </Chapter>
          <Chapter n={2} kicker="Where mathematics moved" cta={<a className="btn no-underline" href={href("map")}>Play the migration map →</a>}
            title={f.migration.us_first_leads ? <>From the {f.migration.us_first_leads}s, more mathematicians worked in the United States than anywhere else</> : <>Mathematics moved west</>}
            chart={mig && <PlotFigure build={migChart} alt="Line chart: share of mathematicians' appointments located in Germany, France and the United States by decade." caption="Employer country of each appointment (3-decade rolling share). Undated jobs placed at birth + 35." />}>
            <p>The institution employing the most mathematicians changes with each century: {Object.entries(f.migration.top_center_by_century).filter(([c]) => Number(c) >= 17).map(([c, inst]) => `${inst} in the ${c}th century`).join(", ")}.</p>
            <p>{f.migration.pct_worked_abroad.toFixed(0)}% of mathematicians with a known birthplace and employer worked in a country other than the one they were born in.</p>
          </Chapter>
          {f.fame && <Chapter n={3} kicker="Fame vs. influence" cta={<a className="btn no-underline" href={href("fame")}>See who was overlooked →</a>}
            title={<>Influence and fame barely agree (ρ = {f.fame!.spearman_rho.toFixed(2)})</>}
            chart={fam && (
              <ol className="grid gap-3">
                {fam.overlooked.slice(0, 6).map((r, i) => (
                  <li key={r.qid} className="card p-4 grid grid-cols-[2rem_1fr_auto] gap-3 items-baseline">
                    <span className="serif text-2xl text-accent-ink num">{i + 1}</span>
                    <span><a className="font-medium" href={href(`person/${r.qid}`)}>{r.display_name}</a>{r.description && <span className="block text-sm text-ink-3">{r.description}</span>}</span>
                    <span className="num text-sm text-ink-3">{fmtInt(r.pageviews)} views</span>
                  </li>
                ))}
              </ol>
            )}>
            <p>We scored each of {fmtInt(f.fame!.people)} mathematicians on how central they are in the graph (students, descendants, institutional bridges) and compared it with how often their Wikipedia article is read.</p>
            <p>The most “overlooked” are people at the centre of the graph whom the public rarely looks up.</p>
          </Chapter>}
          <Chapter n={4} kicker="Who is in the record" cta={<a className="btn no-underline" href={href("network", { color: "gender" })}>The network, coloured by gender →</a>}
            title={<>{f.gender.pct_women_born_before_1900.toFixed(1)}% of mathematicians born before 1900 are women; {f.gender.pct_women_born_1950_plus.toFixed(0)}% of those born since 1950</>}
            chart={gnd && <PlotFigure build={gndChart} alt="Line chart with confidence band: percentage of women among mathematicians by birth decade." caption="95% Wilson interval. Decades with fewer than 30 people omitted." table={{ columns: ["decade", "% women", "n"], rows: gnd.by_decade.map((r) => [r.decade, r.pct.toFixed(1), r.n]) }} />}>
            <p>This is as much a measure of <em>Wikidata’s coverage</em> as of history: who gets an item, an English article and the “mathematician” label is shaped by the same biases that shaped who could study mathematics.</p>
          </Chapter>
          <Chapter n={5} kicker="Graph machine learning" cta={<><a className="btn no-underline" href={href("ask")}>Ask the graph →</a> <a className="btn no-underline ml-2" href={href("about")}>Method</a></>}
            title={<>Predicting missing advisors from the shape of the graph</>}
            chart={lpBest && (
              <div className="card p-6">
                <p className="eyebrow mb-4">Held-out advisor links vs. hard negatives (same institution, plausible ages)</p>
                <table className="w-full text-sm num">
                  <thead><tr className="text-left text-ink-3"><th className="font-normal pb-2">method</th><th className="font-normal pb-2">AUC</th><th className="font-normal pb-2">avg. precision</th></tr></thead>
                  <tbody>{Object.entries(lpBest).map(([m, v]) => <tr key={m} className="border-t border-rule"><td className="py-2">{m.replace("_", " ")}</td><td>{v.auc.toFixed(3)}</td><td>{v.ap.toFixed(3)}</td></tr>)}</tbody>
                </table>
              </div>
            )}>
            <p>Node embeddings of people, institutions, fields and awards recover held-out advisor links better than classic neighbourhood heuristics. The model then proposes candidate advisors for mathematicians with none on record, each with its evidence: a shared institution and field.</p>
            <p>A GraphRAG panel answers questions from the same graph and cites the Wikidata items it used.</p>
          </Chapter>
        </>
      )}
    </div>
  );
}
