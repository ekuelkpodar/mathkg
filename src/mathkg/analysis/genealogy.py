"""Q1. Who trained whom: the doctoral family tree."""

from __future__ import annotations

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

from .. import viz
from .common import PATRIARCHS, Context


def descends_from(dag: nx.DiGraph, root: str) -> set[str]:
    return nx.descendants(dag, root) if root in dag else set()


def run(ctx: Context) -> dict:
    viz.setup()
    t, dag = ctx.t, ctx.graphs["advisor_dag"]
    roster = t.roster
    p = ctx.people.set_index("qid")

    # --- connected groups
    comps = sorted(nx.weakly_connected_components(dag), key=len, reverse=True)
    comp_rows = [
        {"rank": i + 1, "size": len(c), "roster_members": len(c & roster)}
        for i, c in enumerate(comps[:10])
    ]
    in_graph = roster & set(dag)
    giant = comps[0]

    # --- top ancestors by descendants (everyone in the lineage graph)
    m = ctx.metrics.set_index("qid")
    top = m[m.in_lineage_graph].nlargest(25, "descendants")
    top_rows = [
        {
            "qid": q,
            "name": p.display_name.get(q, ctx.name(q)) if q in p.index else ctx.name(q),
            "descendants": int(r.descendants),
            "students": int(r.n_students),
            "generation": int(r.generation),
        }
        for q, r in top.iterrows()
    ]

    # --- longest chain
    chain = nx.dag_longest_path(dag)
    # chain members deep in the lineage graph may have no fetched details: get their labels
    from ..wikidata import EntityStore

    store = EntityStore()
    store.ensure([q for q in chain if q not in p.index], "label")

    def chain_name(q: str) -> str:
        if q in p.index:
            return p.display_name[q]
        e = store.get(q) or {}
        return e.get("label") or e.get("enwiki") or q

    chain_rows = [{"qid": q, "name": chain_name(q)} for q in chain]

    # --- patriarchs
    pat = {}
    for q, name in PATRIARCHS.items():
        d = descends_from(dag, q)
        pat[name] = {
            "qid": q,
            "descendants_all": len(d),
            "roster_descendants": len(d & roster),
            "pct_of_roster": round(100 * len(d & roster) / len(roster), 2),
            "pct_of_roster_in_graph": round(100 * len(d & roster) / max(1, len(in_graph)), 2),
        }
    any_pat = set().union(*(descends_from(dag, q) for q in PATRIARCHS)) & roster
    # with informal 'student of' links (pre-doctorate era) as well
    from ..graph import advisor_graph, break_cycles

    loose, _ = break_cycles(advisor_graph(t, include_mentors=True))
    loose_pat = {
        n: round(100 * len(descends_from(loose, q) & roster) / len(roster), 2)
        for q, n in PATRIARCHS.items()
    }

    gens = m.loc[m.index.isin(roster) & m.in_lineage_graph, "generation"]

    # --- figure: share of each birth decade descending from each patriarch
    rp = ctx.roster_people
    rp = rp[rp.birth_year.between(1700, 1990)].copy()
    rp["decade"] = (rp.birth_year // 10 * 10).astype(int)
    series = {}
    for q, name in PATRIARCHS.items():
        d = descends_from(dag, q)
        series[name] = rp.assign(x=rp.qid.isin(d)).groupby("decade").x.mean().mul(100)
    share = pd.DataFrame(series)
    share["n"] = rp.groupby("decade").size()
    share = share[share.n >= 20]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(12.5, 5.2), gridspec_kw={"width_ratios": [1.05, 1]}
    )
    for name, color in zip(PATRIARCHS.values(), viz.SERIES, strict=True):
        ax1.plot(share.index, share[name], color=color, lw=2)
    ax1.set_ylabel("% of mathematicians born that decade")
    ax1.set_xlim(share.index.min(), share.index.max() + 35)
    last = share.index[-1]
    viz.end_labels(
        ax1,
        [last + 3] * 3,
        [share[n].iloc[-1] for n in PATRIARCHS.values()],
        [f"{n} {share[n].iloc[-1]:.0f}%" for n in PATRIARCHS.values()],
    )
    ax1.set_title("Academic descendants, by birth decade", fontsize=11, color=viz.INK_2)

    tt = pd.DataFrame(top_rows[:15]).iloc[::-1]
    ax2.barh(
        tt.name.str.replace(r" \(.*", "", regex=True), tt.descendants, color=viz.MUTED, height=0.62
    )
    hi = tt.name.str.contains("|".join(PATRIARCHS.values()))
    ax2.barh(
        tt.name[hi].str.replace(r" \(.*", "", regex=True),
        tt.descendants[hi],
        color=viz.ACCENT,
        height=0.62,
    )
    for y, v in enumerate(tt.descendants):
        ax2.text(v, y, f" {v:,}", va="center", fontsize=8.5, color=viz.INK_2)
    ax2.grid(axis="y", visible=False)
    ax2.set_xlabel("academic descendants in Wikidata")
    viz.thousands(ax2)
    ax2.set_title("Largest academic families", fontsize=11, color=viz.INK_2)
    lead = max(PATRIARCHS.values(), key=lambda n: share[n].iloc[-1])
    viz.titled(
        fig,
        f"{share[lead].iloc[-1]:.0f}% of mathematicians born in the {int(share.index[-1])}s "
        f"have a doctoral line back to {lead}",
        f"Doctoral-advisor links (P184/P185) across Wikidata · {dag.number_of_nodes():,} people, {dag.number_of_edges():,} links",
    )

    result = {
        "lineage_graph_people": dag.number_of_nodes(),
        "lineage_graph_links": dag.number_of_edges(),
        "roster_in_graph": len(in_graph),
        "pct_roster_in_graph": round(100 * len(in_graph) / len(roster), 1),
        "giant_component": len(giant),
        "giant_roster_members": len(giant & roster),
        "max_generation": int(gens.max()),
        "median_generation_roster": float(gens.median()),
        "longest_chain_length": len(chain),
        "patriarchs": pat,
        "pct_roster_any_patriarch": round(100 * len(any_pat) / len(roster), 2),
        "patriarchs_incl_informal_pct": loose_pat,
    }
    viz.save(
        fig,
        "genealogy",
        {
            **result,
            "components": comp_rows,
            "top_ancestors": top_rows,
            "longest_chain": chain_rows,
            "share_by_decade": share.reset_index().rename(columns={"index": "decade"}),
        },
        alt="Line chart of the share of mathematicians, by birth decade, who are doctoral descendants of Gauss, Euler and Leibniz, and a bar chart of the people with the most academic descendants.",
    )
    return result
