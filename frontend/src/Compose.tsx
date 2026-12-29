import { type FormEvent, useEffect, useState } from "react";
import { AddSource } from "./AddSource";
import { api, message } from "./api";
import { recentRuns, remember } from "./recent";
import { plural } from "./status";
import { NichePanel } from "./NichePanel";
import type { EmojiPreference, Goal, Niche, Platform, Source, Voice } from "./types";
import { VoicePanel } from "./VoicePanel";

const EMOJIS: [EmojiPreference, string][] = [
  ["match_voice", "Like my writing (none if not measured)"],
  ["none", "None"],
  ["few", "A few, neutral ones"],
  ["expressive", "Expressive"],
];

const GOALS: [Goal, string][] = [
  ["", "Let the agent decide"],
  ["story", "Share an experience and what it taught"],
  ["explain", "Explain or teach something"],
  ["announce", "Announce news or a result"],
  ["discuss", "Start a discussion"],
];

const MAX_SOURCES = 20;

export function Compose({ ready }: { ready: boolean }) {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [objective, setObjective] = useState("");
  const [min, setMin] = useState("80");
  const [max, setMax] = useState("400");
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [platform, setPlatform] = useState("linkedin");
  const [format, setFormat] = useState("post");
  const [goal, setGoal] = useState<Goal>("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState("");
  const [hashtags, setHashtags] = useState(false);
  const [voice, setVoice] = useState<Voice | null>(null);
  const [useVoice, setUseVoice] = useState(false);
  const [niche, setNiche] = useState<Niche | null>(null);
  const [useNiche, setUseNiche] = useState(false);
  const [emoji, setEmoji] = useState<EmojiPreference>("match_voice");
  const [fewest, setFewest] = useState("");
  const [most, setMost] = useState("");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const recent = recentRuns();

  useEffect(() => {
    if (!ready && sources) return;
    api.sources().then(setSources, (e) => setError(message(e)));
    api.platforms().then(setPlatforms, (e) => setError(message(e)));
  }, [ready]); // loads again once a lost server is back

  const formats = platforms.find((p) => p.key === platform)?.formats ?? [];
  /** A new platform or format brings its own default length. */
  function choose(nextPlatform: string, nextFormat?: string) {
    const options = platforms.find((p) => p.key === nextPlatform)?.formats ?? [];
    const chosenFormat = options.find((f) => f.key === nextFormat) ?? options[0];
    setPlatform(nextPlatform);
    if (!chosenFormat) return;
    setFormat(chosenFormat.key);
    setMin(chosenFormat.words.min_words?.toString() ?? "");
    setMax(chosenFormat.words.max_words?.toString() ?? "");
    setFewest(chosenFormat.shape.min_parts?.toString() ?? "");
    setMost(chosenFormat.shape.max_parts?.toString() ?? "");
  }
  const shape = formats.find((f) => f.key === format)?.shape;
  const hasVoice = !!voice?.profile;
  const hasNiche = !!niche?.profile && (!!niche.profile.label || !!niche.profile.terms.length);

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
  const [fewParts, manyParts] = [fewest, most].map((v) => (v.trim() === "" ? null : Number(v)));
  const badParts =
    !!shape?.max_parts &&
    [fewParts, manyParts].some(
      (v) =>
        v != null &&
        (!Number.isInteger(v) || v < (shape.min_parts ?? 1) || v > (shape.max_parts ?? 0)),
    ) ||
    (fewParts != null && manyParts != null && fewParts > manyParts);
  const missing = [
    !chosen.length && "choose at least one source",
    chosen.length > MAX_SOURCES && `choose at most ${MAX_SOURCES} sources`,
    !objective.trim() && "say what the post should be about",
    badLimits && "correct the word limits",
    badParts && `ask for ${shape?.min_parts} to ${shape?.max_parts} ${shape?.part_label}s`,
  ].filter(Boolean);

  async function start(event: FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError("");
    try {
      const { id } = await api.startRun({
        objective: objective.trim(),
        source_ids: chosen,
        word_limits: { min_words: low ?? null, max_words: high ?? null },
        platform,
        format,
        goal,
        audience: audience.trim(),
        tone: tone.trim(),
        hashtags,
        use_voice: useVoice && hasVoice,
        use_niche: useNiche && hasNiche,
        emoji,
        ...(shape?.max_parts && { min_parts: fewParts, max_parts: manyParts }),
      });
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
          An agent reads the sources you choose and has a post written for LinkedIn, X or
          Instagram, in your own voice if you like. Then every sentence is compared with those
          sources, and you see the passages behind it.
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

      <section aria-label="Your writing voice">
        <VoicePanel
          ready={ready}
          onChange={(v) => {
            setVoice(v);
            if (!v.profile) setUseVoice(false);
          }}
        />
      </section>

      <section aria-label="Your niche">
        <NichePanel
          ready={ready}
          hasSamples={!!voice?.samples.length}
          onChange={(n) => {
            setNiche(n);
            if (!n.profile) setUseNiche(false);
          }}
        />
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
        <fieldset className="brief">
          <legend>Where and how</legend>
          <label className="field">
            <span>Platform</span>
            <select value={platform} onChange={(e) => choose(e.target.value)}>
              {platforms.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {formats.length > 1 && (
            <label className="field">
              <span>Form</span>
              <select value={format} onChange={(e) => choose(platform, e.target.value)}>
                {formats.map((f) => (
                  <option key={f.key} value={f.key}>
                    {f.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="field">
            <span>Goal</span>
            <select value={goal} onChange={(e) => setGoal(e.target.value as Goal)}>
              {GOALS.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Readers (optional)</span>
            <input
              value={audience}
              maxLength={300}
              onChange={(e) => setAudience(e.target.value)}
              placeholder="Students new to machine learning"
            />
          </label>
          <label className="field">
            <span>Tone wishes (optional, they come first)</span>
            <input
              value={tone}
              maxLength={300}
              onChange={(e) => setTone(e.target.value)}
              placeholder="Warm and plain, no questions at the end"
            />
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={useVoice && hasVoice}
              disabled={!hasVoice}
              onChange={(e) => setUseVoice(e.target.checked)}
            />
            Write in my voice
            {!hasVoice && <span className="quiet"> (learn it above first)</span>}
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={useNiche && hasNiche}
              disabled={!hasNiche}
              onChange={(e) => setUseNiche(e.target.checked)}
            />
            Use my niche's words
            {!hasNiche && <span className="quiet"> (learn it above first)</span>}
          </label>
          <label className="field">
            <span>Emojis</span>
            <select value={emoji} onChange={(e) => setEmoji(e.target.value as EmojiPreference)}>
              {EMOJIS.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={hashtags}
              onChange={(e) => setHashtags(e.target.checked)}
            />
            Add hashtags made of my sources' words
          </label>
          {shape?.max_parts && (
            <div className="parts">
              <label>
                {shape.part_label.charAt(0).toUpperCase() + shape.part_label.slice(1)}s from{" "}
                <input
                  type="number"
                  inputMode="numeric"
                  min={shape.min_parts ?? 1}
                  max={shape.max_parts}
                  value={fewest}
                  onChange={(e) => setFewest(e.target.value)}
                />
              </label>
              <label>
                to{" "}
                <input
                  type="number"
                  inputMode="numeric"
                  min={shape.min_parts ?? 1}
                  max={shape.max_parts}
                  value={most}
                  onChange={(e) => setMost(e.target.value)}
                />
              </label>
              <span className="quiet">
                {shape.part_max_chars ? `Each at most ${shape.part_max_chars} characters.` : ""}
                {shape.part_max_words ? `Each at most ${shape.part_max_words} words.` : ""}
              </span>
            </div>
          )}
          {shape?.max_chars && !shape.max_parts && (
            <p className="quiet">At most {shape.max_chars.toLocaleString()} characters.</p>
          )}
        </fieldset>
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
