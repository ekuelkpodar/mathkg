import { hierarchy, tree as d3tree, type HierarchyPointNode } from "d3-hierarchy";
import { useCallback, useEffect, useMemo, useState } from "react";
import PersonSearch from "../components/PersonSearch";
import { Loading } from "../components/States";
import { load, loadPerson, type Person, type Ref } from "../lib/data";
import { lifespan } from "../lib/format";
import { href, navigate, useParam } from "../lib/router";

const PATRIARCHS: Ref[] = [["Q6722", "Carl Friedrich Gauss"], ["Q7604", "Leonhard Euler"], ["Q9047", "Gottfried Wilhelm Leibniz"]];
const MAX_CHILDREN = 24;

interface TNode { q: string; name: string; children?: TNode[]; more?: number; expandable: boolean }

/** Person cache shared across expansions. */
const people = new Map<string, Person | null>();
async function person(q: string) {
  if (!people.has(q)) people.set(q, await loadPerson(q));
  return people.get(q) ?? null;
}

function build(root: string, dir: "down" | "up", open: Set<string>, depth = 0, seen = new Set<string>()): TNode {
  const p = people.get(root);
  const name = p?.name ?? p?.n ?? root;
  const kids = (dir === "down" ? p?.stu : p?.adv) ?? [];
  const node: TNode = { q: root, name, expandable: !!p && (dir === "down" ? p.nstu : p.adv.length) > 0 };
  seen.add(root);
  if (p && open.has(`${dir}:${root}`) && depth < 12) {
    const shown = kids.filter(([k]) => !seen.has(k)).slice(0, MAX_CHILDREN);
    node.children = shown.map(([k, n]) => (people.has(k) ? build(k, dir, open, depth + 1, seen) : { q: k, name: n, expandable: true }));
    const total = dir === "down" ? p.nstu : p.adv.length;
    if (total > shown.length) node.more = total - shown.length;
  }
  return node;
}

function bfsPath(g: { q: string[]; e: [number, number][] }, a: string, b: string): number[] | null {
  const idx = new Map(g.q.map((q, i) => [q, i]));
  const s = idx.get(a), t = idx.get(b);
  if (s == null || t == null) return null;
  const adj: number[][] = g.q.map(() => []);
  for (const [u, v] of g.e) { adj[u].push(v); adj[v].push(u); }
  const prev = new Int32Array(g.q.length).fill(-1);
  prev[s] = s;
  const queue = [s];
  for (let i = 0; i < queue.length; i++) {
    const u = queue[i];
    if (u === t) break;
    for (const v of adj[u]) if (prev[v] === -1) { prev[v] = u; queue.push(v); }
  }
  if (prev[t] === -1) return null;
  const path = [t];
  while (path[path.length - 1] !== s) path.push(prev[path[path.length - 1]]);
  return path.reverse();
}

function PathFinder({ from }: { from: Ref | null }) {
  const [a, setA] = useState<Ref | null>(from);
  const [b, setB] = useState<Ref | null>(null);
  const [res, setRes] = useState<{ chain: Ref[] | null; dir: boolean[] } | "loading" | null>(null);
  useEffect(() => setA(from), [from]);
  useEffect(() => {
    if (!a || !b) return;
    setRes("loading");
    load<{ q: string[]; n: string[]; e: [number, number][] }>("lineage-graph.json").then((g) => {
      const path = bfsPath(g, a[0], b[0]);
      if (!path) return setRes({ chain: null, dir: [] });
      const edges = new Set(g.e.map(([u, v]) => `${u}>${v}`));
      setRes({
        chain: path.map((i) => [g.q[i], g.n[i]] as Ref),
        dir: path.slice(1).map((v, i) => edges.has(`${path[i]}>${v}`)), // true: left advised right
      });
    });
  }, [a, b]);
  return (
    <section className="card p-5" aria-labelledby="pf-h">
      <h2 id="pf-h" className="serif text-xl mb-1">Path between two mathematicians</h2>
      <p className="text-sm text-ink-2 mb-4">Shortest chain of advisor–student links, in either direction.</p>
      <div className="grid sm:grid-cols-2 gap-3 mb-4">
        <div><p className="text-xs text-ink-3 mb-1">From: <strong className="text-ink">{a?.[1] ?? "–"}</strong></p><PersonSearch label="From mathematician" placeholder="From…" onSelect={(q, n) => setA([q, n])} /></div>
        <div><p className="text-xs text-ink-3 mb-1">To: <strong className="text-ink">{b?.[1] ?? "–"}</strong></p><PersonSearch label="To mathematician" placeholder="To…" onSelect={(q, n) => setB([q, n])} /></div>
      </div>
      <div className="flex flex-wrap gap-2 mb-3 text-sm">
        <span className="text-ink-3">Quick:</span>
        {PATRIARCHS.map((r) => <button key={r[0]} type="button" className="btn" onClick={() => setB(r)}>{r[1].split(" ").at(-1)}</button>)}
      </div>
      <div aria-live="polite">
        {res === "loading" && <p className="text-sm text-ink-3">Searching 100k+ links…</p>}
        {res && res !== "loading" && !res.chain && <p className="text-sm text-ink-2">No chain connects them in Wikidata’s doctoral records.</p>}
        {res && res !== "loading" && res.chain && (
          <ol className="text-sm leading-8">
            <li className="text-ink-3 mb-1">{res.chain.length - 1} links</li>
            {res.chain.map((r, i) => (
              <li key={r[0]} className="inline">
                {i > 0 && <span className="text-accent mx-1.5" title={res.dir[i - 1] ? "advised" : "was advised by"}>{res.dir[i - 1] ? "→" : "←"}</span>}
                <a href={href(`person/${r[0]}`)}>{r[1]}</a>
              </li>
            ))}
            <li className="text-xs text-ink-3 mt-2 block">→ means “advised”, ← means “was advised by”.</li>
          </ol>
        )}
      </div>
    </section>
  );
}

function TreeSvg({ root, dir, layout, onToggle, highlight }: { root: TNode; dir: "down" | "up"; layout: "tree" | "radial"; onToggle: (q: string) => void; highlight: Set<string> }) {
  const h = hierarchy(root);
  if (layout === "radial" && dir === "down") {
    const n = h.descendants().length;
    const R = Math.max(180, Math.min(520, 60 + n * 9));
    const pts = d3tree<TNode>().size([2 * Math.PI, R]).separation((a, b) => (a.parent === b.parent ? 1 : 2) / Math.max(1, a.depth))(h);
    const xy = (d: HierarchyPointNode<TNode>) => [Math.cos(d.x - Math.PI / 2) * d.y, Math.sin(d.x - Math.PI / 2) * d.y];
    const pad = 150;
    return (
      <svg viewBox={`${-R - pad} ${-R - pad} ${2 * (R + pad)} ${2 * (R + pad)}`} className="w-full h-auto max-h-[80vh]" role="tree" aria-label={`Radial tree of ${root.name}'s academic descendants`}>
        <g fill="none" stroke="var(--rule)" strokeWidth={1.2}>
          {pts.links().map((l) => { const [x1, y1] = xy(l.source); const [x2, y2] = xy(l.target); return <line key={l.target.data.q + l.source.data.q} x1={x1} y1={y1} x2={x2} y2={y2} />; })}
        </g>
        {pts.descendants().map((d) => {
          const [x, y] = xy(d);
          const deg = (d.x * 180) / Math.PI - 90;
          const flip = d.x > Math.PI;
          return (
            <g key={d.data.q + d.depth} transform={`translate(${x},${y})`}>
              <NodeDot d={d.data} onToggle={onToggle} hl={highlight.has(d.data.q)} />
              {d.depth > 0 && (
                <text stroke="var(--paper)" strokeWidth={3} paintOrder="stroke" transform={`rotate(${flip ? deg + 180 : deg})`} x={flip ? -9 : 9} dy="0.32em" textAnchor={flip ? "end" : "start"} fontSize={11} fill="var(--ink-2)">{short(d.data.name)}</text>
              )}
              {d.depth === 0 && <text y={-14} textAnchor="middle" fontSize={14} className="serif" fill="var(--ink)">{d.data.name}</text>}
            </g>
          );
        })}
      </svg>
    );
  }
  const dx = 26, dy = 210;
  const pts = d3tree<TNode>().nodeSize([dx, dy])(h);
  let x0 = Infinity, x1 = -Infinity;
  pts.each((d) => { x0 = Math.min(x0, d.x); x1 = Math.max(x1, d.x); });
  const sign = dir === "down" ? 1 : -1;
  const depth = Math.max(1, h.height);
  const width = depth * dy + 260;
  const ox = dir === "down" ? 40 : width - 40;
  return (
    <svg viewBox={`0 ${x0 - 30} ${width} ${x1 - x0 + 60}`} width={width} height={x1 - x0 + 60} role="tree" aria-label={`${dir === "down" ? "Descendants" : "Ancestors"} of ${root.name}`}>
      <g fill="none" stroke="var(--rule)" strokeWidth={1.4}>
        {pts.links().map((l) => {
          const sx = ox + sign * l.source.y, tx = ox + sign * l.target.y, mx = (sx + tx) / 2;
          const hl = highlight.has(l.source.data.q) && highlight.has(l.target.data.q);
          return <path key={l.source.data.q + ">" + l.target.data.q} d={`M${sx},${l.source.x}C${mx},${l.source.x} ${mx},${l.target.x} ${tx},${l.target.x}`} stroke={hl ? "var(--accent)" : undefined} strokeWidth={hl ? 2.2 : undefined} />;
        })}
      </g>
      {pts.descendants().map((d) => (
        <g key={d.data.q + "@" + d.depth} transform={`translate(${ox + sign * d.y},${d.x})`}>
          <NodeDot d={d.data} onToggle={onToggle} hl={highlight.has(d.data.q)} />
          <a href={href(`person/${d.data.q}`)}>
            <text x={sign * 10} dy="0.32em" stroke="var(--paper)" strokeWidth={4} paintOrder="stroke" strokeLinejoin="round" textAnchor={sign > 0 ? "start" : "end"} fontSize={d.depth === 0 ? 14 : 12} fill={d.depth === 0 ? "var(--ink)" : "var(--ink-2)"} fontWeight={d.depth === 0 ? 600 : 400}>
              {d.depth === 0 ? d.data.name : short(d.data.name)}
              {d.data.more ? <tspan fill="var(--ink-3)"> +{d.data.more}</tspan> : null}
            </text>
          </a>
        </g>
      ))}
    </svg>
  );
}

const short = (s: string) => (s.length > 26 ? s.slice(0, 25) + "…" : s);

function NodeDot({ d, onToggle, hl }: { d: TNode; onToggle: (q: string) => void; hl: boolean }) {
  const open = !!d.children?.length;
  return (
    <g
      role="treeitem"
      aria-expanded={d.expandable ? open : undefined}
      aria-label={`${d.name}${d.expandable ? (open ? ", expanded" : ", collapsed") : ""}`}
      tabIndex={d.expandable ? 0 : -1}
      onClick={() => d.expandable && onToggle(d.q)}
      onKeyDown={(e) => { if (d.expandable && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onToggle(d.q); } }}
      style={{ cursor: d.expandable ? "pointer" : "default" }}
      className="focus:outline-none [&:focus-visible>circle:first-child]:stroke-[var(--accent)]"
    >
      <circle r={12} fill="transparent" stroke="transparent" strokeWidth={2} />
      <circle r={hl ? 6 : 5} fill={open ? "var(--paper)" : d.expandable ? (hl ? "var(--accent)" : "var(--ink-2)") : "var(--muted-mark)"} stroke={hl ? "var(--accent)" : "var(--ink-2)"} strokeWidth={1.5} />
    </g>
  );
}

export default function Tree() {
  const [focus, setFocus] = useParam("focus");
  const [layout, setLayout] = useParam("layout");
  const qid = focus ?? "Q6722";
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [, force] = useState(0);
  const [root, setRoot] = useState<Person | null>(null);

  useEffect(() => {
    let alive = true;
    setRoot(null);
    person(qid).then(async (p) => {
      if (!alive) return;
      // preload one generation each way so the first view is informative
      await Promise.all([...(p?.stu ?? []).slice(0, MAX_CHILDREN), ...(p?.adv ?? [])].map(([q]) => person(q)));
      if (!alive) return;
      setOpen(new Set([`down:${qid}`, `up:${qid}`, ...(p?.adv ?? []).map(([q]) => `up:${q}`)]));
      setRoot(p);
    });
    return () => { alive = false; };
  }, [qid]);

  const toggle = useCallback((dir: "down" | "up") => async (q: string) => {
    const key = `${dir}:${q}`;
    const p = await person(q);
    await Promise.all(((dir === "down" ? p?.stu : p?.adv) ?? []).slice(0, MAX_CHILDREN).map(([k]) => person(k)));
    setOpen((s) => { const n = new Set(s); if (n.has(key)) n.delete(key); else n.add(key); return n; });
    force((x) => x + 1);
  }, []);

  const highlight = useMemo(() => {
    const s = new Set<string>();
    for (const chain of Object.values(root?.chains ?? {})) chain.forEach(([q]) => s.add(q));
    return s;
  }, [root]);

  const expandChain = async (chain: Ref[]) => {
    await Promise.all(chain.map(([q]) => person(q)));
    setOpen((s) => { const n = new Set(s); chain.forEach(([q]) => n.add(`up:${q}`)); return n; });
  };

  const down = root ? build(qid, "down", open) : null;
  const up = root ? build(qid, "up", open) : null;
  const radial = layout === "radial";

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 py-10">
      <header className="grid lg:grid-cols-[1fr_minmax(320px,420px)] gap-6 items-end mb-8">
        <div>
          <p className="eyebrow mb-2">Family tree explorer</p>
          <h1 className="serif text-4xl sm:text-5xl leading-tight">{root ? (root.name ?? root.n) : "…"}</h1>
          {root && <p className="text-ink-2 mt-1 num">{lifespan(root.b, root.dd, root.bp, root.dp)}{root.d ? ` · ${root.d}` : ""} · <a href={href(`person/${qid}`)}>Full card</a></p>}
        </div>
        <PersonSearch onSelect={(q) => { setFocus(q); }} placeholder="Explore another lineage…" />
      </header>

      {root && Object.keys(root.chains ?? {}).length > 0 && (
        <div className="mb-6 flex flex-wrap gap-2 items-center text-sm">
          <span className="text-ink-3">Descends from:</span>
          {Object.entries(root.chains!).map(([name, chain]) => (
            <button key={name} type="button" className="btn" onClick={() => expandChain(chain)} title={`Expand the ${chain.length - 1}-generation chain`}>
              <span className="size-2 rounded-full bg-accent" aria-hidden="true" /> {name} · {chain.length - 1} generations
            </button>
          ))}
        </div>
      )}

      {!root ? <Loading label="Loading lineage" /> : (
        <div className="grid gap-6">
          <section className="card p-4 overflow-x-auto" aria-labelledby="anc-h">
            <h2 id="anc-h" className="eyebrow mb-2">Ancestors · advisors of advisors <span className="normal-case tracking-normal font-normal">(click a dot to expand)</span></h2>
            {root.adv.length ? <div className="flex justify-end min-w-max"><TreeSvg root={up!} dir="up" layout="tree" onToggle={toggle("up")} highlight={highlight} /></div> : <p className="text-sm text-ink-3 py-4">No doctoral advisor recorded in Wikidata.</p>}
          </section>
          <section className="card p-4 overflow-x-auto" aria-labelledby="desc-h">
            <div className="flex items-center gap-3 mb-2">
              <h2 id="desc-h" className="eyebrow">Descendants · {root.nstu} students{root.m ? `, ${root.m.desc.toLocaleString()} descendants in all` : ""}</h2>
              <div className="ml-auto flex gap-1" role="group" aria-label="Layout">
                <button type="button" className="btn !py-1" aria-pressed={!radial} onClick={() => setLayout(null)}>Tree</button>
                <button type="button" className="btn !py-1" aria-pressed={radial} onClick={() => setLayout("radial")}>Radial</button>
              </div>
            </div>
            {root.nstu ? <TreeSvg root={down!} dir="down" layout={radial ? "radial" : "tree"} onToggle={toggle("down")} highlight={highlight} /> : <p className="text-sm text-ink-3 py-4">No doctoral students recorded in Wikidata.</p>}
          </section>
          <PathFinder from={[qid, root.name ?? root.n]} />
        </div>
      )}
      <p className="sr-only"><button type="button" onClick={() => navigate(href(`person/${qid}`))}>Open person card</button></p>
    </div>
  );
}
