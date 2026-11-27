"""Field-of-work classification for people with no P101.

Labels: each person's most common *specific* field among the top-K fields. The generic
'mathematics' (Q395) is excluded: it is 70% of all labels and says nothing about subfield.

Features (no leakage: a person's own fields are never used):
  * node embeddings trained on the KG *without* field_of_work edges;
  * neighbour-field profile: distribution of top-K fields among the person's doctoral
    advisors and students (1 hop) and their advisors/students (2 hops, down-weighted).

Evaluated with stratified 5-fold CV against a majority baseline and each feature set alone.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..graph import Tables, knowledge_graph
from .embeddings import embed, matrix

GENERIC = {"Q395"}  # 'mathematics'


def labels(t: Tables, k: int = 12) -> tuple[pd.Series, list[str]]:
    f = t.rel("field_of_work")
    f = f[f.src.isin(t.roster) & ~f.dst.isin(GENERIC)]
    top = f.dst.value_counts().head(k)
    rank = {q: i for i, q in enumerate(top.index)}
    f = f[f.dst.isin(rank)].assign(r=lambda d: d.dst.map(rank))
    y = f.sort_values("r").drop_duplicates("src").set_index("src").dst
    return y, list(top.index)


def neighbour_profile(t: Tables, people: list[str], classes: list[str]) -> np.ndarray:
    """Share of each class among 1-hop (weight 1) and 2-hop (weight 0.5) doctoral neighbours."""
    adv = t.edges[t.edges.rel.isin(["advised", "mentored"])]
    nb: dict[str, set[str]] = {}
    for a, s in zip(adv.src, adv.dst, strict=True):
        nb.setdefault(a, set()).add(s)
        nb.setdefault(s, set()).add(a)
    f = t.rel("field_of_work")
    cidx = {c: i for i, c in enumerate(classes)}
    fields = f[f.dst.isin(cidx)].groupby("src").dst.apply(lambda s: [cidx[x] for x in s]).to_dict()
    x = np.zeros((len(people), len(classes) + 1))
    for row, p in enumerate(people):
        one = nb.get(p, set())
        two = {m for n in one for m in nb.get(n, ())} - one - {p}
        for w, group in ((1.0, one), (0.5, two)):
            for n in group:
                for c in fields.get(n, ()):
                    x[row, c] += w
        tot = x[row, :-1].sum()
        if tot:
            x[row, :-1] /= tot
        x[row, -1] = np.log1p(tot)  # how much neighbour evidence there is
    return x


def run(t: Tables, k: int = 12, seed: int = 7):
    kg = knowledge_graph(t)
    kg.remove_edges_from([(u, v) for u, v, r in kg.edges(data="rel") if r == "field_of_work"])
    emb = embed(kg, seed=seed)
    y, classes = labels(t, k)
    people = list(y.index)
    x_emb = matrix(emb, people)
    x_nb = neighbour_profile(t, people, classes)
    x_all = np.hstack([x_emb, x_nb])
    cv = StratifiedKFold(5, shuffle=True, random_state=seed)

    def model():
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=4000, C=0.3))

    variants = {}
    preds = {}
    for name, x in (("embeddings", x_emb), ("neighbour fields", x_nb), ("combined", x_all)):
        p = cross_val_predict(model(), x, y.to_numpy(), cv=cv)
        preds[name] = p
        variants[name] = {
            "macro_f1": round(f1_score(y, p, average="macro"), 3),
            "accuracy": round(float(np.mean(p == y.to_numpy())), 3),
        }
    pred = preds["combined"]
    lab = t.label
    rep = classification_report(y, pred, output_dict=True, zero_division=0)
    per_class = pd.DataFrame(
        [
            {
                "field": lab.get(c, c),
                "qid": c,
                "f1": rep[c]["f1-score"],
                "precision": rep[c]["precision"],
                "recall": rep[c]["recall"],
                "support": int(rep[c]["support"]),
            }
            for c in classes
        ]
    ).sort_values("f1", ascending=False)
    majority = y.value_counts(normalize=True).iloc[0]
    summary = {
        "classes": k,
        "labelled_people": len(y),
        "excluded_generic": "mathematics (Q395)",
        "macro_f1": variants["combined"]["macro_f1"],
        "accuracy": variants["combined"]["accuracy"],
        "majority_baseline_accuracy": round(float(majority), 3),
        "majority_baseline_macro_f1": round(
            f1_score(y, np.full(len(y), y.value_counts().index[0]), average="macro"), 3
        ),
        "variants": variants,
    }
    clf = model().fit(x_all, y.to_numpy())
    has_field = set(t.rel("field_of_work").src)
    todo = [q for q in sorted(t.roster) if q not in has_field and q in emb]
    if todo:
        x_todo = np.hstack([matrix(emb, todo), neighbour_profile(t, todo, classes)])
        probs = clf.predict_proba(x_todo)
        preds_df = pd.DataFrame(
            {
                "qid": todo,
                "predicted_field_qid": clf.classes_[probs.argmax(1)],
                "probability": probs.max(1).round(3),
            }
        )
    else:
        preds_df = pd.DataFrame(columns=["qid", "predicted_field_qid", "probability"])
    preds_df["predicted_field"] = preds_df.predicted_field_qid.map(lab)
    return summary, per_class, preds_df
