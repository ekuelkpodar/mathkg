"""Graph construction + node metrics shared by the analyses, the ML step and the web export."""

from __future__ import annotations

import logging
import pickle
from dataclasses import dataclass
from functools import cached_property

import networkx as nx
import numpy as np
import pandas as pd

from .config import load_config

log = logging.getLogger(__name__)

KG_RELS = ("advised", "employer", "educated_at", "field_of_work", "award")


@dataclass
class Tables:
    people: pd.DataFrame
    edges: pd.DataFrame
    places: pd.DataFrame
    institutions: pd.DataFrame
    fields: pd.DataFrame
    awards: pd.DataFrame
    entities: pd.DataFrame
    eponyms: pd.DataFrame

    @classmethod
    def load(cls) -> Tables:
        d = load_config().processed
        return cls(**{n: pd.read_parquet(d / f"{n}.parquet") for n in cls.__annotations__})

    @cached_property
    def label(self) -> dict[str, str]:
        m = dict(zip(self.entities.qid, self.entities.label, strict=True))
        m.update(zip(self.people.qid, self.people.name, strict=True))
        return m

    @cached_property
    def roster(self) -> set[str]:
        return set(self.people.loc[self.people.in_set, "qid"])

    def rel(self, rel: str) -> pd.DataFrame:
        return self.edges[self.edges.rel == rel]


# ------------------------------------------------------------------------- advisor DAG
def advisor_graph(t: Tables, include_mentors: bool = False) -> nx.DiGraph:
    """Directed advisor -> student graph over every person in the lineage components."""
    rels = ["advised", "mentored"] if include_mentors else ["advised"]
    e = t.edges[t.edges.rel.isin(rels)]
    g = nx.DiGraph()
    g.add_edges_from(zip(e.src, e.dst, strict=True))
    return g


def break_cycles(g: nx.DiGraph) -> tuple[nx.DiGraph, list[tuple[str, str]]]:
    """Return a DAG copy. For each cycle, drop the edge whose advisor is born latest relative
    to the student (the most implausible direction); without dates, drop an arbitrary edge.

    Cycles can only live inside strongly connected components, which are tiny here, so we
    search those instead of the whole graph."""
    g = g.copy()
    born = nx.get_node_attributes(g, "birth_year")
    removed = []

    def implaus(edge):
        ba, bs = born.get(edge[0]), born.get(edge[1])
        return (ba - bs) if (ba is not None and bs is not None) else -1e9

    stack = [c for c in nx.strongly_connected_components(g) if len(c) > 1]
    while stack:
        comp = stack.pop()
        sub = g.subgraph(comp)
        try:
            cyc = nx.find_cycle(sub)
        except nx.NetworkXNoCycle:
            continue
        u, v = max(cyc, key=implaus)[:2]
        g.remove_edge(u, v)
        removed.append((u, v))
        stack += [c for c in nx.strongly_connected_components(g.subgraph(comp)) if len(c) > 1]
    return g, removed


def descendant_counts(dag: nx.DiGraph, nodes: set[str] | None = None, words: int = 16) -> pd.Series:
    """Exact number of (transitive) academic descendants for each of ``nodes`` (default: all).

    Bit-parallel reachability: each pass tracks ``64 * words`` source nodes as bits in a
    (n_nodes x words) uint64 matrix and pushes them down the DAG one generation at a time
    (an edge always goes to a strictly later generation). Memory is ~n_nodes * words * 8 B,
    so ~40 MB here, instead of the ~10 GB a per-node bitset would need."""
    order = list(nx.topological_sort(dag))
    idx = {n: i for i, n in enumerate(order)}
    gen = generations(dag)
    src = np.fromiter((idx[u] for u, _ in dag.edges), dtype=np.int64, count=dag.number_of_edges())
    dst = np.fromiter((idx[v] for _, v in dag.edges), dtype=np.int64, count=dag.number_of_edges())
    level = gen.reindex(order).to_numpy()[src]
    by_level = (
        [np.flatnonzero(level == lv) for lv in range(int(level.max()) + 1)] if len(level) else []
    )
    targets = [n for n in (set(dag) if nodes is None else nodes & set(dag)) if dag.out_degree(n)]
    out = {n: 0 for n in (set(dag) if nodes is None else nodes & set(dag))}
    per_pass = 64 * words
    for start in range(0, len(targets), per_pass):
        chunk = targets[start : start + per_pass]
        reach = np.zeros((len(order), words), dtype=np.uint64)
        for k, n in enumerate(chunk):
            reach[idx[n], k // 64] |= np.uint64(1) << np.uint64(k % 64)
        for e in by_level:
            if len(e):
                np.bitwise_or.at(reach, dst[e], reach[src[e]])
        for k, n in enumerate(chunk):
            w, b = divmod(k, 64)
            out[n] = int(((reach[:, w] >> np.uint64(b)) & np.uint64(1)).sum()) - 1  # minus self
        log.info("descendants: %d/%d", min(start + per_pass, len(targets)), len(targets))
    return pd.Series(out, name="descendants")


def generations(dag: nx.DiGraph) -> pd.Series:
    """Generation number = length of the longest advisor chain above each node (roots = 0)."""
    gen: dict[str, int] = {}
    for node in nx.topological_sort(dag):
        preds = list(dag.predecessors(node))
        gen[node] = 1 + max(gen[p] for p in preds) if preds else 0
    return pd.Series(gen, name="generation")


def ancestors_of(dag: nx.DiGraph, node: str) -> set[str]:
    return nx.ancestors(dag, node) if node in dag else set()


# ------------------------------------------------------------------ institution graph
def person_institution(t: Tables, rels=("employer", "educated_at")) -> pd.DataFrame:
    e = t.edges[t.edges.rel.isin(rels) & t.edges.src.isin(t.roster)]
    return e[e.dst.isin(set(t.institutions.qid))][["src", "dst", "rel", "start", "end"]]


def institution_projection(pi: pd.DataFrame, min_shared: int = 2) -> nx.Graph:
    """Institutions linked by people who passed through both (weight = #shared people)."""
    from itertools import combinations

    w: dict[tuple[str, str], int] = {}
    for _, insts in pi.groupby("src").dst:
        for a, b in combinations(sorted(set(insts)), 2):
            w[(a, b)] = w.get((a, b), 0) + 1
    g = nx.Graph()
    g.add_weighted_edges_from((a, b, c) for (a, b), c in w.items() if c >= min_shared)
    return g


# ----------------------------------------------------------------------- combined KG
def knowledge_graph(t: Tables) -> nx.Graph:
    """Undirected heterogeneous graph: people, institutions, fields, awards."""
    e = t.edges[t.edges.rel.isin(KG_RELS)]
    people = set(t.people.qid)
    e = e[e.src.isin(people)]
    g = nx.Graph()
    for rel, grp in e.groupby("rel"):
        g.add_edges_from(zip(grp.src, grp.dst, strict=True), rel=rel)
    kind = {q: "person" for q in people}
    kind.update({q: "institution" for q in t.institutions.qid})
    kind.update({q: "field" for q in t.fields.qid})
    kind.update({q: "award" for q in t.awards.qid})
    nx.set_node_attributes(g, {n: kind.get(n, "other") for n in g}, "kind")
    return g


# ----------------------------------------------------------------------- metrics
def node_metrics(t: Tables) -> pd.DataFrame:
    adv = advisor_graph(t)
    nx.set_node_attributes(
        adv, t.people.set_index("qid").birth_year.dropna().astype(int).to_dict(), "birth_year"
    )
    dag, removed = break_cycles(adv)
    log.info(
        "advisor graph: %d nodes, %d edges; %d cycle edges removed",
        adv.number_of_nodes(),
        adv.number_of_edges(),
        len(removed),
    )
    desc = descendant_counts(dag, set(t.people.qid))
    gen = generations(dag)
    students = pd.Series(dict(dag.out_degree()), name="n_students")
    advisors = pd.Series(dict(dag.in_degree()), name="n_advisors")
    pr_adv = pd.Series(nx.pagerank(dag.reverse(copy=False)), name="pagerank_lineage")

    kg = knowledge_graph(t)
    person_nodes = [n for n, k in kg.nodes(data="kind") if k == "person"]
    log.info("KG: %d nodes, %d edges", kg.number_of_nodes(), kg.number_of_edges())
    pr_kg = pd.Series(nx.pagerank(kg), name="pagerank_kg")
    # betweenness on the person-person projection would be quadratic; approximate on KG
    bt = pd.Series(
        nx.betweenness_centrality(kg, k=min(2000, len(kg)), seed=7), name="betweenness_kg"
    )
    deg = pd.Series(dict(kg.degree(person_nodes)), name="degree_kg")

    m = pd.concat([desc, gen, students, advisors, pr_adv, pr_kg, bt, deg], axis=1)
    m.index.name = "qid"
    m = m.reindex(t.people.qid)
    for c in ("descendants", "n_students", "n_advisors", "degree_kg"):
        m[c] = m[c].fillna(0).astype(int)
    m["in_lineage_graph"] = m.index.isin(dag.nodes)
    pd.DataFrame(removed, columns=["src", "dst"]).to_parquet(
        load_config().processed / "cycle_edges_removed.parquet"
    )
    with open(load_config().processed / "graphs.pkl", "wb") as f:
        pickle.dump({"advisor_dag": dag, "kg": kg}, f)
    return m.reset_index()


def load_graphs() -> dict[str, nx.Graph]:
    with open(load_config().processed / "graphs.pkl", "rb") as f:
        return pickle.load(f)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t = Tables.load()
    m = node_metrics(t)
    m.to_parquet(load_config().processed / "node_metrics.parquet", index=False)
    top = m.merge(t.people[["qid", "display_name"]], on="qid").nlargest(10, "descendants")
    print(top[["display_name", "descendants", "n_students", "generation"]].to_string(index=False))
    _ = np  # numpy re-exported for notebooks


if __name__ == "__main__":
    main()
