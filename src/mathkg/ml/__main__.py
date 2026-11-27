"""Run Phase 3 and write reports/ml.md: ``python -m mathkg.ml``."""

from __future__ import annotations

import json
import logging
import time

import pandas as pd

from ..config import load_config
from ..graph import Tables, knowledge_graph
from . import classify, linkpred, similar
from .embeddings import embed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    out = cfg.processed
    t = Tables.load()
    t0 = time.time()

    lp, emb_lp, clf = linkpred.run(t)
    preds = linkpred.predict_missing(t, clf, emb_lp, k=50)
    logging.info("link prediction done %.0fs: %s", time.time() - t0, lp)

    cls_summary, per_class, field_preds = classify.run(t)
    logging.info("classification: %s", cls_summary)

    emb = embed(knowledge_graph(t))
    sim = similar.top_k(emb, sorted(t.roster))
    keys = sorted(emb)
    pd.DataFrame({"qid": keys, "vec": [emb[k].tolist() for k in keys]}).to_parquet(
        out / "embeddings.parquet", index=False
    )
    sim.to_parquet(out / "similar.parquet", index=False)
    preds.to_parquet(out / "advisor_predictions.parquet", index=False)
    field_preds.to_parquet(out / "field_predictions.parquet", index=False)

    lab = t.label

    def sim_example(q):
        s = sim[sim.qid == q].head(5)
        return ", ".join(
            f"{lab.get(x, x)} ({c:.2f})" for x, c in zip(s.similar_qid, s.cosine, strict=True)
        )

    def table(d: dict) -> str:
        rows = ["| method | AUC | AP |", "|---|---|---|"]
        rows += [f"| {m} | {v['auc']:.3f} | {v['ap']:.3f} |" for m, v in d.items()]
        return "\n".join(rows)

    variant_rows = "\n".join(
        f"| {k} | {v['macro_f1']:.3f} | {v['accuracy']:.3f} |"
        for k, v in cls_summary["variants"].items()
    )
    p = preds.head(15).assign(
        evidence=lambda d: (
            d.institution_names.map(lambda x: ", ".join(x[:2]))
            + " · "
            + d.field_names.map(lambda x: ", ".join(x[:2]))
        )
    )[["advisor_name", "student_name", "score", "age_gap", "evidence"]]
    md = f"""# Graph ML report

All numbers below come from `make ml` on the current snapshot. Embeddings: uniform random
walks (node2vec with p = q = 1) over the knowledge graph of people, institutions, fields and
awards, skip-gram with 64 dimensions.

## 1. Link prediction: missing doctoral advisors

Held out {lp["test_pos"]:,} of {lp["test_pos"] + lp["train_pos"]:,} advisor→student edges (15%) and
removed them from the graph *before* training embeddings or computing heuristics.

**Against random negatives** (random person pairs):

{table(lp["random_negatives"])}

**Against hard negatives** (pairs at the same institution, 15–60 years apart in age, who are
*not* advisor and student). This is the realistic setting:

{table(lp["hard_negatives"])}

### Top predictions (full list of 50 in `data/processed/advisor_predictions.parquet` and the web app)

Candidates: a roster mathematician with no recorded advisor, and someone 15–60 years older who
worked at an institution where they studied, sharing at least one field.

{p.to_markdown(index=False, floatfmt=".3f")}

These are **hypotheses to check**, not facts: several will be colleagues or examiners rather than
advisors.

## 2. Field classification for people without P101

{cls_summary["labelled_people"]:,} labelled people, {cls_summary["classes"]} most common *specific* fields
(the generic "mathematics", 70% of all labels, is excluded), stratified 5-fold CV. Embeddings for
this task are trained **without** field edges, and a person's own fields are never a feature.

| features | macro F1 | accuracy |
|---|---|---|
| majority class | {cls_summary["majority_baseline_macro_f1"]:.3f} | {cls_summary["majority_baseline_accuracy"]:.3f} |
{variant_rows}

Predictions written for {len(field_preds):,} people with no field (combined model).

{per_class[["field", "f1", "precision", "recall", "support"]].to_markdown(index=False, floatfmt=".2f")}

## 3. "Most like X"

Cosine similarity over embeddings, top 10 per roster mathematician ({sim.qid.nunique():,} people).

* Carl Friedrich Gauss → {sim_example("Q6722")}
* Emmy Noether → {sim_example("Q7099")}
* Alan Turing → {sim_example("Q7251")}

## What worked, what didn't

**Worked.**
* Embeddings beat the classic heuristics on the realistic test. Against random pairs every method
  looks good (AUC {lp["random_negatives"]["embedding+LR"]["auc"]:.2f} vs. {lp["random_negatives"]["adamic_adar"]["auc"]:.2f} for Adamic-Adar), because random pairs rarely share
  anything. Against *hard* negatives (same institution, plausible ages) common neighbours and
  Adamic-Adar fall to AUC {lp["hard_negatives"]["common_neighbours"]["auc"]:.2f} and {lp["hard_negatives"]["adamic_adar"]["auc"]:.2f}: below chance, since sharing institutions is exactly what
  makes those pairs hard. The embedding model keeps AUC {lp["hard_negatives"]["embedding+LR"]["auc"]:.2f}.
* For fields, the neighbours' fields carry most of the signal (macro F1 {cls_summary["variants"]["neighbour fields"]["macro_f1"]:.2f}); embeddings alone
  reach {cls_summary["variants"]["embeddings"]["macro_f1"]:.2f} and add a little on top ({cls_summary["variants"]["combined"]["macro_f1"]:.2f} combined). Students tend to work in
  their advisor's field, which is the homophily the graph encodes.

**Didn't, or needs care.**
* The first version of the classifier included the generic label "mathematics"; with 70% of labels
  in one uninformative class it scored below the majority baseline. Dropping it was the fix.
* Broad fields (geometry, algebra, mathematical physics) stay hard: they overlap with everything
  and the labels are inconsistent across Wikidata editors.
* Predicted advisors are often plausible *colleagues* (same department, right age gap, same field).
  The model cannot tell an advisor from a mentor or examiner, so predictions are shown as hypotheses
  with their evidence and are never merged into the data.
* Uniform random walks (p = q = 1) were used for speed; tuned node2vec p/q or GraphSAGE might add
  a few points but were not tried.
"""
    (cfg.path("reports") / "ml.md").write_text(md)
    d = cfg.web_data / "findings"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ml.json").write_text(
        json.dumps(
            {
                "linkpred": lp,
                "classification": cls_summary,
                "per_class": json.loads(per_class.to_json(orient="records")),
                "predictions": json.loads(
                    preds.drop(columns=["institution", "shared_fields"]).to_json(orient="records")
                ),
            },
            ensure_ascii=False,
        )
    )
    print(json.dumps({"linkpred": lp, "classification": cls_summary}, indent=1))


if __name__ == "__main__":
    main()
