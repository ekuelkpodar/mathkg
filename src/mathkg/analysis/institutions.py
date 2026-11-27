"""Q3. The institution network: people project a person-institution graph onto
institution-institution links. PageRank, betweenness and Louvain communities."""

from __future__ import annotations

from collections import Counter

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

from .. import viz
from ..graph import institution_projection, person_institution
from .common import Context


def run(ctx: Context) -> dict:
    viz.setup()
    t = ctx.t
    pi = person_institution(t)
    g = institution_projection(pi, min_shared=2)
    inst = t.institutions.set_index("qid")
    people_per = pi.groupby("dst").src.nunique()

    pr = nx.pagerank(g, weight="weight")
    # betweenness uses distance = 1/weight (strong ties are short)
    for _, _, d in g.edges(data=True):
        d["dist"] = 1.0 / d["weight"]
    bt = nx.betweenness_centrality(g, weight="dist", k=min(1500, len(g)), seed=7)
    comms = nx.community.louvain_communities(g, weight="weight", resolution=1.0, seed=7)
    comms = sorted(comms, key=len, reverse=True)
    comm_of = {n: i for i, c in enumerate(comms) for n in c}

    df = pd.DataFrame(
        {
            "qid": list(g.nodes),
            "label": [inst.label.get(n) for n in g.nodes],
            "country": [inst.country.get(n) for n in g.nodes],
            "people": [int(people_per.get(n, 0)) for n in g.nodes],
            "pagerank": [pr[n] for n in g.nodes],
            "betweenness": [bt[n] for n in g.nodes],
            "community": [comm_of[n] for n in g.nodes],
            "lat": [inst.lat.get(n) for n in g.nodes],
            "lon": [inst.lon.get(n) for n in g.nodes],
        }
    )
    # name each community by its top institution and dominant country
    comm_rows = []
    for i, c in enumerate(comms[:12]):
        sub = df[df.community == i].sort_values("pagerank", ascending=False)
        countries = Counter(sub.country.dropna())
        comm_rows.append(
            {
                "community": i,
                "size": len(c),
                "top": sub.label.head(5).tolist(),
                "countries": dict(countries.most_common(4)),
            }
        )

    # bridges: high betweenness relative to pagerank
    df["bridge_score"] = df.betweenness.rank(pct=True) - df.pagerank.rank(pct=True)
    bridges = df[df.people >= 15].nlargest(15, "betweenness")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.5, 5.6))
    top = df.nlargest(15, "pagerank").iloc[::-1]
    a1.barh(top.label, top.pagerank * 1000, color=viz.MUTED, height=0.62)
    a1.barh(top.label.iloc[-1:], top.pagerank.iloc[-1:] * 1000, color=viz.ACCENT, height=0.62)
    a1.set_xlabel("PageRank (×1000)")
    a1.set_title("Most central institutions", fontsize=11, color=viz.INK_2)
    a1.grid(axis="y", visible=False)
    a2.scatter(
        df.pagerank * 1000,
        df.betweenness * 100,
        s=8 + df.people.clip(upper=400) / 6,
        color=viz.SERIES[1],
        alpha=0.35,
        linewidths=0,
    )
    from adjustText import adjust_text

    texts = [
        a2.text(
            r.pagerank * 1000,
            r.betweenness * 100,
            viz.shorten(r.label, 30),
            fontsize=8,
            color=viz.INK,
        )
        for r in bridges.head(8).itertuples()
    ]
    a2.set_xscale("log")
    adjust_text(texts, ax=a2, arrowprops={"arrowstyle": "-", "color": viz.MUTED, "lw": 0.6})
    a2.set_xlabel("PageRank (×1000, log)")
    a2.set_ylabel("betweenness (%)")
    a2.set_title("Hubs vs. bridges (size = people)", fontsize=11, color=viz.INK_2)
    viz.titled(
        fig,
        "The institutions that hold mathematics together",
        f"{g.number_of_nodes():,} institutions linked when ≥2 mathematicians studied or worked at both · {len(comms)} Louvain communities",
    )

    # web: keep the top 600 institutions by pagerank and their strongest links
    keep = set(df.nlargest(600, "pagerank").qid)
    links = [
        {"s": u, "t": v, "w": d["weight"]}
        for u, v, d in g.edges(data=True)
        if u in keep and v in keep and d["weight"] >= 3
    ]
    result = {
        "institutions": g.number_of_nodes(),
        "links": g.number_of_edges(),
        "communities": len(comms),
        "modularity": round(nx.community.modularity(g, comms, weight="weight"), 3),
        "top_pagerank": df.nlargest(5, "pagerank").label.tolist(),
        "top_bridges": bridges.label.head(5).tolist(),
    }
    viz.save(
        fig,
        "institutions",
        {
            **result,
            "community_summary": comm_rows,
            "nodes": df[df.qid.isin(keep)].round(6),
            "edges": links,
        },
        alt="Bar chart of the most central institutions by PageRank and a scatter of PageRank against betweenness.",
    )
    df.to_parquet(ctx_path("institution_metrics.parquet"), index=False)
    return result


def ctx_path(name: str):
    from ..config import load_config

    return load_config().processed / name
