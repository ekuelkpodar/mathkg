"""Export per-view JSON for the static explorer (web/public/data/).

Files are loaded lazily, one per view, so the first page stays small:

  summary.json           headline numbers (landing page)
  search.json            fuzzy-search index: roster + notable ancestors
  people/<k>.json        person cards, sharded by int(QID) % 256
  lineage-graph.json     compact doctoral graph for 'path between two people'
  network.json           person network with precomputed ForceAtlas2 layout + attributes
  map.json               birthplaces and birthplace -> employer arcs
  fame.json              fame vs influence scatter points
  findings/*.json        written by the analysis step
"""

from __future__ import annotations

import json
import logging
import shutil
from collections import defaultdict
from functools import cached_property

import networkx as nx
import numpy as np
import pandas as pd

from .analysis.common import PATRIARCHS, Context
from .analysis.fame import scores as fame_scores
from .analysis.migration import career_moves
from .config import load_config

log = logging.getLogger(__name__)
N_SHARDS = 256
MAJOR_PRIZES = {"Q28835": "fields", "Q188184": "abel", "Q915604": "wolf"}


def _clean(o):
    """Recursively replace non-finite floats (NaN, inf) with None: JSON has no NaN."""
    if isinstance(o, float):
        return o if np.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    return o


def dump(path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    s = json.dumps(
        _clean(obj), ensure_ascii=False, separators=(",", ":"), default=_default, allow_nan=False
    )
    path.write_text(s)
    return len(s)


def _default(o):
    if isinstance(o, np.integer | np.int64):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else round(float(o), 5)
    if o is pd.NA:
        return None
    raise TypeError(type(o))


def nn(v):
    """pandas NA/NaN -> None; numpy scalars -> python."""
    if v is None or (not isinstance(v, str | list | dict) and pd.isna(v)):
        return None
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def shard_of(qid: str) -> int:
    return int(qid[1:]) % N_SHARDS


def packed_layout(g: nx.Graph, seed: int = 7) -> dict[str, tuple[float, float]]:
    """Fast layout for a forest-like graph: spring-layout each connected component on its own,
    scale it by sqrt(size), then pack components on a sunflower spiral, largest in the centre.
    (networkx's ForceAtlas2 is O(n^2) in pure Python: hours for ~7k nodes.)"""
    comps = sorted(nx.connected_components(g), key=len, reverse=True)
    pos: dict[str, tuple[float, float]] = {}
    golden = np.pi * (3 - np.sqrt(5))
    r_acc = 0.0
    for i, comp in enumerate(comps):
        sub = g.subgraph(comp)
        n = len(comp)
        if n <= 2:
            local = {v: np.array([j * 0.5, 0.0]) for j, v in enumerate(comp)}
        else:
            local = nx.spring_layout(
                sub, k=1.6 / np.sqrt(n), iterations=150 if n < 2000 else 60, seed=seed
            )
        arr = np.array(list(local.values()))
        arr -= arr.mean(0)
        radius = np.sqrt(n) * 1.2
        span = np.abs(arr).max() or 1.0
        arr = arr / span * radius
        if i == 0:
            cx = cy = 0.0
            r_acc = radius
        else:
            r_acc += radius * 0.35
            ang = i * golden
            dist = r_acc + radius
            cx, cy = dist * np.cos(ang), dist * np.sin(ang)
        for v, (x, y) in zip(local, arr, strict=True):
            pos[v] = (float(x + cx), float(y + cy))
    return pos


class Exporter:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.t = ctx.t
        self.out = load_config().web_data
        self.p = ctx.people.set_index("qid")
        self.dag = ctx.graphs["advisor_dag"]
        self.lab = self.t.label
        self.sizes: dict[str, int] = {}

    # ------------------------------------------------------------- helpers
    def name(self, q: str) -> str:
        if q in self.p.index and isinstance(self.p.at[q, "display_name"], str):
            return self.p.at[q, "display_name"]
        label = self.lab.get(q)
        return label if isinstance(label, str) else q  # labels can be NaN for unlabeled items

    @cached_property
    def displayable(self) -> set[str]:
        """People who get a card: roster + everyone we fetched details for."""
        return set(self.p.index[self.p.name.notna()])

    def notable(self) -> set[str]:
        roster = self.t.roster
        m = self.ctx.metrics.set_index("qid")
        anc = set(m.index[(m.descendants >= 10)]) & self.displayable
        return roster | anc

    # ------------------------------------------------------------- views
    def summary(self) -> None:
        f = json.loads((load_config().path("reports") / "findings.json").read_text())
        self.sizes["summary.json"] = dump(
            self.out / "summary.json",
            {
                "counts": {
                    "roster": len(self.t.roster),
                    "seed": int(self.p.in_seed.sum()),
                    "lineage_people": self.dag.number_of_nodes(),
                    "lineage_links": self.dag.number_of_edges(),
                    "institutions": int(self.t.institutions.shape[0]),
                    "edges": int(self.t.edges.shape[0]),
                },
                "findings": f,
            },
        )

    def search(self) -> None:
        keep = sorted(self.notable(), key=lambda q: int(q[1:]))
        rows = []
        for q in keep:
            r = self.p.loc[q]
            desc = r.description if isinstance(r.description, str) else ""
            rows.append(
                [
                    q,
                    r["name"] if isinstance(r["name"], str) else q,
                    nn(r.birth_year),
                    nn(r.death_year),
                    desc[:80],
                    int(r.pageviews) if pd.notna(r.pageviews) else 0,
                    int(bool(r.in_set)),
                ]
            )
        self.sizes["search.json"] = dump(self.out / "search.json", rows)

    def people_shards(self) -> None:
        t = self.t
        e = t.edges
        by_rel = {rel: g for rel, g in e[e.src.isin(self.displayable)].groupby("rel")}

        def grouped(rel):
            g = by_rel.get(rel)
            return g.groupby("src") if g is not None else None

        emp, edu, fld, awd, wrk = (
            grouped(r)
            for r in ("employer", "educated_at", "field_of_work", "award", "notable_work")
        )
        places = t.places.set_index("qid")
        eps = t.eponyms.groupby("person_qid")
        pv_path = load_config().processed / "pageviews.parquet"
        pv = (
            pd.read_parquet(pv_path)
            if pv_path.exists()
            else pd.DataFrame(columns=["wikipedia_title", "month", "views"])
        )
        months = sorted(pv.month.unique())
        pvw = pv.pivot_table(index="wikipedia_title", columns="month", values="views", fill_value=0)
        sim = pd.read_parquet(load_config().processed / "similar.parquet").groupby("qid")
        fpred = pd.read_parquet(load_config().processed / "field_predictions.parquet").set_index(
            "qid"
        )
        m = self.ctx.metrics.set_index("qid")
        # one BFS parent tree per patriarch; chains are read back from it (O(depth) each)
        pat_parent = {
            name: dict(nx.bfs_predecessors(self.dag, q)) if q in self.dag else {}
            for q, name in PATRIARCHS.items()
        }

        def chain(root: str, parent: dict[str, str], q: str) -> list[str]:
            path = [q]
            while path[-1] != root:
                path.append(parent[path[-1]])
            return path[::-1]

        def items(gb, q, with_years=False):
            if gb is None or q not in gb.groups:
                return []
            d = gb.get_group(q)
            if with_years:
                return [
                    [x, self.name(x), nn(s), nn(en)]
                    for x, s, en in zip(d.dst, d.start, d.end, strict=True)
                ]
            return [[x, self.name(x)] for x in d.dst]

        def place(q):
            if not isinstance(q, str) or q not in places.index:
                return None
            r = places.loc[q]
            return [q, r.label, nn(r.lat), nn(r.lon), r.country]

        shards: dict[int, dict] = defaultdict(dict)
        for q in sorted(self.displayable):
            r = self.p.loc[q]
            adv = sorted(self.dag.predecessors(q)) if q in self.dag else []
            stu = (
                sorted(
                    self.dag.successors(q), key=lambda s: -float(self.p.pageviews.get(s, 0) or 0)
                )
                if q in self.dag
                else []
            )
            rec = {
                "q": q,
                "n": r.display_name,
                "name": nn(r["name"]),
                "d": r.description if isinstance(r.description, str) else None,
                "b": nn(r.birth_year),
                "bp": nn(r.birth_precision),
                "dd": nn(r.death_year),
                "dp": nn(r.death_precision),
                "born": place(r.birthplace_qid),
                "died": place(r.deathplace_qid),
                "g": self.lab.get(r.gender_qid) if isinstance(r.gender_qid, str) else None,
                "cit": self.lab.get(r.citizenship_qid)
                if isinstance(r.citizenship_qid, str)
                else None,
                "img": r.image if isinstance(r.image, str) else None,
                "wp": r.wikipedia_title if isinstance(r.wikipedia_title, str) else None,
                "set": bool(r.in_set),
                "adv": [[a, self.name(a)] for a in adv],
                "stu": [[s, self.name(s)] for s in stu[:200]],
                "nstu": len(stu),
                "emp": items(emp, q, True),
                "edu": items(edu, q, True),
                "fields": items(fld, q),
                "awards": items(awd, q, True),
                "works": items(wrk, q)[:10],
            }
            if q in eps.groups:
                g = eps.get_group(q)
                rec["named"] = [len(g), g.label.dropna().head(10).tolist()]
            if q in m.index:
                mr = m.loc[q]
                rec["m"] = {
                    "desc": int(mr.descendants),
                    "gen": nn(mr.generation),
                    "pr": round(float(mr.pagerank_kg), 8) if pd.notna(mr.pagerank_kg) else None,
                    "bt": round(float(mr.betweenness_kg), 6)
                    if pd.notna(mr.betweenness_kg)
                    else None,
                }
            if isinstance(r.wikipedia_title, str) and r.wikipedia_title in pvw.index:
                rec["pv"] = [months, pvw.loc[r.wikipedia_title].astype(int).tolist()]
            if q in sim.groups:
                s = sim.get_group(q)
                rec["sim"] = [
                    [x, self.name(x), round(float(c), 3)]
                    for x, c in zip(s.similar_qid, s.cosine, strict=True)
                ]
            if q in fpred.index:
                rec["pf"] = [fpred.at[q, "predicted_field"], float(fpred.at[q, "probability"])]
            chains = {}
            for pq, pname in PATRIARCHS.items():
                if r.in_set and q in pat_parent[pname]:  # roster only: chains are ~half the bytes
                    chains[pname] = [[x, self.name(x)] for x in chain(pq, pat_parent[pname], q)]
            if chains:
                rec["chains"] = chains
            shards[shard_of(q)][q] = rec
        d = self.out / "people"
        shutil.rmtree(d, ignore_errors=True)
        total = 0
        for k, recs in shards.items():
            total += dump(d / f"{k}.json", recs)
        self.sizes["people/*.json (total)"] = total
        self.sizes["people/<shard> (avg)"] = total // max(1, len(shards))

    def lineage_graph(self) -> None:
        nodes = [q for q in self.dag if q in self.displayable]
        idx = {q: i for i, q in enumerate(nodes)}
        edges = [[idx[u], idx[v]] for u, v in self.dag.edges if u in idx and v in idx]
        names = [n if isinstance(n := self.p.at[q, "name"], str) else q for q in nodes]
        births = [nn(self.p.at[q, "birth_year"]) for q in nodes]
        self.sizes["lineage-graph.json"] = dump(
            self.out / "lineage-graph.json", {"q": nodes, "n": names, "b": births, "e": edges}
        )

    def network(self) -> None:
        t = self.t
        roster = t.roster
        e = t.edges[t.edges.rel.isin(["advised", "mentored"])]
        e = e[e.src.isin(roster) & e.dst.isin(roster)]
        g = nx.Graph()
        g.add_edges_from(zip(e.src, e.dst, strict=True))
        g = g.subgraph([n for c in nx.connected_components(g) if len(c) >= 3 for n in c]).copy()
        log.info("network: %d nodes %d edges", g.number_of_nodes(), g.number_of_edges())
        comms = sorted(nx.community.louvain_communities(g, seed=7), key=len, reverse=True)
        comm_of = {n: i for i, c in enumerate(comms) for n in c}
        pos = packed_layout(g)
        top_fields = t.rel("field_of_work").dst.value_counts().head(12).index.tolist()
        ffirst = (
            t.rel("field_of_work")[t.rel("field_of_work").dst.isin(top_fields)]
            .assign(r=lambda d: d.dst.map({q: i for i, q in enumerate(top_fields)}))
            .sort_values("r")
            .drop_duplicates("src")
            .set_index("src")
            .dst
        )
        aw = t.rel("award")
        prize_q = MAJOR_PRIZES
        prizes = (
            aw[aw.dst.isin(prize_q)]
            .assign(p=lambda d: d.dst.map(prize_q))
            .groupby("src")
            .p.apply(lambda s: sorted(set(s)))
        )
        n_awards = aw.groupby("src").size()
        m = self.ctx.metrics.set_index("qid")
        countries = self.p.citizenship_qid.map(self.lab)
        top_countries = countries.reindex(list(g)).value_counts().head(15).index.tolist()
        nodes = []
        for n in g.nodes:
            r = self.p.loc[n]
            by = nn(r.birth_year)
            c = countries.get(n)
            nodes.append(
                [
                    n,
                    r["name"] if isinstance(r["name"], str) else n,
                    round(float(pos[n][0]), 2),
                    round(float(pos[n][1]), 2),
                    comm_of[n],
                    round(float(np.nan_to_num(m.at[n, "pagerank_kg"])) * 1e5, 2)
                    if n in m.index
                    else 0,
                    by,
                    top_fields.index(ffirst[n]) if n in ffirst.index else -1,
                    top_countries.index(c) if c in top_countries else -1,
                    {"Q6581072": "f", "Q6581097": "m"}.get(r.gender_qid, "?"),
                    int(n_awards.get(n, 0)),
                    prizes.get(n, []),
                ]
            )
        idx = {n[0]: i for i, n in enumerate(nodes)}
        edges = [[idx[u], idx[v]] for u, v in g.edges]
        comm_labels = []
        for i, c in enumerate(comms[:20]):
            top = sorted(
                c, key=lambda q: -float(m.at[q, "pagerank_kg"] or 0) if q in m.index else 0
            )[:3]
            comm_labels.append(
                {"id": i, "size": len(c), "top": [self.p.at[q, "name"] for q in top]}
            )
        self.sizes["network.json"] = dump(
            self.out / "network.json",
            {
                "cols": [
                    "qid",
                    "name",
                    "x",
                    "y",
                    "community",
                    "size",
                    "birth",
                    "field",
                    "country",
                    "gender",
                    "awards",
                    "prizes",
                ],
                "nodes": nodes,
                "edges": edges,
                "fields": [self.lab.get(f, f) for f in top_fields],
                "countries": top_countries,
                "communities": comm_labels,
            },
        )

    def map(self) -> None:
        rp = self.ctx.roster_people
        pl = self.t.places.set_index("qid")
        b = rp[rp.birthplace_qid.isin(pl.index)].copy()
        b["lat"], b["lon"] = b.birthplace_qid.map(pl.lat), b.birthplace_qid.map(pl.lon)
        b = b.dropna(subset=["lat", "lon", "birth_year"])
        births = [
            [
                round(float(r.lon), 2),
                round(float(r.lat), 2),
                int(r.birth_year),
                r.qid,
                self.name(r.qid),
            ]
            for _, r in b.iterrows()
        ]
        mv = career_moves(self.ctx).dropna(subset=["from_lat", "to_lat", "to_lon", "from_lon"])
        mv = mv[mv.year.between(1500, 2025)].drop_duplicates(["person", "dst"])
        arcs = [
            [
                round(float(r.from_lon), 2),
                round(float(r.from_lat), 2),
                round(float(r.to_lon), 2),
                round(float(r.to_lat), 2),
                int(r.year),
                int(r.year_imputed),
                r.person,
                r.institution if isinstance(r.institution, str) else r.dst,
            ]
            for r in mv.itertuples()
        ]
        self.sizes["map.json"] = dump(self.out / "map.json", {"births": births, "arcs": arcs})

    def fame(self) -> None:
        _ = self.ctx.people  # resolves the attention source
        if self.ctx.attention_window == "none":
            log.warning("no pageviews yet; skipping fame.json")
            return
        p = fame_scores(self.ctx)
        pts = [
            [
                r.qid,
                r["name"] if isinstance(r["name"], str) else r.qid,
                round(float(r.influence), 4),
                int(r.pageviews),
                round(float(r.residual), 3),
                nn(r.birth_year),
            ]
            for _, r in p.iterrows()
        ]
        self.sizes["fame.json"] = dump(
            self.out / "fame.json",
            {"fit": list(p.attrs["fit"]), "window": self.ctx.attention_window, "points": pts},
        )

    def run(self) -> dict[str, int]:
        for step in (
            self.summary,
            self.search,
            self.lineage_graph,
            self.fame,
            self.map,
            self.network,
            self.people_shards,
        ):
            log.info("export: %s", step.__name__)
            step()
        return self.sizes


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sizes = Exporter(Context()).run()
    for k, v in sizes.items():
        print(f"{k:28s} {v / 1024:9.1f} KB")


if __name__ == "__main__":
    main()
