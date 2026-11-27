import Fuse from "fuse.js";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { load, type SearchRow } from "../lib/data";
import { compact, lifespan } from "../lib/format";

let fusePromise: Promise<Fuse<SearchRow>> | null = null;
function getFuse() {
  fusePromise ??= load<SearchRow[]>("search.json").then(
    (rows) =>
      new Fuse(rows, {
        keys: [
          { name: "1", weight: 0.9 },
          { name: "0", weight: 0.1 },
        ],
        getFn: (row, path) => String(row[Number(Array.isArray(path) ? path[0] : path) as 0 | 1] ?? ""),
        threshold: 0.32,
        ignoreLocation: true,
        includeScore: true,
      }),
  );
  return fusePromise;
}

/** Accessible combobox: fuzzy by name or exact QID; namesakes are told apart by dates + description. */
export default function PersonSearch({
  onSelect,
  placeholder = "Search 14,000+ mathematicians by name or QID…",
  autoFocus = false,
  label = "Search mathematicians",
}: {
  onSelect: (qid: string, name: string) => void;
  placeholder?: string;
  autoFocus?: boolean;
  label?: string;
}) {
  const [q, setQ] = useState("");
  const [fuse, setFuse] = useState<Fuse<SearchRow> | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (q && !fuse) getFuse().then(setFuse);
  }, [q, fuse]);

  const results = useMemo(() => {
    if (!fuse || q.trim().length < 2) return [];
    const term = q.trim();
    if (/^Q\d+$/i.test(term)) {
      const hit = (fuse as unknown as { _docs: SearchRow[] })._docs.find((r) => r[0].toLowerCase() === term.toLowerCase());
      return hit ? [hit] : [];
    }
    // fuzzy score, nudged by attention so the famous namesake comes first
    return fuse
      .search(term, { limit: 40 })
      .map((r) => ({ row: r.item, s: (r.score ?? 1) - Math.log10(1 + r.item[5]) * 0.015 - r.item[6] * 0.02 }))
      .sort((a, b) => a.s - b.s)
      .slice(0, 8)
      .map((r) => r.row);
  }, [fuse, q]);

  const choose = (row: SearchRow) => {
    onSelect(row[0], row[1]);
    setQ("");
    setOpen(false);
    inputRef.current?.blur();
  };

  return (
    <div className="relative">
      <label htmlFor={`${id}-input`} className="sr-only">{label}</label>
      <input
        ref={inputRef}
        id={`${id}-input`}
        className="input pl-9"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls={`${id}-list`}
        aria-activedescendant={results.length ? `${id}-opt-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        autoFocus={autoFocus}
        placeholder={placeholder}
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          else if (e.key === "Enter" && results[active]) { e.preventDefault(); choose(results[active]); }
          else if (e.key === "Escape") setOpen(false);
        }}
      />
      <svg className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
      {open && q.trim().length >= 2 && (
        <ul
          id={`${id}-list`}
          role="listbox"
          className="absolute z-50 mt-2 w-full card shadow-[var(--shadow)] overflow-hidden max-h-[60vh] overflow-y-auto"
        >
          {!fuse && <li className="px-4 py-3 text-sm text-ink-3">Loading index…</li>}
          {fuse && results.length === 0 && <li className="px-4 py-3 text-sm text-ink-3">No match. Try a surname or a QID like Q6722.</li>}
          {results.map((r, i) => (
            <li
              key={r[0]}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => { e.preventDefault(); choose(r); }}
              onMouseEnter={() => setActive(i)}
              className={`px-4 py-2.5 cursor-pointer border-b border-rule last:border-0 ${i === active ? "bg-paper-2" : ""}`}
            >
              <div className="flex items-baseline gap-2">
                <span className="font-medium text-ink">{r[1]}</span>
                <span className="text-xs text-ink-3 num">{lifespan(r[2], r[3])}</span>
                <span className="ml-auto text-[11px] text-ink-3 num" title="Wikipedia pageviews (see About for the window)">{r[5] ? `${compact(r[5])} views` : ""}</span>
              </div>
              <div className="text-xs text-ink-2 truncate">{r[4] || <span className="text-ink-3">{r[0]}</span>}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
