import { type FormEvent, useEffect, useState } from "react";
import { AddSource } from "./AddSource";
import { api, message } from "./api";
import { recentRuns, remember } from "./recent";
import { plural } from "./status";
import type { Source } from "./types";

const MAX_SOURCES = 20;

export function Compose({ ready }: { ready: boolean }) {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [objective, setObjective] = useState("");
  const [min, setMin] = useState("50");
  const [max, setMax] = useState("400");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const recent = recentRuns();

  useEffect(() => {
    if (!ready && sources) return;
    api.sources().then(setSources, (e) => setError(message(e)));
  }, [ready]); // loads again once a lost server is back

  const added = (source: Source) => {
    setSources((old) => [...(old ?? []).filter((s) => s.id !== source.id), source]);
    setChosen((old) => (old.includes(source.id) ? old : [...old, source.id]));
  };
  const toggle = (id: string) =>
    setChosen((old) => (old.includes(id) ? old.filter((i) => i !== id) : [...old, id]));

  const [low, high] = [min, max].map((v) => (v.trim() === "" ? null : Number(v)));
  const badLimits =
    [low, high].some((v) => v != null && (!Number.isInteger(v) || v < 1)) ||
    (low != null && high != null && low > high);
  const missing = [
    !chosen.length && "choose at least one source",
    chosen.length > MAX_SOURCES && `choose at most ${MAX_SOURCES} sources`,
    !objective.trim() && "say what the post should be about",
    badLimits && "correct the word limits",
  ].filter(Boolean);

  async function start(event: FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError("");
    try {
      const limits = { min_words: low ?? null, max_words: high ?? null };
      const { id } = await api.startRun(objective.trim(), chosen, limits);
      remember({ id, objective: objective.trim() });
      location.hash = `#/runs/${id}`;
    } catch (e) {
      setError(message(e));
      setStarting(false);
    }
  }

  return (
    <main className="compose">
      <section className="intro">
        <h1>Write a post your own sources back up</h1>
        <p>
          An agent reads the sources you choose and drafts a LinkedIn post. Then every sentence is
          compared with those sources, and you see the passages behind it.
        </p>
      </section>

      <section aria-labelledby="sources-title">
        <h2 id="sources-title">Sources</h2>
        {!sources && !error && <p className="quiet">Loading your sources…</p>}
        {sources?.length === 0 && (
          <p className="quiet">Nothing here yet. Add notes, a report or anything else to draw on.</p>
        )}
        {!!sources?.length && (
          <ul className="sources">
            {sources.map((s) => (
              <li key={s.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={chosen.includes(s.id)}
                    onChange={() => toggle(s.id)}
                  />
                  <span className="source-title">{s.title}</span>
                  <span className={`owner ${s.ownership}`}>
                    {s.ownership === "mine" ? "Mine" : "Someone else's"}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}
        <AddSource onAdded={added} known={sources ?? []} />
      </section>

      <form onSubmit={start} aria-labelledby="objective-title">
        <h2 id="objective-title">Objective</h2>
        <label className="field">
          <span>What should the post say, and for whom?</span>
          <textarea
            rows={4}
            maxLength={1000}
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Explain why our database migration took twice as long as planned, for other small teams."
          />
        </label>
        <fieldset className="limits">
          <legend>Length in words</legend>
          <label>
            From <input inputMode="numeric" value={min} onChange={(e) => setMin(e.target.value)} />
          </label>
          <label>
            to <input inputMode="numeric" value={max} onChange={(e) => setMax(e.target.value)} />
          </label>
          <span className="quiet">Leave a box empty for no limit.</span>
        </fieldset>
        <button className="button primary" disabled={!ready || starting || missing.length > 0}>
          {starting ? "Starting…" : "Write the draft"}
        </button>
        <p className="quiet" aria-live="polite">
          {missing.length > 0
            ? `First ${missing.join(", then ")}.`
            : `Uses ${plural(chosen.length, "source")}. This can take a few minutes.`}
        </p>
        {error && (
          <p className="notice bad" role="alert">
            {error}
          </p>
        )}

        {recent.length > 0 && (
          <nav className="recent" aria-labelledby="recent-title">
            <h2 id="recent-title">Recent drafts</h2>
            <ul>
              {recent.map((r) => (
                <li key={r.id}>
                  <a href={`#/runs/${r.id}`}>{r.objective}</a>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </form>
    </main>
  );
}
