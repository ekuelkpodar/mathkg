import { Suspense, lazy, useEffect } from "react";
import { href, useRoute } from "./lib/router";
import { useTheme } from "./lib/theme";
import { Loading } from "./components/States";

const Story = lazy(() => import("./views/Story"));
const Tree = lazy(() => import("./views/Tree"));
const Connect = lazy(() => import("./views/Connect"));
const Network = lazy(() => import("./views/Network"));
const MapView = lazy(() => import("./views/MapView"));
const PersonView = lazy(() => import("./views/Person"));
const Fame = lazy(() => import("./views/Fame"));
const Ask = lazy(() => import("./views/Ask"));
const About = lazy(() => import("./views/About"));
const Disciplines = lazy(() => import("./views/Disciplines"));

const NAV: [string, string][] = [
  ["", "Story"],
  ["tree", "Family tree"],
  ["connect", "Connect"],
  ["network", "Network"],
  ["map", "Map"],
  ["fame", "Fame vs. influence"],
  ["disciplines", "Disciplines"],
  ["ask", "Ask the graph"],
  ["about", "About"],
];

export const REPO_URL = "https://github.com/ekuelkpodar/mathkg";

export default function App() {
  const route = useRoute();
  const [theme, toggle] = useTheme();
  const view = route.path[0] ?? "";

  useEffect(() => {
    const label = NAV.find(([k]) => k === view)?.[1];
    document.title = label && view ? `${label} · The Mathematicians' Atlas` : "The Mathematicians' Atlas";
    if (!["map", "network"].includes(view)) window.scrollTo({ top: 0 });
  }, [view, route.path[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  let page;
  switch (view) {
    case "tree": page = <Tree />; break;
    case "connect": page = <Connect />; break;
    case "network": page = <Network />; break;
    case "map": page = <MapView />; break;
    case "person": page = <PersonView qid={route.path[1] ?? null} />; break;
    case "fame": page = <Fame />; break;
    case "ask": page = <Ask />; break;
    case "about": page = <About />; break;
    case "disciplines": page = <Disciplines />; break;
    default: page = <Story />;
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-40 border-b border-rule bg-paper/90 backdrop-blur supports-[backdrop-filter]:bg-paper/75">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 flex flex-wrap items-center gap-x-4 min-h-14 py-2 lg:py-0 lg:h-14 lg:flex-nowrap">
          <a href="#/" className="serif text-[1.15rem] text-ink no-underline whitespace-nowrap" aria-label="The Mathematicians' Atlas, home">
            The Mathematicians’ <span className="italic text-accent-ink">Atlas</span>
          </a>
          <nav aria-label="Views" className="order-last w-full lg:order-none lg:w-auto lg:flex-1 overflow-x-auto [scrollbar-width:none] -mx-1 pt-1 lg:pt-0">
            <ul className="flex gap-1 text-sm lg:justify-end min-w-max">
              {NAV.slice(1).map(([k, label]) => (
                <li key={k}>
                  <a
                    href={href(k)}
                    aria-current={view === k ? "page" : undefined}
                    className={`block rounded-full px-3 py-1.5 no-underline transition-colors ${
                      view === k ? "bg-ink text-paper" : "text-ink-2 hover:text-ink hover:bg-paper-2"
                    }`}
                  >
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <button
            type="button"
            onClick={toggle}
            className="btn !px-2.5 ml-auto lg:ml-0"
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            title="Toggle theme"
          >
            {theme === "dark" ? (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
            ) : (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" /></svg>
            )}
          </button>
        </div>
      </header>
      <main id="main" className="flex-1">
        <Suspense fallback={<Loading label="Loading view" />}>{page}</Suspense>
      </main>
      <footer className="border-t border-rule mt-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-8 text-sm text-ink-3 flex flex-wrap gap-x-6 gap-y-2 justify-between">
          <p>Data: <a href="https://www.wikidata.org">Wikidata</a> (CC0) and Wikimedia pageviews. No Wikipedia text is reproduced.</p>
          <p><a href={href("about")}>Method &amp; caveats</a> · <a href={REPO_URL}>Source code</a></p>
        </div>
      </footer>
    </div>
  );
}
