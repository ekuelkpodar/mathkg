"""Optional GraphRAG server. ``make api`` -> http://localhost:8000/ask?q=...

The provider/model come from env (``MATHKG_LLM_PROVIDER``, ``MATHKG_LLM_MODEL``) and the key only
from ``.env`` (git-ignored). The static site works without this server.
"""

from __future__ import annotations

from functools import lru_cache

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .rag import GraphRAG

load_dotenv()
app = FastAPI(title="mathkg GraphRAG", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])


@lru_cache(maxsize=1)
def rag() -> GraphRAG:
    return GraphRAG()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/ask")
def ask(q: str = Query(..., min_length=3, max_length=300)) -> dict:
    try:
        return rag().answer(q)
    except Exception as e:  # surface a clean error to the UI
        raise HTTPException(500, str(e)) from e
