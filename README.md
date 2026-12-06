# The Mathematicians' Atlas

**A knowledge graph of 14,437 mathematicians built from Wikidata: who trained whom, where mathematics moved, and who history overlooked.**

[**Explore the live site →**](https://ekuelkpodar.github.io/mathkg/) · [Method](https://ekuelkpodar.github.io/mathkg/#/about) · [Data-quality report](reports/data_quality.md) · [ML report](reports/ml.md)

![The migration map playing from 1700 to 1990: arcs from birthplace (blue) to employer (orange)](assets/hero-map.gif)

Starting from a scraped list of 10,000 mathematicians (a query that had silently hit `LIMIT 10000`), this project rebuilds the full set from Wikidata, enriches every person with dates, places, institutions, fields, awards and doctoral links, follows those links through **294,389 people and 340,752 advisor→student edges**, and turns the result into analyses, graph-ML models, a GraphRAG question-answering service and an interactive explorer. Everything is reproducible with `make all`; every API response is cached so a rerun is free.

## Three findings

1. **One family.** 291,987 of the 294,389 people in Wikidata's doctoral graph belong to a single connected family. 27% of all mathematicians with an English Wikipedia article have a recorded line back to **Leibniz** and 25% to **Gauss**; for those born in the 1980s it is 40% and 38%. The longest unbroken chain runs 36 people, from the Renaissance schoolmaster Vittorino da Feltre (b. 1378) through Huygens, Leibniz, Laplace, Dirichlet, Klein and Sommerfeld to the internet pioneer Leonard Kleinrock and beyond.
2. **Mathematics moved west, and the US has led since the 1890s.** Across 20,060 appointments, France led the early 1800s (École polytechnique was the top employer of both the 18th and 19th centuries); from the 1890s every decade's leading country is the United States, peaking at ~49% of all appointments in the 1950s. 44% of mathematicians worked outside their country of birth (58% in the 21st century).
3. **Fame and influence only loosely agree (Spearman ρ = 0.31).** Ranking 14,429 mathematicians by how central they are in the knowledge graph (PageRank, betweenness, academic descendants) and comparing that with their Wikipedia pageviews over the last 60 days, expected attention rises only about 5× from the least to the most central person. Johann Schröder (109 academic descendants), Dimitrie D. Stancu (43 students, 117 descendants) and Yurii Mitropolskiy (90 students, 227 descendants) each drew 13–31 views in that window. The most-read people in the less central half include Leonardo da Vinci, Ada Lovelace, Lewis Carroll and, in this window, several living people in the news.

Also in the data: Fields medallists were 28–40 when they won (median 37), Abel laureates 63–90 (median 77); prize winners are 5–8× more likely than birth-matched random mathematicians to sit within four advisor links of each other.

| Family tree | Person card | Network |
|---|---|---|
| ![Hilbert's ancestors and students](assets/screenshots/tree.png) | ![Emmy Noether's card](assets/screenshots/person.png) | ![Advisor network focused on Hilbert](assets/screenshots/network-focus.png) |

## What's inside

| | |
|---|---|
| **Pipeline** | Paged SPARQL for the roster (by QID range, adaptive bisection on timeouts), `wbgetentities` for enrichment (50 per request, 1 req/s, exponential backoff, SQLite cache), Wikimedia pageviews |
| **Graph analytics** | Doctoral DAG with exact descendant counts (bit-parallel reachability), generations, institution projection with PageRank / betweenness / Louvain |
| **Graph ML** | DeepWalk-style node2vec embeddings, advisor link prediction (AUC **0.80** vs. hard negatives where Adamic-Adar scores 0.18), field classification (macro F1 **0.43**, 12 classes), "most similar" index |
| **GraphRAG** | FastAPI service: entity linking → intent-specific subgraph → LLM answer citing Wikidata QIDs (Anthropic or OpenAI, key from `.env` only); saved answers ship with the static site |
| **Explorer** | Vite + React + TypeScript + Tailwind, Sigma.js, MapLibre + deck.gl, Observable Plot; a [Connect](https://ekuelkpodar.github.io/mathkg/#/connect?a=Q17714&b=Q83163) view that finds the shortest advisor chain and nearest shared academic ancestor between any two people; static build in `docs/`, state in the URL, light/dark, keyboard and screen-reader friendly |
| **Combined science graph** | Mathematics merged with physics, chemistry and biology lists on QID: 2,597 people in two or more disciplines |

## Architecture

```mermaid
flowchart LR
  CSV[mathematician.csv<br/>10,000 rows] --> F[fetch_full<br/>paged SPARQL]
  WDQS[(Wikidata Query<br/>Service)] --> F
  F --> R[roster<br/>14,439]
  R --> E[enrich<br/>wbgetentities + advisor graph<br/>+ named-after]
  WD[(Wikidata API)] --> E
  E --> C[(SQLite entity cache<br/>+ HTTP cache)]
  R --> W[wikipedia<br/>pageviews + length]
  PV[(Wikimedia REST)] --> W
  E --> P[(Parquet: people, places,<br/>institutions, fields, awards, edges)]
  W --> P
  P --> Q[quality report]
  P --> G[graph metrics<br/>DAG, KG, projection]
  G --> A[analyses x6<br/>PNG + SVG + JSON]
  G --> M[ML: embeddings,<br/>link prediction, fields,<br/>similarity]
  G --> RAG[GraphRAG<br/>FastAPI]
  A --> X[export<br/>per-view JSON]
  M --> X
  RAG --> X
  X --> WEB[Vite + React explorer] --> DOCS[docs/ on GitHub Pages]
```

## Quickstart

```bash
make setup     # uv venv + pinned Python deps + npm ci
make all       # fetch → enrich → wiki → quality → graph → analyze → ml → disciplines → examples → export → web
make api       # optional: GraphRAG server on :8000 (copy .env.example to .env first)
make test lint
```

A cold run takes several hours, almost all of it polite waiting on the Wikimedia APIs (1 request/second; ~14k pageview requests alone). Every response is cached in `data/cache/`, so interrupted runs resume and reruns take minutes. Phase 6 runs only if the sibling dataset paths in `config.yaml` exist.

## Data model

All tables are Parquet in `data/processed/`. Everything is keyed on Wikidata QIDs, never names (four names in the original list belong to two different people each).

| table | rows | contents |
|---|---:|---|
| `people` | 79,814 | roster (14,437) + everyone whose details the lineage needs; dates as `year` + Wikidata `precision`, places, gender, `display_name` with life dates |
| `edges` | 736,297 | one long table `src, dst, rel, start, end, prop`: `advised`, `mentored`, `employer`, `educated_at`, `field_of_work`, `award`, `born_in`, `died_in`, `citizen_of`, `notable_work`, `influenced_by`, `occupation`, `named_after` |
| `places`, `institutions` | 10,479 / 9,453 | label, coordinates (own or via P131/P159), country |
| `fields`, `awards`, `entities` | | labels for every referenced item |
| `eponyms` | 12,960 | things named after a mathematician, with their type |
| `pageviews`, `attention_60d` | | monthly views (last 12 complete months, where fetched) and 60-day totals for every article |
| `node_metrics`, `similar`, `advisor_predictions`, `field_predictions` | | derived |

## Limitations

* **This is Wikidata coverage, not history.** Who has an item, an English article and the "mathematician" occupation is shaped by language, geography, fame and editor bias. Older, European, male and famous people are better described. The gender and migration charts say so on their face.
* The occupation filter is broad: Galileo, Einstein and Leonardo da Vinci are in it (they top the eponym ranking).
* Embeddings are trained with multithreaded Word2Vec, so ML metrics move by about ±0.01 between runs (link-prediction AUC 0.797–0.804 and field macro F1 0.430–0.435 across two full rebuilds).
* Only 64% of mathematicians have any doctoral link; some links are wrong (e.g. a "student" born before their advisor). 248 date contradictions and 17 advisor cycles are flagged, not silently fixed; see the [data-quality report](reports/data_quality.md).
* Half of all appointments have no start date and are placed at birth + 35 years for the migration analysis (marked as estimates in the map).
* Predicted advisors and fields are model hypotheses, never merged into the data.
* The Wikidata Query Service was in outage-mode rate limiting (1 request/minute) during the build, which shaped the pipeline: SPARQL is used only where unavoidable.
* Wikimedia's pageview service throttled this build to ~15 requests/minute. Attention therefore uses **60 days** of daily views for every article (fetched 50 titles at a time); the 12-month monthly series is cached for ~8,100 articles and `make wiki` resumes it. Once it covers ≥99% of articles the analysis switches to it automatically.

## Repository layout

```
src/mathkg/        pipeline, graph, analysis/, ml/, rag.py, api.py, export.py
notebooks/         one notebook per analysis question
reports/           data_quality.md, ml.md, figures/ (PNG + SVG)
web/               Vite + React explorer   →   docs/  (static build for Pages)
posts/             LinkedIn drafts
tests/             pytest: parsers, dates, edges, graph algorithms, RAG linking
```

## Licence

Code: MIT. Data: Wikidata is CC0. Wikipedia article text (CC BY-SA) is not reproduced, only titles, links and pageview counts. Portraits are loaded from Wikimedia Commons under their own licences. Basemap: Natural Earth (public domain).
