"""'Mathematicians most like X': cosine similarity over KG embeddings (roster only)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .embeddings import matrix


def top_k(emb: dict, keys: list[str], k: int = 10, chunk: int = 2048) -> pd.DataFrame:
    keys = [q for q in keys if q in emb]
    x = matrix(emb, keys).astype(np.float32)
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
    rows = []
    for i in range(0, len(keys), chunk):
        s = x[i : i + chunk] @ x.T
        for j in range(s.shape[0]):
            s[j, i + j] = -1  # not yourself
        idx = np.argpartition(-s, k, axis=1)[:, :k]
        for j, cand in enumerate(idx):
            order = cand[np.argsort(-s[j, cand])]
            rows += [(keys[i + j], keys[c], round(float(s[j, c]), 4)) for c in order]
    return pd.DataFrame(rows, columns=["qid", "similar_qid", "cosine"])
