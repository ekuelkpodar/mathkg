import { useCallback, useEffect, useState } from "react";

/** Hash routing so every view (and its state) is a shareable deep link on GitHub Pages.
 *  #/person/Q6722?tab=tree  ->  { path: ["person", "Q6722"], params: {tab: "tree"} } */
export interface Route {
  path: string[];
  params: URLSearchParams;
}

function parse(): Route {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [p, q = ""] = raw.split("?");
  return { path: p.split("/").filter(Boolean).map(decodeURIComponent), params: new URLSearchParams(q) };
}

export function href(path: string, params?: Record<string, string | number | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  const s = qs.toString();
  return `#/${path}${s ? `?${s}` : ""}`;
}

export function useRoute(): Route {
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

/** Read/write a single query param of the current route without adding history entries. */
export function useParam(key: string): [string | null, (v: string | null) => void] {
  const route = useRoute();
  const set = useCallback(
    (v: string | null) => {
      const cur = parse();
      if (v === null || v === "") cur.params.delete(key);
      else cur.params.set(key, v);
      const qs = cur.params.toString();
      const next = `#/${cur.path.map(encodeURIComponent).join("/")}${qs ? `?${qs}` : ""}`;
      history.replaceState(null, "", next);
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    },
    [key],
  );
  return [route.params.get(key), set];
}

export function navigate(to: string) {
  window.location.hash = to.replace(/^#/, "");
}
