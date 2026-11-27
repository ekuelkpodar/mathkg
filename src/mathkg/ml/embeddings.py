"""Node embeddings over the heterogeneous knowledge graph.

Uniform random walks (node2vec with p = q = 1, i.e. DeepWalk) vectorised with numpy over a
CSR adjacency, then skip-gram (gensim Word2Vec). Uniform walks are ~100x faster than
biased ones in pure Python and, on graphs like this, usually within noise of tuned p/q.
"""

from __future__ import annotations

import logging

import networkx as nx
import numpy as np
import scipy.sparse as sp
from gensim.models import Word2Vec

log = logging.getLogger(__name__)


def random_walks(
    g: nx.Graph, num_walks: int = 10, walk_length: int = 40, seed: int = 7
) -> list[list[str]]:
    nodes = list(g.nodes)
    a = nx.to_scipy_sparse_array(g, nodelist=nodes, weight=None, format="csr")
    a = sp.csr_matrix(a)
    indptr, indices = a.indptr, a.indices
    deg = np.diff(indptr)
    rng = np.random.default_rng(seed)
    starts = np.repeat(np.arange(len(nodes)), num_walks)
    starts = starts[deg[starts] > 0]
    rng.shuffle(starts)
    walks = np.empty((len(starts), walk_length), dtype=np.int64)
    walks[:, 0] = cur = starts
    for step in range(1, walk_length):
        d = deg[cur]
        off = (rng.random(len(cur)) * d).astype(np.int64)
        cur = indices[indptr[cur] + off]
        walks[:, step] = cur
    names = np.array(nodes, dtype=object)
    return [list(w) for w in names[walks]]


def embed(g: nx.Graph, dim: int = 64, seed: int = 7, **walk_kw) -> dict[str, np.ndarray]:
    walks = random_walks(g, seed=seed, **walk_kw)
    log.info("walks: %d x %d", len(walks), len(walks[0]) if walks else 0)
    model = Word2Vec(
        walks,
        vector_size=dim,
        window=5,
        min_count=1,
        sg=1,
        negative=5,
        workers=8,
        epochs=2,
        seed=seed,
    )
    return {n: model.wv[n] for n in model.wv.index_to_key}


def matrix(emb: dict[str, np.ndarray], keys: list[str]) -> np.ndarray:
    dim = len(next(iter(emb.values())))
    return np.stack([emb.get(k, np.zeros(dim, dtype=np.float32)) for k in keys])
