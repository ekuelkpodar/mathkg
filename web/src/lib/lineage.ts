import { load } from "./data";

/** The doctoral graph as shipped in lineage-graph.json, plus adjacency built once per session. */
export interface Lineage {
  q: string[];
  n: string[];
  b: (number | null)[];
  idx: Map<string, number>;
  /** up[i]: advisors of i; down[i]: students of i */
  up: number[][];
  down: number[][];
}

interface Raw { q: string[]; n: string[]; b: (number | null)[]; e: [number, number][] }

let promise: Promise<Lineage> | null = null;
export function loadLineage(): Promise<Lineage> {
  promise ??= load<Raw>("lineage-graph.json").then((g) => {
    const up: number[][] = g.q.map(() => []);
    const down: number[][] = g.q.map(() => []);
    for (const [advisor, student] of g.e) {
      down[advisor].push(student);
      up[student].push(advisor);
    }
    return { q: g.q, n: g.n, b: g.b, idx: new Map(g.q.map((q, i) => [q, i])), up, down };
  });
  promise.catch(() => (promise = null));
  return promise;
}

function bfs(n: number, start: number, next: (u: number) => Iterable<number>, stop?: number) {
  const dist = new Int32Array(n).fill(-1);
  const prev = new Int32Array(n).fill(-1);
  dist[start] = 0;
  const queue = [start];
  for (let i = 0; i < queue.length; i++) {
    const u = queue[i];
    if (u === stop) break;
    for (const v of next(u)) {
      if (dist[v] === -1) {
        dist[v] = dist[u] + 1;
        prev[v] = u;
        queue.push(v);
      }
    }
  }
  return { dist, prev, order: queue };
}

function walk(prev: Int32Array, from: number): number[] {
  const path = [from];
  while (prev[path[path.length - 1]] !== -1) path.push(prev[path[path.length - 1]]);
  return path;
}

/** Shortest chain of advisor–student links in either direction, or null if the two are not connected. */
export function shortestChain(g: Lineage, a: number, b: number): number[] | null {
  const { dist, prev } = bfs(g.q.length, a, function* (u) { yield* g.up[u]; yield* g.down[u]; }, b);
  return dist[b] === -1 ? null : walk(prev, b).reverse();
}

export interface SharedAncestor {
  /** ancestor first, then each generation down to the person (who is last) */
  toA: number[];
  toB: number[];
}

/** The common academic ancestor with the fewest generations to the two people combined.
 *  If one is an ancestor of the other, that person is the answer and their own branch has length 1. */
export function sharedAncestor(g: Lineage, a: number, b: number): SharedAncestor | null {
  const A = bfs(g.q.length, a, (u) => g.up[u]);
  const B = bfs(g.q.length, b, (u) => g.up[u]);
  let best = -1;
  const better = (x: number, y: number) => {
    const sx = A.dist[x] + B.dist[x], sy = A.dist[y] + B.dist[y];
    if (sx !== sy) return sx < sy;
    const mx = Math.max(A.dist[x], B.dist[x]), my = Math.max(A.dist[y], B.dist[y]);
    if (mx !== my) return mx < my; // prefer the more balanced split
    return x < y; // deterministic
  };
  for (const x of A.order) if (B.dist[x] !== -1 && (best === -1 || better(x, best))) best = x;
  return best === -1 ? null : { toA: walk(A.prev, best), toB: walk(B.prev, best) };
}

/** True when u is recorded as an advisor of v. */
export const advised = (g: Lineage, u: number, v: number) => g.down[u].includes(v);
