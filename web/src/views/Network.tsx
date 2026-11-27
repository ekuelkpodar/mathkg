import Graph from "graphology";
import Sigma from "sigma";
import { useEffect, useMemo, useRef, useState } from "react";
import PersonSearch from "../components/PersonSearch";
import { ErrorState, Loading } from "../components/States";
import { useData } from "../lib/data";
import { categorical, MUTED, sequential, ACCENT, SECOND } from "../lib/palette";
import { href, useParam } from "../lib/router";
import { cssVar, useTheme } from "../lib/theme";

// [qid, name, x, y, community, size, birth, field, country, gender, awards, prizes]
type NodeRow = [string, string, number, number, number, number, number | null, number, number, "f" | "m" | "?", number, string[]];
interface NetworkData {
  nodes: NodeRow[];
  edges: [number, number][];
  fields: string[];
  countries: string[];
  communities: { id: number; size: number; top: string[] }[];
}
type ColorBy = "community" | "century" | "gender";

const centuryOf = (b: number | null) => (b == null ? null : Math.floor((b - 1) / 100) + 1);

export default function Network() {
  const { data, error } = useData<NetworkData>("network.json");
  const [theme] = useTheme();
  const container = useRef<HTMLDivElement>(null);
  const sigmaRef = useRef<Sigma | null>(null);
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);

  const [focus, setFocus] = useParam("focus");
  const [colorBy, setColorBy] = useParam("color");
  const [field, setField] = useParam("field");
  const [country, setCountry] = useParam("country");
  const [gender, setGender] = useParam("gender");
  const [prize, setPrize] = useParam("prize");
  const [century, setCentury] = useParam("century");
  const color = (colorBy ?? "community") as ColorBy;

  const index = useMemo(() => new Map(data?.nodes.map((n, i) => [n[0], i]) ?? []), [data]);

  const visible = useMemo(() => {
    if (!data) return null;
    const f = field != null ? Number(field) : null, c = country != null ? Number(country) : null, cen = century != null ? Number(century) : null;
    return data.nodes.map((n) =>
      (f == null || n[7] === f) && (c == null || n[8] === c) && (!gender || n[9] === gender) &&
      (!prize || (prize === "any" ? n[10] > 0 : n[11].includes(prize))) && (cen == null || centuryOf(n[6]) === cen),
    );
  }, [data, field, country, gender, prize, century]);
  const nVisible = visible?.filter(Boolean).length ?? 0;

  const neighbors = useMemo(() => {
    if (!data || !focus || !index.has(focus)) return null;
    const i = index.get(focus)!;
    const s = new Set<number>([i]);
    for (const [u, v] of data.edges) { if (u === i) s.add(v); if (v === i) s.add(u); }
    return s;
  }, [data, focus, index]);
  // force labels only for the focus and its most central neighbours; the rest use collision-aware auto labels
  const forced = useMemo(() => {
    if (!data || !neighbors) return null;
    const top = [...neighbors].sort((a, b) => data.nodes[b][5] - data.nodes[a][5]).slice(0, 16);
    return new Set(top);
  }, [data, neighbors]);

  // Current styling inputs, read by the reducers on every refresh (reducers are fixed at construction).
  const styleRef = useRef<{ visible: boolean[] | null; neighbors: Set<number> | null; forced: Set<number> | null; key: string; focusIdx: number | null }>({
    visible: null, neighbors: null, forced: null, key: "c_comm", focusIdx: null,
  });
  styleRef.current = {
    visible, neighbors, forced,
    key: color === "community" ? "c_comm" : color === "century" ? "c_cent" : "c_gen",
    focusIdx: focus && index.has(focus) ? index.get(focus)! : null,
  };

  // build sigma once per data/theme
  useEffect(() => {
    if (!data || !container.current) return;
    const g = new Graph({ type: "undirected" });
    const cat = categorical(), seq = sequential(), muted = MUTED(), ink = cssVar("--ink"), ink2 = cssVar("--ink-2"), rule = cssVar("--rule");
    data.nodes.forEach((n, i) => {
      g.addNode(String(i), {
        x: n[2], y: n[3], label: n[1],
        size: 0.9 + Math.sqrt(n[5]) * 0.7,
        major: n[4] < 8,
        c_comm: n[4] < 8 ? cat[n[4]] : muted,
        c_cent: n[6] == null ? muted : seq[Math.max(0, Math.min(6, (centuryOf(n[6]) ?? 15) - 15))],
        c_gen: n[9] === "f" ? ACCENT() : n[9] === "m" ? SECOND() : muted,
      });
    });
    data.edges.forEach(([u, v]) => { if (!g.hasEdge(String(u), String(v))) g.addEdge(String(u), String(v)); });
    const sigma = new Sigma(g, container.current, {
      settings: { labelDensity: 0.6, labelRenderedSizeThreshold: 9, hideEdgesOnMove: true, minCameraRatio: 0.03, maxCameraRatio: 2 },
      nodeReducer: (k, d, a) => {
        const { visible: vis, neighbors: nb, forced: fl, key, focusIdx } = styleRef.current;
        const i = Number(k);
        const on = (vis?.[i] ?? true) && (!nb || nb.has(i));
        return {
          color: on ? (a[key] as string) : muted,
          labelColor: ink,
          label: on ? (a.label as string) : null,
          zIndex: on ? (key !== "c_comm" || a.major ? 2 : 1) : 0,
          size: i === focusIdx ? d.size * 1.8 : d.size,
          labelVisibility: fl?.has(i) ? "visible" : "auto",
        };
      },
      edgeReducer: (k, _d, _a, _s, _gs, graph) => {
        const { visible: vis, neighbors: nb } = styleRef.current;
        const [u, v] = graph.extremities(k).map(Number);
        const on = (vis?.[u] ?? true) && (vis?.[v] ?? true) && (!nb || (nb.has(u) && nb.has(v)));
        return { color: nb ? ink2 : rule, visibility: on ? "visible" : "hidden" };
      },
    });
    sigmaRef.current = sigma;
    sigma.on("enterNode", ({ node, event }) => setHover({ i: Number(node), x: event.x, y: event.y }));
    sigma.on("leaveNode", () => setHover(null));
    sigma.on("clickNode", ({ node }) => setFocus(data.nodes[Number(node)][0]));
    sigma.on("clickStage", () => setFocus(null));
    return () => { sigma.kill(); sigmaRef.current = null; };
  }, [data, theme]); // eslint-disable-line react-hooks/exhaustive-deps

  // re-style on filter / colour / focus changes
  useEffect(() => {
    const sigma = sigmaRef.current;
    if (!sigma || !data) return;
    sigma.setSetting("labelRenderedSizeThreshold", neighbors ? 4 : 9);
    sigma.refresh();
    if (focus && index.has(focus)) {
      const dd = sigma.getNodeDisplayData(String(index.get(focus)));
      if (dd) sigma.getCamera().animate({ x: dd.x, y: dd.y, ratio: 0.28 }, { duration: 600 });
    }
  }, [data, visible, neighbors, color, focus, index, theme]);

  if (error) return <ErrorState error={error} />;
  const focused = focus && index.has(focus) ? data!.nodes[index.get(focus)!] : null;
  const legend = !data ? [] : color === "community"
    ? data.communities.slice(0, 8).map((c, i) => [categorical()[i], `${c.top.slice(0, 2).join(", ")} (${c.size})`])
    : color === "century"
      ? [15, 16, 17, 18, 19, 20, 21].map((c, i) => [sequential()[i], `${c}th c.`])
      : [[ACCENT(), "women"], [SECOND(), "men"], [MUTED(), "not recorded"]];

  return (
    <div className="relative h-[calc(100vh-3.5rem)] flex flex-col lg:flex-row">
      <aside className="lg:w-80 shrink-0 border-b lg:border-b-0 lg:border-r border-rule p-5 overflow-y-auto max-h-[45vh] lg:max-h-none" aria-label="Network filters">
        <p className="eyebrow mb-1">Network</p>
        <h1 className="serif text-2xl leading-tight mb-2">Who trained whom, as one graph</h1>
        <p className="text-sm text-ink-2 mb-4">Advisor and mentor links between mathematicians in the dataset. Size = knowledge-graph PageRank. Each connected group is laid out with a force-directed layout; the largest sits in the centre.</p>
        <PersonSearch onSelect={(q) => setFocus(q)} placeholder="Focus a mathematician…" />
        <div className="grid gap-3 mt-5 text-sm">
          <label className="grid gap-1">Colour by
            <select className="input" value={color} onChange={(e) => setColorBy(e.target.value === "community" ? null : e.target.value)}>
              <option value="community">Community (Louvain)</option><option value="century">Birth century</option><option value="gender">Gender</option>
            </select>
          </label>
          <label className="grid gap-1">Birth century
            <select className="input" value={century ?? ""} onChange={(e) => setCentury(e.target.value || null)}>
              <option value="">All</option>{[15, 16, 17, 18, 19, 20].map((c) => <option key={c} value={c}>{c}th century</option>)}
            </select>
          </label>
          <label className="grid gap-1">Field
            <select className="input" value={field ?? ""} onChange={(e) => setField(e.target.value || null)}>
              <option value="">All</option>{data?.fields.map((f, i) => <option key={f} value={i}>{f}</option>)}
            </select>
          </label>
          <label className="grid gap-1">Country (citizenship)
            <select className="input" value={country ?? ""} onChange={(e) => setCountry(e.target.value || null)}>
              <option value="">All</option>{data?.countries.map((c, i) => <option key={c} value={i}>{c}</option>)}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="grid gap-1">Award
              <select className="input" value={prize ?? ""} onChange={(e) => setPrize(e.target.value || null)}>
                <option value="">All</option><option value="any">Any award</option><option value="fields">Fields</option><option value="abel">Abel</option><option value="wolf">Wolf</option>
              </select>
            </label>
            <label className="grid gap-1">Gender
              <select className="input" value={gender ?? ""} onChange={(e) => setGender(e.target.value || null)}>
                <option value="">All</option><option value="f">Women</option><option value="m">Men</option>
              </select>
            </label>
          </div>
          <p className="text-xs text-ink-3 num" aria-live="polite">{data ? `${nVisible.toLocaleString()} of ${data.nodes.length.toLocaleString()} people shown` : ""}</p>
        </div>
        <ul className="mt-5 grid gap-1.5 text-xs" aria-label="Legend">
          {legend.map(([c, l]) => <li key={l} className="flex items-center gap-2"><span className="size-2.5 rounded-full shrink-0" style={{ background: c }} aria-hidden="true" />{l}</li>)}
          {color === "community" && <li className="flex items-center gap-2 text-ink-3"><span className="size-2.5 rounded-full shrink-0" style={{ background: MUTED() }} aria-hidden="true" />smaller communities</li>}
        </ul>
      </aside>
      <div className="relative flex-1 min-h-[420px]">
        {!data && <Loading label="Loading network" />}
        <div ref={container} className="absolute inset-0" role="img" aria-label="Interactive network of advisor-student links between mathematicians. Use the filters and search to explore; a text version of each person is on their card." />
        {hover && data && (
          <div className="pointer-events-none absolute z-10 card shadow-[var(--shadow)] px-3 py-2 text-sm max-w-64" style={{ left: hover.x + 14, top: hover.y + 14 }}>
            <p className="font-medium">{data.nodes[hover.i][1]}</p>
            <p className="text-xs text-ink-2 num">b. {data.nodes[hover.i][6] ?? "?"}{data.nodes[hover.i][7] >= 0 ? ` · ${data.fields[data.nodes[hover.i][7]]}` : ""}{data.nodes[hover.i][8] >= 0 ? ` · ${data.countries[data.nodes[hover.i][8]]}` : ""}</p>
            {data.nodes[hover.i][10] > 0 && <p className="text-xs text-ink-3">{data.nodes[hover.i][10]} awards{data.nodes[hover.i][11].length ? ` incl. ${data.nodes[hover.i][11].join(", ")}` : ""}</p>}
          </div>
        )}
        {focused && (
          <div className="absolute bottom-4 left-4 right-4 sm:right-auto sm:w-96 card shadow-[var(--shadow)] p-4" role="region" aria-label="Focused mathematician">
            <p className="serif text-xl">{focused[1]}</p>
            <p className="text-sm text-ink-2 mb-3">{(neighbors?.size ?? 1) - 1} direct advisor/student links in view</p>
            <div className="flex gap-2"><a className="btn no-underline" href={href(`person/${focused[0]}`)}>Open card</a><a className="btn no-underline" href={href("tree", { focus: focused[0] })}>Family tree</a><button type="button" className="btn" onClick={() => setFocus(null)}>Clear</button></div>
          </div>
        )}
      </div>
    </div>
  );
}
