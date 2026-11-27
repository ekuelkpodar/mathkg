"""Q6. Eponyms and awards: who has the most things named after them; at what age the big
prizes arrive; and how close prize winners sit to each other in the training graph."""

from __future__ import annotations

import random

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from .. import viz
from .common import Context

PRIZES = {"Q28835": "Fields", "Q188184": "Abel", "Q915604": "Wolf"}  # keyed on QID, not label


def type_bucket(label: str | None) -> str:
    s = label.lower() if isinstance(label, str) else ""
    for key, bucket in [
        ("asteroid", "asteroid"),
        ("crater", "lunar/planetary crater"),
        ("theorem", "theorem/lemma"),
        ("lemma", "theorem/lemma"),
        ("conjecture", "conjecture"),
        ("equation", "equation"),
        ("prize", "award"),
        ("award", "award"),
        ("medal", "award"),
        ("school", "school/institute"),
        ("institute", "school/institute"),
        ("street", "street/place"),
        ("square", "street/place"),
        ("ship", "ship"),
    ]:
        if key in s:
            return bucket
    return "other"


def pair_distances(g: nx.Graph, nodes: list[str], cap: int = 12) -> list[int]:
    nodes = [n for n in nodes if n in g]
    out = []
    for i, a in enumerate(nodes):
        lengths = nx.single_source_shortest_path_length(g, a, cutoff=cap)
        out += [lengths.get(b, cap + 1) for b in nodes[i + 1 :]]
    return out


def run(ctx: Context) -> dict:
    viz.setup()
    t = ctx.t
    eps = t.eponyms[t.eponyms.person_qid.isin(t.roster)].copy()
    eps["bucket"] = eps.instance_label.map(type_bucket)
    per = (
        eps.groupby("person_qid")
        .agg(things=("qid", "nunique"))
        .sort_values("things", ascending=False)
    )
    per["name"] = per.index.map(lambda q: ctx.people.set_index("qid").display_name.get(q, q))
    mix = pd.crosstab(eps.person_qid, eps.bucket).reindex(per.index[:15])

    # prizes
    births = t.people.set_index("qid").birth_year
    rows = []
    for q in PRIZES:
        a = t.rel("award")
        a = a[(a.dst == q) & a.src.isin(t.roster)]
        for r in a.itertuples():
            by = births.get(r.src)
            rows.append(
                {
                    "prize": PRIZES[q],
                    "qid": r.src,
                    "year": r.start,
                    "age": (r.start - by) if pd.notna(r.start) and pd.notna(by) else None,
                }
            )
    prize = pd.DataFrame(rows)
    ages = (
        prize.dropna(subset=["age"]).groupby("prize").age.describe()[["count", "min", "50%", "max"]]
    )

    # closeness of winners in the (undirected) training graph vs matched random cohorts
    ug = ctx.graphs["advisor_dag"].to_undirected(as_view=True)
    rng = random.Random(7)
    pool = ctx.roster_people.dropna(subset=["birth_year"])
    pool = pool[pool.qid.isin(set(ug))]
    closeness = {}
    for pz, grp in prize.groupby("prize"):
        winners = sorted(set(grp.qid) & set(ug))
        d = pair_distances(ug, winners)
        decs = births.reindex(winners).dropna() // 10 * 10
        base = []
        for _ in range(5):  # birth-decade-matched random cohorts
            sample = []
            for dd in decs:
                cands = pool[pool.birth_year // 10 * 10 == dd].qid.tolist()
                if cands:
                    sample.append(rng.choice(cands))
            base += pair_distances(ug, sorted(set(sample)))
        closeness[pz] = {
            "winners_in_graph": len(winners),
            "median_distance": float(np.median(d)) if d else None,
            "pct_within_4": round(100 * np.mean(np.array(d) <= 4), 1) if d else None,
            "baseline_median": float(np.median(base)) if base else None,
            "baseline_pct_within_4": round(100 * np.mean(np.array(base) <= 4), 1) if base else None,
        }

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.5, 5.4), gridspec_kw={"width_ratios": [1.25, 1]})
    top = per.head(15).iloc[::-1]
    a1.barh(
        top.name.str.replace(r" \(.*", "", regex=True), top.things, color=viz.MUTED, height=0.62
    )
    a1.barh(
        top.name.str.replace(r" \(.*", "", regex=True).iloc[-1:],
        top.things.iloc[-1:],
        color=viz.ACCENT,
        height=0.62,
    )
    for y, v in enumerate(top.things):
        a1.text(v, y, f" {v}", va="center", fontsize=8.5, color=viz.INK_2)
    a1.grid(axis="y", visible=False)
    a1.set_xlabel("Wikidata items 'named after' (P138)")
    a1.set_title("Most eponyms", fontsize=11, color=viz.INK_2)
    order = [p for p in ["Fields", "Abel", "Wolf"] if p in set(prize.prize)]
    for i, (pz, col) in enumerate(zip(order, viz.SERIES, strict=False)):
        ag = prize[(prize.prize == pz)].age.dropna().astype(float)
        jitter = np.random.default_rng(i).uniform(-0.18, 0.18, len(ag))
        a2.scatter(ag, np.full(len(ag), i) + jitter, s=14, color=col, alpha=0.75, linewidths=0)
        a2.plot([ag.median()] * 2, [i - 0.3, i + 0.3], color=viz.INK, lw=2)
        a2.text(ag.median(), i + 0.36, f"median {ag.median():.0f}", ha="center", fontsize=8.5)
    a2.set_yticks(range(len(order)))
    a2.set_yticklabels(order)
    a2.set_xlabel("age when the prize was awarded")
    a2.grid(axis="y", visible=False)
    a2.set_title("Age at award", fontsize=11, color=viz.INK_2)
    viz.titled(
        fig,
        "Theorems, craters and asteroids: who the world names things after",
        f"{eps.qid.nunique():,} items named after {per.shape[0]:,} mathematicians · prize ages from P166 + P585",
    )

    result = {
        "named_items": int(eps.qid.nunique()),
        "people_with_eponyms": int(per.shape[0]),
        "top_eponyms": per.head(5)[["name", "things"]].to_dict("records"),
        "prize_ages": ages.round(1).to_dict("index"),
        "prize_closeness": closeness,
    }
    viz.save(
        fig,
        "eponyms",
        {
            **result,
            "top": per.head(40).reset_index(),
            "mix": mix.fillna(0).reset_index(),
            "prize_winners": prize,
        },
        alt="Bar chart of the mathematicians with the most things named after them, and a dot plot of the age at which Fields, Abel and Wolf prizes were awarded.",
    )
    return result
