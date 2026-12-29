import { useTitle } from "./route";

const REPO = "https://github.com/Abdul770562/Content-Intelligence-Platform/blob/main";

const STEPS: [string, string][] = [
  [
    "Your sources are stored",
    "Text, PDF and Word files are split into passages; images are read for their text and described by a local model; recordings are transcribed. Each source is marked as yours or someone else's. Sentences that read like instructions to an AI are marked and never used as evidence.",
  ],
  [
    "An agent plans the post",
    "A local model chooses each next step itself: which sources to read, what to search for, what the post is about. Code limits its steps, searches, revisions and time. It never sees your voice, tone, niche or emoji settings.",
  ],
  [
    "A separate call writes it",
    "The writer gets only the passages the agent chose, plus your voice, tone and niche as guidance for wording. Words that only your niche has, and not your sources, are not kept. Emojis are placed by code afterwards.",
  ],
  [
    "Every sentence is checked",
    "The local model compares each sentence with the passages; a second model, MiniCheck, may accept a sentence the first found not fully stated, but never one it found contradicted; then code checks numbers, quotations, citations and who wrote the source, and can only ever take a “supported” away. A sentence about you needs a source of yours or your confirmation.",
  ],
  [
    "You settle what is flagged",
    "Each flag shows the passages behind it. You edit, delete or, for a claim about yourself, confirm it. A changed sentence is checked again. Nothing flagged counts as supported.",
  ],
];

/** Results are copied from evals/phase5/RESULTS.md and must stay identical to it. */
const RESULTS: [string, string, string, string, boolean][] = [
  ["Synthetic", "Problems caught (recall)", "≥ 90%", "77/82 = 93.9%", true],
  ["Synthetic", "Correct statements flagged", "≤ 15%", "15/40 = 37.5%", false],
  ["Your own material", "Problems caught (recall)", "≥ 90%", "46/63 = 73.0%", false],
  ["Your own material", "Correct statements flagged", "≤ 15%", "29/113 = 25.7%", false],
  ["Synthetic", "Agent tasks ended appropriately", "≥ 75%", "7/24 = 29.2%", false],
  ["Your own material", "Agent tasks ended appropriately", "≥ 75%", "7/9 = 77.8%", true],
];

export function HowItWorks() {
  useTitle("How it works");
  return (
    <main className="page narrow">
      <header className="page-head">
        <div>
          <h1>How it works</h1>
          <p className="lede">
            Contigence writes posts only from what your sources say, and shows you the passage
            behind every sentence. Everything runs on this computer with open models; nothing is
            sent anywhere.
          </p>
        </div>
      </header>

      <section aria-labelledby="pipeline-title">
        <h2 id="pipeline-title" className="section-title">
          From sources to a checked post
        </h2>
        <ol className="pipeline">
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span className="step-n">{i + 1}</span>
              <div>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="results-title">
        <h2 id="results-title" className="section-title">
          How well the checker did
        </h2>
        <div className="result-verdict">
          <strong>The pre-registered evaluation failed: 4 of 6 targets were missed.</strong>
          <p>
            One run on a locked test set, on 2026-12-29, before Contigence had its current name. It
            had two parts: synthetic statements built with known problems, and the owner's own
            recordings and documents. Labels come from how statements were built or from AI
            models; no person checked them.
          </p>
        </div>
        <table className="table results">
          <caption className="sr">Phase 5 results against the pre-registered targets</caption>
          <thead>
            <tr>
              <th scope="col">Material</th>
              <th scope="col">Measure</th>
              <th scope="col">Target</th>
              <th scope="col">Result</th>
              <th scope="col">Met</th>
            </tr>
          </thead>
          <tbody>
            {RESULTS.map(([track, metric, target, result, met]) => (
              <tr key={track + metric}>
                <td>{track}</td>
                <td>{metric}</td>
                <td className="num">{target}</td>
                <td className="num">{result}</td>
                <td className={met ? "met" : "missed"}>{met ? "Yes" : "No"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="quiet">
          What this means: the checker catches most problems in built examples, but it flags many
          correct sentences and misses more problems in real material. Read the passages before
          you trust a result either way. Changes made after this evaluation have not been measured
          on the locked set, and no target is claimed as met because of them.
        </p>
        <p className="links">
          <a href={`${REPO}/evals/phase5/RESULTS.md`} target="_blank" rel="noreferrer">
            Full results (RESULTS.md)
          </a>
          <a href={`${REPO}/evals/phase5/ANALYSIS.md`} target="_blank" rel="noreferrer">
            Why it failed (ANALYSIS.md)
          </a>
        </p>
      </section>
    </main>
  );
}
