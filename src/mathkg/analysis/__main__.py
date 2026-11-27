"""Run every Phase 2 analysis: ``python -m mathkg.analysis [name ...]``."""

from __future__ import annotations

import json
import logging
import sys

from ..config import load_config
from . import eponyms, fame, gender, genealogy, institutions, migration
from .common import Context

MODULES = {
    "genealogy": genealogy,
    "migration": migration,
    "institutions": institutions,
    "fame": fame,
    "gender": gender,
    "eponyms": eponyms,
}


def main(names: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ctx = Context()
    out = load_config().path("reports") / "findings.json"
    findings = json.loads(out.read_text()) if out.exists() else {}
    for name in names or list(MODULES):
        logging.info("analysis: %s", name)
        findings[name] = MODULES[name].run(ctx)
        print(
            f"== {name}\n{json.dumps(findings[name], indent=1, default=str, ensure_ascii=False)[:2500]}"
        )
    out.write_text(json.dumps(findings, indent=1, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
