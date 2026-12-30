# Contigence

*Formerly Groundwork. The code keeps that name internally: the Python package `groundwork`, the `GROUNDWORK_*` settings, data paths, tags and all evaluation records.*

Turn your own notes, documents, images and recordings into publishable content, without invented facts or made-up personal experiences.

> **Status: early development, not ready for release.** The agent reads text, PDF and DOCX files, images and English recordings, decides what a post should be about, has it written in a separate step, has each sentence checked and repairs what fails. You can edit the result and confirm personal claims. This works in the browser on your own computer. Author voice profiles and LinkedIn, X and Instagram formats are built; no person has judged whether drafts sound like their author. Images and recordings have been tested on only a few files; the original is shown or played beside each passage so that you can compare.
>
> **Agent benchmark (Gate A):** passed on 2026-12-13. With the separate writing step it missed two criteria (2026-12-16), and on 2026-12-26 it missed three and then four ([results](docs/TECH_STACK.md#gate-a-after-steps-6-and-7)). After fixes to the agent's tool calls and the post's length it passed again on 2026-12-28, in two rounds with 22 of 24 tasks and once on the current code with 23 of 24 ([results](docs/TECH_STACK.md#gate-a-after-step-15)). Each round used the same set of seeds.
>
> **How sentences are checked now:** Qwen3.5 4B judges each sentence against your sources. MiniCheck-Flan-T5-Large, a second model on the CPU, is on by default: when the judge finds a sentence not stated or overstated, but not contradicted, MiniCheck can accept it at a support probability of at least 0.9. A calibration on the development set would have raised that threshold and added false flags, so it stays at 0.9 ([results](evals/dev/BASELINE.md#step-11-clearing-threshold-calibration-and-warning-levels-d-039)). Code checks for numbers, quotations, citations, first-person ownership and contradictions decide last. On a development set of 164 statements, with labels from construction rules or an AI panel that no person has checked, and which was also used while making these changes, the current checker caught 88 of 89 problems and wrongly flagged 10 of 75 correct statements (a replay of recorded model answers, [D-042](docs/DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)). Contextual chunks and checking several facts in a sentence separately were tested there; of these only location headers on PDF passages (page and section) are on, and six hand-written wording rules were removed. Flags have three levels, set by the checker and drawn as distinct shapes as well as colours: a filled disc for "A source says otherwise", a half-filled disc for "No support found" and a ring for "Worded differently — quick check", which is used only when one wording rule objects to a sentence a passage otherwise states. Personal claims that need your confirmation are listed apart. The review page lists open flags most urgent first and can filter them by level. When a source is added, a prompt-injection classifier marks sentences that read as instructions to an AI; like the passages that only tell a writer what to say, they are never used as evidence ([D-040](docs/DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)). It misses many such instructions, and it is no guarantee.
>
> **Checking still makes mistakes.** In the largest [test](evals/verification/gate_b/RESULTS-3.md), on text, it caught 75 of 78 problem statements and wrongly flagged 14 of 96 correct ones. In the smaller [development evaluation](evals/mvp/RESULTS-DEV.md), with all input types except DOCX, it caught 32 of 32 and wrongly flagged 3 of 28, but 3 of 143 sentences in the agent's drafts were misleading without a flag. In the [final evaluation](evals/mvp/RESULTS-FINAL.md), on new material, it caught 31 of 32 and wrongly flagged 7 of 28, but **7 of the agent's 18 drafts had a misleading sentence without a flag**, so the target for agent tasks was missed. [Fixes](evals/mvp/RESULTS-REMEDIATION.md) since then reduced such sentences from 11 to 3 in 24 runs on other new material, but the checker wrongly flagged about one correct statement in four, missed about half of the sentences taken out of their context, and the criteria for these fixes weren't met. Later changes, including the separate writing step, have only been checked on material that was already known. Posts are now longer and keep more details, but **the checker still accepts some invented or exaggerated sentences**. Until this improves, read every sentence yourself before you publish. No person has independently checked the labels of any of these tests. A flag means "please review", not "this is false", and a sentence without a flag can still be wrong. The release is postponed. The next two sections describe the intended product. Current state: [progress.md](progress.md).
>
> **Final locked evaluation (Phase 5, 2026-12-29): failed 4 of 6 pre-registered targets.** On the synthetic track the checker caught 77 of 82 problems but wrongly flagged 15 of 40 correct statements; on the owner's real documents and recordings it caught 46 of 63 and wrongly flagged 29 of 113. The agent ended 7 of 24 synthetic tasks appropriately (9 runs hit the step limit) and 7 of 9 owner tasks; a plain prompt with the same model managed 2 of 24 and 1 of 9. Labels come from construction rules, not from a person, and samples are small ([results](evals/phase5/RESULTS.md)).
>
> **v1 changes (2026-12-30), after the owner's seven manual test runs:** wording that is more certain than the source, joins facts the sources keep apart, adds words, or is mostly not the sources' words is flagged; a fact graph of the sources catches one-sided figures and figures from another occasion ([D-046](docs/DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding), [D-049](docs/DECISIONS.md#d-049-the-writers-own-words-hedges-by-clause-spelled-out-hashtags)). A complete draft ends the run, and a first-person request without a source of your own is refused. The voice is a separate rewrite that keeps the facts, with a voice-match score. Paragraphs, hashtags from your sources' key phrases and emojis are placed by code, and repeats are removed ([D-047](docs/DECISIONS.md#d-047-v1-agent-voice-and-form)). Median time to a checked draft fell from over six minutes of agent time to under four ([D-048](docs/DECISIONS.md#d-048-fewer-repeated-model-questions-v1-speed)). **Limits:** the new thresholds were set on the same seven runs that were used to judge the result, and the development replay only shows that nothing got worse there. The voice rewrite changes little in some drafts. Merged claims and single added words ("straightforward") still pass sometimes. A requested sentence count is now enforced as a maximum, and people's names found in the sources never become hashtags ([D-050](docs/DECISIONS.md#d-050-the-asked-length-is-the-last-word-no-person-as-a-hashtag)). Not re-measured on the locked set.

## The problem

AI writing tools are fast, but they can publish invented facts and invented experiences ("Last week a client told me...") under your name. Checking every line by hand removes the time they save.

Contigence is for creators, influencers and professionals who publish under their own name and already have source material.

## How it is intended to work

1. Add sources, and mark each as yours or someone else's.
2. Say what the content should be about.
3. An agent investigates your sources, has the content written and each claim checked, and repairs what fails. You can watch each step.
4. Click a sentence to open the page, image or moment in a recording that supports it.
5. Edit, confirm or delete anything flagged, then copy the result.

"I" and "we" statements get extra care: they must come from your own material or be confirmed by you. When your sources don't support something, Contigence should say so instead of filling the gap.

## Planned MVP

| Area | Plan |
|---|---|
| Input | Text, PDF, DOCX, images and audio |
| Output | LinkedIn post, X post or thread, Instagram caption or carousel text; optionally in the author's voice and with their niche's words, both learnt from their own writing, and emojis placed by code to a chosen level (built, not evaluated by the owner; see [progress](progress.md)) |
| Agent | One autonomous agent that chooses its tools, with limits on steps, time and permissions |
| Trust | Source links, claim verification, first-person protection |
| Transparency | A record of every agent action, tool call, piece of evidence and verification result |
| Quality | Automated tests and a published evaluation, including failures |

Not in the MVP: video, publishing to social networks, scheduling, analytics, accounts and web research. The full scope is in the [product specification](docs/PRODUCT_SPEC.md#scope).

## Planned technology

Python and FastAPI, with React, TypeScript and Vite for the interface. Open-source models run on your own computer, with no paid services. The agent is a small hand-written loop using Qwen3.5 4B through Ollama. It also reads images. faster-whisper turns recordings into text, and MiniCheck-Flan-T5-Large, through PyTorch and Transformers on the CPU, gives the checker an independent second opinion.

## Run it

Recordings also need the faster-whisper `base` model in the local Hugging Face cache. The independent verifier needs MiniCheck-Flan-T5-Large (`lytang/MiniCheck-Flan-T5-Large`, revision `96eafd01`, about 3.1 GB) in the same cache and about 3.4 GB of free RAM; its weights are checked against a pinned SHA-256. Adding sources needs the injection classifier `protectai/deberta-v3-base-prompt-injection-v2` (revision `89b085cd`, about 750 MB with its tokenizer) in the same cache and about 1.1 GB of free RAM while sources are stored; MiniCheck is released meanwhile. Alignment uses `BAAI/bge-small-en-v1.5` (revision `5c38ec7c`, about 130 MB) from the same cache; without it only exact word forms align. Contigence itself never downloads any of these models; `scripts/setup-models.ps1` downloads the three pinned ones, below. Without MiniCheck, sentences are checked by Qwen and code alone; `GROUNDWORK_VERIFIER_MODE=qwen` skips loading it. Without the classifier, sources can't be added; `GROUNDWORK_INJECTION_CLASSIFIER=false` switches it off.

Needs Windows, [uv](https://docs.astral.sh/uv/), Node.js, and an NVIDIA GPU with Ollama and `qwen3.5:4b`. `start-ollama.ps1` expects the Ollama standalone zip extracted to `%LOCALAPPDATA%\Groundwork\ollama`.

On a fresh computer, in Windows PowerShell from the project folder:

```powershell
uv sync --project backend                                           # Python packages, once
powershell -ExecutionPolicy Bypass -File scripts/setup-models.ps1   # MiniCheck, the classifier and bge-small, about 4 GB
cd frontend
npm install
npm run build
cd ..
powershell -ExecutionPolicy Bypass -File scripts/start-ollama.ps1   # in a second terminal, keep it open
uv run --project backend python -m groundwork
```

`setup-models.ps1` installs no packages. It downloads each model at its pinned revision into the Hugging Face cache that Contigence reads, and reports it ready only when its weights match the pinned SHA-256. A model already cached and matching is left alone, damaged weights are downloaded again, and a download that fails or doesn't match ends with an error and exit code 1; running it again is safe. It doesn't fetch `qwen3.5:4b` (use Ollama) or the faster-whisper `base` model.

Then open http://127.0.0.1:8000. Add your notes, files, images or recordings (up to 15 minutes), say what the post should be about and start a draft; it takes a few minutes. Click any sentence to see the evidence behind its result.

The interface has a sidebar with an overview of your drafts, a new-draft page, the run and its review, a sources library, your voice and niche, how it works (with the Phase 5 results) and settings, in light and dark. [Screenshots](docs/screenshots/) were taken with scripted model replies, not real output. Defaults for new drafts and the theme are kept in your browser.

## Development

The tests need no model or GPU. The browser tests use the installed Microsoft Edge, with scripted model replies.

```powershell
cd backend
uv sync
uv run pytest                      # offline, no model needed
uv run pytest ../evals             # checks the evaluation material and graders
cd ../frontend
npm test                           # builds the interface, then browser tests
npm run dev                        # live reload; needs the app running too
cd ..
uv run --project backend python evals/gate_a/run.py           # needs Ollama
uv run --project backend python evals/verification/dev.py     # needs Ollama
uv run --project backend python evals/mvp/run.py              # needs Ollama
uv run --project backend python evals/dev/run.py              # development set; needs Ollama and MiniCheck
```

The API is described at http://127.0.0.1:8000/docs while the app runs.

## Documentation

| Document | Contents |
|---|---|
| [Progress](progress.md) | Current state, blockers and next steps |
| [Product specification](docs/PRODUCT_SPEC.md) | Users, workflow and scope |
| [Architecture](docs/ARCHITECTURE.md) | Agent, verification and data design |
| [Technology stack](docs/TECH_STACK.md) | Choices and candidates |
| [Free-tier constraints](docs/FREE_TIER_CONSTRAINTS.md) | Zero-cost rules and hardware limits |
| [Roadmap](docs/ROADMAP.md) | 12-day plan, evaluation and risks |
| [Decisions](docs/DECISIONS.md) | Decisions and open questions |
| [Code map](docs/CODE_MAP.md) | A guided tour of the code |
| [Claude Code setup](docs/CLAUDE_CODE_SETUP.md) | Development tool record |

## Licence

[MIT](LICENSE)
