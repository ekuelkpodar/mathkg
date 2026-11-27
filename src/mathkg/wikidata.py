"""Wikidata entity access and claim parsing.

Entities are fetched with ``wbgetentities`` (50 per request) and stored *slimmed* in a
SQLite cache (``data/cache/entities.sqlite``): only the properties we use, with values
normalised and the qualifiers that carry dates. That keeps the cache small (full JSON for
Gauss alone is ~1 MB) while still making every rerun free and every interruption resumable.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from .config import load_config
from .http import CachedClient

log = logging.getLogger(__name__)

API = "https://www.wikidata.org/w/api.php"

PERSON_PROPS = [
    "P31",
    "P21",
    "P27",
    "P569",
    "P570",
    "P19",
    "P20",
    "P106",
    "P101",
    "P108",
    "P69",
    "P166",
    "P800",
    "P737",
    "P184",
    "P185",
    "P1066",
    "P802",
    "P18",
]
PLACE_PROPS = ["P31", "P625", "P17", "P131", "P159", "P571", "P576"]
QUALIFIERS = ["P580", "P582", "P585", "P512"]  # start, end, point in time, academic degree


# ----------------------------------------------------------------------------- values
def parse_time(value: dict[str, Any]) -> dict[str, int] | None:
    """Wikidata time value -> {"y": year, "p": precision}.

    Precision: 6 millennium, 7 century, 8 decade, 9 year, 10 month, 11 day.
    Years are signed (BCE negative), as Wikidata stores them.
    """
    t = value.get("time")
    if not t:
        return None
    sign = -1 if t[0] == "-" else 1
    try:
        year = int(t[1:].split("-", 1)[0]) * sign
    except ValueError:
        return None
    return {"y": year, "p": int(value.get("precision", 9))}


def parse_value(snak: dict[str, Any]) -> Any:
    if snak.get("snaktype") != "value":
        return None  # somevalue / novalue
    dv = snak["datavalue"]
    typ, v = dv["type"], dv["value"]
    if typ == "wikibase-entityid":
        return v.get("id") or f"Q{v['numeric-id']}"
    if typ == "time":
        return parse_time(v)
    if typ == "globecoordinate":
        return [round(v["latitude"], 5), round(v["longitude"], 5)]
    if typ == "monolingualtext":
        return v["text"]
    if typ == "quantity":
        return float(v["amount"])
    return v  # string, commonsMedia, external-id


def slim_claims(claims: dict[str, list], props: Iterable[str]) -> dict[str, list[dict]]:
    """Keep non-deprecated statements for ``props``; if any statement of a property is
    preferred, keep only the preferred ones (Wikidata's own 'truthy' semantics)."""
    out: dict[str, list[dict]] = {}
    for prop in props:
        stmts = [s for s in claims.get(prop, []) if s.get("rank") != "deprecated"]
        if any(s.get("rank") == "preferred" for s in stmts):
            stmts = [s for s in stmts if s.get("rank") == "preferred"]
        vals = []
        for s in stmts:
            v = parse_value(s["mainsnak"])
            if v is None:
                continue
            item: dict[str, Any] = {"v": v}
            quals = {}
            for q in QUALIFIERS:
                for qs in s.get("qualifiers", {}).get(q, []):
                    qv = parse_value(qs)
                    if qv is not None:
                        quals[q] = qv
                        break
            if quals:
                item["q"] = quals
            vals.append(item)
        if vals:
            out[prop] = vals
    return out


def slim_entity(e: dict[str, Any], props: Iterable[str]) -> dict[str, Any]:
    if "missing" in e:
        return {"id": e.get("id"), "missing": True}
    return {
        "id": e["id"],
        "label": e.get("labels", {}).get("en", {}).get("value"),
        "description": e.get("descriptions", {}).get("en", {}).get("value"),
        "enwiki": e.get("sitelinks", {}).get("enwiki", {}).get("title"),
        "claims": slim_claims(e.get("claims", {}), props),
    }


# ----------------------------------------------------------------------------- store
class EntityStore:
    """Slim-entity cache in SQLite, filled lazily from the Wikidata API."""

    def __init__(self, path: Path | None = None, client: CachedClient | None = None):
        cfg = load_config()
        self.path = path or cfg.path("cache") / "entities.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS entities (qid TEXT PRIMARY KEY, kind TEXT, json TEXT)"
        )
        self.db.execute("CREATE TABLE IF NOT EXISTS redirects (src TEXT PRIMARY KEY, dst TEXT)")
        self.client = client or CachedClient()
        self.batch = cfg["wikidata"]["entity_batch_size"]

    def known(self, kind: str | None = None) -> set[str]:
        q = "SELECT qid FROM entities" + (" WHERE kind=?" if kind else "")
        return {r[0] for r in self.db.execute(q, (kind,) if kind else ())}

    def redirects(self) -> dict[str, str]:
        return dict(self.db.execute("SELECT src, dst FROM redirects"))

    def ensure(self, qids: Iterable[str], kind: str) -> int:
        """Fetch any of ``qids`` not yet stored with at least this ``kind`` of detail.

        kind='person' stores PERSON_PROPS; kind='place' stores PLACE_PROPS;
        kind='label' stores only label/description. A richer kind satisfies a poorer one.
        """
        rank = {"label": 0, "place": 1, "person": 2}
        have = {
            q
            for q, k in self.db.execute("SELECT qid, kind FROM entities")
            if k == "missing" or rank[k] >= rank[kind]
        }
        have |= set(self.redirects())
        todo = sorted({q for q in qids if q and q not in have}, key=lambda q: int(q[1:]))
        props = {"person": PERSON_PROPS, "place": PLACE_PROPS, "label": []}[kind]
        api_props = "labels|descriptions|sitelinks" + ("|claims" if props else "")
        for i in range(0, len(todo), self.batch):
            chunk = todo[i : i + self.batch]
            res = self.client.get_json(
                API,
                params={
                    "action": "wbgetentities",
                    "ids": "|".join(chunk),
                    "props": api_props,
                    "languages": "en",
                    "sitefilter": "enwiki",
                    "format": "json",
                },
                use_cache=False,
            )
            rows, reds = [], []
            for key, e in res.get("entities", {}).items():
                s = slim_entity(e, props)
                real = s.get("id") or key
                if real != key:
                    reds.append((key, real))
                rows.append((real, "missing" if s.get("missing") else kind, json.dumps(s)))
            for r in res.get("entities", {}).values():
                if "redirects" in r:
                    reds.append((r["redirects"]["from"], r["redirects"]["to"]))
            self.db.executemany("INSERT OR REPLACE INTO entities VALUES (?,?,?)", rows)
            self.db.executemany("INSERT OR REPLACE INTO redirects VALUES (?,?)", reds)
            self.db.commit()
            if (i // self.batch) % 20 == 0:
                log.info("%s: %d/%d fetched", kind, i + len(chunk), len(todo))
        return len(todo)

    def get(self, qid: str) -> dict[str, Any] | None:
        qid = self.redirects().get(qid, qid)
        row = self.db.execute("SELECT json FROM entities WHERE qid=?", (qid,)).fetchone()
        return json.loads(row[0]) if row else None

    def iter(self, qids: Iterable[str] | None = None) -> Iterator[dict[str, Any]]:
        if qids is None:
            for (j,) in self.db.execute("SELECT json FROM entities"):
                yield json.loads(j)
            return
        red = self.redirects()
        for q in qids:
            e = self.get(red.get(q, q))
            if e:
                yield e
