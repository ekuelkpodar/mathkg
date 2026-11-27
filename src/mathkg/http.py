"""A polite, cached HTTP client for Wikimedia APIs.

* Descriptive User-Agent (from config).
* Per-host minimum interval between requests (default 1 req/s).
* Exponential backoff on 429/5xx, honouring ``Retry-After``.
* Every successful response is cached on disk keyed by (method, url, params, body),
  so a rerun is free and an interrupted run resumes where it stopped.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from .config import load_config

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class CachedClient:
    def __init__(self, cache_dir: Path | None = None, cfg: dict[str, Any] | None = None):
        conf = load_config()
        self.cfg = cfg or conf["http"]
        self.cache_dir = cache_dir or conf.path("cache")
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.cfg["user_agent"]
        self._last: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self.stats = {"hit": 0, "miss": 0, "retry": 0}

    # ------------------------------------------------------------------ cache
    def _key(self, method: str, url: str, params: dict | None, data: dict | None) -> Path:
        blob = json.dumps([method, url, params or {}, data or {}], sort_keys=True)
        h = hashlib.sha1(blob.encode()).hexdigest()
        host = urlparse(url).netloc.replace(":", "_")
        return self.cache_dir / host / h[:2] / f"{h}.json"

    def cached(self, method: str, url: str, params=None, data=None) -> bool:
        return self._key(method, url, params, data).exists()

    # ------------------------------------------------------------- throttling
    def _throttle(self, host: str) -> None:
        lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            interval = self.cfg["min_interval_s"].get(host, 1.0)
            wait = self._last.get(host, 0.0) + interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last[host] = time.monotonic()

    # ---------------------------------------------------------------- request
    def request_json(
        self,
        method: str,
        url: str,
        params: dict | None = None,
        data: dict | None = None,
        headers: dict | None = None,
        allow_404: bool = False,
        use_cache: bool = True,
    ) -> Any:
        path = self._key(method, url, params, data)
        if use_cache and path.exists():
            self.stats["hit"] += 1
            return json.loads(path.read_text())

        host = urlparse(url).netloc
        for attempt in range(self.cfg["max_retries"] + 1):
            self._throttle(host)
            try:
                r = self.session.request(
                    method,
                    url,
                    params=params,
                    data=data,
                    headers=headers,
                    timeout=self.cfg["timeout_s"],
                )
            except requests.RequestException as e:
                status, retry_after = None, None
                log.warning("network error %s on %s (attempt %d)", e, host, attempt)
            else:
                status = r.status_code
                if status == 200:
                    payload = r.json()
                    self.stats["miss"] += 1
                    if not use_cache:
                        return payload
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(payload))
                    tmp.replace(path)  # atomic: never leave a half-written cache file
                    return payload
                if status == 404 and allow_404:
                    payload = {"_status": 404}
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(payload))
                    return payload
                if status not in RETRY_STATUS:
                    r.raise_for_status()
                retry_after = r.headers.get("Retry-After")
            self.stats["retry"] += 1
            delay = min(self.cfg["backoff_cap_s"], self.cfg["backoff_base_s"] * 2**attempt)
            if retry_after and str(retry_after).isdigit():
                delay = max(delay, float(retry_after))
            elif status == 429 and "query.wikidata.org" in host:
                delay = max(delay, 61.0)  # WDQS outage mode: 1 req/min
            log.warning(
                "HTTP %s from %s; sleeping %.0fs (attempt %d)", status, host, delay, attempt
            )
            time.sleep(delay)
        raise RuntimeError(f"giving up on {url} after {self.cfg['max_retries']} retries")

    def get_json(self, url: str, params: dict | None = None, **kw) -> Any:
        return self.request_json("GET", url, params=params, **kw)

    def post_json(self, url: str, data: dict, **kw) -> Any:
        return self.request_json("POST", url, data=data, **kw)
