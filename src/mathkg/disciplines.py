"""Phase 6: combined science graph. Runs only when sibling CSV paths are set in config.yaml.

Each sibling CSV (physics / chemistry / biology) is read, its QIDs auto-detected, run through
the same entity store, and merged with the mathematicians on QID. Output: overlaps (exact
intersections, for a Venn/UpSet view), polymaths, and advisors whose students span fields.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from itertools import combinations

import matplotlib.pyplot as plt
import pandas as pd

from . import viz
from .config import load_config
from .enrich import global_advisor_edges
from .http import CachedClient
from .wikidata import EntityStore

log = logging.getLogger(__name__)
QID = re.compile(r"Q\d+")


def read_qids(path) -> set[str]:
    """Find the column that holds Wikidata QIDs (wd:Q.., Q.., or entity URLs)."""
    df = pd.read_csv(path, dtype=str)
    best, best_n = None, 0
    for c in df.columns:
        s = df[c].dropna().astype(str)
        n = s.str.fullmatch(r"(wd:)?Q\d+|https?://www\.wikidata\.org/entity/Q\d+").sum()
        if n > best_n:
            best, best_n = c, n
    if best is None:
        raise ValueError(f"no QID column in {path}")
    return {QID.search(v).group(0) for v in df[best].dropna() if QID.search(v)}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    sib = cfg.siblings()
    if not sib:
        print("No sibling datasets configured; skipping Phase 6.")
        return
    roster = set(pd.read_parquet(cfg.processed / "roster.parquet").qid)
    members: dict[str, set[str]] = {"mathematics": roster}
    for name, path in sib.items():
        members[name] = read_qids(path)
        log.info("%s: %d QIDs from %s", name, len(members[name]), path)

    client = CachedClient()
    store = EntityStore(client=client)
    everyone = set().union(*members.values())
    store.ensure(everyone, "person")
    red = store.redirects()
    members = {k: {red.get(q, q) for q in v} for k, v in members.items()}
    everyone = set().union(*members.values())

    disc_of: dict[str, list[str]] = defaultdict(list)
    for d, qs in members.items():
        for q in qs:
            disc_of[q].append(d)

    # exact intersections (UpSet-style)
    combo = Counter(tuple(sorted(v)) for v in disc_of.values())
    overlaps = [{"sets": list(k), "size": n} for k, n in combo.most_common() if n > 0]

    # people info
    info = {}
    for e in store.iter(sorted(everyone)):
        if e.get("missing"):
            continue
        c = e["claims"]
        info[e["id"]] = {
            "name": e.get("label") or e.get("enwiki") or e["id"],
            "birth": (c.get("P569") or [{}])[0].get("v", {}).get("y") if c.get("P569") else None,
            "awards": len(c.get("P166", [])),
            "students": len(c.get("P185", [])),
        }
    pv_path = cfg.processed / "pageviews.parquet"
    people = pd.read_parquet(cfg.processed / "people.parquet")[["qid", "wikipedia_title"]]
    pv = {}
    if pv_path.exists():
        views = pd.read_parquet(pv_path).groupby("wikipedia_title").views.sum()
        pv = dict(zip(people.qid, people.wikipedia_title.map(views), strict=True))

    poly = [q for q, ds in disc_of.items() if len(ds) >= 2 and q in info]
    poly.sort(key=lambda q: (-len(disc_of[q]), -(pv.get(q) or 0), -info[q]["awards"]))
    polymaths = [
        {
            "qid": q,
            "name": info[q]["name"],
            "disciplines": sorted(disc_of[q]),
            "pageviews": int(pv.get(q) or 0),
        }
        for q in poly[:60]
    ]

    # connectors: advisors whose doctoral students come from several disciplines
    adv = global_advisor_edges(client)
    adv = adv[adv.prop.isin(["P184", "P185"])].drop_duplicates(["advisor", "student"])
    adv = adv[adv.student.isin(everyone)]
    rows = []
    for a, grp in adv.groupby("advisor"):
        by = Counter(d for s in grp.student for d in disc_of[s])
        if len(by) >= 2 and a in info:
            rows.append((a, len(by), sum(by.values()), dict(by)))
    rows.sort(key=lambda r: (-r[1], -r[2]))
    connectors = [
        {
            "qid": a,
            "name": info[a]["name"],
            "disciplines": sorted(disc_of.get(a, [])),
            "students_by_discipline": by,
        }
        for a, _, _, by in rows[:40]
    ]

    # cross-discipline doctoral links: share of advisor->student pairs that cross fields
    cross = Counter()
    for r in adv.itertuples():
        for da in disc_of.get(r.advisor, []):
            for ds in disc_of.get(r.student, []):
                cross[(da, ds)] += 1
    pair_rows = [
        {"advisor_field": a, "student_field": b, "links": n} for (a, b), n in cross.most_common()
    ]

    counts = {d: len(v) for d, v in members.items()}
    pairwise = {f"{a} & {b}": len(members[a] & members[b]) for a, b in combinations(members, 2)}
    out = {
        "disciplines": list(members),
        "counts": counts,
        "pairwise": pairwise,
        "overlaps": overlaps,
        "polymaths": polymaths,
        "connectors": connectors,
        "advisor_student_fields": pair_rows,
        "people_total": len(everyone),
        "in_two_or_more": len(poly),
    }
    (cfg.web_data / "disciplines.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    )

    viz.setup()
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ov = [o for o in overlaps if len(o["sets"]) >= 2][:10][::-1]
    labels = [" + ".join(o["sets"]) for o in ov]
    ax.barh(labels, [o["size"] for o in ov], color=viz.MUTED, height=0.6)
    ax.barh(labels[-1:], [ov[-1]["size"]], color=viz.ACCENT, height=0.6)
    for y, o in enumerate(ov):
        ax.text(o["size"], y, f" {o['size']:,}", va="center", fontsize=9, color=viz.INK_2)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("people in exactly these disciplines")
    viz.titled(
        fig,
        "Where the sciences overlap",
        f"{len(everyone):,} scientists from four Wikidata occupation lists, merged on QID · {len(poly):,} in two or more",
    )
    viz.save(fig, "disciplines", None)
    print(
        json.dumps(
            {
                "counts": counts,
                "pairwise": pairwise,
                "in_two_or_more": len(poly),
                "top_polymaths": [p["name"] for p in polymaths[:8]],
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
