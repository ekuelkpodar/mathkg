"""Data-quality report (reports/data_quality.md) and the safe fixes we can apply.

Fixes applied (written back to data/processed/):
* advisor self-loops dropped;
* every person gets ``display_name`` = "Name (born–died)" with a QID suffix when the
  name+dates still collide, so people who share a name are never confused;
* contradictory records are *flagged* (``date_issue``), never silently changed.
"""

from __future__ import annotations

import json
import logging

import networkx as nx
import pandas as pd

from .config import load_config

log = logging.getLogger(__name__)


def fmt_year(y, p) -> str:
    if pd.isna(y):
        return "?"
    y = int(y)
    if not pd.isna(p) and int(p) <= 7:
        c = (abs(y) - 1) // 100 + 1
        return f"{c}th c.{' BCE' if y < 0 else ''}"
    if not pd.isna(p) and int(p) == 8:
        return f"{y}s"
    return f"{-y} BCE" if y < 0 else str(y)


def add_display_names(people: pd.DataFrame) -> pd.DataFrame:
    people = people.copy()
    name = people["name"].fillna(people["wikipedia_title"]).fillna(people["qid"])
    dates = [
        # no death date: "1934–" (likely living) rather than "1934–?"
        f"{fmt_year(b, bp)}–{'' if pd.isna(d) else fmt_year(d, dp)}"
        if not (pd.isna(b) and pd.isna(d))
        else ""
        for b, bp, d, dp in zip(
            people.birth_year,
            people.birth_precision,
            people.death_year,
            people.death_precision,
            strict=True,
        )
    ]
    disp = [f"{n} ({d})" if d else n for n, d in zip(name, dates, strict=True)]
    people["display_name"] = disp
    clash = people.duplicated("display_name", keep=False)
    people.loc[clash, "display_name"] = (
        people.loc[clash, "display_name"] + " · " + people.loc[clash, "qid"]
    )
    return people


def date_issues(people: pd.DataFrame, edges: pd.DataFrame) -> pd.DataFrame:
    p = people.set_index("qid")
    issues = []
    bad = p[(p.death_year < p.birth_year)]
    issues += [(q, "death before birth") for q in bad.index]
    long = p[(p.death_year - p.birth_year) > 110]
    issues += [(q, "lifespan > 110 years") for q in long.index]
    adv = edges[edges.rel == "advised"]
    by = p.birth_year
    a_b, s_b = adv.src.map(by), adv.dst.map(by)
    inv = adv[(s_b < a_b - 5).fillna(False)]  # student born well before advisor
    issues += [(r.dst, f"born >5y before advisor {r.src}") for r in inv.itertuples()]
    aw = edges[(edges.rel == "award") & edges.start.notna()]
    early = aw[(aw.start < aw.src.map(by)).fillna(False)]
    issues += [(r.src, f"award {r.dst} dated {r.start} before birth") for r in early.itertuples()]
    return pd.DataFrame(issues, columns=["qid", "issue"])


def fill_rates(
    people: pd.DataFrame, edges: pd.DataFrame, pageviews: pd.DataFrame | None
) -> pd.Series:
    s = people[people.in_set]
    n = len(s)
    has = lambda rel, col="src": s.qid.isin(edges.loc[edges.rel == rel, col]).mean()  # noqa: E731
    rates = {
        "English label": (~s.label_missing).mean(),
        "description": s.description.notna().mean(),
        "birth year": s.birth_year.notna().mean(),
        "birth year (day precision)": (s.birth_precision == 11).mean(),
        "death year": s.death_year.notna().mean(),
        "gender": s.gender_qid.notna().mean(),
        "birthplace": s.birthplace_qid.notna().mean(),
        "citizenship": s.citizenship_qid.notna().mean(),
        "image": s.image.notna().mean(),
        "field of work (P101)": has("field_of_work"),
        "employer (P108)": has("employer"),
        "educated at (P69)": has("educated_at"),
        "award (P166)": has("award"),
        "notable work (P800)": has("notable_work"),
        "influenced by (P737)": has("influenced_by"),
        "doctoral advisor (in or out)": has("advised", "dst"),
        "doctoral student(s)": has("advised", "src"),
        "something named after them": has("named_after", "dst"),
    }
    if pageviews is not None:
        rates["pageviews (12 mo)"] = s.wikipedia_title.isin(pageviews.wikipedia_title).mean()
    return pd.Series(rates).mul(100).round(1).rename(f"% of {n:,} people")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    out = cfg.processed
    people = pd.read_parquet(out / "people.parquet")
    edges = pd.read_parquet(out / "edges.parquet")
    places = pd.read_parquet(out / "places.parquet")
    insts = pd.read_parquet(out / "institutions.parquet")
    pv_path = out / "pageviews.parquet"
    pageviews = pd.read_parquet(pv_path) if pv_path.exists() else None
    stats = json.loads((out / "_enrich_stats.json").read_text())

    # --- fixes
    loops = edges[(edges.src == edges.dst)]
    edges = edges[edges.src != edges.dst]
    people = add_display_names(people)
    issues = date_issues(people, edges)
    people["date_issue"] = people.qid.isin(issues.qid)
    people.to_parquet(out / "people.parquet", index=False)
    edges.to_parquet(out / "edges.parquet", index=False)

    s = people[people.in_set]
    same = s[s.name.notna() & s.duplicated("name", keep=False)].sort_values("name")
    adv = edges[edges.rel == "advised"]
    g = nx.DiGraph(list(zip(adv.src, adv.dst, strict=True)))
    cycles = [c for c in nx.simple_cycles(g, length_bound=4)]
    rates = fill_rates(people, edges, pageviews)

    roster = pd.read_parquet(out / "roster.parquet")
    md = [
        "# Data quality report",
        "",
        "Generated by `make quality` from Wikidata/Wikipedia snapshots cached in `data/cache/`.",
        "",
        "## Coverage",
        "",
        f"* Seed CSV: **{roster.in_seed.sum():,}** people (the original query hit `LIMIT 10000`).",
        f"* Full query (P106=Q170790 with an English Wikipedia article): **{roster.in_full.sum():,}**.",
        f"* {(roster.in_seed & ~roster.in_full).sum()} seed people no longer match the query "
        "(Wikidata was edited since the scrape); they are kept with `in_full=False`.",
        f"* Analysis set (roster): **{len(roster):,}** people. Lineage graph adds "
        f"**{stats['lineage_outside_roster']:,}** non-roster people (advisors/students in the same "
        "doctoral components, e.g. physicists and philosophers in Leibniz's line).",
        "",
        "## Field fill rates (roster only)",
        "",
        rates.to_frame().to_markdown(),
        "",
        "## Identity problems",
        "",
        f"* Unlabeled items (no English label): **{int(s.label_missing.sum())}**; names filled "
        "from the seed CSV or Wikipedia title.",
        f"* People sharing an English name with another roster person: **{len(same)}** "
        f"({same.name.nunique()} names). Everything is keyed on QID; the explorer shows "
        "`display_name` with life dates (and a QID suffix if still ambiguous).",
        "",
        same[["name", "qid", "display_name", "description"]].head(40).to_markdown(index=False),
        "",
        "## Contradictions and duplicates",
        "",
        f"* Duplicate edge statements collapsed: **{stats['duplicate_edge_statements']:,}** "
        "(mostly the same advisor link stated on both ends via P184 and P185).",
        f"* Redirected QIDs resolved: **{stats['redirects']}**.",
        f"* Advisor self-loops dropped: **{len(loops[loops.rel == 'advised'])}**.",
        f"* Short advisor cycles (length ≤ 4) remaining, flagged: **{len(cycles)}**.",
        f"* People with a date issue (flagged `date_issue`, not changed): **{issues.qid.nunique()}**.",
        "",
        "Breakdown:",
        "",
        issues.assign(kind=issues.issue.str.replace(r" Q\d+.*| \d+ .*", "", regex=True))
        .kind.value_counts()
        .to_frame()
        .to_markdown()
        if len(issues)
        else "none",
        "",
        "## Geography",
        "",
        f"* Birth/death places with coordinates: **{places.lat.notna().mean():.1%}** "
        f"({(places.coord_source != 'self').sum()} via the parent place, P131/P159).",
        f"* Institutions with coordinates: **{insts.lat.notna().mean():.1%}**.",
        "",
        "## Caveats",
        "",
        "* Wikidata reflects what editors have entered. Gaps are not random: older, European, "
        "male and famous mathematicians are better described. Read every statistic in this "
        "project as *Wikidata coverage* as well as history.",
        "* Dates keep Wikidata's precision code (9 = year, 8 = decade, 7 = century); "
        "century-precision dates are binned by their stored year.",
    ]
    rep = cfg.path("reports") / "data_quality.md"
    rep.write_text("\n".join(md) + "\n")
    issues.to_csv(cfg.path("reports") / "date_issues.csv", index=False)
    print(rates.to_string())
    print(f"date issues: {issues.qid.nunique()}  same-name: {len(same)}  cycles: {len(cycles)}")


if __name__ == "__main__":
    main()
