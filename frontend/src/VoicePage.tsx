import { useState } from "react";
import { NichePanel } from "./NichePanel";
import { readPrefs, savePrefs } from "./prefs";
import { useTitle } from "./route";
import type { Niche, Voice } from "./types";
import { VoicePanel } from "./VoicePanel";

/** The author's samples, and the voice and niche learnt from them. Both shape how a draft is
 * worded, never what it says: neither is ever a source. */
export function VoicePage({ ready }: { ready: boolean }) {
  useTitle("Voice and niche");
  const [voice, setVoice] = useState<Voice | null>(null);
  const [niche, setNiche] = useState<Niche | null>(null);
  const [prefs, setPrefs] = useState(readPrefs);
  const hasVoice = !!voice?.profile;
  const hasNiche = !!niche?.profile && (!!niche.profile.label || !!niche.profile.terms.length);

  return (
    <main className="page">
      <header className="page-head">
        <div>
          <h1>Voice and niche</h1>
          <p className="lede">
            Learnt only from samples of your own writing that you add here. They change how a
            draft is worded, never what it says: neither is a source, and the checker never sees
            them.
          </p>
        </div>
      </header>
      <section className="panel pad" aria-labelledby="use-title">
        <header className="panel-head">
          <h2 id="use-title">In new drafts</h2>
          <span className="quiet">You can still change both for each draft</span>
        </header>
        <label className="check">
          <input
            type="checkbox"
            checked={prefs.useVoice}
            disabled={!hasVoice}
            onChange={(e) => setPrefs(savePrefs({ useVoice: e.target.checked }))}
          />
          Start new drafts in my voice
          {!hasVoice && <span className="quiet"> (learn it below first)</span>}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={prefs.useNiche}
            disabled={!hasNiche}
            onChange={(e) => setPrefs(savePrefs({ useNiche: e.target.checked }))}
          />
          Start new drafts with my niche's words
          {!hasNiche && <span className="quiet"> (learn it below first)</span>}
        </label>
      </section>
      <VoicePanel ready={ready} onChange={setVoice} />
      <NichePanel ready={ready} hasSamples={!!voice?.samples.length} onChange={setNiche} />
    </main>
  );
}
