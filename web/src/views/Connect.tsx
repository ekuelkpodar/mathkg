import { useEffect, useMemo, useState } from "react";
import PersonSearch from "../components/PersonSearch";
import { ErrorState, Loading } from "../components/States";
import { loadPerson } from "../lib/data";
import { fmtYear } from "../lib/format";
import { advised, loadLineage, sharedAncestor, shortestChain, type Lineage } from "../lib/lineage";
import { href, useRoute } from "../lib/router";

const EXAMPLES: [a: string, b: string, label: string][] = [
  ["Q7099", "Q7251", "Emmy Noether · Alan Turing"],
  ["Q17455", "Q83163", "John von Neumann · Ramanujan"],
  ["Q295981", "Q7604", "Terence Tao · Euler"],
  ["Q41585", "Q39246", "David Hilbert · Richard Feynman"],
  ["Q17714", "Q83163", "Stephen Hawking · Ramanujan"],
];

const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;

/** Both ends live in the URL, so every connection is a shareable link. */
function setEnds(a: string | null, b: string | null) {
  history.replaceState(null, "", href("connect", { a, b }));
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

function Who({ g, i, strong }: { g: Lineage; i: number; strong?: boolean }) {
  return (
    <>
      <a href={href(`person/${g.q[i]}`)} className={strong ? "font-semibold text-ink" : undefined}>{g.n[i]}</a>
      {g.b[i] != null && <span className="text-ink-3 num text-xs ml-1.5">b. {fmtYear(g.b[i])}</span>}
    </>
  );
}

function End({ side, qid, name, onPick, onClear }: { side: string; qid: string | null; name: string | null; onPick: (q: string) => void; onClear: () => void }) {
  return (
    <div>
      <p className="eyebrow mb-2">{side}</p>
      {qid ? (
        <div className="card px-4 py-2.5 flex items-center gap-3">
          <a href={href(`person/${qid}`)} className="serif text-xl text-ink no-underline truncate">{name ?? qid}</a>
          <button type="button" className="btn !py-1 ml-auto shrink-0" onClick={onClear} aria-label={`Change ${side.toLowerCase()} mathematician`}>Change</button>
        </div>
      ) : (
        <PersonSearch label={`${side} mathematician`} placeholder="Search by name…" onSelect={onPick} />
      )}
    </div>
  );
}

/** One line of descent, drawn top (earliest) to bottom. `skipFirst` omits the shared ancestor shown above both branches. */
function Branch({ g, nodes, skipFirst = false }: { g: Lineage; nodes: number[]; skipFirst?: boolean }) {
  const list = skipFirst ? nodes.slice(1) : nodes;
  return (
    <ol className="border-l border-rule ml-1.5">
      {list.map((i, k) => (
        <li key={i} className="relative pl-5 py-1.5 text-sm">
          <span className={`absolute -left-[5px] top-[0.8rem] size-[9px] rounded-full border-2 border-paper ${k === list.length - 1 ? "bg-accent" : "bg-ink-3"}`} aria-hidden="true" />
          <Who g={g} i={i} strong={k === list.length - 1} />
        </li>
      ))}
    </ol>
  );
}

/** A chain that changes direction: each step says who advised whom. */
function Steps({ g, chain }: { g: Lineage; chain: number[] }) {
  return (
    <ol className="border-l border-rule ml-1.5">
      {chain.map((i, k) => (
        <li key={i} className="relative pl-5 py-1.5 text-sm">
          <span className={`absolute -left-[5px] top-[0.8rem] size-[9px] rounded-full border-2 border-paper ${k === 0 || k === chain.length - 1 ? "bg-accent" : "bg-ink-3"}`} aria-hidden="true" />
          {k > 0 && <span className="text-ink-3 text-xs mr-2">{advised(g, chain[k - 1], i) ? "who advised" : "a student of"}</span>}
          <Who g={g} i={i} strong={k === 0 || k === chain.length - 1} />
        </li>
      ))}
    </ol>
  );
}

function Result({ g, a, b }: { g: Lineage; a: number; b: number }) {
  const { chain, anc } = useMemo(() => ({ chain: shortestChain(g, a, b), anc: sharedAncestor(g, a, b) }), [g, a, b]);
  if (a === b) return <p className="text-ink-2">Pick two different people.</p>;
  if (!chain) {
    return (
      <div className="card p-6">
        <p className="serif text-2xl mb-2">No recorded connection</p>
        <p className="text-ink-2 text-sm max-w-prose">No chain of doctoral-advisor links joins {g.n[a]} and {g.n[b]} in Wikidata. That usually means a link is missing from the record, not that there never was one.</p>
      </div>
    );
  }
  const links = chain.length - 1;
  const ga = anc ? anc.toA.length - 1 : 0, gb = anc ? anc.toB.length - 1 : 0;
  const direct = anc && (ga === 0 || gb === 0); // one descends from the other
  const viaAncestor = anc && ga + gb === links; // the shortest chain can run through the shared ancestor
  const top = anc?.toA[0];

  return (
    <div className="grid gap-6">
      <p className="serif text-2xl sm:text-3xl leading-snug max-w-3xl">
        {direct ? (
          <>{g.n[ga === 0 ? b : a]} is an academic descendant of {g.n[ga === 0 ? a : b]}, <span className="text-accent-ink">{plural(ga + gb, "generation")}</span> down.</>
        ) : (
          <>{g.n[a]} and {g.n[b]} are <span className="text-accent-ink">{plural(links, "advisor link")}</span> apart.</>
        )}
      </p>

      {direct && anc && (
        <section className="card p-5" aria-labelledby="cx-line">
          <h2 id="cx-line" className="eyebrow mb-3">Line of descent · advisor to student</h2>
          <Branch g={g} nodes={ga === 0 ? anc.toB : anc.toA} />
        </section>
      )}

      {!direct && !viaAncestor && (
        <section className="card p-5" aria-labelledby="cx-chain">
          <h2 id="cx-chain" className="eyebrow mb-1">Shortest chain · {plural(links, "link")}</h2>
          <p className="text-sm text-ink-2 mb-3">This route passes through a shared student or changes direction more than once, so it is shorter than going up to a common ancestor.</p>
          <Steps g={g} chain={chain} />
        </section>
      )}

      {!direct && anc && top != null && (
        <section className="card p-5" aria-labelledby="cx-anc">
          <h2 id="cx-anc" className="eyebrow mb-1">Nearest shared ancestor{viaAncestor ? " · the shortest chain" : ` · ${plural(ga + gb, "link")}`}</h2>
          <p className="text-sm text-ink-2 mb-4">
            Both descend from <Who g={g} i={top} strong />: {g.n[a]} {plural(ga, "generation")} down, {g.n[b]} {plural(gb, "generation")} down.
          </p>
          <div className="text-center mb-1">
            <span className="inline-block rounded-full border border-accent px-4 py-1.5 text-sm"><Who g={g} i={top} strong /></span>
          </div>
          <div className="grid grid-cols-2 gap-4 sm:gap-10">
            <Branch g={g} nodes={anc.toA} skipFirst />
            <Branch g={g} nodes={anc.toB} skipFirst />
          </div>
        </section>
      )}

      {!direct && !anc && (
        <p className="text-sm text-ink-2">They share no recorded academic ancestor; the chain above runs through students instead.</p>
      )}

      <p className="flex flex-wrap gap-2">
        <a className="btn no-underline" href={href("tree", { focus: g.q[a] })}>{g.n[a]}’s family tree</a>
        <a className="btn no-underline" href={href("tree", { focus: g.q[b] })}>{g.n[b]}’s family tree</a>
      </p>
    </div>
  );
}

export default function Connect() {
  const route = useRoute();
  const a = route.params.get("a"), b = route.params.get("b");
  const [g, setG] = useState<Lineage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null); // the pair whose link was copied
  // names for people who are searchable but have no doctoral links (so are absent from the graph)
  const [extra, setExtra] = useState<Record<string, string>>({});

  useEffect(() => { loadLineage().then(setG, (e) => setError(String(e))); }, []);
  useEffect(() => {
    if (!g) return;
    for (const q of [a, b]) {
      if (q && !g.idx.has(q) && !(q in extra)) loadPerson(q).then((p) => setExtra((x) => ({ ...x, [q]: p?.name ?? p?.n ?? q })), () => {});
    }
  }, [g, a, b, extra]);

  const nameOf = (q: string | null) => (q == null ? null : g?.idx.has(q) ? g.n[g.idx.get(q)!] : (extra[q] ?? null));
  const ia = a && g ? g.idx.get(a) : undefined, ib = b && g ? g.idx.get(b) : undefined;
  const unlinked = g ? [a, b].filter((q): q is string => !!q && !g.idx.has(q)) : [];

  if (error) return <ErrorState error={error} />;

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-10">
      <header className="max-w-3xl mb-8">
        <p className="eyebrow mb-2">Connect</p>
        <h1 className="serif text-4xl sm:text-5xl leading-tight mb-3">How are two mathematicians related?</h1>
        <p className="text-lg text-ink-2">Pick any two people. The Atlas finds the shortest chain of doctoral-advisor links between them and their nearest shared academic ancestor.</p>
      </header>

      <div className="grid sm:grid-cols-[1fr_auto_1fr] gap-4 items-end mb-4">
        <End side="From" qid={a} name={nameOf(a)} onPick={(q) => setEnds(q, b)} onClear={() => setEnds(null, b)} />
        <button type="button" className="btn justify-self-center sm:mb-1.5" onClick={() => setEnds(b, a)} disabled={!a && !b} aria-label="Swap the two mathematicians" title="Swap">⇄</button>
        <End side="To" qid={b} name={nameOf(b)} onPick={(q) => setEnds(a, q)} onClear={() => setEnds(a, null)} />
      </div>

      <div className="flex flex-wrap gap-2 items-center text-sm mb-10">
        <span className="text-ink-3">Try:</span>
        {EXAMPLES.map(([x, y, label]) => (
          <button key={label} type="button" className="btn" aria-pressed={a === x && b === y} onClick={() => setEnds(x, y)}>{label}</button>
        ))}
        {a && b && (
          <button
            type="button"
            className="btn ml-auto"
            onClick={() => navigator.clipboard?.writeText(window.location.href).then(() => setCopied(`${a}>${b}`), () => {})}
          >
            {copied === `${a}>${b}` ? "Link copied" : "Copy link"}
          </button>
        )}
      </div>

      <div aria-live="polite">
        {!g && a && b && <Loading label="Loading the doctoral graph" />}
        {g && unlinked.length > 0 && (
          <div className="card p-6">
            <p className="serif text-2xl mb-2">No doctoral links on record</p>
            <p className="text-ink-2 text-sm max-w-prose">
              Wikidata records no doctoral advisor or student for {unlinked.map((q) => nameOf(q) ?? q).join(" or ")}, so there is nothing to follow. About a third of the mathematicians in the Atlas are in this position.
            </p>
          </div>
        )}
        {g && !unlinked.length && ia != null && ib != null && <Result g={g} a={ia} b={ib} />}
        {(!a || !b) && <p className="text-ink-3">Choose two people, or try one of the examples.</p>}
      </div>
    </div>
  );
}
