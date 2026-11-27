import { useData } from "../lib/data";
import { fmtInt } from "../lib/format";
import { REPO_URL } from "../App";

interface Summary { counts: Record<string, number>; findings?: { fame?: { attention_window?: string } } }

const SPARQL = `SELECT ?p ?article WHERE {
  ?p wdt:P106 wd:Q170790 .                       # occupation: mathematician
  ?article schema:about ?p ;
           schema:isPartOf <https://en.wikipedia.org/> .
  BIND(xsd:integer(STRAFTER(STR(?p), "Q")) AS ?n)
  FILTER(?n >= {lo} && ?n < {hi})                # paged by QID range, not OFFSET
}`;

export default function About() {
  const { data } = useData<Summary>("summary.json");
  const c = data?.counts;
  return (
    <article className="mx-auto max-w-3xl px-4 sm:px-6 py-12 leading-relaxed text-[1.05rem]">
      <p className="eyebrow mb-2">About · method · data</p>
      <h1 className="serif text-4xl sm:text-5xl leading-tight mb-6">How this was made</h1>
      <p className="mb-4">The Mathematicians’ Atlas is a knowledge graph of every person Wikidata lists with the occupation <em>mathematician</em> and an English Wikipedia article{c && <> ({fmtInt(c.roster)} people; the original scraped list stopped at {fmtInt(c.seed)} because of a query limit)</>}. It is enriched with dates, places, institutions, fields, awards and doctoral links, then analysed as a graph.</p>

      <h2 className="serif text-2xl mt-10 mb-3">Pipeline</h2>
      <ol className="list-decimal pl-6 grid gap-2">
        <li><strong>Roster</strong>: the full list is pulled from the Wikidata Query Service, paged by QID range (large <code>OFFSET</code>s time out).</li>
        <li><strong>Enrichment</strong>: entities are fetched with the Wikidata API (50 per request, 1 request/second, exponential backoff, every response cached). Dates keep Wikidata’s precision.</li>
        <li><strong>Lineage</strong>: all {c ? fmtInt(c.lineage_links) : "…"} doctoral-advisor links in the components that touch the roster ({c ? fmtInt(c.lineage_people) : "…"} people). Lineages run through physicists and philosophers, so non-mathematicians are kept as graph nodes.</li>
        <li><strong>Attention</strong>: Wikipedia pageviews per article{data?.findings?.fame?.attention_window ? <> over the last <strong>{data.findings.fame.attention_window}</strong></> : null}. The pipeline prefers 12 months of monthly views (Wikimedia REST API) and falls back to 60 days of daily views (MediaWiki action API, 50 titles per call) when the 12-month data is incomplete: during this build the per-article endpoint was throttled to about 15 requests a minute. Person cards show the 12-month sparkline wherever it was fetched.</li>
        <li><strong>Analysis &amp; ML</strong>: genealogy, migration, institution networks, fame vs. influence, gender, eponyms; node embeddings, advisor link prediction, field classification, similarity.</li>
      </ol>
      <h3 className="font-semibold mt-6 mb-2">The roster query</h3>
      <pre className="card p-4 text-sm overflow-x-auto font-mono leading-snug"><code>{SPARQL}</code></pre>

      <h2 className="serif text-2xl mt-10 mb-3">Read the numbers carefully</h2>
      <ul className="list-disc pl-6 grid gap-2">
        <li><strong>This is Wikidata coverage, not history.</strong> Who has an item, an English article and the “mathematician” occupation is shaped by language, geography, fame and the biases of editors. Gaps are not random: older, European, male and famous mathematicians are better described.</li>
        <li>The occupation filter is broad: Galileo, Josef Stefan and Sophie Wilson are in it.</li>
        <li>Doctoral links are incomplete, especially outside Europe and North America and before the 19th century. A missing advisor usually means a missing record, not a self-taught mathematician.</li>
        <li>Names are not unique (four pairs of different people share a name in the original list). Everything is keyed on Wikidata QIDs; the explorer shows life dates to tell namesakes apart.</li>
        <li>Undated jobs are placed at birth + 35 years for the migration map; these are marked as estimates.</li>
        <li>Predicted advisors and fields are model hypotheses, labelled as such, never merged into the data.</li>
      </ul>

      <h2 className="serif text-2xl mt-10 mb-3">Licences</h2>
      <p>Wikidata content is <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>. Wikipedia article text is CC BY-SA and is <strong>not</strong> reproduced here: only titles and links. Portraits are loaded from Wikimedia Commons under their own licences. Basemap: Natural Earth (public domain). Code: MIT.</p>
      <p className="mt-8"><a className="btn no-underline" href={REPO_URL}>View the source on GitHub ↗</a></p>
    </article>
  );
}
