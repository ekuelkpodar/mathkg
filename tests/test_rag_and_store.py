import json

from mathkg.rag import Retrieval, candidate_grams, deterministic_answer
from mathkg.wikidata import EntityStore


def test_grams_keep_trailing_s_and_drop_possessive():
    g = candidate_grams("Who were Gauss's doctoral students?")
    assert "gauss" in g  # not 'gau': strip() must not eat the letter s
    assert "doctoral students" in g


def test_grams_multiword_names():
    assert "carl friedrich gauss" in candidate_grams(
        "How is Emmy Noether connected to Carl Friedrich Gauss?"
    )


def test_deterministic_answer_lists_facts_with_qids():
    r = Retrieval("q", "person")
    r.add("Gauss [Q6722] advised Dedekind [Q6247].", "Q6722", "Q6247")
    out = deterministic_answer(r)
    assert "[Q6722]" in out and out.startswith("From the knowledge graph")


def test_store_handles_missing_entities(tmp_path):
    store = EntityStore(path=tmp_path / "e.sqlite", client=object())
    store.db.execute(
        "INSERT INTO entities VALUES (?,?,?)",
        ("Q1", "missing", json.dumps({"id": "Q1", "missing": True})),
    )
    store.db.execute(
        "INSERT INTO entities VALUES (?,?,?)",
        ("Q2", "person", json.dumps({"id": "Q2", "claims": {}})),
    )
    # nothing to fetch: Q1 is known-missing and Q2 already has person detail
    assert store.ensure({"Q1", "Q2"}, "place") == 0
