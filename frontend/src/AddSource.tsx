import { type DragEvent, type FormEvent, useRef, useState } from "react";
import { api, message } from "./api";
import type { Ownership, Source } from "./types";

const DOCUMENTS = [".pdf", ".docx", ".txt", ".md"];
const IMAGES = [".png", ".jpg", ".jpeg", ".webp"];
const RECORDINGS = [".mp3", ".m4a", ".mp4", ".wav", ".ogg"];
const TYPES = [...DOCUMENTS, ...IMAGES, ...RECORDINGS];
const MAX_MB = 20;

export function AddSource({
  onAdded,
  known,
}: {
  onAdded: (source: Source) => void;
  known: Source[];
}) {
  const [way, setWay] = useState<"file" | "text">("file");
  const [ownership, setOwnership] = useState<Ownership | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [notes, setNotes] = useState<{ bad: boolean; text: string }[]>([]);
  const picker = useRef<HTMLInputElement>(null);

  const filled = way === "file" ? files.length > 0 : title.trim() && text.trim();

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    setFiles([...event.dataTransfer.files]);
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!ownership) return;
    setBusy(true);
    const results: typeof notes = [];
    const failed: File[] = [];
    if (way === "text") {
      try {
        onAdded(await api.addText(title.trim(), text, ownership));
        results.push({ bad: false, text: `Added “${title.trim()}”.` });
        setTitle("");
        setText("");
      } catch (e) {
        results.push({ bad: true, text: message(e) });
      }
    } else {
      for (const file of files) {
        try {
          if (file.size > MAX_MB * 1_000_000) throw new Error(`It's larger than ${MAX_MB} MB.`);
          const source = await api.addFile(file, ownership);
          const old = known.find((s) => s.id === source.id);
          onAdded(source);
          results.push({
            bad: false,
            text: old
              ? `${file.name} was already here as “${old.title}”, marked ${old.ownership === "mine" ? "mine" : "someone else's"}.`
              : `Added “${source.title}”.`,
          });
        } catch (e) {
          failed.push(file);
          results.push({ bad: true, text: `${file.name} wasn't added. ${message(e)}` });
        }
      }
      setFiles(failed);
      if (picker.current) picker.current.value = "";
    }
    setNotes(results);
    setBusy(false);
  }

  return (
    <form className="add" onSubmit={add} aria-label="Add a source">
      <div className="tabs" role="group" aria-label="How to add it">
        <button type="button" aria-pressed={way === "file"} onClick={() => setWay("file")}>
          Upload files
        </button>
        <button type="button" aria-pressed={way === "text"} onClick={() => setWay("text")}>
          Paste text
        </button>
      </div>

      {way === "file" ? (
        <label
          className={over ? "drop over" : "drop"}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
        >
          <input
            ref={picker}
            type="file"
            multiple
            accept={TYPES.join(",")}
            onChange={(e) => setFiles([...(e.target.files ?? [])])}
          />
          <strong>
            {files.length ? files.map((f) => f.name).join(", ") : "Choose files or drop them here"}
          </strong>
          <span className="quiet">
            PDF with selectable text, Word, TXT or MD; PNG, JPG or WEBP images; English recordings
            up to 15 minutes (MP3, M4A, WAV). At most {MAX_MB} MB each.
          </span>
        </label>
      ) : (
        <>
          <label className="field">
            <span>Title</span>
            <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="field">
            <span>Text</span>
            <textarea
              rows={6}
              value={text}
              maxLength={100_000}
              onChange={(e) => setText(e.target.value)}
            />
          </label>
        </>
      )}

      <fieldset className="ownership">
        <legend>Who wrote or said it?</legend>
        {(
          [
            ["mine", "I did", "Can back up what you say about yourself."],
            ["someone_else", "Someone else", "Can back up facts, but never an “I” or “we”."],
          ] as const
        ).map(([value, label, note]) => (
          <label key={value}>
            <input
              type="radio"
              name="ownership"
              checked={ownership === value}
              onChange={() => setOwnership(value)}
            />
            <span>
              {label} <small>{note}</small>
            </span>
          </label>
        ))}
      </fieldset>

      <button className="button" disabled={!filled || !ownership || busy}>
        {busy ? "Reading…" : "Add source"}
      </button>
      {busy && way === "file" && (
        <p className="quiet" role="status">
          Images and recordings are read by a model on this computer, which can take a minute.
        </p>
      )}
      {notes.map((note) => (
        <p key={note.text} className={note.bad ? "notice bad" : "quiet"} role={note.bad ? "alert" : "status"}>
          {note.text}
        </p>
      ))}
    </form>
  );
}
