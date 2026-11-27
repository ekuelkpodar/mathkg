"""Shared chart style: editorial, quiet, one accent. Every figure is saved as PNG + SVG
(text kept as text in SVG) next to a JSON payload the web app reads.

Palette: validated with the dataviz skill's checker (orange, blue, aqua pass all-pairs CVD
in light and dark). Orange is the single accent; everything else is ink and gray.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import load_config

ACCENT = "#e4602a"
SERIES = ["#f47230", "#257de0", "#00b894"]  # validated order; cap at 3 for scatter/maps
INK = "#1d1b18"
INK_2 = "#5f5a52"
GRID = "#e6e1d8"
PAPER = "#faf8f4"
MUTED = "#b9b2a6"
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

SERIF = ["Iowan Old Style", "Charter", "Georgia", "DejaVu Serif"]
SANS = ["Avenir Next", "Helvetica Neue", "Helvetica", "DejaVu Sans"]


def setup() -> None:
    mpl.rcParams.update(
        {
            "figure.facecolor": PAPER,
            "axes.facecolor": PAPER,
            "savefig.facecolor": PAPER,
            "font.family": "sans-serif",
            "font.sans-serif": SANS,
            "font.serif": SERIF,
            "font.size": 10.5,
            "text.color": INK,
            "axes.labelcolor": INK_2,
            "axes.edgecolor": GRID,
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "axes.axisbelow": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "xtick.color": INK_2,
            "ytick.color": INK_2,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "axes.titlelocation": "left",
            "axes.titlesize": 12,
            "axes.titleweight": "regular",
            "legend.frameon": False,
            "lines.linewidth": 2.0,
            "svg.fonttype": "none",
            "figure.dpi": 110,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def titled(
    fig,
    title: str,
    subtitle: str = "",
    source: str = "Source: Wikidata (CC0), Wikimedia pageviews",
    top: float = 0.84,
) -> None:
    """Editorial header in figure coordinates (serif headline, sans dek, small source line).
    Owns the layout: call it last, after all axes are drawn."""
    fig.tight_layout(rect=(0, 0.05, 1, top))
    fig.text(0.01, 0.985, title, family="serif", fontsize=17, color=INK, ha="left", va="top")
    if subtitle:
        fig.text(
            0.01,
            0.985 - 0.075 * 5.4 / fig.get_figheight(),
            subtitle,
            fontsize=10.5,
            color=INK_2,
            ha="left",
            va="top",
        )
    fig.text(0.01, 0.01, source, fontsize=8, color=MUTED, ha="left", va="bottom")


def end_labels(ax, xs, ys, labels, min_gap: float | None = None, **kw) -> None:
    """Direct labels at line ends, nudged apart vertically so they never overlap."""
    lo, hi = ax.dataLim.y0, ax.dataLim.y1  # data range: get_ylim may not be autoscaled yet
    gap = min_gap if min_gap is not None else (hi - lo) * 0.075
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    placed: list[float] = []
    pos = [0.0] * len(ys)
    for i in order:
        y = ys[i]
        if placed and y - placed[-1] < gap:
            y = placed[-1] + gap
        placed.append(y)
        pos[i] = y
    for x, y, yp, lab in zip(xs, ys, pos, labels, strict=True):
        ax.annotate(
            lab,
            (x, y),
            xytext=(x, yp),
            textcoords="data",
            fontsize=9.5,
            va="center",
            ha="left",
            color=INK,
            annotation_clip=False,
            **kw,
        )


def thousands(ax, axis: str = "x") -> None:
    from matplotlib.ticker import FuncFormatter

    fmt = FuncFormatter(lambda v, _: f"{v:,.0f}")
    (ax.xaxis if axis == "x" else ax.yaxis).set_major_formatter(fmt)


def shorten(s: str, n: int = 24) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _jsonable(o: Any) -> Any:
    if isinstance(o, pd.DataFrame):
        return json.loads(o.to_json(orient="records"))
    if isinstance(o, pd.Series):
        return json.loads(o.to_json())
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else round(float(o), 6)
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(type(o))


def save(fig, name: str, data: dict | None = None, alt: str = "") -> Path:
    """Write reports/figures/<name>.png|svg and web/public/data/findings/<name>.json."""
    cfg = load_config()
    out = cfg.figures
    fig.savefig(out / f"{name}.png")
    fig.savefig(out / f"{name}.svg")
    plt.close(fig)
    if data is not None:
        d = cfg.web_data / "findings"
        d.mkdir(parents=True, exist_ok=True)
        payload = {"id": name, "alt": alt, **data}
        (d / f"{name}.json").write_text(
            json.dumps(payload, default=_jsonable, ensure_ascii=False, separators=(",", ":"))
        )
    return out / f"{name}.png"
