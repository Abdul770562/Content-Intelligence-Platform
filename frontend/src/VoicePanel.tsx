import { type FormEvent, useEffect, useState } from "react";
import { api, message } from "./api";
import { plural } from "./status";
import type { Basis, Trait, Voice } from "./types";

const bases: Record<Basis, (t: Trait) => string> = {
  measured: () => "Counted in your samples",
  observed: (t) => `Seen in ${t.samples} samples`,
  tentative: () => "Seen once or not always; used lightly",
  author: () => "Yours",
};

/** The author's own writing, and the voice learnt from it. It shapes how drafts read, never
 * what they say. */
export function VoicePanel({ ready, onChange }: { ready: boolean; onChange: (v: Voice) => void }) {
  const [voice, setVoice] = useState<Voice | null>(null);
  const [traits, setTraits] = useState<Trait[]>([]);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [added, setAdded] = useState("");
  const [busy, setBusy] = useState<"" | "sample" | "learn" | "save">("");
  const [error, setError] = useState("");

  const show = (v: Voice) => {
    setVoice(v);
    setTraits(v.profile?.traits ?? []);
    onChange(v);
  };
  useEffect(() => {
    api.voice().then(show, (e) => setError(message(e)));
  }, []); // loads once

  async function attempt(kind: typeof busy, change: () => Promise<Voice>): Promise<boolean> {
    setBusy(kind);
    setError("");
    try {
      show(await change());
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally {
      setBusy("");
    }
  }

  async function addSample(event: FormEvent) {
    event.preventDefault();
    if (await attempt("sample", () => api.addSample(title.trim(), text))) {
      setAdded(`Added “${title.trim() || "your sample"}”.`);
      setTitle("");
      setText("");
    }
  }

  const changed = JSON.stringify(traits) !== JSON.stringify(voice?.profile?.traits ?? []);
  const edit = (index: number, instruction: string) =>
    setTraits(traits.map((t, i) => (i === index ? { ...t, instruction } : t)));
  const profile = voice?.profile;

  return (
    <section className="panel pad voice" aria-labelledby="voice-title">
      <header className="panel-head">
        <h2 id="voice-title">Your writing voice</h2>
        <span className="quiet">
          {profile
            ? `Learnt from ${plural(profile.samples, "sample")}${voice?.stale ? ", out of date" : ""}`
            : "Not learnt yet"}
        </span>
      </header>
      <p className="quiet">
        Paste posts or articles you wrote yourself. Contigence learns how you write: sentence
        length, tone, openings and endings. It never takes facts from them, and drafts are still
        checked against your sources only.
      </p>

      {!!voice?.samples.length && (
        <ul className="samples">
          {voice.samples.map((s) => (
            <li key={s.id}>
              <span>{s.title}</span>
              <span className="quiet">{plural(s.words, "word")}</span>
              <button
                className="link"
                disabled={!!busy}
                onClick={() => attempt("sample", () => api.removeSample(s.id))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      <form className="sample-form" onSubmit={addSample}>
        <label className="field">
          <span>Where it appeared (optional)</span>
          <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="field">
          <span>Something you wrote</span>
          <textarea
            rows={5}
            maxLength={20000}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <button className="button" disabled={!text.trim() || !!busy}>
          {busy === "sample" ? "Adding…" : "Add sample"}
        </button>
        {added && (
          <span className="quiet" role="status">
            {added}
          </span>
        )}
      </form>

      <div className="actions">
        <button
          className="button primary"
          disabled={!ready || !!busy || !voice?.samples.length}
          onClick={() => attempt("learn", api.learnVoice)}
        >
          {busy === "learn"
            ? "Reading your writing…"
            : profile
              ? "Learn my voice again"
              : "Learn my voice"}
        </button>
        {busy === "learn" && <span className="quiet">This can take a minute or two.</span>}
        {voice?.stale && (
          <span className="quiet">Your samples changed since the voice was learnt.</span>
        )}
      </div>

      {profile && (
        <section aria-label="Voice profile">
          {profile.limited && (
            <p className="notice warn">
              Learnt from fewer than three samples, so habits and chance are hard to tell apart.
              Add more of your writing for a surer profile.
            </p>
          )}
          <ol className="traits">
            {traits.map((t, i) => (
              <li key={i}>
                <span className={`basis ${t.basis}`}>{bases[t.basis](t)}</span>
                <input
                  aria-label={`Voice: ${t.aspect}`}
                  value={t.instruction}
                  maxLength={300}
                  onChange={(e) => edit(i, e.target.value)}
                />
                {t.examples[0] && <q className="quiet">{t.examples[0]}</q>}
                <button
                  className="link"
                  onClick={() => setTraits(traits.filter((_, j) => j !== i))}
                  aria-label={`Remove ${t.aspect}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
          <div className="actions">
            <button
              className="button small"
              onClick={() =>
                setTraits([
                  ...traits,
                  { aspect: "other", instruction: "", basis: "author", examples: [], samples: 0 },
                ])
              }
            >
              Add an instruction
            </button>
            {changed && (
              <button
                className="button primary small"
                disabled={!!busy || traits.some((t) => !t.instruction.trim())}
                onClick={() => attempt("save", () => api.saveVoice(traits))}
              >
                {busy === "save" ? "Saving…" : "Save the voice"}
              </button>
            )}
          </div>
        </section>
      )}
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
