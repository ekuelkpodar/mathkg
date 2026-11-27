import { useEffect, useRef, useState } from "react";
import { useTheme } from "../lib/theme";

type PlotLib = typeof import("@observablehq/plot");

/** Renders an Observable Plot spec (lazy-loaded) with a caption, alt text, and an optional
 *  data table so no information is conveyed by the chart alone. Re-renders on theme change. */
export default function PlotFigure({
  build,
  alt,
  caption,
  table,
  className = "",
}: {
  build: (Plot: PlotLib, width: number) => SVGSVGElement | HTMLElement;
  alt: string;
  caption?: React.ReactNode;
  table?: { columns: string[]; rows: (string | number | null)[][] };
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [theme] = useTheme();
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    let alive = true;
    let ro: ResizeObserver | null = null;
    import("@observablehq/plot").then((Plot) => {
      if (!alive || !ref.current) return;
      const draw = () => {
        if (!ref.current) return;
        const w = Math.max(280, ref.current.clientWidth);
        const el = build(Plot, w);
        el.setAttribute("role", "img");
        el.setAttribute("aria-label", alt);
        ref.current.replaceChildren(el);
      };
      draw();
      ro = new ResizeObserver(() => draw());
      ro.observe(ref.current);
    });
    return () => {
      alive = false;
      ro?.disconnect();
    };
  }, [build, alt, theme]);

  return (
    <figure className={className}>
      <div ref={ref} className="plot min-h-[200px]" />
      {(caption || table) && (
        <figcaption className="mt-2 flex flex-wrap items-baseline gap-x-4 text-xs text-ink-3">
          {caption && <span className="flex-1">{caption}</span>}
          {table && (
            <button type="button" className="underline underline-offset-2 hover:text-ink" aria-expanded={showTable} onClick={() => setShowTable((s) => !s)}>
              {showTable ? "Hide" : "Show"} data table
            </button>
          )}
        </figcaption>
      )}
      {table && showTable && (
        <div className="mt-3 max-h-72 overflow-auto border border-rule rounded-lg">
          <table className="w-full text-xs num">
            <thead className="sticky top-0 bg-paper-2"><tr>{table.columns.map((c) => <th key={c} className="text-left px-3 py-1.5 font-semibold">{c}</th>)}</tr></thead>
            <tbody>
              {table.rows.map((r, i) => (
                <tr key={i} className="border-t border-rule">{r.map((v, j) => <td key={j} className="px-3 py-1">{v ?? "–"}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </figure>
  );
}
