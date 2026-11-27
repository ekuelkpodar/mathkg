"""Enrich the roster from Wikidata and write tidy Parquet tables.

Pipeline
--------
1. Person entities for the roster (wbgetentities, 50/request, cached in SQLite).
2. The *global* doctoral-advisor graph (P184/P185, plus P1066/P802 'student of') via paged
   SPARQL. Lineages pass through non-mathematicians (Leibniz's line runs through
   philosophers), so we keep every advisor edge in any connected component that touches
   the roster, and fetch those people too.
3. Second hop: labels, coordinates and countries for places, institutions, fields,
   awards, works; a third hop for institutions that only have a 'located in' (P131/P159).
4. Things named after a mathematician (reverse P138) via SPARQL.

Outputs (data/processed/): people, places, institutions, fields, awards, entities, edges.
Dates are stored as an integer year plus a Wikidata precision code.
"""

from __future__ import annotations

import logging
from collections import defaultdict

import networkx as nx
import pandas as pd

from . import sparql
from .config import load_config
from .http import CachedClient
from .sparql_queries import ADVISOR_EDGES, NAMED_AFTER
from .wikidata import EntityStore

log = logging.getLogger(__name__)

# property -> (relation name, direction). 'out' means person -> value.
PERSON_RELS = {
    "P19": "born_in",
    "P20": "died_in",
    "P27": "citizen_of",
    "P101": "field_of_work",
    "P108": "employer",
    "P69": "educated_at",
    "P166": "award",
    "P800": "notable_work",
    "P737": "influenced_by",
    "P106": "occupation",
}
ADVISOR_REL = {"P184": "advised", "P185": "advised", "P1066": "mentored", "P802": "mentored"}
HUMAN = "Q5"


def first(claims: dict, prop: str):
    vals = claims.get(prop)
    return vals[0] if vals else None


def year_of(stmt) -> tuple[int | None, int | None]:
    if not stmt or not isinstance(stmt.get("v"), dict):
        return None, None
    return stmt["v"]["y"], stmt["v"]["p"]


def qual_year(stmt: dict, prop: str) -> int | None:
    q = stmt.get("q", {}).get(prop)
    return q["y"] if isinstance(q, dict) else None


# ----------------------------------------------------------------------------- steps
def global_advisor_edges(client: CachedClient) -> pd.DataFrame:
    cfg = load_config()
    rows = sparql.run_paged(client, ADVISOR_EDGES, cfg["wikidata"]["qid_pages"])
    df = pd.DataFrame(rows, columns=["student", "advisor", "prop"])
    df = df[df.student.str.match(r"^Q\d+$") & df.advisor.str.match(r"^Q\d+$")]
    log.info("global advisor/mentor statements: %d", len(df))
    return df


def lineage_nodes(adv: pd.DataFrame, roster: set[str]) -> tuple[set[str], set[str]]:
    """Return (graph_nodes, detail_nodes).

    graph_nodes:  everyone in a doctoral (P184/P185) component touching the roster; kept as
                  edges so descendant counts are exact across all of Wikidata.
    detail_nodes: roster + all their ancestors (doctoral and 'student of' links) + direct
                  advisors/students. These get full entity fetches (names, dates, places).
    """
    doc = adv[adv.prop.isin(["P184", "P185"])]
    g = nx.Graph()
    g.add_edges_from(zip(doc.advisor, doc.student, strict=True))
    graph_nodes: set[str] = set()
    for comp in nx.connected_components(g):
        if comp & roster:
            graph_nodes |= comp
    up = nx.DiGraph()
    up.add_edges_from(zip(adv.student, adv.advisor, strict=True))  # student -> advisor
    detail = set(roster)
    frontier = [q for q in roster if q in up]
    while frontier:  # upward closure: ancestors of every roster person
        nxt = []
        for q in frontier:
            for a in up.successors(q):
                if a not in detail:
                    detail.add(a)
                    nxt.append(a)
        frontier = nxt
    near = adv.student.isin(roster) | adv.advisor.isin(roster)
    detail |= set(adv[near].student) | set(adv[near].advisor)
    return graph_nodes | detail, detail


def named_after(client: CachedClient) -> pd.DataFrame:
    cfg = load_config()
    occ = cfg["wikidata"]["occupation"]
    rows = sparql.run_paged(client, NAMED_AFTER, cfg["wikidata"]["qid_pages"], occ=occ)
    df = pd.DataFrame(rows, columns=["thing", "person", "label"]).drop_duplicates(
        ["thing", "person"]
    )
    return df[df.thing.str.match(r"^Q\d+$")]


# ----------------------------------------------------------------------------- tables
def build_people(store: EntityStore, qids: set[str], roster: pd.DataFrame) -> pd.DataFrame:
    meta = roster.set_index("qid")
    red = store.redirects()
    rows = []
    for q in sorted(qids, key=lambda x: int(x[1:])):
        e = store.get(red.get(q, q))
        if not e or e.get("missing"):
            continue
        c = e["claims"]
        by, bp = year_of(first(c, "P569"))
        dy, dp = year_of(first(c, "P570"))
        m = meta.loc[q] if q in meta.index else None
        name = e.get("label") or (m["seed_name"] if m is not None else None)
        rows.append(
            {
                "qid": e["id"],
                "name": name,
                "label_missing": e.get("label") is None,
                "description": e.get("description"),
                "wikipedia_title": e.get("enwiki")
                or (m["wikipedia_title"] if m is not None else None),
                "in_set": m is not None,
                "in_seed": bool(m["in_seed"]) if m is not None else False,
                "in_full": bool(m["in_full"]) if m is not None else False,
                "is_human": any(s["v"] == HUMAN for s in c.get("P31", [])),
                "gender_qid": (first(c, "P21") or {}).get("v"),
                "birth_year": by,
                "birth_precision": bp,
                "death_year": dy,
                "death_precision": dp,
                "birthplace_qid": (first(c, "P19") or {}).get("v"),
                "deathplace_qid": (first(c, "P20") or {}).get("v"),
                "citizenship_qid": (first(c, "P27") or {}).get("v"),
                "image": (first(c, "P18") or {}).get("v"),
            }
        )
    # redirected QIDs resolve to the same entity: keep one row per real QID
    df = pd.DataFrame(rows).drop_duplicates("qid")
    df["wikipedia_url"] = "https://en.wikipedia.org/wiki/" + df["wikipedia_title"].str.replace(
        " ", "_"
    )
    for col in ("birth_year", "birth_precision", "death_year", "death_precision"):
        df[col] = df[col].astype("Int64")
    return df


def build_edges(store: EntityStore, people: set[str], adv: pd.DataFrame, eponyms: pd.DataFrame):
    rows = []
    for e in store.iter(sorted(people)):
        c = e["claims"]
        for prop, rel in PERSON_RELS.items():
            for s in c.get(prop, []):
                if not isinstance(s["v"], str):
                    continue
                start = qual_year(s, "P580") or qual_year(s, "P585")
                rows.append((e["id"], s["v"], rel, start, qual_year(s, "P582"), prop))
    # advisor edges (already restricted to the lineage graph): src = advisor, dst = student
    for r in adv.itertuples(index=False):
        rows.append((r.advisor, r.student, ADVISOR_REL[r.prop], None, None, r.prop))
    for r in eponyms.itertuples(index=False):
        rows.append((r.thing, r.person, "named_after", None, None, "P138"))
    edges = pd.DataFrame(rows, columns=["src", "dst", "rel", "start", "end", "prop"])
    edges["start"] = edges["start"].astype("Int64")
    edges["end"] = edges["end"].astype("Int64")
    return edges


def dedupe_edges(edges: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Collapse statements that describe the same edge (e.g. P184 on the student and P185 on
    the advisor). Keeps the earliest start / latest end and records all source properties."""
    key = ["src", "dst", "rel"]
    n_dup = int(edges.duplicated(key).sum())
    agg = edges.groupby(key, as_index=False, sort=False).agg(
        start=("start", "min"),
        end=("end", "max"),
        prop=("prop", lambda s: "|".join(sorted(set(s)))),
    )
    return agg, n_dup


def place_table(store: EntityStore, qids: set[str]) -> pd.DataFrame:
    rows = []
    for e in store.iter(sorted(qids)):
        if e.get("missing"):
            continue
        c = e.get("claims", {})
        coord = (first(c, "P625") or {}).get("v")
        src = "self" if coord else None
        if not coord:
            for p in ("P131", "P159"):
                parent = (first(c, p) or {}).get("v")
                pe = store.get(parent) if parent else None
                pc = (first(pe.get("claims", {}), "P625") or {}).get("v") if pe else None
                if pc:
                    coord, src = pc, p
                    break
        rows.append(
            {
                "qid": e["id"],
                "label": e.get("label"),
                "description": e.get("description"),
                "lat": coord[0] if coord else None,
                "lon": coord[1] if coord else None,
                "coord_source": src,
                "country_qid": (first(c, "P17") or {}).get("v"),
                "instance_of": (first(c, "P31") or {}).get("v"),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    out = cfg.processed
    client = CachedClient()
    store = EntityStore(client=client)
    roster = pd.read_parquet(out / "roster.parquet")
    roster_q = set(roster.qid)

    log.info("1/5 roster people")
    store.ensure(roster_q, "person")

    log.info("2/5 advisor graph")
    adv = global_advisor_edges(client)
    red = store.redirects()
    adv["student"] = adv.student.map(lambda q: red.get(q, q))
    adv["advisor"] = adv.advisor.map(lambda q: red.get(q, q))
    graph_nodes, lineage = lineage_nodes(adv, roster_q)
    log.info(
        "lineage graph: %d people; %d get details (%d outside roster)",
        len(graph_nodes),
        len(lineage),
        len(lineage - roster_q),
    )
    store.ensure(lineage, "person")
    people_q = roster_q | lineage

    log.info("3/5 named-after")
    eps = named_after(client)
    store.ensure(set(eps.thing), "place")  # P31 tells us what kind of thing it is

    log.info("4/5 second hop")
    edges = build_edges(
        store, people_q, adv[adv.student.isin(graph_nodes) | adv.advisor.isin(graph_nodes)], eps
    )
    targets: dict[str, set[str]] = defaultdict(set)
    for rel, grp in edges.groupby("rel"):
        targets[rel] = set(grp.dst)
    geo = targets["born_in"] | targets["died_in"] | targets["employer"] | targets["educated_at"]
    store.ensure(geo, "place")
    labels_only = (
        targets["citizen_of"]
        | targets["field_of_work"]
        | targets["award"]
        | targets["notable_work"]
        | targets["occupation"]
        | targets["influenced_by"]
    )
    store.ensure(labels_only, "label")
    # third hop: parents of coordinate-less places; countries of all places; thing types
    parents, countries, types = set(), set(), set()
    for e in store.iter(sorted(geo | set(eps.thing))):
        c = e.get("claims", {})
        if "P625" not in c:
            parents |= {s["v"] for p in ("P131", "P159") for s in c.get(p, [])[:1]}
        countries |= {s["v"] for s in c.get("P17", [])[:1]}
        types |= {s["v"] for s in c.get("P31", [])[:1]}
    store.ensure(parents, "place")
    people_gender = {
        e["claims"]["P21"][0]["v"] for e in store.iter(sorted(people_q)) if "P21" in e["claims"]
    }
    store.ensure(countries | types | people_gender, "label")

    log.info("5/5 tables")
    edges = edges.assign(
        src=edges.src.map(lambda q: red.get(q, q)), dst=edges.dst.map(lambda q: red.get(q, q))
    )
    edges, n_dup = dedupe_edges(edges)
    people = build_people(store, people_q, roster)
    places = place_table(store, targets["born_in"] | targets["died_in"])
    insts = place_table(store, targets["employer"] | targets["educated_at"])
    lab = pd.DataFrame(
        [
            {"qid": e["id"], "label": e.get("label"), "description": e.get("description")}
            for e in store.iter()
            if not e.get("missing")
        ]
    )
    lab_map = dict(zip(lab.qid, lab.label, strict=True))
    for t in (places, insts):
        t["country"] = t.country_qid.map(lab_map)
    people["gender"] = people.gender_qid.map(lab_map)
    fields = lab[lab.qid.isin(targets["field_of_work"])][["qid", "label"]]
    awards = lab[lab.qid.isin(targets["award"])][["qid", "label"]]
    eps_out = eps.rename(columns={"thing": "qid", "person": "person_qid"})
    things = place_table(store, set(eps.thing))[["qid", "instance_of"]]
    eps_out = eps_out.merge(things, on="qid", how="left")
    eps_out["instance_label"] = eps_out.instance_of.map(lab_map)

    for name, df in {
        "people": people,
        "places": places,
        "institutions": insts,
        "fields": fields,
        "awards": awards,
        "entities": lab,
        "edges": edges,
        "eponyms": eps_out,
    }.items():
        df.to_parquet(out / f"{name}.parquet", index=False)
        log.info("wrote %-12s %8d rows", name, len(df))
    (out / "_enrich_stats.json").write_text(
        pd.Series(
            {
                "duplicate_edge_statements": n_dup,
                "lineage_people": len(lineage),
                "lineage_graph_nodes": len(graph_nodes),
                "lineage_outside_roster": len(lineage - roster_q),
                "redirects": len(red),
            }
        ).to_json()
    )


if __name__ == "__main__":
    main()
