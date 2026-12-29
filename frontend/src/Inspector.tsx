import { useEffect, useRef, useState } from "react";
import { api, message } from "./api";
import { Mark, markOf } from "./Mark";
import { viewOf } from "./status";
import type { Evidence, Passage, Sentence, Source, SourceDetail } from "./types";

/** Everything known about one sentence: what the sources say, then what the author can do. */
export function Inspector({
  sentence,
  busy,
  onEdit,
  onRemove,
  onDecide,
  onCheckAgain,
}: {
  sentence: Sentence;
  busy: boolean;
  onEdit: () => void;
  onRemove: () => void;
  onDecide: (decision: "confirmed" | "rejected") => void;
  onCheckAgain: () => void;
}) {
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [error, setError] = useState("");
  const view = viewOf(sentence);
  const { check, decision } = sentence;
  const disputed = check?.warning?.level === "critical";

  useEffect(() => {
    let active = true;
    api.evidence(sentence.id).then(
      (found) => active && setEvidence(found.evidence),
      (e) => active && setError(message(e)),
    );
    return () => {
      active = false;
    };
  }, [sentence.id]);

  return (
    <div className={`inspector ${view.key}`}>
      <h3 className="inspector-title">
        <Mark kind={markOf(view.key)} /> {view.review && "Please review: "}
        {view.label}
      </h3>
      <p className="inspector-quote">{sentence.text}</p>
      <p>{view.meaning}</p>
      {check && check.reasons.length > 0 && view.review && check.checked && (
        <details className="note" open>
          <summary>The checker's reason, which may be wrong</summary>
          {check.reasons.map((reason) => (
            <p key={reason}>{reason}</p>
          ))}
        </details>
      )}

      <h4>What your sources say</h4>
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
      {!evidence && !error && <p className="quiet">Loading passages…</p>}
      {evidence?.length === 0 && (
        <p className="quiet">
          {check ? "The checker didn't point to any passage." : "No passages until it's checked."}
        </p>
      )}
      {evidence?.map((item) => (
        <PassageCard key={`${item.role} ${item.passage.id}`} item={item} flagged={view.review} />
      ))}

      <h4>What you can do</h4>
      {decision?.decision === "rejected" && (
        <p>You rejected this sentence. It stays in the draft until you edit or delete it.</p>
      )}
      {decision?.decision === "confirmed" && sentence.unresolved && (
        <p>You confirmed this, but a source still seems to say otherwise. Edit it or delete it.</p>
      )}
      <div className="actions">
        {sentence.confirmable && decision?.decision !== "confirmed" && (
          <button className="button primary" disabled={busy} onClick={() => onDecide("confirmed")}>
            It's true, I confirm it
          </button>
        )}
        {check && !check.checked && (
          <button className="button primary" disabled={busy} onClick={onCheckAgain}>
            Check again
          </button>
        )}
        <button className="button" disabled={busy} onClick={onEdit}>
          Edit
        </button>
        {check && view.review && decision?.decision !== "rejected" && (
          <button className="button" disabled={busy} onClick={() => onDecide("rejected")}>
            Reject
          </button>
        )}
        <button className="button" disabled={busy} onClick={onRemove}>
          Delete
        </button>
      </div>
      {view.review && check?.checked && !sentence.confirmable && (
        <p className="quiet">
          If it's true, reword it to match a passage, or start a new post with a source that says
          it. Facts about the world can't be confirmed by hand.
        </p>
      )}
      {sentence.confirmable && disputed && decision?.decision !== "confirmed" && (
        <p className="quiet">
          Your confirmation is recorded, but the sentence stays open while a source disagrees.
        </p>
      )}
    </div>
  );
}

function PassageCard({ item, flagged }: { item: Evidence; flagged: boolean }) {
  const { role, passage, quote, source } = item;
  const heading = {
    supports: flagged ? "Says something close" : "Backs this up",
    contradicts: "May say otherwise",
    cited: "Named by the agent, not confirmed by the checker",
  }[role];
  return (
    <article className={`passage ${role}`}>
      <h5>{heading}</h5>
      <blockquote>
        <Marked text={passage.text} quote={quote} />
      </blockquote>
      <p className="from">
        {source.title}, {placeOf(passage)}{" "}
        <span className={`owner ${source.ownership}`}>
          {source.ownership === "mine" ? "Mine" : "Someone else's"}
        </span>{" "}
        <code>{passage.id}</code>
      </p>
      <Original source={source} passage={passage} />
      <InContext sourceId={source.id} passageId={passage.id} />
    </article>
  );
}

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export function placeOf(p: Passage): string {
  if (p.kind === "speech") return `${clock(p.start_seconds ?? 0)} to ${clock(p.end_seconds ?? 0)}`;
  if (p.kind === "visible_text") return "text in the image";
  if (p.kind === "ai_description") return "seen in the image";
  return p.page ? `page ${p.page}` : `paragraph ${p.paragraph ?? p.position}`;
}

const READ_BY_AI = {
  text: "",
  visible_text: "An AI read this text. Compare it with the image.",
  ai_description:
    "The original image is the evidence. The line above is only an AI's note about it, so compare them.",
  speech: "An AI wrote down what it heard. Listen to check the words.",
};

/** The image, or the recording from the moment of the passage. */
function Original({ source, passage }: { source: Source; passage: Passage }) {
  const file = `/sources/${source.id}/file`;
  if (passage.kind === "text") return null;
  return (
    <figure className="original">
      {passage.kind === "speech" ? (
        <audio
          controls
          preload="metadata"
          src={`${file}#t=${passage.start_seconds},${passage.end_seconds}`}
          aria-label={`${source.title}, from ${clock(passage.start_seconds ?? 0)}`}
        />
      ) : (
        <a href={file} target="_blank" rel="noreferrer">
          <img src={file} alt={`${source.title}, the original image`} loading="lazy" />
        </a>
      )}
      <figcaption>{READ_BY_AI[passage.kind]}</figcaption>
    </figure>
  );
}

/** The quoted words highlighted, if they can be found in the passage. */
function Marked({ text, quote }: { text: string; quote: string | null }) {
  const at = quote ? text.toLowerCase().indexOf(quote.toLowerCase()) : -1;
  if (!quote || at < 0 || quote.length === text.length) return <>{text}</>;
  return (
    <>
      {text.slice(0, at)}
      <mark>{text.slice(at, at + quote.length)}</mark>
      {text.slice(at + quote.length)}
    </>
  );
}

function InContext({ sourceId, passageId }: { sourceId: string; passageId: string }) {
  const [source, setSource] = useState<SourceDetail | null>(null);
  const [error, setError] = useState("");
  const here = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const box = here.current?.parentElement;
    if (here.current && box) box.scrollTop = here.current.offsetTop - box.offsetTop - 48;
  }, [source]);

  return (
    <details
      onToggle={(e) => {
        if (!e.currentTarget.open || source) return;
        setError("");
        api.source(sourceId).then(setSource, (problem) => setError(message(problem)));
      }}
    >
      <summary>Show it in the source</summary>
      {error && <p className="notice bad">{error}</p>}
      {!source && !error && <p className="quiet">Loading the source…</p>}
      {source && (
        <div className="context" tabIndex={0} role="region" aria-label={`Text of ${source.title}`}>
          {source.evidence.map((p) => (
            <p key={p.id} ref={p.id === passageId ? here : null} className={p.id === passageId ? "here" : ""}>
              {p.kind !== "text" && <small>{placeOf(p)}: </small>}
              {p.text}
            </p>
          ))}
        </div>
      )}
    </details>
  );
}
