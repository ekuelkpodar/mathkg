"""Link prediction for missing doctoral-advisor edges.

Protocol
--------
* Positives: advisor->student edges between people we have details for.
* Hold out 15% of positives as the test set and remove them from the graph *before*
  computing embeddings or heuristics (no leakage).
* Negatives: (a) random person pairs, and (b) *hard* negatives: pairs that share an
  institution and are 15-60 years apart in age but are not advisor/student.
* Model: logistic regression on [hadamard(u, v), |u - v|, age gap]; baselines: common
  neighbours and Adamic-Adar on the same training graph.
"""

from __future__ import annotations

import logging
import random

import networkx as nx
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from ..graph import Tables, knowledge_graph
from .embeddings import embed

log = logging.getLogger(__name__)


def features(emb: dict, births: dict, pairs: list[tuple[str, str]]) -> np.ndarray:
    dim = len(next(iter(emb.values())))
    z = np.zeros(dim, dtype=np.float32)
    u = np.stack([emb.get(a, z) for a, _ in pairs])
    v = np.stack([emb.get(b, z) for _, b in pairs])
    gap = np.array([(births.get(b, np.nan) - births.get(a, np.nan)) for a, b in pairs], dtype=float)
    has = ~np.isnan(gap)
    gap = np.nan_to_num(gap, nan=0.0)
    return np.hstack([u * v, np.abs(u - v), np.c_[gap / 50, (gap / 50) ** 2, has]])


def heuristic(g: nx.Graph, pairs, kind: str) -> np.ndarray:
    f = (
        nx.adamic_adar_index
        if kind == "aa"
        else (lambda G, ps: ((a, b, len(list(nx.common_neighbors(G, a, b)))) for a, b in ps))
    )
    ok = [(a, b) for a, b in pairs if a in g and b in g]
    scores = {(a, b): s for a, b, s in f(g, ok)}
    return np.array([scores.get(p, 0.0) for p in pairs])


def hard_negatives(
    t: Tables, positives: set, people: list[str], births: dict, n: int, rng: random.Random
):
    inst = t.edges[t.edges.rel.isin(["employer", "educated_at"]) & t.edges.src.isin(set(people))]
    by_inst = inst.groupby("dst").src.apply(list)
    out = set()
    tries = 0
    insts = [v for v in by_inst if len(v) >= 2]
    while len(out) < n and tries < n * 50:
        tries += 1
        grp = rng.choice(insts)
        a, b = rng.sample(grp, 2)
        ba, bb = births.get(a), births.get(b)
        if ba is None or bb is None or not (15 <= bb - ba <= 60):
            continue
        if (a, b) not in positives:
            out.add((a, b))
    return list(out)


def run(t: Tables, test_frac: float = 0.15, seed: int = 7) -> dict:
    rng = random.Random(seed)
    people = set(t.people.qid)
    births = t.people.set_index("qid").birth_year.dropna().astype(int).to_dict()
    adv = t.rel("advised")
    pos = [(a, b) for a, b in zip(adv.src, adv.dst, strict=True) if a in people and b in people]
    rng.shuffle(pos)
    n_test = int(len(pos) * test_frac)
    test_pos, train_pos = pos[:n_test], pos[n_test:]
    pos_set = set(pos)

    kg = knowledge_graph(t)
    kg_train = kg.copy()
    kg_train.remove_edges_from(test_pos)
    log.info(
        "link prediction: %d train / %d test positives; KG %d nodes",
        len(train_pos),
        len(test_pos),
        kg.number_of_nodes(),
    )
    emb = embed(kg_train)

    plist = sorted(people)

    def rand_neg(k):
        out = set()
        while len(out) < k:
            a, b = rng.sample(plist, 2)
            if (a, b) not in pos_set:
                out.add((a, b))
        return list(out)

    tr_neg = rand_neg(len(train_pos) // 2) + hard_negatives(
        t, pos_set, plist, births, len(train_pos) // 2, rng
    )
    te_rand = rand_neg(len(test_pos))
    te_hard = hard_negatives(t, pos_set | set(tr_neg), plist, births, len(test_pos), rng)

    x_tr = features(emb, births, train_pos + tr_neg)
    y_tr = np.r_[np.ones(len(train_pos)), np.zeros(len(tr_neg))]
    clf = LogisticRegression(max_iter=2000, C=1.0).fit(x_tr, y_tr)

    res = {"train_pos": len(train_pos), "test_pos": len(test_pos)}
    for name, neg in [("random_negatives", te_rand), ("hard_negatives", te_hard)]:
        pairs = test_pos + neg
        y = np.r_[np.ones(len(test_pos)), np.zeros(len(neg))]
        s_model = clf.predict_proba(features(emb, births, pairs))[:, 1]
        s_cn = heuristic(kg_train, pairs, "cn")
        s_aa = heuristic(kg_train, pairs, "aa")
        res[name] = {
            m: {"auc": round(roc_auc_score(y, s), 3), "ap": round(average_precision_score(y, s), 3)}
            for m, s in [
                ("embedding+LR", s_model),
                ("common_neighbours", s_cn),
                ("adamic_adar", s_aa),
            ]
        }
    return res, emb, clf


def predict_missing(t: Tables, clf, emb, k: int = 50) -> pd.DataFrame:
    """Score plausible (advisor, student) candidates for roster people with no advisor:
    candidate advisors worked at an institution where the student studied, and were born
    15-60 years earlier. Evidence = the shared institution(s) and fields."""
    births = t.people.set_index("qid").birth_year.dropna().astype(int).to_dict()
    has_adv = set(t.rel("advised").dst)
    students = [q for q in t.roster if q not in has_adv and q in births]
    edu = t.rel("educated_at")
    emp = t.rel("employer")
    staff = emp.groupby("dst").src.apply(set)
    fields = t.rel("field_of_work").groupby("src").dst.apply(set)
    cands = []
    for s, insts in edu[edu.src.isin(set(students))].groupby("src").dst:
        for inst in set(insts):
            for a in staff.get(inst, ()):
                ba, bs = births.get(a), births.get(s)
                if ba is not None and 15 <= bs - ba <= 60 and a != s:
                    cands.append((a, s, inst))
    df = pd.DataFrame(cands, columns=["advisor", "student", "institution"])
    ev = (
        df.groupby(["advisor", "student"]).institution.apply(lambda x: sorted(set(x))).reset_index()
    )
    pairs = list(zip(ev.advisor, ev.student, strict=True))
    ev["score"] = clf.predict_proba(features(emb, births, pairs))[:, 1] if pairs else []
    ev["shared_fields"] = [sorted(fields.get(a, set()) & fields.get(s, set())) for a, s in pairs]
    ev["age_gap"] = [births[s] - births[a] for a, s in pairs]
    lab = t.label
    ev["advisor_name"] = ev.advisor.map(lab)
    ev["student_name"] = ev.student.map(lab)
    ev["institution_names"] = ev.institution.map(lambda xs: [lab.get(x, x) for x in xs])
    ev["field_names"] = ev.shared_fields.map(lambda xs: [lab.get(x, x) for x in xs])
    ev = ev[ev.shared_fields.map(len) > 0]  # require topical evidence too
    return ev.sort_values("score", ascending=False).head(k).reset_index(drop=True)
