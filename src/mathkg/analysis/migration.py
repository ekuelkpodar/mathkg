"""Q2. Where mathematics moved: birthplace -> employer flows, and the centers of each century."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from .. import viz
from .common import Context

CAREER_OFFSET = 35  # if an employer has no start date, place the job at birth + 35 years


def career_moves(ctx: Context) -> pd.DataFrame:
    """One row per (person, employer) with birth & job coordinates/countries and a year."""
    t = ctx.t
    rp = ctx.roster_people[["qid", "display_name", "birth_year", "birthplace_qid"]]
    pl = t.places.set_index("qid")
    inst = t.institutions.set_index("qid")
    emp = t.rel("employer")
    emp = emp[emp.src.isin(t.roster) & emp.dst.isin(inst.index)]
    df = emp.merge(rp, left_on="src", right_on="qid")
    df["year"] = df.start.astype("Float64")
    df["year_imputed"] = df.year.isna()
    df["year"] = df.year.fillna(df.birth_year.astype("Float64") + CAREER_OFFSET)
    df = df[df.year.notna()]
    df["year"] = df.year.astype(int)
    df["from_country"] = df.birthplace_qid.map(pl.country)
    df["from_lat"], df["from_lon"] = df.birthplace_qid.map(pl.lat), df.birthplace_qid.map(pl.lon)
    df["to_country"] = df.dst.map(inst.country)
    df["to_lat"], df["to_lon"] = df.dst.map(inst.lat), df.dst.map(inst.lon)
    df["institution"] = df.dst.map(inst.label)
    df["decade"] = df.year // 10 * 10
    df["century"] = (df.year - 1) // 100 + 1
    return df.rename(columns={"src": "person"})[
        [
            "person",
            "display_name",
            "dst",
            "institution",
            "year",
            "year_imputed",
            "decade",
            "century",
            "from_country",
            "from_lat",
            "from_lon",
            "to_country",
            "to_lat",
            "to_lon",
        ]
    ]


def ordinal(n: int) -> str:
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def run(ctx: Context) -> dict:
    viz.setup()
    mv = career_moves(ctx)
    mv = mv[mv.year.between(1500, 2025)]

    # centers per century: distinct people employed there
    centers = (
        mv.groupby(["century", "dst", "institution", "to_country"])
        .person.nunique()
        .rename("people")
        .reset_index()
    )
    top = (
        centers.sort_values(["century", "people"], ascending=[True, False])
        .groupby("century")
        .head(8)
    )

    # country share of jobs by decade
    jobs = mv.drop_duplicates(["person", "dst"])
    share = pd.crosstab(jobs.decade, jobs.to_country, normalize="index").mul(100)
    n_dec = jobs.groupby("decade").size()
    share = share[n_dec.reindex(share.index) >= 40]
    focus = ["Germany", "France", "United States"]
    focus = [c for c in focus if c in share.columns]

    # the leading country per decade (to *check* the Göttingen/Paris -> USA story)
    leader = share.idxmax(axis=1)

    # flows birth country -> job country (cross-border only)
    fl = jobs[jobs.from_country.notna() & jobs.to_country.notna()]
    cross = fl[fl.from_country != fl.to_country]
    flows = (
        cross.groupby(["from_country", "to_country"])
        .person.nunique()
        .rename("people")
        .reset_index()
        .sort_values("people", ascending=False)
    )
    pct_abroad = round(
        100 * fl.assign(x=fl.from_country != fl.to_country).groupby("person").x.any().mean(), 1
    )
    abroad_by_century = (
        fl.assign(x=fl.from_country != fl.to_country)
        .groupby(["century", "person"])
        .x.any()
        .groupby("century")
        .mean()
        .mul(100)
        .round(1)
    )

    # --- figure
    fig = plt.figure(figsize=(14, 7.4))
    gs = fig.add_gridspec(2, 4, height_ratios=[1.1, 1], hspace=0.6, wspace=1.15)
    ax = fig.add_subplot(gs[0, :])
    sm = share[focus].rolling(3, center=True, min_periods=1).mean()
    sm = sm[sm.index >= 1750]
    for c, col in zip(focus, viz.SERIES, strict=True):
        ax.plot(sm.index, sm[c], color=col)
    ax.set_xlim(1750, sm.index.max() + 30)
    viz.end_labels(
        ax, [sm.index.max() + 3] * len(focus), [sm[c].dropna().iloc[-1] for c in focus], focus
    )
    ax.set_ylabel("% of appointments that decade")
    ax.set_title(
        "Where mathematicians held jobs (employer country, 3-decade rolling share)",
        fontsize=11,
        color=viz.INK_2,
    )
    for i, c in enumerate([17, 18, 19, 20]):
        a = fig.add_subplot(gs[1, i])
        d = top[top.century == c].head(6).iloc[::-1]
        names = (
            d.institution.str.replace(r"^University of California,?\s*", "UC ", regex=True)
            .str.strip()
            .map(lambda x: viz.shorten(x, 24))
        )
        a.barh(names, d.people, color=viz.MUTED, height=0.6)
        a.barh(
            names.iloc[-1:],
            d.people.iloc[-1:],
            color=viz.ACCENT,
            height=0.6,
        )
        a.grid(axis="y", visible=False)
        a.tick_params(axis="y", labelsize=8)
        a.set_title(f"{ordinal(c)} century", fontsize=10, color=viz.INK_2)
    viz.titled(
        fig,
        "From Paris and Göttingen to the United States",
        f"Employer (P108) of {mv.person.nunique():,} mathematicians; undated jobs placed at birth + {CAREER_OFFSET} years",
        top=0.8,
    )

    arcs = fl.dropna(subset=["from_lat", "to_lat"]).assign(
        from_lat=lambda d: d.from_lat.round(2),
        from_lon=lambda d: d.from_lon.round(2),
        to_lat=lambda d: d.to_lat.round(2),
        to_lon=lambda d: d.to_lon.round(2),
    )[
        [
            "person",
            "dst",
            "year",
            "year_imputed",
            "from_lat",
            "from_lon",
            "to_lat",
            "to_lon",
            "from_country",
            "to_country",
        ]
    ]
    result = {
        "people_with_jobs": int(mv.person.nunique()),
        "appointments": len(jobs),
        "pct_year_imputed": round(100 * jobs.year_imputed.mean(), 1),
        "pct_worked_abroad": pct_abroad,
        "abroad_by_century": abroad_by_century.to_dict(),
        "leader_by_decade": leader.to_dict(),
        "us_first_leads": int(leader[leader == "United States"].index.min())
        if (leader == "United States").any()
        else None,
        "top_center_by_century": {int(c): g.iloc[0].institution for c, g in top.groupby("century")},
    }
    viz.save(
        fig,
        "migration",
        {
            **result,
            "share_by_decade": share[focus].round(2).reset_index(),
            "centers": top,
            "flows": flows.head(60),
        },
        alt="Line chart of the share of mathematicians' appointments held in Germany, France and the United States by decade, with the top institutions of each century below.",
    )
    ctx.web_arcs = arcs  # exported by the map view
    return result
