# mathkg pipeline. Every network step is cached under data/cache/, so reruns are free.
PY ?= .venv/bin/python
NPM ?= npm

.PHONY: all setup fetch enrich wiki quality graph analyze ml disciplines examples export web notebooks api test lint clean

all: fetch enrich wiki quality graph analyze ml disciplines examples export web

setup:            ## create venv + install pinned deps + web deps
	uv venv -p 3.11 .venv && uv pip install -p $(PY) -r requirements.txt && uv pip install -p $(PY) -e .
	cd web && $(NPM) ci

fetch:            ## full mathematician list from WDQS (paged by QID range), merged with the seed CSV
	$(PY) -m mathkg.fetch_full

enrich:           ## Wikidata entities, second-hop labels/coords, advisor closure, eponyms -> parquet
	$(PY) -m mathkg.enrich

wiki:             ## Wikipedia attention: 60-day views (batched) + 12-month monthly views (resumable) + article length
	$(PY) -m mathkg.wikipedia attention
	$(PY) -m mathkg.wikipedia

quality:          ## reports/data_quality.md
	$(PY) -m mathkg.quality

graph:            ## networkx graphs (advisor DAG, person-institution, combined KG)
	$(PY) -m mathkg.graph

analyze:          ## Phase 2 analyses -> reports/figures/*.png|svg + JSON for the web app
	$(PY) -m mathkg.analysis

ml:               ## embeddings, link prediction, field classification, similarity index
	$(PY) -m mathkg.ml

disciplines:      ## Phase 6: combined science graph (only if sibling paths are set in config.yaml)
	$(PY) -m mathkg.disciplines

export:           ## per-view compressed JSON for the explorer + Open Graph image
	$(PY) -m mathkg.export
	$(PY) -m mathkg.og

web:              ## static build into docs/ for GitHub Pages
	cd web && $(NPM) run build

notebooks:        ## re-execute analysis notebooks in place
	$(PY) -m ipykernel install --sys-prefix --name mathkg --display-name "Python 3 (mathkg)" >/dev/null
	cd notebooks && ../$(PY) -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=mathkg *.ipynb

api:              ## optional GraphRAG server (needs .env for LLM answers)
	$(PY) -m uvicorn mathkg.api:app --reload --port 8000

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests
	$(PY) -m ruff format --check src tests

clean:            ## remove derived data (keeps the API cache)
	rm -rf data/processed reports/figures web/public/data

examples:         ## saved GraphRAG answers for the static chat panel
	$(PY) -m mathkg.rag
