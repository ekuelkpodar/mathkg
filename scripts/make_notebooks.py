"""Generate one thin notebook per Phase 2 question. The logic lives in src/mathkg/analysis;
the notebooks narrate it, show the figure and leave room to poke at the tables.
Run `make notebooks` afterwards to execute them in place."""

from pathlib import Path

import nbformat as nbf

SETUP = """import os, sys
from pathlib import Path
os.chdir(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd())
import pandas as pd
from IPython.display import Image, display
from mathkg.analysis.common import Context
ctx = Context()
pd.set_option("display.max_colwidth", 60)"""

NOTEBOOKS = {
    "01_who_trained_whom": (
        "Who trained whom",
        "genealogy",
        """
The doctoral-advisor graph (P184/P185) across all of Wikidata, restricted to the connected
components that touch our mathematicians. Questions: the largest groups connected by training,
the ancestors with the most descendants, the longest unbroken chain, and how many people trace
back to Gauss, Euler or Leibniz.""",
        [
            "m = ctx.metrics.merge(ctx.t.people[['qid', 'display_name']], on='qid')\nm.nlargest(20, 'descendants')[['display_name', 'descendants', 'n_students', 'generation']]",
            "# generation depth distribution for roster mathematicians\nctx.roster_people.generation.describe()",
        ],
    ),
    "02_where_mathematics_moved": (
        "Where mathematics moved",
        "migration",
        """
Birthplace -> employer flows by decade and the top centres per century. We *check* the
familiar story (Paris and Göttingen, then Princeton and the US) rather than assume it.""",
        [
            "from mathkg.analysis.migration import career_moves\nmv = career_moves(ctx)\nmv.groupby('century').institution.value_counts().groupby(level=0).head(5)",
            "mv.year_imputed.mean()  # share of appointments whose year is estimated (birth + 35)",
        ],
    ),
    "03_institution_network": (
        "The institution network",
        "institutions",
        """
A person–institution graph (employer + educated at) projected onto institution–institution
links weighted by shared people. PageRank, betweenness and Louvain communities.""",
        [
            "im = pd.read_parquet('data/processed/institution_metrics.parquet')\nim.nlargest(15, 'betweenness')[['label', 'country', 'people', 'pagerank', 'betweenness', 'community']]",
        ],
    ),
    "04_fame_vs_influence": (
        "Fame vs. influence",
        "fame",
        """
Structural influence (mean percentile of KG PageRank, betweenness and academic descendants)
against Wikipedia pageviews (12 months where fetched, otherwise the last 60 days). Who is overlooked, and who is famous but peripheral?""",
        [
            "from mathkg.analysis.fame import scores\ns = scores(ctx)\ns.nsmallest(15, 'residual')[['display_name', 'pageviews', 'influence', 'residual']]",
        ],
    ),
    "05_gender_over_time": (
        "Gender representation over time",
        "gender",
        """
Share of women by birth decade, field and award, with Wilson intervals. **This measures
Wikidata coverage as much as history**: who gets an item, an English article and the
'mathematician' occupation is itself shaped by bias.""",
        [
            "import json\nf = json.load(open('web/public/data/findings/gender.json'))\npd.DataFrame(f['by_award']).sort_values('pct', ascending=False).head(15)",
        ],
    ),
    "06_eponyms_and_awards": (
        "Eponyms and awards",
        "eponyms",
        """
Who has the most things named after them (reverse P138), at what age the Fields, Abel and Wolf
prizes arrive, and whether prize winners sit closer together in the training graph than
birth-decade-matched random mathematicians.""",
        [
            "import json\nf = json.load(open('web/public/data/findings/eponyms.json'))\npd.DataFrame(f['top']).head(20)",
        ],
    ),
}

out = Path("notebooks")
out.mkdir(exist_ok=True)
for fname, (title, module, intro, extra) in NOTEBOOKS.items():
    nb = nbf.v4.new_notebook()
    nb.cells = [
        nbf.v4.new_markdown_cell(
            f"# {title}\n{intro.strip()}\n\nAll logic lives in `src/mathkg/analysis/{module}.py`; this notebook runs it and shows the result."
        ),
        nbf.v4.new_code_cell(SETUP),
        nbf.v4.new_code_cell(
            f"from mathkg.analysis import {module}\nresult = {module}.run(ctx)\nresult"
        ),
        nbf.v4.new_code_cell(f"display(Image('reports/figures/{module}.png'))"),
        nbf.v4.new_markdown_cell("## Explore"),
        *[nbf.v4.new_code_cell(c) for c in extra],
    ]
    nb.metadata["kernelspec"] = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    nbf.write(nb, out / f"{fname}.ipynb")
    print("wrote", out / f"{fname}.ipynb")
