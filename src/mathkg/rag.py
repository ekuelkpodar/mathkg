"""GraphRAG over the mathematician graph.

question -> entity linking (people, institutions, countries) -> intent-specific subgraph
retrieval -> numbered facts that carry Wikidata QIDs -> LLM answer that cites those QIDs.
Without an LLM configured, a deterministic answer is assembled from the same facts, so the
static site and tests never depend on a network call.
"""

from __future__ import annotations

import itertools
import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from functools import cached_property

import networkx as nx
import pandas as pd
from rapidfuzz import fuzz, process

from .analysis.common import Context
from .config import load_config

log = logging.getLogger(__name__)

DEMONYMS = {
    "french": ["France"],
    "russian": ["Russia", "Soviet Union", "Russian Empire"],
    "german": ["Germany"],
    "american": ["United States"],
    "british": ["United Kingdom"],
    "english": ["United Kingdom"],
    "italian": ["Italy"],
    "hungarian": ["Hungary"],
    "polish": ["Poland"],
    "japanese": ["Japan"],
    "chinese": ["People's Republic of China", "China"],
    "indian": ["India"],
    "swiss": ["Switzerland"],
    "dutch": ["Netherlands"],
    "austrian": ["Austria"],
}
SURNAME_STOP = {
    "mathematician",
    "mathematicians",
    "school",
    "university",
    "the",
    "great",
    "elder",
    "younger",
    "junior",
    "senior",
    "student",
    "students",
    "descendants",
    "academic",
}
SYSTEM_PROMPT = """You answer questions about the history of mathematics using ONLY the numbered facts
provided, which come from a Wikidata knowledge graph. Cite every claim with the Wikidata QIDs from
the facts in square brackets, e.g. [Q6722]. If the facts do not answer the question, say what is
missing instead of guessing. Do not use outside knowledge. Keep the answer under 200 words, plain prose."""


@dataclass
class Retrieval:
    question: str
    intent: str
    entities: list[dict] = field(default_factory=list)
    facts: list[dict] = field(default_factory=list)  # {"text":..., "qids":[...]}

    def add(self, text: str, *qids: str) -> None:
        self.facts.append({"text": text, "qids": [q for q in qids if q]})

    def context(self, limit: int = 120) -> str:
        return "\n".join(f"{i + 1}. {f['text']}" for i, f in enumerate(self.facts[:limit]))


def candidate_grams(question: str) -> set[str]:
    """Lower-cased 1-4 word n-grams with punctuation and possessives removed."""
    tokens = re.findall(r"[\w'’.-]+", question.lower())
    grams = {" ".join(tokens[i : i + n]) for n in (1, 2, 3, 4) for i in range(len(tokens) - n + 1)}
    grams = {g.strip("?.,").removesuffix("'s").removesuffix("’s") for g in grams}
    return {g for g in grams if len(g) > 3}


class GraphRAG:
    def __init__(self, ctx: Context | None = None):
        self.ctx = ctx or Context()
        self.cfg = load_config()

    # ------------------------------------------------------------------ indexes
    @cached_property
    def people(self) -> pd.DataFrame:
        p = self.ctx.people.set_index("qid")
        return p

    @cached_property
    def person_index(self) -> dict[str, str]:
        """normalised name -> qid (most-viewed person wins a name clash)."""
        p = self.people[self.people.name.notna()].copy()
        p["pv"] = (
            p.pageviews.astype(float).fillna(0)
            + p.degree_kg.astype(float).fillna(0)
            + p.in_set.astype(float)
        )
        p = p.sort_values("pv")  # ascending: the most-viewed person is written last and wins
        idx: dict[str, str] = {}
        surnames: dict[str, str] = {}
        for q, r in p.iterrows():
            idx[r["name"].lower()] = q
            surname = r["name"].split()[-1].lower()
            if (
                len(surname) > 3
                and r.in_set
                and surname not in SURNAME_STOP
                and r["name"][0].isupper()
            ):
                surnames[surname] = q  # 'hilbert' -> David Hilbert
        return {**surnames, **idx}  # full names take precedence over bare surnames

    @cached_property
    def inst_index(self) -> dict[str, str]:
        i = self.ctx.t.institutions.dropna(subset=["label"])
        return {lab.lower(): q for q, lab in zip(i.qid, i.label, strict=True)}

    @cached_property
    def dag(self) -> nx.DiGraph:
        return self.ctx.graphs["advisor_dag"]

    def describe(self, q: str) -> str:
        if q in self.people.index:
            r = self.people.loc[q]
            d = f"; {r.description}" if isinstance(r.description, str) else ""
            return f"{r.display_name} [{q}]{d}"
        return f"{self.ctx.name(q)} [{q}]"

    # ---------------------------------------------------------------- linking
    def link(self, question: str) -> tuple[list[str], list[str], list[str]]:
        text = question.lower()
        grams = candidate_grams(question)
        persons, insts = [], []
        for g in sorted(grams, key=len, reverse=True):
            if (
                g in self.person_index
                and self.person_index[g] not in persons
                and not any(g in self.people.loc[p, "name"].lower() for p in persons)
            ):
                persons.append(self.person_index[g])
            if g in self.inst_index and self.inst_index[g] not in insts:
                insts.append(self.inst_index[g])
        if not persons:
            for g in grams:
                hit = process.extractOne(
                    g, self.person_index.keys(), scorer=fuzz.ratio, score_cutoff=92
                )
                if hit and len(g) > 6 and " " in g:  # single words are too ambiguous to fuzz
                    persons.append(self.person_index[hit[0]])
        countries = [c for w, cs in DEMONYMS.items() if re.search(rf"\b{w}\b", text) for c in cs]
        countries += [
            c
            for c in (
                "France",
                "Germany",
                "Russia",
                "United States",
                "Hungary",
                "Italy",
                "Poland",
                "Japan",
                "India",
            )
            if c.lower() in text and c not in countries
        ]
        return persons[:4], insts[:3], countries

    # ---------------------------------------------------------------- retrieval
    def retrieve(self, question: str) -> Retrieval:
        persons, insts, countries = self.link(question)
        ql = question.lower()
        if "most" in ql and "descendant" in ql:
            r = Retrieval(question, "overview")
            self._overview(r, ql)
            r.entities = []
            return r
        if len({c.split()[0] for c in countries}) >= 2 and (
            "institution" in ql or "connect" in ql or "bridge" in ql
        ):
            r = Retrieval(question, "country_bridge")
            self._country_bridge(r, countries, ql)
        elif len(persons) >= 2 and any(
            w in ql for w in ("path", "connect", "between", "related", "link")
        ):
            r = Retrieval(question, "path")
            self._path(r, persons[0], persons[1])
        elif insts and not persons:
            r = Retrieval(question, "institution")
            for i in insts:
                self._institution(r, i)
        elif persons:
            deep = any(
                w in ql
                for w in (
                    "descendant",
                    "students' students",
                    "student's students",
                    "students train",
                    "lineage",
                    "family",
                    "grand",
                )
            )
            r = Retrieval(question, "person_lineage" if deep else "person")
            for p in persons:
                self._person(r, p, depth=2 if deep else 1)
            if any(w in ql for w in ("work on", "worked on", "field", "study", "studied")):
                for p in persons:
                    self._student_fields(r, p)
        else:
            r = Retrieval(question, "overview")
            self._overview(r, ql)
        r.entities = [{"qid": q, "label": self.ctx.name(q)} for q in persons + insts]
        r.entities += [{"country": c} for c in countries]
        return r

    def _person(self, r: Retrieval, q: str, depth: int = 1) -> None:
        t = self.ctx.t
        r.add(f"{self.describe(q)}.", q)
        for a in self.dag.predecessors(q) if q in self.dag else []:
            r.add(f"{self.describe(a)} was the doctoral advisor of {self.ctx.name(q)} [{q}].", a, q)
        frontier = [q]
        for level in range(depth):
            nxt = []
            for s in frontier:
                kids = (
                    sorted(self.dag.successors(s), key=lambda k: -self._weight(k))
                    if s in self.dag
                    else []
                )
                for k in kids[: 25 if level == 0 else 6]:
                    r.add(f"{self.ctx.name(s)} [{s}] advised {self.describe(k)}.", s, k)
                    nxt.append(k)
            frontier = nxt
        m = self.ctx.metrics.set_index("qid")
        if q in m.index:
            row = m.loc[q]
            r.add(
                f"{self.ctx.name(q)} [{q}] has {int(row.n_students)} recorded doctoral students and {int(row.descendants):,} academic descendants in Wikidata.",
                q,
            )
        for rel, verb in (
            ("employer", "worked at"),
            ("educated_at", "studied at"),
            ("award", "received"),
            ("field_of_work", "worked in"),
        ):
            e = t.edges[(t.edges.src == q) & (t.edges.rel == rel)]
            for d, s in zip(e.dst.head(8), e.start.head(8), strict=True):
                yr = f" ({int(s)})" if pd.notna(s) else ""
                r.add(f"{self.ctx.name(q)} [{q}] {verb} {self.ctx.name(d)} [{d}]{yr}.", q, d)

    def _student_fields(self, r: Retrieval, q: str) -> None:
        t = self.ctx.t
        kids = (
            sorted(self.dag.successors(q), key=lambda k: -self._weight(k))[:15]
            if q in self.dag
            else []
        )
        f = t.rel("field_of_work")
        for k in kids:
            fs = f[f.src == k].dst.head(3).tolist()
            if fs:
                r.add(
                    f"{self.ctx.name(k)} [{k}] worked in "
                    + ", ".join(f"{self.ctx.name(x)} [{x}]" for x in fs)
                    + ".",
                    k,
                    *fs,
                )

    def _weight(self, q: str) -> float:
        """Ranking weight: Wikipedia attention if known, else graph degree (both null-safe)."""
        if q not in self.people.index:
            return 0.0
        pv = self.people.at[q, "pageviews"]
        deg = self.people.at[q, "degree_kg"]
        return (0.0 if pd.isna(pv) else float(pv)) + (0.0 if pd.isna(deg) else float(deg))

    def _path(self, r: Retrieval, a: str, b: str) -> None:
        ug = self.dag.to_undirected(as_view=True)
        r.add(f"{self.describe(a)}.", a)
        r.add(f"{self.describe(b)}.", b)
        try:
            path = nx.shortest_path(ug, a, b)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            r.add(
                f"No chain of doctoral advisor/student links connects {self.ctx.name(a)} and {self.ctx.name(b)} in Wikidata.",
                a,
                b,
            )
            return
        r.add(f"Shortest advisor/student chain between them has {len(path) - 1} links.", a, b)
        for u, v in itertools.pairwise(path):
            if self.dag.has_edge(u, v):
                r.add(f"{self.describe(u)} advised {self.describe(v)}.", u, v)
            else:
                r.add(f"{self.describe(v)} advised {self.describe(u)}.", v, u)

    def _institution(self, r: Retrieval, i: str) -> None:
        t = self.ctx.t
        e = t.edges[
            (t.edges.dst == i)
            & t.edges.rel.isin(["employer", "educated_at"])
            & t.edges.src.isin(t.roster)
        ]
        r.add(
            f"{self.ctx.name(i)} [{i}] is linked to {e.src.nunique()} mathematicians in the dataset.",
            i,
        )
        top = sorted(set(e.src), key=lambda q: -self._weight(q))[:25]
        for q in top:
            rel = "worked at" if (e[(e.src == q)].rel == "employer").any() else "studied at"
            r.add(f"{self.describe(q)} {rel} {self.ctx.name(i)} [{i}].", q, i)

    def _country_bridge(self, r: Retrieval, countries: list[str], ql: str) -> None:
        t = self.ctx.t
        groups: dict[str, list[str]] = {}
        for w, cs in DEMONYMS.items():
            if re.search(rf"\b{w}\b", ql):
                groups[w] = cs
        if len(groups) < 2:
            groups = {c: [c] for c in countries[:2]}
        (ga, ca), (gb, cb) = list(groups.items())[:2]
        p = self.people
        born = p.birthplace_qid.map(t.places.set_index("qid").country)
        pa = set(p.index[born.isin(ca) & p.in_set])
        pb = set(p.index[born.isin(cb) & p.in_set])
        e = t.edges[t.edges.rel.isin(["employer", "educated_at"])]
        by = e.groupby("dst").src.apply(set)
        rows = []
        for inst, ppl in by.items():
            na, nb = len(ppl & pa), len(ppl & pb)
            if na and nb:
                rows.append((inst, na, nb, min(na, nb)))
        rows.sort(key=lambda x: -x[3])
        r.add(
            f"Group A: {len(pa):,} mathematicians born in {', '.join(ca)}; group B: {len(pb):,} born in {', '.join(cb)}."
        )
        for inst, na, nb, _ in rows[:10]:
            ex_a = sorted(by[inst] & pa, key=lambda q: -self._weight(q))[:2]
            ex_b = sorted(by[inst] & pb, key=lambda q: -self._weight(q))[:2]
            r.add(
                f"{self.ctx.name(inst)} [{inst}] hosted {na} {ga} and {nb} {gb} mathematicians, e.g. "
                + ", ".join(f"{self.ctx.name(x)} [{x}]" for x in ex_a + ex_b)
                + ".",
                inst,
                *ex_a,
                *ex_b,
            )

    def _overview(self, r: Retrieval, ql: str) -> None:
        m = self.ctx.metrics.merge(self.ctx.t.people[["qid", "display_name"]], on="qid")
        for row in m.nlargest(10, "descendants").itertuples():
            r.add(
                f"{row.display_name} [{row.qid}] has {row.descendants:,} academic descendants.",
                row.qid,
            )

    # ---------------------------------------------------------------- answering
    def answer(self, question: str) -> dict:
        r = self.retrieve(question)
        provider = os.getenv("MATHKG_LLM_PROVIDER", "").lower()
        text, mode, model = None, "retrieval", None
        if provider and r.facts:
            try:
                text, model = llm_answer(provider, question, r.context())
                mode = "llm"
            except Exception as e:  # never fail the request because the LLM did
                log.warning("LLM call failed (%s); returning retrieval-only answer", e)
        if text is None:
            text = deterministic_answer(r)
        cited = sorted(set(re.findall(r"Q\d+", text)))
        return {**asdict(r), "answer": text, "mode": mode, "model": model, "cited_qids": cited}


def deterministic_answer(r: Retrieval) -> str:
    if not r.facts:
        return "I could not find people, institutions or countries from this question in the graph."
    head = {
        "path": "Here is the chain of doctoral links that connects them:",
        "country_bridge": "Institutions where both groups studied or worked, strongest overlap first:",
        "person_lineage": "From the doctoral-advisor graph:",
        "person": "From the knowledge graph:",
        "institution": "From the knowledge graph:",
        "overview": "The largest academic families in Wikidata:",
    }[r.intent]
    return head + "\n" + "\n".join(f"- {f['text']}" for f in r.facts[:20])


def llm_answer(provider: str, question: str, context: str) -> tuple[str, str]:
    user = f"Facts:\n{context}\n\nQuestion: {question}"
    if provider == "anthropic":
        import anthropic

        model = os.getenv("MATHKG_LLM_MODEL", "claude-opus-5-5")
        client = anthropic.Anthropic()  # key from ANTHROPIC_API_KEY (.env), never hard-coded
        resp = client.beta.messages.create(
            model=model,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": user}],
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("model declined")
        return "".join(b.text for b in resp.content if b.type == "text").strip(), resp.model
    if provider == "openai":
        import openai

        model = os.getenv("MATHKG_LLM_MODEL", "gpt-5")
        resp = openai.OpenAI().chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content.strip(), model
    raise ValueError(f"unknown MATHKG_LLM_PROVIDER={provider!r}")


EXAMPLE_QUESTIONS = [
    "Who did Hilbert's students train?",
    "Which institutions connect the French and Russian schools?",
    "How is Emmy Noether connected to Carl Friedrich Gauss?",
    "Who were Gauss's doctoral students?",
    "Which institutions connect the Hungarian and American schools?",
    "What is the academic lineage of Alan Turing?",
    "Who studied or worked at the University of Göttingen?",
    "How is Srinivasa Ramanujan connected to G. H. Hardy?",
    "Who are Andrey Kolmogorov's students and what did they work on?",
    "Which mathematicians have the most academic descendants?",
]


def build_examples() -> None:
    """Save answers for the example questions (static site uses these when no API runs)."""
    from dotenv import load_dotenv

    load_dotenv()
    rag = GraphRAG()
    out = [rag.answer(q) for q in EXAMPLE_QUESTIONS]
    d = load_config().web_data / "findings"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ask_examples.json").write_text(json.dumps(out, ensure_ascii=False, default=str))
    for a in out:
        print(
            f"\n## {a['question']}  [{a['intent']}, {a['mode']}, {len(a['facts'])} facts]\n{a['answer'][:600]}"
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_examples()
