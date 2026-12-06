import { useState } from "react";
import PersonSearch from "../components/PersonSearch";
import Sparkline from "../components/Sparkline";
import { ErrorState, Loading } from "../components/States";
import { usePerson, type Dated, type Ref } from "../lib/data";
import { commonsThumb, fmtInt, fmtYear, lifespan, wikidataUrl, wikipediaUrl } from "../lib/format";
import { href, navigate } from "../lib/router";

const PersonLink = ({ r }: { r: Ref }) => <a href={href(`person/${r[0]}`)}>{r[1]}</a>;

function Section({ title, children, count }: { title: string; children: React.ReactNode; count?: number }) {
  return (
    <section className="py-5 border-t border-rule">
      <h2 className="eyebrow mb-3">{title}{count != null && <span className="ml-2 text-ink-3 normal-case tracking-normal font-normal num">{fmtInt(count)}</span>}</h2>
      {children}
    </section>
  );
}

function List({ items, limit = 12 }: { items: React.ReactNode[]; limit?: number }) {
  const [all, setAll] = useState(false);
  if (!items.length) return <p className="text-sm text-ink-3">None recorded in Wikidata.</p>;
  const shown = all ? items : items.slice(0, limit);
  return (
    <>
      <ul className="flex flex-wrap gap-x-1 gap-y-1.5 text-[0.95rem] leading-relaxed">
        {shown.map((x, i) => (
          <li key={i} className="after:content-['·'] after:mx-1.5 after:text-ink-3 last:after:content-none">{x}</li>
        ))}
      </ul>
      {items.length > limit && (
        <button type="button" className="mt-2 text-sm text-accent-ink underline underline-offset-2" onClick={() => setAll((a) => !a)}>
          {all ? "Show fewer" : `Show all ${items.length}`}
        </button>
      )}
    </>
  );
}

const yrs = (d: Dated) => (d[2] || d[3] ? <span className="text-ink-3 text-sm num"> ({d[2] ?? "?"}{d[3] ? `–${d[3]}` : d[2] ? "–" : ""})</span> : null);

export default function PersonView({ qid }: { qid: string | null }) {
  const { data: p, error, missing } = usePerson(qid);

  if (!qid)
    return (
      <div className="mx-auto max-w-2xl px-6 py-20">
        <h1 className="serif text-4xl mb-6">Find a mathematician</h1>
        <PersonSearch autoFocus onSelect={(q) => navigate(href(`person/${q}`))} />
      </div>
    );
  if (error) return <ErrorState error={error} />;
  if (missing)
    return (
      <div className="mx-auto max-w-2xl px-6 py-20">
        <p className="serif text-2xl mb-2">No card for {qid}.</p>
        <p className="text-ink-2">This item is outside the dataset. <a href={wikidataUrl(qid)}>Open it on Wikidata</a>.</p>
      </div>
    );
  if (!p) return <Loading label="Loading mathematician" />;

  const name = p.name ?? p.q;
  const chains = Object.entries(p.chains ?? {});
  return (
    <article className="mx-auto max-w-5xl px-4 sm:px-6 py-10">
      <div className="mb-8 max-w-md"><PersonSearch onSelect={(q) => navigate(href(`person/${q}`))} placeholder="Jump to another mathematician…" /></div>
      <header className="grid sm:grid-cols-[1fr_auto] gap-8 items-start pb-6">
        <div>
          <p className="eyebrow mb-2">{p.set ? "Mathematician" : "In the lineage graph"} · <a href={wikidataUrl(p.q)} className="num">{p.q}</a></p>
          <h1 className="serif text-4xl sm:text-5xl leading-[1.05] mb-3">{name}</h1>
          <p className="text-lg text-ink-2 num">{lifespan(p.b, p.dd, p.bp, p.dp)}{p.d && <span className="text-ink-2"> · {p.d}</span>}</p>
          <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-sm">
            {p.born && (<><dt className="text-ink-3">Born</dt><dd>{p.born[1]}{p.born[4] && <span className="text-ink-3">, {p.born[4]}</span>} <span className="text-ink-3 num">{fmtYear(p.b, p.bp)}</span></dd></>)}
            {p.died && (<><dt className="text-ink-3">Died</dt><dd>{p.died[1]}{p.died[4] && <span className="text-ink-3">, {p.died[4]}</span>} <span className="text-ink-3 num">{fmtYear(p.dd, p.dp)}</span></dd></>)}
            {p.cit && (<><dt className="text-ink-3">Citizenship</dt><dd>{p.cit}</dd></>)}
            {p.m && (<><dt className="text-ink-3">Descendants</dt><dd className="num">{fmtInt(p.m.desc)} academic descendants · generation {p.m.gen ?? "–"}</dd></>)}
            {p.pv && (<><dt className="text-ink-3">Attention</dt><dd className="flex items-center gap-3 num"><Sparkline values={p.pv[1]} labels={p.pv[0]} />{fmtInt(p.pv[1].reduce((a, b) => a + b, 0))} views / 12 mo</dd></>)}
          </dl>
          <p className="mt-5 flex flex-wrap gap-2">
            <a className="btn no-underline" href={href("tree", { focus: p.q })}>Family tree</a>
            <a className="btn no-underline" href={href("connect", { a: p.q })}>Connect to…</a>
            <a className="btn no-underline" href={href("network", { focus: p.q })}>In the network</a>
            {p.wp && <a className="btn no-underline" href={wikipediaUrl(p.wp)}>Wikipedia ↗</a>}
            <a className="btn no-underline" href={wikidataUrl(p.q)}>Wikidata ↗</a>
          </p>
        </div>
        {p.img && (
          <img
            src={commonsThumb(p.img, 320)}
            alt={`Portrait of ${name} (Wikimedia Commons)`}
            loading="lazy"
            className="w-40 sm:w-48 aspect-[4/5] object-cover rounded-xl border border-rule grayscale-[30%]"
          />
        )}
      </header>

      {chains.length > 0 && (
        <Section title="Line of descent">
          {chains.map(([root, chain]) => (
            <p key={root} className="text-sm leading-7 mb-2">
              <span className="text-ink-3">From {root} ({chain.length - 1} generations): </span>
              {chain.map((r, i) => (
                <span key={r[0]}>{i > 0 && <span className="text-accent mx-1" aria-hidden="true">→</span>}<PersonLink r={r} /></span>
              ))}
            </p>
          ))}
        </Section>
      )}

      <div className="grid md:grid-cols-2 md:gap-x-12">
        <Section title="Doctoral advisors" count={p.adv.length}><List items={p.adv.map((r) => <PersonLink key={r[0]} r={r} />)} /></Section>
        <Section title="Doctoral students" count={p.nstu}><List items={p.stu.map((r) => <PersonLink key={r[0]} r={r} />)} /></Section>
        <Section title="Fields of work" count={p.fields.length}>
          <List items={p.fields.map((r) => <span key={r[0]}>{r[1]}</span>)} />
          {!p.fields.length && p.pf && <p className="text-sm text-ink-2 mt-1">Model guess: <em>{p.pf[0]}</em> <span className="text-ink-3 num">(p = {p.pf[1].toFixed(2)}, from graph embeddings)</span></p>}
        </Section>
        <Section title="Awards" count={p.awards.length}><List items={p.awards.map((d) => <span key={d[0] + d[2]}>{d[1]}{d[2] ? <span className="text-ink-3 text-sm num"> ({d[2]})</span> : null}</span>)} /></Section>
        <Section title="Worked at" count={p.emp.length}><List items={p.emp.map((d) => <span key={d[0]}>{d[1]}{yrs(d)}</span>)} /></Section>
        <Section title="Studied at" count={p.edu.length}><List items={p.edu.map((d) => <span key={d[0]}>{d[1]}{yrs(d)}</span>)} /></Section>
        {p.named && (
          <Section title="Named after them" count={p.named[0]}>
            <List items={p.named[1].map((s, i) => <span key={i}>{s}</span>)} />
          </Section>
        )}
        {p.works.length > 0 && <Section title="Notable work" count={p.works.length}><List items={p.works.map((r) => <span key={r[0]}>{r[1]}</span>)} /></Section>}
      </div>

      {p.sim && (
        <Section title="Most similar mathematicians">
          <p className="text-xs text-ink-3 mb-3">Nearest neighbours in a graph embedding of advisors, institutions, fields and awards (cosine similarity). Similar position in the graph, not similar ideas.</p>
          <ol className="grid sm:grid-cols-2 gap-x-8 gap-y-1.5 text-sm">
            {p.sim.map(([q, n, c]) => (
              <li key={q} className="flex items-baseline gap-2">
                <a href={href(`person/${q}`)} className="truncate">{n}</a>
                <span className="flex-1 border-b border-dotted border-rule" aria-hidden="true" />
                <span className="num text-ink-3">{c.toFixed(2)}</span>
              </li>
            ))}
          </ol>
        </Section>
      )}
    </article>
  );
}
