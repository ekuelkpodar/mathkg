"""Wikipedia attention layer: monthly pageviews (last N full months) and article length.

Pageviews: Wikimedia REST API, one request per article (no batch endpoint), 1 req/s.
Length:    MediaWiki action API ``prop=info``, 50 titles per request.
"""

from __future__ import annotations

import datetime as dt
import logging
from urllib.parse import quote

import pandas as pd

from .config import load_config
from .http import CachedClient

log = logging.getLogger(__name__)

PV_URL = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
    "en.wikipedia/all-access/user/{title}/monthly/{start}/{end}"
)
WP_API = "https://en.wikipedia.org/w/api.php"


def month_window(n_months: int, today: dt.date | None = None) -> tuple[str, str]:
    """The last ``n_months`` *complete* calendar months as (YYYYMMDD start, YYYYMMDD end)."""
    today = today or dt.date.today()
    end = today.replace(day=1) - dt.timedelta(days=1)  # last day of previous month
    y, m = end.year, end.month - n_months + 1
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y:04d}{m:02d}01", end.strftime("%Y%m%d")


def pageviews(
    client: CachedClient, titles: list[str], n_months: int, budget_s: float | None = None
) -> pd.DataFrame:
    """Monthly views per article. Stops after ``budget_s`` seconds of wall-clock time; cached
    responses are free, so the next run resumes where this one stopped."""
    import time

    start, end = month_window(n_months)
    rows = []
    t0 = time.monotonic()
    for i, t in enumerate(titles):
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            log.warning(
                "monthly pageviews: time budget reached at %d/%d; rerun to resume", i, len(titles)
            )
            break
        url = PV_URL.format(title=quote(t.replace(" ", "_"), safe=""), start=start, end=end)
        res = client.get_json(url, allow_404=True)
        for item in res.get("items", []):
            rows.append(
                {"wikipedia_title": t, "month": item["timestamp"][:6], "views": item["views"]}
            )
        if i % 500 == 0:
            log.info("pageviews %d/%d (cache hits %d)", i, len(titles), client.stats["hit"])
    return pd.DataFrame(rows, columns=["wikipedia_title", "month", "views"])


def article_info(client: CachedClient, titles: list[str]) -> pd.DataFrame:
    rows = []
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        res = client.get_json(
            WP_API,
            params={
                "action": "query",
                "prop": "info",
                "titles": "|".join(batch),
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
        )
        q = res.get("query", {})
        # map requested title -> final title through normalisation and redirects
        back = {}
        for k in ("normalized", "redirects"):
            for m in q.get(k, []):
                back[m["to"]] = back.get(m["from"], m["from"])
        for p in q.get("pages", []):
            if p.get("missing"):
                continue
            rows.append(
                {
                    "wikipedia_title": back.get(p["title"], p["title"]),
                    "article_title_resolved": p["title"],
                    "article_length": p.get("length"),
                }
            )
    return pd.DataFrame(rows)


def _pageviews_60d_batch(client: CachedClient, batch: list[str]) -> list[dict]:
    params = {
        "action": "query",
        "prop": "pageviews",
        "titles": "|".join(batch),
        "pvipdays": 60,
        "redirects": 1,
        "format": "json",
        "formatversion": 2,
    }
    back: dict[str, str] = {}
    rows = []
    while True:
        res = client.get_json(WP_API, params=params)
        q = res.get("query", {})
        for k in ("normalized", "redirects"):
            for m in q.get(k, []):
                back[m["to"]] = back.get(m["from"], m["from"])
        for pg in q.get("pages", []):
            pv = pg.get("pageviews")
            if pv:
                rows.append(
                    {
                        "wikipedia_title": back.get(pg["title"], pg["title"]),
                        "views_60d": int(sum(v or 0 for v in pv.values())),
                        "days": len(pv),
                    }
                )
        if "continue" not in res:
            return rows
        params = {**params, **res["continue"]}


def pageviews_60d(client: CachedClient, titles: list[str], workers: int = 1) -> pd.DataFrame:
    """Daily views for the last 60 days via the MediaWiki action API (``prop=pageviews``).

    The API returns data for ~5 of 50 titles per call and continues, and each call takes
    ~3 s server-side, so a few batches run concurrently. The client's per-host throttle still
    caps the request *rate* at the configured 1/s. Used as the attention measure when the
    12-month REST data is incomplete (that endpoint has no batch mode and was throttled to
    ~15 requests/minute during the build)."""
    from concurrent.futures import ThreadPoolExecutor

    batches = [titles[i : i + 50] for i in range(0, len(titles), 50)]
    rows: list[dict] = []
    with ThreadPoolExecutor(workers) as pool:
        for n, part in enumerate(pool.map(lambda b: _pageviews_60d_batch(client, b), batches)):
            rows += part
            if n % 25 == 0:
                log.info("pageviews (60 days): batch %d/%d", n + 1, len(batches))
    df = pd.DataFrame(rows, columns=["wikipedia_title", "views_60d", "days"])
    # continuation can return a page twice (first without data): keep the fullest record
    return df.sort_values("days").drop_duplicates("wikipedia_title", keep="last")


def attention_main() -> None:
    """``python -m mathkg.wikipedia attention``: fast 60-day attention for every article."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    roster = pd.read_parquet(cfg.processed / "roster.parquet")
    titles = sorted(roster["wikipedia_title"].dropna().unique())
    df = pageviews_60d(CachedClient(), titles)
    df.to_parquet(cfg.processed / "attention_60d.parquet", index=False)
    log.info("60-day pageviews for %d/%d articles", len(df), len(titles))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    client = CachedClient()
    roster = pd.read_parquet(cfg.processed / "roster.parquet")
    titles = sorted(roster["wikipedia_title"].dropna().unique())
    info = article_info(client, titles)
    info.to_parquet(cfg.processed / "article_info.parquet", index=False)
    log.info("article info: %d rows", len(info))
    # follow redirects so pageviews are counted on the live article
    resolved = dict(zip(info.wikipedia_title, info.article_title_resolved, strict=True))
    budget = cfg["wikipedia"].get("monthly_budget_minutes")
    pv = pageviews(
        client,
        sorted({resolved.get(t, t) for t in titles}),
        cfg["wikipedia"]["pageviews_months"],
        budget_s=None if budget is None else 60 * float(budget),
    )
    inv = {v: k for k, v in resolved.items()}
    pv["wikipedia_title"] = pv["wikipedia_title"].map(lambda t: inv.get(t, t))
    pv.to_parquet(cfg.processed / "pageviews.parquet", index=False)
    log.info("pageviews: %d rows for %d articles", len(pv), pv.wikipedia_title.nunique())


if __name__ == "__main__":
    import sys

    attention_main() if sys.argv[1:] == ["attention"] else main()
