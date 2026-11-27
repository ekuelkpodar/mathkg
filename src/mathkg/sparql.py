"""Minimal SPARQL helpers over the cached client, with adaptive range paging."""

from __future__ import annotations

import logging

import requests

from .http import CachedClient

log = logging.getLogger(__name__)

WDQS = "https://query.wikidata.org/sparql"
MIN_SPAN = 250_000  # don't bisect QID ranges below this


def run(client: CachedClient, query: str) -> list[dict[str, str]]:
    """Run a SELECT query; return rows as {var: value} with entity URIs shortened to QIDs."""
    res = client.post_json(
        WDQS,
        data={"query": query, "format": "json"},
        headers={"Accept": "application/sparql-results+json"},
    )
    rows = []
    for b in res["results"]["bindings"]:
        row = {}
        for k, v in b.items():
            val = v["value"]
            if v["type"] == "uri" and val.startswith("http://www.wikidata.org/entity/"):
                val = val.rsplit("/", 1)[-1]
            row[k] = val
        rows.append(row)
    return rows


def run_paged(client: CachedClient, template: str, ranges: list[list[int]], **fmt) -> list[dict]:
    """Run ``template`` (with {lo}/{hi} placeholders) over QID ranges. A range whose query
    times out (WDQS returns truncated JSON or 5xx) is split in half, recursively."""
    rows: list[dict] = []
    stack = [tuple(r) for r in reversed(ranges)]
    while stack:
        lo, hi = stack.pop()
        try:
            page = run(client, template.format(lo=lo, hi=hi, **fmt))
        except (requests.JSONDecodeError, requests.HTTPError, RuntimeError) as e:
            hi_eff = min(hi, 200_000_000)
            if hi_eff - lo <= MIN_SPAN:
                raise
            mid = (lo + hi_eff) // 2
            log.warning("range [%d,%d) failed (%s); splitting at %d", lo, hi, type(e).__name__, mid)
            stack += [(mid, hi), (lo, mid)]
            continue
        log.info("range [%d,%d): %d rows", lo, hi, len(page))
        rows += page
    return rows
