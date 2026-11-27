import { useState } from "react";
import { Loading } from "../components/States";
import { useData } from "../lib/data";
import { href, useParam } from "../lib/router";

interface Answer {
  question: string; intent: string; answer: string; mode: "llm" | "retrieval"; model: string | null;
  facts: { text: string; qids: string[] }[]; cited_qids: string[];
}

// The static site never needs a server. Set VITE_API_URL at build time (or ?api= in the URL)
// to point the panel at a running `make api`.
const API = (new URLSearchParams(location.hash.split("?")[1] ?? "").get("api") ?? import.meta.env.VITE_API_URL ?? "") as string;

/** Render text with [Q123] citations as links to person cards. */
function Cited({ text }: { text: string }) {
  const parts = text.split(/(\[Q\d+(?:,\s*Q\d+)*\]|\bQ\d+\b)/g);
  return (
    <>
      {parts.map((p, i) => {
        const qs = p.match(/Q\d+/g);
        if (!qs || !/^\[?Q\d+/.test(p)) return <span key={i}>{p}</span>;
        return (
          <sup key={i} className="text-[0.7em] mx-0.5">
            {qs.map((q, j) => <a key={q} href={href(`person/${q}`)} className="num">{j ? "," : ""}{q}</a>)}
          </sup>
        );
      })}
    </>
  );
}

function AnswerCard({ a }: { a: Answer }) {
  const [showFacts, setShowFacts] = useState(false);
  return (
    <article className="card p-6">
      <h2 className="serif text-2xl mb-3">{a.question}</h2>
      <div className="whitespace-pre-line leading-relaxed text-[1.02rem]"><Cited text={a.answer} /></div>
      <p className="mt-4 text-xs text-ink-3">
        {a.mode === "llm" ? `Answered by ${a.model} from ${a.facts.length} retrieved graph facts.` : `Retrieval-only answer: ${a.facts.length} facts from the graph (no language model).`} Intent: {a.intent.replace("_", " ")}.
        {" "}<button type="button" className="underline" aria-expanded={showFacts} onClick={() => setShowFacts((s) => !s)}>{showFacts ? "Hide" : "Show"} evidence</button>
      </p>
      {showFacts && (
        <ol className="mt-3 text-sm text-ink-2 list-decimal pl-5 grid gap-1">
          {a.facts.map((f, i) => <li key={i}><Cited text={f.text} /></li>)}
        </ol>
      )}
    </article>
  );
}

export default function Ask() {
  const { data: examples } = useData<Answer[]>("findings/ask_examples.json");
  const [sel, setSel] = useParam("q");
  const [q, setQ] = useState("");
  const [live, setLive] = useState<Answer | "loading" | { error: string } | null>(null);
  const current = examples?.find((e) => e.question === sel) ?? examples?.[0];

  const ask = async () => {
    if (!API || q.trim().length < 3) return;
    setLive("loading");
    try {
      const r = await fetch(`${API.replace(/\/$/, "")}/ask?q=${encodeURIComponent(q)}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      setLive(await r.json());
    } catch (e) {
      setLive({ error: String(e) });
    }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6 py-10">
      <header className="max-w-3xl mb-8">
        <p className="eyebrow mb-2">Ask the graph · GraphRAG</p>
        <h1 className="serif text-4xl sm:text-5xl leading-tight mb-3">Questions, answered from the graph</h1>
        <p className="text-lg text-ink-2">A question is linked to people, institutions and countries, a subgraph is retrieved, and the answer cites the Wikidata items it used. Nothing comes from outside the graph.</p>
      </header>
      {API ? (
        <form className="flex gap-2 mb-8" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <label htmlFor="askq" className="sr-only">Your question</label>
          <input id="askq" className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Who did Hilbert's students train?" />
          <button className="btn !bg-ink !text-paper" type="submit">Ask</button>
        </form>
      ) : (
        <p className="text-sm text-ink-3 mb-8 card p-4">No API server is configured for this static site, so the panel shows saved answers. Run <code className="text-ink">make api</code> locally (with a key in <code className="text-ink">.env</code>) and open this page with <code className="text-ink">?api=http://localhost:8000</code> to ask your own questions.</p>
      )}
      {live && (
        <div className="mb-10" aria-live="polite">
          {live === "loading" ? <Loading label="Retrieving and answering" /> : "error" in live ? <p role="alert" className="text-sm">The API failed: {live.error}</p> : <AnswerCard a={live} />}
        </div>
      )}
      <div className="grid lg:grid-cols-[18rem_1fr] gap-8">
        <nav aria-label="Example questions">
          <h2 className="eyebrow mb-3">Saved examples</h2>
          <ul className="grid gap-1">
            {examples?.map((e) => (
              <li key={e.question}>
                <button type="button" onClick={() => setSel(e.question)} aria-current={current?.question === e.question}
                  className={`text-left w-full rounded-lg px-3 py-2 text-sm transition-colors ${current?.question === e.question ? "bg-paper-2 text-ink" : "text-ink-2 hover:bg-paper-2"}`}>
                  {e.question}
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <div aria-live="polite">{current ? <AnswerCard a={current} /> : <Loading />}</div>
      </div>
    </div>
  );
}
