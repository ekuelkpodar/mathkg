"""Load the raw scraped CSV (never modified) into a tidy frame keyed on QID."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

import pandas as pd

QID_RE = re.compile(r"^Q\d+$")

RAW_COLUMNS = {
    "item-link": "qid",
    "tablescraper-selected-row": "name",
    "item-link href 2": "wikipedia_url",
}


def title_from_url(url: str | None) -> str | None:
    """'https://en.wikipedia.org/wiki/Jos%C3%A9_X' -> 'José X' (spaces, not underscores)."""
    if not isinstance(url, str) or "/wiki/" not in url:
        return None
    return unquote(url.split("/wiki/", 1)[1]).replace("_", " ")


def normalize_qid(value: str) -> str:
    """Accept 'wd:Q42', 'Q42' or a full entity URL; return 'Q42'."""
    v = str(value).strip().rsplit("/", 1)[-1].removeprefix("wd:")
    if not QID_RE.match(v):
        raise ValueError(f"not a QID: {value!r}")
    return v


def load_seed(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str)
    df = df[list(RAW_COLUMNS)].rename(columns=RAW_COLUMNS)
    df["qid"] = df["qid"].map(normalize_qid)
    # 17 rows carry the bare QID instead of a label: treat as unlabeled.
    df.loc[df["name"].fillna("").str.match(QID_RE), "name"] = None
    df["wikipedia_title"] = df["wikipedia_url"].map(title_from_url)
    if df["qid"].duplicated().any():
        raise ValueError("duplicate QIDs in seed CSV")
    return df.reset_index(drop=True)
