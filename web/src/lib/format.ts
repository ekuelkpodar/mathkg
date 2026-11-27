export const fmtInt = (n: number | null | undefined) => (n == null ? "–" : n.toLocaleString("en-US"));

export function fmtYear(y: number | null | undefined, precision?: number | null): string {
  if (y == null) return "?";
  if (precision != null && precision <= 7) {
    const c = Math.floor((Math.abs(y) - 1) / 100) + 1;
    return `${c}${ordinalSuffix(c)} c.${y < 0 ? " BCE" : ""}`;
  }
  if (precision === 8) return `${y}s`;
  return y < 0 ? `${-y} BCE` : String(y);
}

export const lifespan = (b: number | null, d: number | null, bp?: number | null, dp?: number | null) =>
  b == null && d == null ? "" : `${fmtYear(b, bp)}–${d == null ? "" : fmtYear(d, dp)}`;

export function ordinalSuffix(n: number) {
  const v = n % 100;
  if (v >= 11 && v <= 13) return "th";
  return ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
}

export const wikidataUrl = (q: string) => `https://www.wikidata.org/wiki/${q}`;
export const wikipediaUrl = (title: string) => `https://en.wikipedia.org/wiki/${encodeURIComponent(title.replace(/ /g, "_"))}`;
/** Wikimedia Commons thumbnail for a P18 filename. */
export const commonsThumb = (file: string, width = 240) =>
  `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(file)}?width=${width}`;

export const compact = (n: number) =>
  n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(n >= 1e4 ? 0 : 1)}k` : String(n);
