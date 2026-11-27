"""Project configuration: a thin, typed view over ``config.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    raw: dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def path(self, key: str) -> Path:
        """Resolve a path from the ``paths`` section relative to the project root."""
        p = ROOT / self.raw["paths"][key]
        if key != "seed_csv":
            p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def processed(self) -> Path:
        return self.path("processed")

    @property
    def figures(self) -> Path:
        p = self.path("reports") / "figures"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def web_data(self) -> Path:
        return self.path("web_data")

    def siblings(self) -> dict[str, Path]:
        """Sibling discipline CSVs that are configured *and* exist on disk."""
        out = {}
        for name, rel in (self.raw["paths"].get("siblings") or {}).items():
            if rel:
                p = (ROOT / rel).resolve()
                if p.exists():
                    out[name] = p
        return out


@lru_cache(maxsize=1)
def load_config(path: str | Path | None = None) -> Config:
    p = Path(path) if path else ROOT / "config.yaml"
    with open(p) as f:
        return Config(yaml.safe_load(f))
