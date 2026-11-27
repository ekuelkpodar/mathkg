"""Q5. Gender representation over time, by field and by award.

Framing: these are *Wikidata coverage* numbers as much as history. Who gets a Wikidata
item, an English article, and the 'mathematician' occupation is itself shaped by bias.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .. import viz
from .common import Context

FEMALE, MALE = "Q6581072", "Q6581097"


def wilson(k: np.ndarray, n: np.ndarray, z: float = 1.96) -> tuple[np.ndarray, np.ndarray]:
    p = k / n
    den = 1 + z**2 / n
    c = (p + z**2 / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / den
    return c - h, c + h


def share_table(df: pd.DataFrame, by: str, min_n: int) -> pd.DataFrame:
    g = df.groupby(by).agg(n=("female", "size"), women=("female", "sum"))
    g = g[g.n >= min_n]
    g["pct"] = 100 * g.women / g.n
    lo, hi = wilson(g.women.to_numpy(float), g.n.to_numpy(float))
    g["lo"], g["hi"] = 100 * lo, 100 * hi
    return g


def run(ctx: Context) -> dict:
    viz.setup()
    t = ctx.t
    p = ctx.roster_people
    known = p[p.gender_qid.notna()].copy()
    known["female"] = known.gender_qid.eq(FEMALE)
    known["decade"] = (known.birth_year // 10 * 10).astype("Int64")
    dec = share_table(known[known.birth_year.between(1700, 1999)], "decade", 30)
    dec = dec[dec.index <= 1990]  # later cohorts are too young and too thin to read

    fld = t.rel("field_of_work").merge(known[["qid", "female"]], left_on="src", right_on="qid")
    fld["field"] = fld.dst.map(t.label)
    fields = share_table(fld, "field", 60).sort_values("pct")

    aw = t.rel("award").merge(known[["qid", "female"]], left_on="src", right_on="qid")
    aw["award"] = aw.dst.map(t.label)
    awards = share_table(aw, "award", 25).sort_values("pct")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.5, 5.4), gridspec_kw={"width_ratios": [1.2, 1]})
    a1.fill_between(dec.index.astype(int), dec.lo, dec.hi, color=viz.ACCENT, alpha=0.15, lw=0)
    a1.plot(dec.index.astype(int), dec.pct, color=viz.ACCENT)
    last = dec.iloc[-1]
    a1.annotate(
        f"{last.pct:.0f}% (born {int(dec.index[-1])}s)",
        (int(dec.index[-1]), last.pct),
        xytext=(-14, -22),
        textcoords="offset points",
        ha="right",
        fontsize=9,
    )
    a1.set_ylabel("% women (95% Wilson interval)")
    a1.set_title("Women among mathematicians, by birth decade", fontsize=11, color=viz.INK_2)
    ff = pd.concat([fields.head(6), fields.tail(6)])
    a2.barh(ff.index.str.slice(0, 30), ff.pct, color=viz.MUTED, height=0.6)
    a2.errorbar(
        ff.pct,
        range(len(ff)),
        xerr=[ff.pct - ff.lo, ff.hi - ff.pct],
        fmt="none",
        ecolor=viz.INK_2,
        lw=0.8,
    )
    a2.axhline(5.5, color=viz.GRID, lw=1)
    a2.grid(axis="y", visible=False)
    a2.set_xlabel("% women")
    a2.set_title("Lowest and highest fields (n ≥ 60)", fontsize=11, color=viz.INK_2)
    viz.titled(
        fig,
        "Women in the record of mathematics",
        f"{len(known):,} mathematicians with a recorded gender. This measures Wikidata coverage as much as history.",
    )

    overall = 100 * known.female.mean()
    post = known[known.birth_year >= 1950]
    result = {
        "people_with_gender": len(known),
        "gender_fill_pct": round(100 * len(known) / len(p), 1),
        "pct_women_overall": round(overall, 1),
        "pct_women_born_1950_plus": round(100 * post.female.mean(), 1),
        "pct_women_born_before_1900": round(100 * known[known.birth_year < 1900].female.mean(), 1),
        "last_decade": {
            "decade": int(dec.index[-1]),
            "pct": round(dec.pct.iloc[-1], 1),
            "n": int(dec.n.iloc[-1]),
        },
        "other_genders": int((~known.gender_qid.isin([FEMALE, MALE])).sum()),
    }
    viz.save(
        fig,
        "gender",
        {
            **result,
            "by_decade": dec.round(2).reset_index(),
            "by_field": fields.round(2).reset_index(),
            "by_award": awards.round(2).reset_index(),
        },
        alt="Line chart of the share of women among mathematicians by birth decade with confidence band, and bars of the share of women by field.",
    )
    return result
