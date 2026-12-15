import { useEffect, useState } from "react";
import { api, message } from "./api";
import { Inspector } from "./Inspector";
import { plural, viewOf } from "./status";
import type { Draft, Sentence, SentenceEdit } from "./types";

const keep = ({ id, text }: Sentence): SentenceEdit => ({ id, text });

/** Wide screens show the evidence beside the draft, narrow ones below the chosen sentence. */
function useWide(): boolean {
  const [wide, setWide] = useState(() => matchMedia("(min-width: 60rem)").matches);
  useEffect(() => {
    const media = matchMedia("(min-width: 60rem)");
    const update = () => setWide(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return wide;
}

export function DraftReview({
  draft,
  onChange,
}: {
  draft: Draft;
  onChange: (draft: Draft) => void;
}) {
  const { sentences } = draft;
  const wide = useWide();
  const [selected, setSelected] = useState<number | null>(() => {
    const first = sentences.find((s) => viewOf(s).review) ?? (wide ? sentences[0] : undefined);
    return first?.id ?? null;
  });
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [removed, setRemoved] = useState<{ index: number; text: string } | null>(null);

  async function attempt(change: () => Promise<Draft>): Promise<boolean> {
    setBusy(true);
    setError("");
    try {
      onChange(await change());
      setEditing(null);
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally {
      setBusy(false);
    }
  }
  const save = (edits: SentenceEdit[]) => attempt(() => api.saveDraft(draft.run_id, edits));

  const edit = (id: number, text: string) =>
    save(sentences.map((s) => (s.id === id ? { id, text } : keep(s))));
  const append = (text: string) => save([...sentences.map(keep), { id: null, text }]);
  const checkAgain = () => save(sentences.map(keep));

  async function remove(sentence: Sentence) {
    const index = sentences.indexOf(sentence);
    if (await save(sentences.filter((s) => s !== sentence).map(keep))) {
      setRemoved({ index, text: sentence.text });
      setSelected(null);
    }
  }
  async function restore() {
    if (!removed) return;
    const edits: SentenceEdit[] = sentences.map(keep);
    edits.splice(removed.index, 0, { id: null, text: removed.text });
    if (await save(edits)) setRemoved(null);
  }
  const decide = (sentence: Sentence, decision: "confirmed" | "rejected") =>
    attempt(async () => {
      await api.decide(sentence, decision);
      return api.draft(draft.run_id);
    });

  const current = sentences.find((s) => s.id === selected);
  const inspector = current && (
    <Inspector
      key={`${current.id} ${current.text} ${current.check?.status}`}
      sentence={current}
      busy={busy}
      onEdit={() => setEditing(current.id)}
      onRemove={() => remove(current)}
      onDecide={(decision) => decide(current, decision)}
      onCheckAgain={checkAgain}
    />
  );

  return (
    <div className="review">
      <section className="draft" aria-labelledby="draft-title">
        <h2 id="draft-title">Draft</h2>
        <Readiness draft={draft} onCheckAgain={checkAgain} busy={busy} />
        {error && (
          <p className="notice bad" role="alert">
            {error}
          </p>
        )}
        <ol className="sentences">
          {sentences.map((s) => {
            const view = viewOf(s);
            return (
              <li
                key={s.id}
                className={`sentence ${view.key}${selected === s.id ? " open" : ""}${
                  s.starts_paragraph ? " paragraph" : ""
                }`}
              >
                {editing === s.id ? (
                  <Editor
                    start={s.text}
                    busy={busy}
                    onSave={(text) => (text === s.text ? setEditing(null) : edit(s.id, text))}
                    onCancel={() => setEditing(null)}
                  />
                ) : (
                  <button
                    className="words"
                    aria-expanded={selected === s.id}
                    onClick={() => setSelected(selected === s.id && !wide ? null : s.id)}
                  >
                    <span className="text">{s.text}</span>
                    <span className="badge">
                      <span aria-hidden="true">{view.mark}</span>{" "}
                      {view.review && <strong>Please review: </strong>}
                      {view.label}
                      {s.decision?.decision === "rejected" && " · You rejected this"}
                    </span>
                  </button>
                )}
                {!wide && selected === s.id && editing !== s.id && inspector}
              </li>
            );
          })}
        </ol>
        {editing === "new" ? (
          <Editor start="" busy={busy} onSave={append} onCancel={() => setEditing(null)} />
        ) : (
          <button className="button small" onClick={() => setEditing("new")}>
            Add a sentence
          </button>
        )}
        {removed && (
          <p className="quiet undo" role="status">
            Sentence deleted.{" "}
            <button className="link" onClick={restore} disabled={busy}>
              Undo
            </button>
          </p>
        )}
        <details className="about">
          <summary>How far to trust the checks</summary>
          <p>
            A small language model on this computer compares each sentence with your sources, and
            code checks numbers, quotations and who wrote the source. It sometimes flags sentences
            that are true and can miss ones that aren't. Read the passages before you decide.
          </p>
        </details>
      </section>
      {wide && (
        <aside className="side" aria-label="Evidence">
          {inspector ?? (
            <p className="quiet">Choose a sentence to see the passages behind it.</p>
          )}
        </aside>
      )}
    </div>
  );
}

function Editor({
  start,
  busy,
  onSave,
  onCancel,
}: {
  start: string;
  busy: boolean;
  onSave: (text: string) => void;
  onCancel: () => void;
}) {
  const [text, setText] = useState(start);
  const ready = text.trim() !== "" && !busy;
  return (
    <form
      className="editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onSave(text.trim());
      }}
    >
      <textarea
        aria-label={start ? "Edit the sentence" : "New sentence"}
        autoFocus
        rows={3}
        maxLength={1000}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && onCancel()}
      />
      <div className="actions">
        <button className="button primary" disabled={!ready}>
          {busy ? "Saving…" : "Save and check"}
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Readiness({
  draft,
  onCheckAgain,
  busy,
}: {
  draft: Draft;
  onCheckAgain: () => void;
  busy: boolean;
}) {
  const { length, problems, ready, sentences } = draft;
  const [asking, setAsking] = useState(false);
  const [copied, setCopied] = useState("");
  const text = sentences
    .map((s, i) => (i === 0 ? "" : s.starts_paragraph ? "\n\n" : " ") + s.text)
    .join("");
  useEffect(() => {
    setAsking(false);
    setCopied("");
  }, [text, ready]);

  const open = sentences.filter((s) => s.check && s.unresolved).length;
  const waiting = sentences.filter((s) => !s.check).length;
  const { words, min_words: min, max_words: max } = length;
  const todo = problems.map((problem) => {
    switch (problem) {
      case "checks_pending":
        return `${plural(waiting, "sentence is", "sentences are")} being checked`;
      case "checks_incomplete":
        return "some sentences couldn't be checked";
      case "unresolved_sentences":
        return `${plural(open, "sentence needs", "sentences need")} your review`;
      case "length":
        return length.status === "too_short"
          ? `it's ${plural(min! - words, "word")} too short`
          : `it's ${plural(words - max!, "word")} too long`;
      default:
        return "there is no draft";
    }
  });
  const range =
    min && max ? `${min} to ${max}` : min ? `at least ${min}` : max ? `at most ${max}` : "no limit";

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied("Copied.");
    } catch {
      setCopied("The browser didn't allow copying. Select the text instead.");
    }
    setAsking(false);
  }

  return (
    <div className={ready ? "readiness ready" : "readiness"}>
      <div className="ready-text" role="status">
        <strong>{ready ? "Ready for your final read" : "Not ready yet"}</strong>
        {todo.length > 0 && <span>: {todo.join("; ")}</span>}
        <p className={length.status === "within_limits" ? "quiet" : "length-off"}>
          {plural(words, "word")} ({range})
        </p>
      </div>
      <div className="actions">
        {problems.includes("checks_incomplete") && (
          <button className="button" onClick={onCheckAgain} disabled={busy}>
            Check again
          </button>
        )}
        {asking ? (
          <>
            <button className="button primary" onClick={copy}>
              Copy anyway
            </button>
            <button className="button" onClick={() => setAsking(false)}>
              Cancel
            </button>
          </>
        ) : (
          <button className="button primary" onClick={() => (ready ? copy() : setAsking(true))}>
            Copy post
          </button>
        )}
      </div>
      {asking && (
        <p className="ask" role="alert">
          This draft isn't ready: {todo.join("; ")}.
        </p>
      )}
      {copied && (
        <p className="ask" role="status">
          {copied}
        </p>
      )}
    </div>
  );
}
