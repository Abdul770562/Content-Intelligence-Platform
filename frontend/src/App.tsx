import { useEffect, useState } from "react";
import { api, message } from "./api";
import { Compose } from "./Compose";
import { HowItWorks } from "./HowItWorks";
import { Mark } from "./Mark";
import { Missing } from "./Missing";
import { Overview, summaryMark } from "./Overview";
import { applyTheme, readPrefs } from "./prefs";
import { type Route, useRoute } from "./route";
import { RunPage } from "./RunPage";
import { Settings } from "./Settings";
import { SourcePage, SourcesPage } from "./Sources";
import type { RunSummary } from "./types";
import { VoicePage } from "./VoicePage";

/** Null while the model is ready or not yet asked. */
function useModelProblem(): string | null {
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    const ask = () =>
      api.health().then(
        (health) => setProblem(health.ok ? null : health.model),
        (error) => setProblem(message(error)),
      );
    ask();
    const timer = setInterval(ask, 5_000);
    return () => clearInterval(timer);
  }, []);
  return problem;
}

/** The newest drafts for the sidebar, asked again whenever the page changes. */
function useRecent(route: Route): RunSummary[] | null {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [tick, setTick] = useState(0);
  const busy = !!runs?.some((r) => r.status !== "finished" || r.verification === "pending");
  useEffect(() => {
    let active = true;
    api.runs().then(
      (found) => active && setRuns(found),
      () => active && setRuns((old) => old ?? []),
    );
    return () => {
      active = false;
    };
  }, [route, tick]);
  useEffect(() => {
    // While a draft is still being written or checked, its state is asked again.
    if (!busy) return;
    const timer = setTimeout(() => setTick((n) => n + 1), 3000);
    return () => clearTimeout(timer);
  }, [busy, runs]);
  return runs;
}

const icon = (d: string) => (
  <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
    <path d={d} />
  </svg>
);

const NAV: [Route["page"], string, string, string][] = [
  ["overview", "#/", "Overview", "M3 11.5 12 4l9 7.5M5.5 9.5V20h13V9.5"],
  ["new", "#/new", "New draft", "M14 3H6v18h12V7zM14 3v4h4M12 11v6M9 14h6"],
  ["sources", "#/sources", "Sources", "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zm0 0v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"],
  ["voice", "#/voice", "Voice and niche", "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"],
  ["how", "#/how", "How it works", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16v-4M12 8h.01"],
  ["settings", "#/settings", "Settings", "M4 7h10M18 7h2M4 17h4M12 17h8M14 4v6M8 14v6"],
];

export function App() {
  const route = useRoute();
  const problem = useModelProblem();
  const recent = useRecent(route);
  const [menu, setMenu] = useState(false);
  useEffect(() => applyTheme(readPrefs().theme), []);
  useEffect(() => setMenu(false), [route]);

  const current = route.page === "source" ? "sources" : route.page;
  return (
    <div className="shell">
      <a className="skip" href="#main">
        Skip to the page
      </a>
      <aside className={menu ? "side open" : "side"} aria-label="Contigence">
        <div className="side-top">
          <a className="brand" href="#/">
            <span className="glyph" aria-hidden="true">
              C
            </span>
            Contigence
          </a>
          <button
            className="menu-button"
            aria-expanded={menu}
            aria-controls="side-nav"
            onClick={() => setMenu(!menu)}
          >
            Menu
          </button>
        </div>
        <div className="side-body" id="side-nav">
          <nav aria-label="Main">
            <ul className="nav">
              {NAV.map(([page, href, name, d]) => (
                <li key={page}>
                  <a href={href} aria-current={current === page ? "page" : undefined}>
                    {icon(d)}
                    {name}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <h2 className="side-heading">Recent</h2>
          {recent === null ? (
            <p className="side-note">Loading…</p>
          ) : recent.length === 0 ? (
            <p className="side-note">None yet.</p>
          ) : (
            <ul className="recent">
              {recent.slice(0, 6).map((run) => (
                <li key={run.id}>
                  <a
                    href={`#/runs/${run.id}`}
                    aria-current={route.page === "run" && route.id === run.id ? "page" : undefined}
                  >
                    <Mark kind={summaryMark(run)} />
                    <span className="recent-title">{run.objective}</span>
                    <span className="recent-meta">
                      run {run.id} · {recentState(run)}
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          )}
          <p className={problem ? "side-foot down" : "side-foot"} role="status">
            <span className="live" aria-hidden="true" />
            {problem ? "Not ready" : "Runs on this computer"}
          </p>
        </div>
      </aside>
      <div className="main" id="main" tabIndex={-1}>
        {problem && (
          <p className="notice warn banner" role="alert">
            {problem} Your sources and drafts are safe, but nothing can be written or checked
            until then.
          </p>
        )}
        <Page route={route} ready={!problem} />
      </div>
    </div>
  );
}

function recentState(run: RunSummary): string {
  if (run.status !== "finished") return run.status === "queued" ? "waiting" : "working";
  if (run.verification === "pending") return "checking";
  if (run.ready) return "ready";
  return run.flagged_sentences ? `${run.flagged_sentences} open` : "not ready";
}

function Page({ route, ready }: { route: Route; ready: boolean }) {
  switch (route.page) {
    case "overview":
      return <Overview ready={ready} />;
    case "new":
      return <Compose ready={ready} />;
    case "run":
      return <RunPage key={route.id} id={route.id} />;
    case "sources":
      return <SourcesPage />;
    case "source":
      return <SourcePage key={route.id} id={route.id} />;
    case "voice":
      return <VoicePage ready={ready} />;
    case "how":
      return <HowItWorks />;
    case "settings":
      return <Settings />;
    default:
      return <Missing />;
  }
}
