import { useEffect, useState } from "react";

const BASE = `${import.meta.env.BASE_URL}data/`;
const cache = new Map<string, Promise<unknown>>();

/** Fetch a JSON file from /data once; later callers share the same promise. */
export function load<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    const p = fetch(BASE + path).then((r) => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    });
    p.catch(() => cache.delete(path));
    cache.set(path, p);
  }
  return cache.get(path) as Promise<T>;
}

export interface Loaded<T> {
  data: T | null;
  error: string | null;
}

export function useData<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ data: null, error: null });
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setState({ data: null, error: null });
    load<T>(path).then(
      (data) => alive && setState({ data, error: null }),
      (e) => alive && setState({ data: null, error: String(e) }),
    );
    return () => {
      alive = false;
    };
  }, [path]);
  return state;
}

export const shardOf = (qid: string) => Number(qid.slice(1)) % 256;

export function loadPerson(qid: string): Promise<Person | null> {
  return load<Record<string, Person>>(`people/${shardOf(qid)}.json`).then((s) => s[qid] ?? null);
}

export function usePerson(qid: string | null): Loaded<Person> & { missing: boolean } {
  const [state, setState] = useState<Loaded<Person> & { missing: boolean }>({ data: null, error: null, missing: false });
  useEffect(() => {
    if (!qid) return;
    let alive = true;
    setState({ data: null, error: null, missing: false });
    loadPerson(qid).then(
      (data) => alive && setState({ data, error: null, missing: data === null }),
      (e) => alive && setState({ data: null, error: String(e), missing: false }),
    );
    return () => {
      alive = false;
    };
  }, [qid]);
  return state;
}

// ---- data contract (mirrors src/mathkg/export.py) -------------------------------------
export type Ref = [qid: string, name: string];
export type Dated = [qid: string, name: string, start: number | null, end: number | null];
export type Place = [qid: string, label: string, lat: number | null, lon: number | null, country: string | null];

export interface Person {
  q: string; n: string; name: string | null; d: string | null;
  b: number | null; bp: number | null; dd: number | null; dp: number | null;
  born: Place | null; died: Place | null; g: string | null; cit: string | null;
  img: string | null; wp: string | null; set: boolean;
  adv: Ref[]; stu: Ref[]; nstu: number;
  emp: Dated[]; edu: Dated[]; fields: Ref[]; awards: Dated[]; works: Ref[];
  named?: [count: number, examples: string[]];
  m?: { desc: number; gen: number | null; pr: number | null; bt: number | null };
  pv?: [months: string[], views: number[]];
  sim?: [qid: string, name: string, cosine: number][];
  pf?: [field: string, prob: number];
  chains?: Record<string, Ref[]>;
}

/** [qid, name, birth, death, description, pageviews, inRoster] */
export type SearchRow = [string, string, number | null, number | null, string, number, 0 | 1];
