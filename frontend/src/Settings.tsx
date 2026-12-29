import { useEffect, useState } from "react";
import { api, message } from "./api";
import { EMOJIS } from "./Compose";
import { Mark } from "./Mark";
import { type Prefs, readPrefs, savePrefs } from "./prefs";
import { useTitle } from "./route";
import type { Platform, Setup } from "./types";

const LIMITS: [string, string][] = [
  ["max_steps", "Steps per run"],
  ["max_searches", "Searches per run"],
  ["max_revisions", "Revisions per run"],
  ["max_run_seconds", "Seconds per run"],
];

/** What this installation uses, read from the server, and this browser's own choices. */
export function Settings() {
  useTitle("Settings");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [prefs, setPrefs] = useState<Prefs>(readPrefs);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  useEffect(() => {
    api.setup().then(setSetup, (e) => setError(message(e)));
    api.platforms().then(setPlatforms, () => setPlatforms([]));
  }, []);
  const change = (next: Partial<Prefs>) => {
    setPrefs(savePrefs(next));
    setSaved("Saved in this browser.");
  };
  const formats = platforms.find((p) => p.key === prefs.platform)?.formats ?? [];

  return (
    <main className="page narrow">
      <header className="page-head">
        <div>
          <h1>Settings</h1>
          <p className="lede">
            Models and limits are set where Contigence is installed and only shown here. The
            choices below are kept in this browser.
          </p>
        </div>
      </header>

      <section className="panel pad" aria-labelledby="setup-title">
        <header className="panel-head">
          <h2 id="setup-title">Setup</h2>
        </header>
        {error && (
          <p className="notice bad" role="alert">
            {error}
          </p>
        )}
        {!setup && !error && <p className="quiet">Loading…</p>}
        {setup && (
          <>
            <p className={setup.ready ? "setup-state ok" : "setup-state down"} role="status">
              <Mark kind={setup.ready ? "supported" : "critical"} />
              {setup.ready ? "The local model is ready." : setup.problem}
            </p>
            <dl className="facts-list">
              {(
                [
                  ["Agent, writer and checker", <><code>{setup.model}</code>, {setup.context_tokens.toLocaleString()} tokens of context</>],
                  ["Independent verifier", <><code>{setup.verifier_model}</code>, mode <code>{setup.verifier_mode}</code></>],
                  ["Speech", <code>{setup.speech_model}</code>],
                  ["Instructions hidden in sources", setup.injection_classifier ? "Marked by a classifier when a source is added" : "Classifier off"],
                  ...LIMITS.map(([key, name]) => [name, setup.limits[key]?.toLocaleString()] as const),
                ] as const
              ).map(([name, value]) => (
                <div key={name} className="pair">
                  <dt>{name}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </>
        )}
      </section>

      <section className="panel pad" aria-labelledby="defaults-title">
        <header className="panel-head">
          <h2 id="defaults-title">New drafts start with</h2>
          <span className="quiet" role="status">
            {saved}
          </span>
        </header>
        <div className="grid-fields">
          <label className="field">
            <span>Platform</span>
            <select
              value={prefs.platform}
              onChange={(e) => {
                const first = platforms.find((p) => p.key === e.target.value)?.formats[0];
                change({ platform: e.target.value, format: first?.key ?? "post" });
              }}
            >
              {platforms.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Form</span>
            <select value={prefs.format} onChange={(e) => change({ format: e.target.value })}>
              {formats.map((f) => (
                <option key={f.key} value={f.key}>
                  {f.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Emojis</span>
            <select
              value={prefs.emoji}
              onChange={(e) => change({ emoji: e.target.value as Prefs["emoji"] })}
            >
              {EMOJIS.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={prefs.hashtags}
            onChange={(e) => change({ hashtags: e.target.checked })}
          />
          Add hashtags made of my sources' words
        </label>
      </section>

      <section className="panel pad" aria-labelledby="look-title">
        <header className="panel-head">
          <h2 id="look-title">Appearance</h2>
        </header>
        <div className="segmented" role="group" aria-label="Theme">
          {(["system", "light", "dark"] as const).map((theme) => (
            <button key={theme} aria-pressed={prefs.theme === theme} onClick={() => change({ theme })}>
              {theme === "system" ? "Like this computer" : theme === "light" ? "Light" : "Dark"}
            </button>
          ))}
        </div>
      </section>
    </main>
  );
}
