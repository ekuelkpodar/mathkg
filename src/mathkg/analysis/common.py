from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import networkx as nx
import pandas as pd

from ..config import load_config
from ..graph import Tables, load_graphs

GAUSS, EULER, LEIBNIZ = "Q6722", "Q7604", "Q9047"
PATRIARCHS = {GAUSS: "Gauss", EULER: "Euler", LEIBNIZ: "Leibniz"}


@dataclass
class Context:
    t: Tables = field(default_factory=Tables.load)

    @cached_property
    def graphs(self) -> dict[str, nx.Graph]:
        return load_graphs()

    @cached_property
    def metrics(self) -> pd.DataFrame:
        return pd.read_parquet(load_config().processed / "node_metrics.parquet")

    @cached_property
    def people(self) -> pd.DataFrame:
        """People joined with metrics and attention (Wikipedia pageviews over a window).

        Attention source, in order of preference:
        * 12 months of monthly REST pageviews, if they cover >= 99% of roster articles;
        * otherwise 60 days of daily views from the action API (complete for everyone);
        * otherwise whatever partial data exists (NaN elsewhere).
        The chosen window is recorded in ``self.attention_window``.
        """
        p = self.t.people.merge(self.metrics, on="qid", how="left")
        d = load_config().processed
        roster_titles = set(p.loc[p.in_set, "wikipedia_title"].dropna())
        p["pageviews"] = float("nan")
        self.attention_window = "none"
        monthly = d / "pageviews.parquet"
        daily = d / "attention_60d.parquet"
        pv12 = (
            pd.read_parquet(monthly).groupby("wikipedia_title").views.sum()
            if monthly.exists()
            else None
        )
        cover12 = (
            len(roster_titles & set(pv12.index)) / max(1, len(roster_titles))
            if pv12 is not None
            else 0
        )
        if pv12 is not None and cover12 >= 0.99:
            p["pageviews"] = p.wikipedia_title.map(pv12).astype(float)
            self.attention_window = "12 months"
        elif daily.exists():
            pv60 = pd.read_parquet(daily).set_index("wikipedia_title").views_60d
            p["pageviews"] = p.wikipedia_title.map(pv60).astype(float)
            self.attention_window = "60 days"
        elif pv12 is not None:
            p["pageviews"] = p.wikipedia_title.map(pv12).astype(float)
            self.attention_window = f"12 months (partial, {cover12:.0%} of articles)"
        return p

    @cached_property
    def roster_people(self) -> pd.DataFrame:
        return self.people[self.people.in_set].copy()

    def name(self, qid: str) -> str:
        return self.t.label.get(qid) or qid
