import { useEffect, useState } from "react";
import { api, message } from "./api";
import { Mark, type MarkKind } from "./Mark";
import { useTitle } from "./route";
import { plural } from "./status";
import type { RunSummary, Source, Voice } from "./types";

/** How a run looks in a list: the backend's own state, never a guess about its sentences. */
export function summaryMark(run: RunSummary): MarkKind {
  if (run.status !== "finished" || run.verification === "pending") return "checking";
  if (run.ready) return "supported";
  return run.flagged_sentences ? "critical" : "warning";
}

const outcome: Record<string, string> = {
  completed: "Finished",
  completed_with_flags: "Finished with flags",
  incomplete: "Incomplete",
  insufficient_evidence: "Sources don't say enough",
  limit_reached: "Stopped at a limit",
  cancelled: "Stopped by you",
  failed: "Failed",
};

export function Overview({ ready }: { ready: boolean }) {
  useTitle("Overview");
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [sources, setSources] = useState<Source[] | null>(null);
  const [voice, setVoice] = useState<Voice | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.runs().then(setRuns, (e) => setError(message(e)));
    api.sources().then(setSources, () => setSources(null));
    api.voice().then(setVoice, () => setVoice(null));
  }, [ready]);

  const open = runs?.filter((r) => r.status === "finished" && !r.ready && r.flagged_sentences);
  return (
    <main className="page">
      <header className="page-head">
        <div>
          <h1>Overview</h1>
          <p className="lede">
            Posts written from your own sources. Every sentence is checked against them, and you
            settle what the checker flags.
          </p>
        </div>
        <a className="button primary" href="#/new">
          New draft
        </a>
      </header>

      <section className="facts" aria-label="At a glance">
        <a className="fact" href="#/sources">
          <span className="fact-label">Sources</span>
          <span className="fact-value">{sources ? sources.length : "–"}</span>
          <span className="fact-note">
            {sources ? `${sources.filter((s) => s.ownership === "mine").length} marked yours` : "Not loaded"}
          </span>
        </a>
        <a className="fact" href="#/voice">
          <span className="fact-label">Your voice</span>
          <span className="fact-value small">{voice?.profile ? "Learnt" : "Not learnt"}</span>
          <span className="fact-note">
            {voice ? plural(voice.samples.length, "sample") : "Not loaded"}
            {voice?.stale ? ", out of date" : ""}
          </span>
        </a>
        <div className="fact">
          <span className="fact-label">Drafts with open flags</span>
          <span className="fact-value">{open ? open.length : "–"}</span>
          <span className="fact-note">{runs ? `of ${plural(runs.length, "draft")}` : "Not loaded"}</span>
        </div>
      </section>

      <section aria-labelledby="drafts-title">
        <h2 id="drafts-title" className="section-title">
          Drafts
        </h2>
        {error && (
          <p className="notice bad" role="alert">
            {error}
          </p>
        )}
        {!runs && !error && <p className="quiet">Loading your drafts…</p>}
        {runs?.length === 0 && (
          <div className="empty">
            <h3>No drafts yet</h3>
            <ol className="steps">
              <li>
                <a href="#/sources">Add sources</a>: notes, documents, photos or recordings, each
                marked as yours or someone else's.
              </li>
              <li>
                <a href="#/new">Start a draft</a>: say what the post should be about, and where it
                goes.
              </li>
              <li>Review it: read the passages behind each sentence and settle every flag.</li>
            </ol>
          </div>
        )}
        {!!runs?.length && (
          <ol className="draft-list" aria-label="Drafts">
            {runs.map((run) => (
              <li key={run.id} className={run.ready ? "is-ready" : run.flagged_sentences ? "is-open" : ""}>
                <a href={`#/runs/${run.id}`}>
                  <Mark kind={summaryMark(run)} />
                  <span className="draft-title">{run.objective}</span>
                  <span className="draft-state">{state(run)}</span>
                  <span className="draft-meta">
                    {run.label} · run {run.id} · {new Date(run.started_at).toLocaleString()}
                  </span>
                </a>
              </li>
            ))}
          </ol>
        )}
      </section>
    </main>
  );
}

function state(run: RunSummary): string {
  if (run.status === "queued") return "Waiting";
  if (run.status === "running") return "Working";
  if (run.verification === "pending") return "Checking edits";
  if (run.ready) return "Ready for your final read";
  if (run.flagged_sentences) return `${plural(run.flagged_sentences, "sentence needs", "sentences need")} your review`;
  return outcome[run.stop_reason ?? "failed"] ?? "Not ready";
}
