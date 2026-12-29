import { useEffect, useState } from "react";
import { api, message } from "./api";
import { plural } from "./status";
import type { Niche, NicheItem } from "./types";

const bases: Record<NicheItem["basis"], (item: NicheItem) => string> = {
  observed: (i) => `In ${i.samples} samples`,
  tentative: () => "In one sample; check it",
  author: () => "Yours",
};

/** What the author writes about, learnt from the same samples as the voice. It shapes word
 * choice, never what a draft says. */
export function NichePanel({
  ready,
  hasSamples,
  onChange,
}: {
  ready: boolean;
  hasSamples: boolean;
  onChange: (n: Niche) => void;
}) {
  const [niche, setNiche] = useState<Niche | null>(null);
  const [label, setLabel] = useState("");
  const [terms, setTerms] = useState<string[]>([]);
  const [busy, setBusy] = useState<"" | "learn" | "save">("");
  const [error, setError] = useState("");

  const show = (n: Niche) => {
    setNiche(n);
    setLabel(n.profile?.label?.text ?? "");
    setTerms(n.profile?.terms.map((t) => t.text) ?? []);
    onChange(n);
  };
  useEffect(() => {
    api.niche().then(show, (e) => setError(message(e)));
  }, []); // loads once

  async function attempt(kind: typeof busy, change: () => Promise<Niche>) {
    setBusy(kind);
    setError("");
    try {
      show(await change());
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }

  const profile = niche?.profile;
  const known = profile?.terms ?? [];
  const changed =
    label !== (profile?.label?.text ?? "") ||
    JSON.stringify(terms) !== JSON.stringify(known.map((t) => t.text));
  const item = (text: string) => known.find((t) => t.text === text);

  return (
    <section className="panel pad voice" aria-labelledby="niche-title">
      <header className="panel-head">
        <h2 id="niche-title">Your niche</h2>
        <span className="quiet">
          {profile
            ? `${profile.label?.text ?? "No subject"}, ${plural(profile.terms.length, "term")}${niche?.stale ? ", out of date" : ""}`
            : "Not learnt yet"}
        </span>
      </header>
      <p className="quiet">
        What you usually write about, and the words you use for it, learnt from the same samples as your voice. Drafts may use these words where your sources are about the same thing. They are
        never treated as facts.
      </p>
      <div className="actions">
        <button
          className="button primary"
          disabled={!ready || !!busy || !hasSamples}
          onClick={() => attempt("learn", api.learnNiche)}
        >
          {busy === "learn" ? "Reading your writing…" : profile ? "Learn again" : "Learn my niche"}
        </button>
      </div>
      {profile && (
        <section aria-label="Niche profile">
          {niche?.to_confirm.map((note) => (
            <p key={note} className="notice warn">
              {note}
            </p>
          ))}
          <label className="field">
            <span>Subject</span>
            <input
              aria-label="Niche subject"
              value={label}
              maxLength={60}
              onChange={(e) => setLabel(e.target.value)}
            />
          </label>
          {profile.label && label === profile.label.text && (
            <p className="quiet">
              {bases[profile.label.basis](profile.label)}
              {profile.label.examples[0] && (
                <>
                  : <q>{profile.label.examples[0]}</q>
                </>
              )}
            </p>
          )}
          <ol className="traits">
            {terms.map((term, i) => (
              <li key={i}>
                {item(term) && (
                  <span className={`basis ${item(term)?.basis}`}>{bases[item(term)!.basis](item(term)!)}</span>
                )}
                <input
                  aria-label={`Niche term ${i + 1}`}
                  value={term}
                  maxLength={60}
                  onChange={(e) => setTerms(terms.map((t, j) => (j === i ? e.target.value : t)))}
                />
                {item(term)?.examples[0] && <q className="quiet">{item(term)?.examples[0]}</q>}
                <button
                  className="link"
                  onClick={() => setTerms(terms.filter((_, j) => j !== i))}
                  aria-label={`Remove term ${term}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
          <div className="actions">
            <button
              className="button small"
              disabled={terms.length >= 10}
              onClick={() => setTerms([...terms, ""])}
            >
              Add a term
            </button>
            {changed && (
              <button
                className="button primary small"
                disabled={!!busy}
                onClick={() =>
                  attempt("save", () =>
                    api.saveNiche(
                      label.trim(),
                      terms.map((t) => t.trim()).filter(Boolean),
                    ),
                  )
                }
              >
                {busy === "save" ? "Saving…" : "Save the niche"}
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
