import { useEffect, useState } from "react";
import { AddSource } from "./AddSource";
import { api, message } from "./api";
import { placeOf } from "./Inspector";
import { useTitle } from "./route";
import { plural } from "./status";
import type { Source, SourceDetail } from "./types";

const owner = (s: Source) => (s.ownership === "mine" ? "Mine" : "Someone else's");

/** Every source on this computer, and a way to add more. Sources are never changed or deleted. */
export function SourcesPage() {
  useTitle("Sources");
  const [sources, setSources] = useState<Source[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.sources().then(setSources, (e) => setError(message(e)));
  }, []);
  const added = (source: Source) =>
    setSources((old) => [...(old ?? []).filter((s) => s.id !== source.id), source]);

  return (
    <main className="page">
      <header className="page-head">
        <div>
          <h1>Sources</h1>
          <p className="lede">
            What drafts may draw on. A source marked yours can back up what you say about yourself;
            someone else's can back up facts, but never an “I” or “we”.
          </p>
        </div>
      </header>
      <div className="two">
        <section aria-labelledby="library-title">
          <h2 id="library-title" className="section-title">
            Library
          </h2>
          {error && (
            <p className="notice bad" role="alert">
              {error}
            </p>
          )}
          {!sources && !error && <p className="quiet">Loading your sources…</p>}
          {sources?.length === 0 && (
            <div className="empty">
              <h3>No sources yet</h3>
              <p>Add notes, a report, a photo or a recording to draw on.</p>
            </div>
          )}
          {!!sources?.length && (
            <table className="table">
              <caption className="sr">Your sources</caption>
              <thead>
                <tr>
                  <th scope="col">Source</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Who</th>
                  <th scope="col">
                    <span className="sr">ID</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <a href={`#/sources/${s.id}`}>{s.title}</a>
                      {s.file_name && <span className="cell-note">{s.file_name}</span>}
                    </td>
                    <td>{s.kind}</td>
                    <td>
                      <span className={`owner ${s.ownership}`}>{owner(s)}</span>
                    </td>
                    <td>
                      <code className="keycap">{s.id}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className="panel pad" aria-labelledby="add-title">
          <h2 id="add-title" className="section-title">
            Add a source
          </h2>
          <AddSource onAdded={added} known={sources ?? []} />
        </section>
      </div>
    </main>
  );
}

/** One source as the checker sees it: its passages, where each one is, and the original. */
export function SourcePage({ id }: { id: string }) {
  const [source, setSource] = useState<SourceDetail | null>(null);
  const [error, setError] = useState("");
  useTitle(source?.title ?? "Source");
  useEffect(() => {
    api.source(id).then(setSource, (e) => setError(message(e)));
  }, [id]);

  return (
    <main className="page">
      <p className="crumbs">
        <a href="#/sources">Sources</a> / {source?.title ?? id}
      </p>
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
      {!source && !error && <p className="quiet">Loading the source…</p>}
      {source && (
        <>
          <header className="page-head">
            <div>
              <h1>{source.title}</h1>
              <p className="meta">
                <span>{source.kind}</span>
                <span>
                  <span className={`owner ${source.ownership}`}>{owner(source)}</span>
                </span>
                <span>{plural(source.evidence.length, "passage")}</span>
                <code className="keycap">{source.id}</code>
              </p>
            </div>
          </header>
          {source.kind !== "text" && source.file_name && <Original source={source} />}
          <ol className="passages" aria-label="Passages">
            {source.evidence.map((p) => (
              <li key={p.id}>
                <code className="keycap">{p.id}</code>
                <span className="place">{placeOf(p)}</span>
                <p>{p.text}</p>
              </li>
            ))}
          </ol>
        </>
      )}
    </main>
  );
}

function Original({ source }: { source: SourceDetail }) {
  const file = `/sources/${source.id}/file`;
  const sound = source.evidence.some((p) => p.kind === "speech");
  const picture = source.evidence.some((p) => p.kind === "visible_text" || p.kind === "ai_description");
  if (!sound && !picture) return null;
  return (
    <figure className="original wide">
      {sound ? (
        <audio controls preload="metadata" src={file} aria-label={`${source.title}, the recording`} />
      ) : (
        <img src={file} alt={`${source.title}, the original image`} />
      )}
      <figcaption>
        {sound
          ? "An AI wrote down what it heard. Listen to check the words."
          : "The image is the evidence. Any description below is only an AI's note about it."}
      </figcaption>
    </figure>
  );
}
