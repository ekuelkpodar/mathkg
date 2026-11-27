"""Open Graph preview image (1200x630) drawn from the real network layout."""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
import numpy as np

from . import viz
from .config import load_config


def main() -> None:
    cfg = load_config()
    net = json.loads((cfg.web_data / "network.json").read_text())
    summary = json.loads((cfg.web_data / "summary.json").read_text())
    nodes = net["nodes"]
    xy = np.array([[n[2], n[3]] for n in nodes])
    size = np.array([n[5] or 0 for n in nodes], dtype=float)
    xy = (xy - xy.mean(0)) / xy.std(0)

    viz.setup()
    paper, ink = "#141311", "#ece7df"
    fig = plt.figure(figsize=(12, 6.3), dpi=100, facecolor=paper)
    ax = fig.add_axes([0.42, -0.05, 0.62, 1.1])
    ax.set_facecolor(paper)
    ax.axis("off")
    for u, v in net["edges"]:
        ax.plot(*xy[[u, v]].T, color="#3a3631", lw=0.3, zorder=1)
    big = size > np.quantile(size, 0.97)
    ax.scatter(*xy[~big].T, s=2 + np.sqrt(size[~big]), color="#8a8378", alpha=0.6, lw=0, zorder=2)
    ax.scatter(*xy[big].T, s=6 + 2 * np.sqrt(size[big]), color="#f0804c", lw=0, zorder=3)
    lim = np.quantile(np.abs(xy), 0.995)
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    c = summary["counts"]
    fig.text(0.06, 0.70, "The Mathematicians’", family="serif", fontsize=46, color=ink)
    fig.text(0.06, 0.57, "Atlas", family="serif", fontsize=46, color="#f59a6c", style="italic")
    fig.text(
        0.06,
        0.42,
        f"{c['roster']:,} mathematicians · {c['lineage_links']:,} doctoral links",
        fontsize=17,
        color="#b2aa9d",
    )
    fig.text(
        0.06,
        0.36,
        "Who trained whom, where mathematics moved,\nand who history overlooked.",
        fontsize=17,
        color="#b2aa9d",
        va="top",
        linespacing=1.4,
    )
    fig.text(0.06, 0.08, "A knowledge graph built from Wikidata", fontsize=12, color="#847c70")
    fig.savefig(cfg.web_data.parent / "og-image.png", facecolor=paper, dpi=100)
    print("wrote", cfg.web_data.parent / "og-image.png")


if __name__ == "__main__":
    main()
