import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, message } from "./api";
import { DraftReview } from "./DraftReview";
import { Mark } from "./Mark";
import { useTitle } from "./route";
import { plural } from "./status";
import { Timeline } from "./Timeline";
import type { Draft, Run, Step } from "./types";

const POLL_MS = 1_000;

const outcomes = {
  completed: "The draft is finished.",
  completed_with_flags: "The draft isn't ready. Some sentences need your review.",
  incomplete: "The draft isn't complete. It doesn't have the length you asked for.",
  insufficient_evidence: "Your sources don't say enough for this objective.",
  limit_reached: "The agent stopped early because it reached a limit",
  cancelled: "You stopped this run.",
  failed: "The run failed.",
};

const limitNames: Record<string, string> = {
  steps: "number of steps",
  run_time: "total time",
  model_call_time: "time for one answer from the model",
  invalid_actions: "repeated actions that weren't possible",
};

export function RunPage({ id }: { id: number }) {
  const [run, setRun] = useState<Run | null>(null);
  const [steps, setSteps] = useState<Step[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [gone, setGone] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [round, setRound] = useState(0); // raised to start polling again
  const lastStep = useRef(0);
  useTitle(
    run ? (run.status === "finished" ? "Draft review" : "Live run") : gone ? "Draft not found" : "Draft",
  );

  // Asks again until the run is finished and no edited sentence waits for its check.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let active = true;
    async function load() {
      let again = true;
      try {
        const next = await api.run(id);
        const fresh = await api.steps(id, lastStep.current);
        const text = next.status === "finished" ? await api.draft(id) : null;
        if (!active) return;
        setRun(next);
        setSteps((old) => [...old, ...fresh.filter((s) => s.number > (old.at(-1)?.number ?? 0))]);
        lastStep.current = Math.max(lastStep.current, ...fresh.map((s) => s.number));
        setDraft(text);
        setError("");
        again = !text || text.verification === "pending";
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.status === 404) {
          setGone(true);
          return;
        }
        setError(`${message(e)} Trying again…`);
      }
      if (again) timer = setTimeout(load, POLL_MS);
    }
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, round]);

  const changed = useCallback((next: Draft) => {
    setDraft(next);
    setRound((n) => n + 1);
  }, []);

  async function stop() {
    setStopping(true);
    try {
      await api.cancel(id);
    } catch (e) {
      // It finished a moment earlier. The next answer shows how.
      if (!(e instanceof ApiError && e.status === 409)) {
        setError(message(e));
        setStopping(false);
      }
    }
  }

  if (gone) {
    return (
      <main className="page run">
        <header className="page-head">
          <div>
            <h1>This draft isn't here</h1>
            <p className="lede">
              It may belong to another data folder. Your other drafts are on the overview.
            </p>
          </div>
        </header>
        <a className="button" href="#/">
          Go to the overview
        </a>
      </main>
    );
  }
  if (!run) {
    return (
      <main className="page run">
        {error ? (
          <p className="notice bad" role="alert">
            {error}
          </p>
        ) : (
          <p className="quiet">Loading…</p>
        )}
      </main>
    );
  }

  const working = run.status !== "finished";
  return (
    <main className="page run">
      <p className="crumbs">
        <a href="#/">Drafts</a> / Run {run.id}
      </p>
      <header className="run-head">
        <h1>{run.objective}</h1>
        <p className="meta">
          <span>
            Objective · {run.brief.label}
            {run.brief.voice ? " · in your voice" : ""}
            {run.brief.niche ? " · your niche's words" : ""}
          </span>
          {run.brief.emoji_level && <span>emojis: {run.brief.emoji_level}</span>}
          {run.voice_match && (
            <span
              title={`Measured by code against your writing samples: ${Object.entries(run.voice_match.parts)
                .map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`)
                .join(", ")}. It says nothing about the facts.`}
            >
              voice match: {run.voice_match.score}/100
            </span>
          )}
          <span>
            {plural(run.steps ?? steps.length, "agent step")}
            {run.status === "finished" ? ` in ${Math.round(run.seconds)} s` : ""}
          </span>
        </p>
        {run.brief.tone_notes?.map((note) => (
          <p key={note} className="quiet">
            {note}
          </p>
        ))}
      </header>
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}

      {working ? (
        <section className="working" aria-label="Progress">
          <div>
            <p className="now" role="status">
              <Mark kind="checking" />
              {stopping ? "Stopping after the current step…" : activity(run, steps)}
            </p>
            <p className="quiet">
              {steps.length === 0 && run.status === "running"
                ? "The first step takes longer if the model still has to load. "
                : "The agent chooses each step itself. "}
              You can leave this page and come back.
            </p>
          </div>
          <button className="button" onClick={stop} disabled={stopping}>
            Stop
          </button>
        </section>
      ) : (
        <Outcome run={run} />
      )}

      {draft && draft.sentences.length > 0 && <DraftReview draft={draft} onChange={changed} />}

      {working ? (
        <Timeline steps={steps} />
      ) : (
        <details className="history" open={!draft?.sentences.length}>
          <summary>
            How the agent worked: {plural(steps.length, "step")} in {Math.round(run.seconds)} s
          </summary>
          <Timeline steps={steps} />
        </details>
      )}
    </main>
  );
}

function activity(run: Run, steps: Step[]): string {
  if (run.status === "queued") return "Waiting for another job to finish…";
  switch (steps.at(-1)?.tool) {
    case undefined:
      return "Reading the objective…";
    case "save_draft":
    case "revise_sentence":
      return "Going through the check results…";
    case "finish":
      return "Checking the final draft…";
    default:
      return "Deciding what to do next…";
  }
}

function Outcome({ run }: { run: Run }) {
  const reason = run.stop_reason ?? "failed";
  const calm = reason === "completed" || reason === "completed_with_flags";
  return (
    <section className={calm ? "outcome" : "outcome warn"} aria-label="Result">
      <p className="outcome-title" role="status">
        {outcomes[reason]}
        {reason === "limit_reached" &&
          (run.limit_hit
            ? `: ${limitNames[run.limit_hit] ?? run.limit_hit.replaceAll("_", " ")}.`
            : ".")}
      </p>
      {run.error && <p>{run.error}</p>}
      {calm && run.limit_hit && (
        <p className="quiet">
          The draft was complete when the {limitNames[run.limit_hit] ?? run.limit_hit.replaceAll("_", " ")}{" "}
          limit stopped the agent.
        </p>
      )}
      {(run.agent_summary || run.agent_open_issues.length > 0) && (
        <details open={reason === "insufficient_evidence"}>
          <summary>The agent's own note, which nobody checked</summary>
          {run.agent_summary && <p>{run.agent_summary}</p>}
          {run.agent_open_issues.length > 0 && (
            <ul>
              {run.agent_open_issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          )}
        </details>
      )}
    </section>
  );
}
