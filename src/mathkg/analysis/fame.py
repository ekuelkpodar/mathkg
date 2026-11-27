"""Q4. Fame vs. influence: graph centrality against Wikipedia attention."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .. import viz
from .common import Context

INFLUENCE_PARTS = ["pagerank_kg", "betweenness_kg", "descendants"]


def scores(ctx: Context) -> pd.DataFrame:
    p = ctx.roster_people
    p = p[p.pageviews.notna() & (p.pageviews > 0)].copy()
    p["fame"] = np.log10(p.pageviews.astype(float))
    p["influence"] = p[INFLUENCE_PARTS].rank(pct=True).mean(axis=1)
    slope, intercept = np.polyfit(p.influence, p.fame, 1)
    p["expected_fame"] = intercept + slope * p.influence
    p["residual"] = p.fame - p.expected_fame
    p.attrs["fit"] = (slope, intercept)
    return p


def run(ctx: Context) -> dict:
    viz.setup()
    p = scores(ctx)
    slope, intercept = p.attrs["fit"]
    rho = p[["influence", "fame"]].corr(method="spearman").iloc[0, 1]
    cols = [
        "qid",
        "display_name",
        "description",
        "pageviews",
        "influence",
        "residual",
        "descendants",
        "n_students",
        "degree_kg",
    ]
    overlooked = p[p.influence >= p.influence.quantile(0.95)].nsmallest(25, "residual")[cols]
    peripheral = p[p.influence <= p.influence.quantile(0.5)].nlargest(25, "pageviews")[cols]

    fig, ax = plt.subplots(figsize=(11, 6.6))
    ax.scatter(p.influence, p.fame, s=6, color=viz.MUTED, alpha=0.45, linewidths=0)
    xs = np.linspace(0, 1, 50)
    ax.plot(xs, intercept + slope * xs, color=viz.INK_2, lw=1, ls="--")
    o, f = overlooked.head(10), peripheral.head(8)
    lo = o.head(6)  # label fewer than we highlight: the cluster is tight
    ax.scatter(
        o.influence,
        np.log10(o.pageviews.astype(float)),
        s=34,
        color=viz.SERIES[1],
        edgecolor=viz.PAPER,
        lw=1.5,
        label="overlooked",
    )
    ax.scatter(
        f.influence,
        np.log10(f.pageviews.astype(float)),
        s=34,
        color=viz.ACCENT,
        edgecolor=viz.PAPER,
        lw=1.5,
        label="famous, peripheral",
    )
    from adjustText import adjust_text

    texts = [
        ax.text(
            r.influence,
            np.log10(max(1.0, float(r.pageviews))),
            r.display_name.split(" (")[0],
            fontsize=8.5,
        )
        for r in pd.concat([lo, f]).itertuples()
    ]
    adjust_text(
        texts,
        ax=ax,
        expand=(1.3, 1.6),
        force_text=(0.4, 0.8),
        arrowprops={"arrowstyle": "-", "color": viz.MUTED, "lw": 0.6},
    )
    ax.set_xlabel(
        "structural influence (mean percentile of KG PageRank, betweenness, academic descendants)"
    )
    ax.set_ylabel(f"Wikipedia pageviews, last {ctx.attention_window}")
    ax.set_yticks(range(0, 8))
    ax.set_yticklabels([f"{10**k:,}" for k in range(0, 8)])
    ax.legend(loc="upper left")
    viz.titled(
        fig,
        "Fame and influence only loosely agree",
        f"{len(p):,} mathematicians · Spearman ρ = {rho:.2f} · dashed line = expected attention for a given influence",
    )

    result = {
        "people": len(p),
        "spearman_rho": round(rho, 3),
        "overlooked_top5": overlooked.display_name.head(5).tolist(),
        "peripheral_top5": peripheral.display_name.head(5).tolist(),
        "median_pageviews": int(p.pageviews.median()),
        "attention_window": ctx.attention_window,
    }
    pts = p[["qid", "display_name", "influence", "pageviews", "residual", "birth_year"]].copy()
    pts["influence"] = pts.influence.round(4)
    pts["residual"] = pts.residual.round(3)
    viz.save(
        fig,
        "fame",
        {**result, "fit": [slope, intercept], "overlooked": overlooked, "peripheral": peripheral},
        alt="Scatter plot of Wikipedia pageviews against structural influence for mathematicians, labelling the most overlooked and the famous-but-peripheral.",
    )
    ctx.fame_points = pts
    return result
