import { MapboxOverlay } from "@deck.gl/mapbox";
import { ArcLayer, ScatterplotLayer } from "@deck.gl/layers";
import { Map as MLMap, NavigationControl, setWorkerUrl, type GeoJSONSource, type IControl } from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useMemo, useRef, useState } from "react";
import { ErrorState, Loading } from "../components/States";
import { useData } from "../lib/data";
import { href, navigate, useParam } from "../lib/router";
import { cssVar, prefersReducedMotion, useTheme } from "../lib/theme";

// births: [lon, lat, year, qid, name]; arcs: [lon0, lat0, lon1, lat1, year, imputed, qid, institution]
interface MapData {
  births: [number, number, number, string, string][];
  arcs: [number, number, number, number, number, 0 | 1, string, string][];
}
type Mode = "births" | "flows" | "density";

const hex = (h: string, a = 255): [number, number, number, number] => {
  const n = parseInt(h.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255, a];
};

const MIN = 1500, MAX = 2000;

// Vite bundles the worker as a plain asset; tell MapLibre where it is.
setWorkerUrl(maplibreWorkerUrl);

export default function MapView() {
  const { data, error } = useData<MapData>("map.json");
  const [theme] = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const overlay = useRef<MapboxOverlay | null>(null);
  const [ready, setReady] = useState(false);
  const [modeP, setMode] = useParam("mode");
  const [yearP, setYear] = useParam("year");
  const [spanP, setSpan] = useParam("span");
  const mode = (modeP ?? "flows") as Mode;
  const year = Number(yearP ?? 1880);
  const span = Number(spanP ?? 40);
  const [playing, setPlaying] = useState(false);
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);

  // basemap: Natural Earth countries only (no tiles, no keys, fully static)
  useEffect(() => {
    if (!box.current) return;
    const paper = cssVar("--paper"), land = cssVar("--paper-2"), rule = cssVar("--rule");
    const m = new MLMap({
      container: box.current,
      style: {
        version: 8,
        sources: { world: { type: "geojson", data: `${import.meta.env.BASE_URL}data/world.geojson` } },
        layers: [
          { id: "bg", type: "background", paint: { "background-color": paper } },
          { id: "land", type: "fill", source: "world", paint: { "fill-color": land } },
          { id: "borders", type: "line", source: "world", paint: { "line-color": rule, "line-width": 0.6 } },
        ],
      },
      center: [10, 42],
      zoom: 1.6,
      minZoom: 0.8,
      maxZoom: 9,
      attributionControl: { compact: true, customAttribution: "Natural Earth · Wikidata" },
      dragRotate: false,
      renderWorldCopies: false,
    });
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    const ov = new MapboxOverlay({ interleaved: false, layers: [] });
    m.addControl(ov as unknown as IControl);
    m.on("load", () => {
      m.addSource("density", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({
        id: "density", type: "heatmap", source: "density",
        paint: {
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 1, 8, 6, 28],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 1, 0.6, 6, 2],
          "heatmap-opacity": 0.85,
          "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"], 0, "rgba(0,0,0,0)", 0.15, "#cce3fd", 0.4, "#6aabf1", 0.7, "#2370cd", 1, "#0e3d7e"],
        },
      });
      setReady(true);
    });
    map.current = m;
    overlay.current = ov;
    return () => { m.remove(); map.current = null; overlay.current = null; setReady(false); };
  }, [theme]);

  const lo = year - span / 2, hi = year + span / 2;
  const inWindow = useMemo(() => {
    if (!data) return { births: [], arcs: [] };
    return {
      births: data.births.filter((b) => b[2] >= lo && b[2] < hi),
      arcs: data.arcs.filter((a) => a[4] >= lo && a[4] < hi && (a[0] !== a[2] || a[1] !== a[3])),
    };
  }, [data, lo, hi]);

  useEffect(() => {
    if (!ready || !overlay.current || !map.current) return;
    const accent = hex(cssVar("--accent")), blue = hex(cssVar("--series-2"));
    map.current.setLayoutProperty("density", "visibility", mode === "density" ? "visible" : "none");
    if (mode === "density") {
      (map.current.getSource("density") as GeoJSONSource).setData({
        type: "FeatureCollection",
        features: inWindow.births.map((b) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [b[0], b[1]] } })),
      });
    }
    overlay.current.setProps({
      layers: [
        new ScatterplotLayer({
          id: "births", data: mode === "density" ? [] : inWindow.births,
          getPosition: (d: MapData["births"][number]) => [d[0], d[1]],
          getRadius: 3, radiusUnits: "pixels", radiusMinPixels: 2,
          getFillColor: mode === "flows" ? [...blue.slice(0, 3), 110] as never : [...accent.slice(0, 3), 170] as never,
          pickable: true,
          onHover: (i) => setHover(i.object ? { x: i.x, y: i.y, text: `${i.object[4]} · born ${i.object[2]}` } : null),
          onClick: (i) => i.object && navigate(href(`person/${i.object[3]}`)),
        }),
        new ArcLayer({
          id: "arcs", data: mode === "flows" ? inWindow.arcs : [],
          getSourcePosition: (d: MapData["arcs"][number]) => [d[0], d[1]],
          getTargetPosition: (d: MapData["arcs"][number]) => [d[2], d[3]],
          getSourceColor: [...blue.slice(0, 3), 90] as never,
          getTargetColor: [...accent.slice(0, 3), 200] as never,
          getWidth: 1.2, greatCircle: false, pickable: true,
          onHover: (i) => setHover(i.object ? { x: i.x, y: i.y, text: `→ ${i.object[7]} (${i.object[4]}${i.object[5] ? ", estimated" : ""})` } : null),
          onClick: (i) => i.object && navigate(href(`person/${i.object[6]}`)),
        }),
      ],
    });
  }, [ready, inWindow, mode, theme]);

  // play: advance the window; with reduced motion, jump in larger steps less often
  useEffect(() => {
    if (!playing) return;
    const reduced = prefersReducedMotion();
    const t = setInterval(() => {
      const next = year + (reduced ? 25 : 5);
      if (next > MAX) { setPlaying(false); return; }
      setYear(String(next));
    }, reduced ? 1500 : 350);
    return () => clearInterval(t);
  }, [playing, year, setYear]);

  if (error) return <ErrorState error={error} />;
  return (
    <div className="relative h-[calc(100vh-3.5rem)] flex flex-col">
      <div ref={box} className="flex-1" role="img" aria-label={`Map of mathematicians ${mode === "flows" ? "moving from birthplace to employer" : "by birthplace"}, ${Math.round(lo)} to ${Math.round(hi)}. ${inWindow.births.length} births and ${inWindow.arcs.length} moves in this window.`} />
      {!data && <div className="absolute inset-0 grid place-items-center"><Loading label="Loading map" /></div>}
      {hover && <div className="pointer-events-none absolute z-10 card shadow-[var(--shadow)] px-3 py-1.5 text-sm" style={{ left: hover.x + 12, top: hover.y + 12 }}>{hover.text}</div>}
      <div className="absolute left-3 right-3 sm:left-5 sm:right-auto top-3 sm:top-5 sm:w-[25rem] card shadow-[var(--shadow)] p-4">
        <p className="eyebrow mb-1">Map + timeline</p>
        <h1 className="serif text-2xl leading-tight mb-1">Where mathematics moved</h1>
        <p className="text-sm text-ink-2 mb-3">
          <span className="num font-medium text-ink">{Math.max(MIN, Math.round(lo))}–{Math.round(hi)}</span>: {inWindow.births.length.toLocaleString()} born, {inWindow.arcs.length.toLocaleString()} moves from birthplace to an employer.
        </p>
        <div className="flex gap-1 mb-3" role="group" aria-label="Map layer">
          {(["flows", "births", "density"] as Mode[]).map((m) => (
            <button key={m} type="button" className="btn !py-1 capitalize" aria-pressed={mode === m} onClick={() => setMode(m === "flows" ? null : m)}>{m === "density" ? "Heatmap" : m}</button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <button type="button" className="btn !px-3" onClick={() => { if (!playing && year >= MAX) setYear(String(MIN + span / 2)); setPlaying((p) => !p); }} aria-label={playing ? "Pause timeline" : "Play timeline"}>
            {playing ? "❚❚" : "▶"}
          </button>
          <label className="flex-1">
            <span className="sr-only">Centre year</span>
            <input type="range" min={MIN} max={MAX} step={5} value={year} onChange={(e) => setYear(e.target.value)} className="w-full accent-[var(--accent)]" />
          </label>
          <label className="text-xs text-ink-3">window
            <select className="ml-1 bg-transparent" value={span} onChange={(e) => setSpan(e.target.value)}>
              {[20, 40, 100].map((s) => <option key={s} value={s}>{s}y</option>)}
            </select>
          </label>
        </div>
        <p className="text-[11px] text-ink-3 mt-3">{mode === "flows" ? "Arcs run from birthplace (blue) to employer (orange). Undated jobs are placed at birth + 35 years." : mode === "density" ? "Density of birthplaces in the window." : "Each dot is a birthplace."} Click a mark to open the person.</p>
      </div>
    </div>
  );
}
