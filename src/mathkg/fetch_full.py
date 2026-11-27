"""Pull the complete list of mathematicians (P106=Q170790) with an English Wikipedia article.

The seed CSV stopped at LIMIT 10000. We page by numeric QID ranges instead of OFFSET
(large OFFSETs time out on WDQS) and union the result with the seed, flagging ``in_seed``.
"""

from __future__ import annotations

import logging

import pandas as pd

from . import sparql
from .config import load_config
from .http import CachedClient
from .seed import load_seed, title_from_url

log = logging.getLogger(__name__)

PAGE_QUERY = """
SELECT ?p ?article WHERE {{
  ?p wdt:P106 wd:{occ} .
  ?article schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> .
  BIND(xsd:integer(STRAFTER(STR(?p), "Q")) AS ?n)
  FILTER(?n >= {lo} && ?n < {hi})
}}
"""


def fetch_full(client: CachedClient | None = None) -> pd.DataFrame:
    cfg = load_config()
    client = client or CachedClient()
    occ = cfg["wikidata"]["occupation"]
    rows = []
    for lo, hi in cfg["wikidata"]["qid_pages"]:
        page = sparql.run(client, PAGE_QUERY.format(occ=occ, lo=lo, hi=hi))
        log.info("QID range [%s, %s): %d rows", lo, hi, len(page))
        rows += page
    full = pd.DataFrame(rows).rename(columns={"p": "qid", "article": "wikipedia_url"})
    full = full.drop_duplicates("qid")
    full["wikipedia_title"] = full["wikipedia_url"].map(title_from_url)
    return full


def build_roster() -> pd.DataFrame:
    cfg = load_config()
    seed = load_seed(cfg.path("seed_csv"))
    full = fetch_full()
    roster = full.merge(
        seed[["qid", "name", "wikipedia_url", "wikipedia_title"]],
        on="qid",
        how="outer",
        suffixes=("", "_seed"),
        indicator=True,
    )
    roster["in_seed"] = roster["_merge"].isin(["both", "right_only"])
    roster["in_full"] = roster["_merge"].isin(["both", "left_only"])
    for c in ("wikipedia_url", "wikipedia_title"):
        roster[c] = roster[c].fillna(roster[f"{c}_seed"])
    roster = roster.rename(columns={"name": "seed_name"})
    roster = roster[["qid", "seed_name", "wikipedia_url", "wikipedia_title", "in_seed", "in_full"]]
    roster = roster.sort_values("qid", key=lambda s: s.str[1:].astype(int)).reset_index(drop=True)
    return roster


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    roster = build_roster()
    out = load_config().processed / "roster.parquet"
    roster.to_parquet(out, index=False)
    n_seed, n_full = roster.in_seed.sum(), roster.in_full.sum()
    both = (roster.in_seed & roster.in_full).sum()
    print(f"seed CSV: {n_seed:,}  full WDQS set: {n_full:,}  overlap: {both:,}")
    print(
        f"new (not in seed): {n_full - both:,}   seed no longer matching query: {n_seed - both:,}"
    )
    print(f"roster total: {len(roster):,} -> {out}")


if __name__ == "__main__":
    main()
