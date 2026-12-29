import { useEffect, useState } from "react";
import { api, message } from "./api";
import { Inspector } from "./Inspector";
import { Mark, type MarkKind, markOf } from "./Mark";
import { LEVELS, openFlags, plural, viewOf } from "./status";
import type { Draft, Level, Sentence, SentenceEdit, Source } from "./types";

const keep = ({ id, text }: Sentence): SentenceEdit => ({ id, text });
const isHashtags = (text: string) => /^(#\w[\w-]*[.,]?\s*)+$/.test(text.trim());

/** The posts of a thread or the slides of a carousel: sentences grouped by paragraph. */
export function partsOf(draft: Draft): Sentence[][] {
  const parts: Sentence[][] = [];
  for (const s of draft.sentences) {
    if (!parts.length || (s.starts_paragraph && !isHashtags(s.text))) parts.push([]);
    parts.at(-1)!.push(s);
  }
  return parts;
}

const joined = (sentences: Sentence[]) =>
  sentences
    .map((s, i) => (i === 0 ? "" : s.starts_paragraph || isHashtags(s.text) ? "\n\n" : " ") + s.text)
    .join("");

const capital = (word: string) => word.charAt(0).toUpperCase() + word.slice(1);

/** The text to publish. A thread's posts are numbered, a carousel's slides labelled. */
export function postText(draft: Draft): string {
  const shape = draft.length.shape;
  if (!shape?.max_parts) return joined(draft.sentences);
  const parts = partsOf(draft);
  return parts
    .map((part, i) =>
      shape.part_label === "post"
        ? `${i + 1}/${parts.length} ${joined(part)}`
        : `${capital(shape.part_label)} ${i + 1}\n${joined(part)}`,
    )
    .join("\n\n");
}

/** The passages the checker found for or against each sentence, numbered like footnotes in the
 * order they first appear. Only the checker's findings count; IDs the agent merely named don't. */
function footnotes(sentences: Sentence[]): Map<string, { n: number; against: boolean }> {
  const notes = new Map<string, { n: number; against: boolean }>();
  for (const s of sentences) {
    for (const q of s.check?.conflicting ?? []) {
      if (!notes.has(q.evidence_id)) notes.set(q.evidence_id, { n: notes.size + 1, against: true });
    }
    for (const q of s.check?.supporting ?? []) {
      if (!notes.has(q.evidence_id)) notes.set(q.evidence_id, { n: notes.size + 1, against: false });
    }
  }
  return notes;
}
const refsOf = (s: Sentence) => [
  ...new Set([...(s.check?.conflicting ?? []), ...(s.check?.supporting ?? [])].map((q) => q.evidence_id)),
];

/** Wide screens show the evidence beside the draft, narrow ones below the chosen sentence. */
function useWide(): boolean {
  const [wide, setWide] = useState(() => matchMedia("(min-width: 72rem)").matches);
  useEffect(() => {
    const media = matchMedia("(min-width: 72rem)");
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
  const [view, setView] = useState<"review" | "posted">("review");
  const [sources, setSources] = useState<Source[]>([]);
  useEffect(() => {
    api.sources().then(setSources, () => setSources([]));
  }, []);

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
  const append = (text: string, newPart = false) =>
    save([...sentences.map(keep), { id: null, text, ...(newPart && { starts_paragraph: true }) }]);
  const shape = draft.length.shape;
  const parted = !!shape?.max_parts;
  const parts = parted ? partsOf(draft) : [];
  const partOf = (s: Sentence) => parts.findIndex((p) => p.includes(s)) + 1;
  const [newPart, setNewPart] = useState(false);
  const checkAgain = () => save(sentences.map(keep));
  const notes = footnotes(sentences);
  const titleOf = (id: string) => sources.find((s) => s.id === id.split("-")[0])?.title ?? "";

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
        <div className="draft-head">
          <h2 id="draft-title" className="section-title">
            Draft
          </h2>
          <div className="segmented" role="group" aria-label="View">
            <button aria-pressed={view === "review"} onClick={() => setView("review")}>
              Review
            </button>
            <button aria-pressed={view === "posted"} onClick={() => setView("posted")}>
              As posted
            </button>
          </div>
        </div>
        <Readiness draft={draft} onCheckAgain={checkAgain} busy={busy} />
        {view === "posted" ? (
          <Posted draft={draft} />
        ) : (
          <>
            <FlagList
              sentences={sentences}
              selected={selected}
              onSelect={setSelected}
              partOf={parted && shape ? (s) => `${capital(shape.part_label)} ${partOf(s)}` : null}
            />
            {error && (
              <p className="notice bad" role="alert">
                {error}
              </p>
            )}
            <div className="galley">
              <ol className="sentences" aria-label="Sentences">
                {sentences.map((s) => {
                  const look = viewOf(s);
                  const part = parts.findIndex((p) => p[0] === s);
                  const refs = refsOf(s);
                  return (
                    <li
                      key={s.id}
                      className={`sentence ${look.key}${selected === s.id ? " open" : ""}${
                        s.starts_paragraph ? " paragraph" : ""
                      }${isHashtags(s.text) ? " hashtags" : ""}`}
                    >
                      {part >= 0 && shape && (
                        <PartLabel
                          number={part + 1}
                          of={parts.length}
                          text={parts[part]!.map((x) => x.text).join(" ")}
                          shape={shape}
                          long={draft.length.long_parts.includes(part + 1)}
                        />
                      )}
                      {editing === s.id ? (
                        <Editor
                          start={s.text}
                          busy={busy}
                          onSave={(text) => (text === s.text ? setEditing(null) : edit(s.id, text))}
                          onCancel={() => setEditing(null)}
                        />
                      ) : (
                        // A span, so that a sentence wraps like prose in the galley; a button can't.
                        <span
                          className="words"
                          role="button"
                          tabIndex={0}
                          aria-expanded={selected === s.id}
                          onClick={() => setSelected(selected === s.id && !wide ? null : s.id)}
                          onKeyDown={(e) => {
                            if (e.key !== "Enter" && e.key !== " ") return;
                            e.preventDefault();
                            setSelected(selected === s.id && !wide ? null : s.id);
                          }}
                        >
                          <span className="text">{s.text}</span>
                          {refs.length > 0 && (
                            <sup className="fn">
                              {refs.map((r) => notes.get(r)!.n).join(",")}
                            </sup>
                          )}
                          {(look.key === "checking" || look.key === "confirmed") && (
                            <span className="inline-tag" aria-hidden="true">
                              <Mark kind={markOf(look.key)} />
                              {look.key === "checking" ? "Checking" : "Confirmed"}
                            </span>
                          )}
                          {s.decision?.decision === "rejected" && (
                            <span className="inline-tag rejected" aria-hidden="true">
                              Rejected
                            </span>
                          )}
                          <span className="badge">
                            {" "}
                            ({look.review && <>Please review: </>}
                            {look.label}
                            {s.decision?.decision === "rejected" && " · You rejected this"})
                          </span>
                        </span>
                      )}
                      {!wide && selected === s.id && editing !== s.id && inspector}
                    </li>
                  );
                })}
              </ol>
            </div>
            <Legend />
            {notes.size > 0 && (
              <ol className="footnotes" aria-label="Footnotes: the passages found">
                {[...notes].map(([id, { n, against }]) => (
                  <li key={id} className={against ? "against" : ""}>
                    <span className="fn-n">{n}</span>
                    <code className="keycap">{id}</code>
                    {titleOf(id)}
                    {against && <span className="fn-note"> · says otherwise</span>}
                  </li>
                ))}
              </ol>
            )}
            <div className="draft-actions">
              {editing === "new" ? (
                <>
                  <Editor
                    start=""
                    busy={busy}
                    onSave={(text) => append(text, parted && newPart)}
                    onCancel={() => setEditing(null)}
                  />
                  {parted && shape && (
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={newPart}
                        onChange={(e) => setNewPart(e.target.checked)}
                      />
                      Start a new {shape.part_label}
                    </label>
                  )}
                </>
              ) : (
                <button className="button" onClick={() => setEditing("new")}>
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
            </div>
            <details className="about">
              <summary>How far to trust the checks</summary>
              <p>
                A small language model on this computer compares each sentence with your sources,
                and code checks numbers, quotations and who wrote the source. It sometimes flags
                sentences that are true and can miss ones that aren't. Read the passages before you
                decide. <a href="#/how">How it was measured</a>
              </p>
            </details>
          </>
        )}
      </section>
      {wide && view === "review" && (
        <aside className="evidence-panel" aria-label="Evidence">
          {inspector ?? <p className="quiet">Choose a sentence to see the passages behind it.</p>}
        </aside>
      )}
    </div>
  );
}

function Legend() {
  const items: [string, string][] = [
    ["critical", "A source says otherwise"],
    ["warning", "No support found"],
    ["review", "Worded differently"],
    ["confirm", "Needs your confirmation"],
  ];
  return (
    <p className="legend" aria-hidden="true">
      {items.map(([key, name]) => (
        <span key={key} className={`legend-item is-${key}`}>
          <span className="legend-line" />
          {name}
        </span>
      ))}
      <span className="legend-item">
        <sup className="fn">1</sup> passage that the checker found
      </span>
    </p>
  );
}

/** The post as it will be published, part by part. */
function Posted({ draft }: { draft: Draft }) {
  const shape = draft.length.shape;
  const parts = shape?.max_parts ? partsOf(draft) : [draft.sentences];
  return (
    <ol className="posted" aria-label="As posted">
      {parts.map((part, i) => (
        <li key={i}>
          {shape?.max_parts && (
            <span className="posted-label">
              {shape.part_label === "post" ? `${i + 1}/${parts.length}` : `${capital(shape.part_label)} ${i + 1}`}
            </span>
          )}
          <p>{joined(part)}</p>
        </li>
      ))}
    </ol>
  );
}

/** The flags still to settle, most urgent first as the API ranks them, with a filter by level.
 * Confirmations are listed apart: they ask the author, not the sources. */
function FlagList({
  sentences,
  selected,
  onSelect,
  partOf,
}: {
  sentences: Sentence[];
  selected: number | null;
  onSelect: (id: number) => void;
  partOf: ((s: Sentence) => string) | null;
}) {
  const [chosen, setChosen] = useState<Level | "all">("all");
  const flags = openFlags(sentences);
  if (!flags.length) return null;
  const levelOf = (s: Sentence) => s.check!.warning!.level;
  const counts = new Map<Level, number>();
  for (const s of flags) counts.set(levelOf(s), (counts.get(levelOf(s)) ?? 0) + 1);
  const shown = chosen !== "all" && counts.has(chosen) ? chosen : "all";
  const visible = flags.filter((s) => shown === "all" || levelOf(s) === shown);
  const item = (s: Sentence) => (
    <li key={s.id} className={`is-${levelOf(s)}`}>
      <button className="flag" aria-current={selected === s.id} onClick={() => onSelect(s.id)}>
        <Mark kind={levelOf(s) as MarkKind} />
        <span className="flag-kind">
          {s.check!.warning!.label}
          <span className="sr">: </span>
        </span>
        <span className="flag-text">{s.text}</span>
        {partOf && <span className="flag-where">{partOf(s)}</span>}
      </button>
    </li>
  );
  const asked = visible.filter((s) => levelOf(s) !== "confirm");
  const personal = visible.filter((s) => levelOf(s) === "confirm");
  return (
    <section className="flags" aria-label="Flags to review">
      <div className="flags-head">
        <h3 className="flags-title">To review, most urgent first</h3>
        <div className="filters" role="group" aria-label="Show flags">
          <button className="chip" aria-pressed={shown === "all"} onClick={() => setChosen("all")}>
            All <span className="n">({flags.length})</span>
          </button>
          {(Object.keys(LEVELS) as Level[])
            .filter((level) => counts.has(level))
            .map((level) => (
              <button
                key={level}
                className={`chip is-${level}`}
                aria-pressed={shown === level}
                onClick={() => setChosen(level)}
              >
                <Mark kind={level} />
                {LEVELS[level].name} <span className="n">({counts.get(level)})</span>
              </button>
            ))}
        </div>
      </div>
      {asked.length > 0 && (
        <ol className="flag-list" aria-label="Flags">
          {asked.map(item)}
        </ol>
      )}
      {personal.length > 0 && (
        <>
          <h3 className="flag-heading">Needs your confirmation</h3>
          <ol className="flag-list" aria-label="Confirmations">
            {personal.map(item)}
          </ol>
        </>
      )}
    </section>
  );
}

function PartLabel({
  number,
  of,
  text,
  shape,
  long,
}: {
  number: number;
  of: number;
  text: string;
  shape: NonNullable<Draft["length"]["shape"]>;
  long: boolean;
}) {
  const size = shape.part_max_chars
    ? `${text.length} of ${shape.part_max_chars} characters`
    : `${plural(text.split(/\s+/).filter(Boolean).length, "word")} of ${shape.part_max_words}`;
  return (
    <span className={long ? "part-label length-off" : "part-label"}>
      {capital(shape.part_label)} {number} of {of} · {size}
    </span>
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

/** The share of sentences in each state, as one bar. Each state is the API's own. */
function Tally({ sentences }: { sentences: Sentence[] }) {
  const order = ["supported", "confirmed", "is-critical", "is-warning", "is-review", "is-confirm", "not_checked", "checking"];
  const names: Record<string, string> = {
    supported: "supported",
    confirmed: "confirmed by you",
    "is-critical": "contradicted by a source",
    "is-warning": "no support found",
    "is-review": "quick check",
    "is-confirm": "need your confirmation",
    not_checked: "opinion",
    checking: "being checked",
  };
  const counts = new Map<string, number>();
  for (const s of sentences) counts.set(viewOf(s).key, (counts.get(viewOf(s).key) ?? 0) + 1);
  const shown = order.filter((k) => counts.has(k));
  const description = shown.map((k) => `${counts.get(k)} ${names[k]}`).join(", ");
  return (
    <div className="tally">
      <div className="tally-bar" role="img" aria-label={`Sentences: ${description}`}>
        {shown.map((k) => (
          <i key={k} className={`tally-${k}`} style={{ flexGrow: counts.get(k) }} />
        ))}
      </div>
      <p className="tally-legend" aria-hidden="true">
        {shown.map((k) => (
          <span key={k}>
            <span className={`swatch tally-${k}`} />
            <b>{counts.get(k)}</b> {names[k]}
          </span>
        ))}
      </p>
    </div>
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
  const text = postText(draft);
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
        return lengthProblem(draft);
      default:
        return "there is no draft";
    }
  });
  const range =
    min && max ? `${min} to ${max}` : min ? `at least ${min}` : max ? `at most ${max}` : "no limit";
  const shape = length.shape;
  const extra = shape?.max_parts
    ? ` · ${plural(length.parts, shape.part_label)} (${shape.min_parts} to ${shape.max_parts})`
    : shape?.max_chars
      ? ` · ${length.chars.toLocaleString()} of ${shape.max_chars.toLocaleString()} characters`
      : "";
  const worst = openFlags(sentences)[0]?.check?.warning?.level;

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
    <div className={ready ? "readiness ready" : `readiness${worst ? ` worst-${worst}` : ""}`}>
      <div className="ready-row">
        <Mark kind={ready ? "supported" : ((worst ?? "warning") as MarkKind)} />
        <div className="ready-text" role="status">
          <strong>{ready ? "Ready for your final read" : "Not ready yet"}</strong>
          {todo.length > 0 && <span>: {todo.join("; ")}</span>}
          <p className={length.status === "within_limits" ? "quiet" : "length-off"}>
            {plural(words, "word")} ({range}){extra}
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
            <button
              className={ready ? "button primary" : "button"}
              onClick={() => (ready ? copy() : setAsking(true))}
            >
              Copy post
            </button>
          )}
        </div>
      </div>
      <Tally sentences={sentences} />
      {asking && (
        <p className="ask" role="alert">
          This draft isn't ready: {todo.join("; ")}. Nothing flagged counts as supported.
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

function lengthProblem({ length }: Draft): string {
  const { words, min_words: min, max_words: max, shape } = length;
  if (length.status === "too_short") return `it's ${plural(min! - words, "word")} too short`;
  if (shape?.max_chars && length.chars > shape.max_chars)
    return `it's ${plural(length.chars - shape.max_chars, "character")} too long`;
  if (length.status === "too_long") return `it's ${plural(words - max!, "word")} too long`;
  if (shape && length.long_parts.length)
    return `${shape.part_label} ${length.long_parts.join(", ")} ${
      length.long_parts.length === 1 ? "is" : "are"
    } too long`;
  return shape
    ? `it needs ${shape.min_parts} to ${shape.max_parts} ${shape.part_label}s, not ${length.parts}`
    : "the length doesn't fit";
}
