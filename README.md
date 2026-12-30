# Contigence

**An evidence-grounded writing agent: posts from your own sources, with every sentence checked against them.**

*Formerly Groundwork. The code keeps that name internally: the Python package `groundwork`, the `GROUNDWORK_*` settings, data paths, tags and all evaluation records.*

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)](backend/pyproject.toml)
[![Runs locally](https://img.shields.io/badge/runs-100%25%20local-2f6f4e)](docs/FREE_TIER_CONSTRAINTS.md)
[![Tests](https://img.shields.io/badge/tests-1%2C453%20backend%20%C2%B7%2020%20browser%20passing-2ea44f)](#development)

![A checked LinkedIn draft: every sentence carries footnotes to its passages, flagged sentences are listed by warning level, and the evidence for the selected sentence is open beside the draft](docs/screenshots/review-light.png)

## Why Contigence

AI writing tools are fast, but they can publish invented facts and invented experiences ("Last week a client told me…") under your name. Checking every line by hand takes back the time they save. Contigence starts from what you already have, such as notes, documents, photos and voice recordings, and writes only what those sources say. Each sentence is checked against the sources, and the passage behind it is one click away. Anything that isn't backed is flagged for you to settle. It runs entirely on your own computer, with open models and no paid services.

## Features

- **An autonomous agent.** A local model chooses each next step itself: which sources to list, what to search for, what to read, when to write, repair or stop. Code enforces limits on steps, searches, revisions and time.
- **Every sentence checked.** A judge model, an independent second model (MiniCheck) and code checks compare each sentence with your passages. They cover numbers, quotations, citations, certainty, added words, links between facts and disagreeing sources. Code can only make a result stricter, never more lenient.
- **Your experiences stay yours.** A sentence with "I" or "we" needs a source marked as yours, or your confirmation. A first-person request with none of your own sources is refused before any model call.
- **Evidence you can open.** Footnotes come from the checker's own passages. Each opens in its source, at its page, paragraph, image or moment in a recording.
- **Three warning levels.** *A source says otherwise*, *No support found* and *Worded differently*, plus *Needs your confirmation*. Each has a distinct drawn mark and underline, so the levels don't rely on colour alone.
- **Your voice, without new facts.** A voice and a niche vocabulary are learnt from samples of your own writing. The voice is applied as a separate rewrite that keeps every figure and quotation, and a voice-match score shows how close the result is.
- **Platform forms.** LinkedIn posts, X posts and threads, Instagram captions and carousel text, with limits enforced in code. Paragraphs, hashtags made from your sources' key phrases, and optional emojis are all placed by code.
- **Text, PDF, DOCX, images and recordings.** Text in images is read by the same local model, and English speech is transcribed with timestamps.
- **A full record.** Every agent step, tool call, piece of evidence and check is stored and shown as a timeline.
- **Hidden-instruction defence.** A classifier marks sentences in your sources that read as instructions to an AI. Marked sentences and writing orders are never used as evidence.

| | |
|---|---|
| ![The evidence panel for one sentence: the passage that backs it, the one that disagrees, ownership tags and the source text opened at the passage](docs/screenshots/evidence-light.png) | ![The voice and niche page: three writing samples and the habits learnt from them, each counted in the samples or quoted from them](docs/screenshots/voice-light.png) |
| **Evidence panel.** The passages behind a sentence, which one disagrees, and whose source each is | **Voice and niche.** Habits counted in your own samples, editable, never used as evidence |
| ![The new draft page: sources with ownership, the objective, platform, goal, readers, tone, voice, emojis, hashtags and length](docs/screenshots/new-draft-light.png) | ![A run in progress: the agent's searches appear one by one, with a Stop button](docs/screenshots/live-run-light.png) |
| **New draft brief.** Choose the sources, say what the post is for, and set the form and length | **Live run.** Watch each step the agent chooses, and stop it at any time |
| ![A refused request: the objective asks for the author's own experience, but none of the selected sources is marked as theirs](docs/screenshots/refusal-light.png) | ![The How it works page, explaining the five stages and showing the pre-registered evaluation results](docs/screenshots/how-it-works-light.png) |
| **Refusal with reasons.** No first-person post without a source of your own | **How it works.** The pipeline and the evaluation results, inside the app |
| ![The agent's timeline after a run: listing sources, reading passages, writing a draft with four sentences flagged, a refused finish and the end of the run](docs/screenshots/timeline-light.png) | ![The draft review in the dark theme](docs/screenshots/review-dark.png) |
| **Agent timeline.** Every step with its result and time | **Light and dark.** Both themes meet WCAG AA contrast for text |

The screenshots were taken with the browser-test server and scripted model replies, so they show the interface, not real model output. More are in [docs/screenshots](docs/screenshots/).

**Demo video:** to be added.

## How it works

```mermaid
flowchart LR
  S["Your sources<br/>text, PDF, DOCX,<br/>images, recordings"] --> I["Ingestion<br/>passages, ownership,<br/>instruction marks, facts"]
  I --> A["Agent<br/>chooses each step:<br/>search, read, write,<br/>repair, finish"]
  A --> W["Writer<br/>a separate call that<br/>words the post"]
  W --> C["Checks<br/>judge, MiniCheck,<br/>code rules"]
  C -->|flags| A
  C --> F["Form<br/>voice rewrite, length,<br/>paragraphs, hashtags, emojis"]
  F --> R["Your review<br/>evidence, edits,<br/>confirmations"]
```

You add sources and mark each one as yours or someone else's. Contigence splits them into numbered passages, marks any sentence that reads like an instruction to an AI, and records the figures each source gives. A local model then works as an agent: it decides what to search for and read, and what the post should say. A separate call to the same model writes the wording. Every sentence is compared with the passages by the model acting as a judge, by MiniCheck as an independent second opinion, and by code rules that can only make a result stricter. The agent sees what was flagged and decides whether to repair it, search further or stop. Code then applies your voice, length, paragraphs, hashtags and emojis, checks every changed sentence again, and shows you the draft with its evidence. The full design is in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

| Measure | Result | Source |
|---|---|---|
| Agent tasks ending appropriately, agent vs plain prompt (same model) | Synthetic 7/24 vs 2/24; owner's material 7/9 vs 1/9 | [Phase 5](evals/phase5/RESULTS.md) |
| Problematic sentences per draft, agent vs plain prompt | Synthetic 0.28 vs 11.96; owner's material 0.00 vs 9.17 | [Phase 5](evals/phase5/RESULTS.md) |
| Agent benchmark (Gate A), latest round, 2026-12-30 | Passed: 23 of 24 tasks correct, 98.6% valid actions, 24 of 24 structured and stopping by themselves | [TECH_STACK](docs/TECH_STACK.md#gate-a-after-step-15) |
| Development set, 164 statements (replay) | 88 of 89 problems caught, 10 of 75 correct statements flagged, 142 of 164 exact | [BASELINE](evals/dev/BASELINE.md) |
| Time to a checked draft (seven manual test runs) | Median 216 s of agent time, down from 369 s | [D-048](docs/DECISIONS.md#d-048-fewer-repeated-model-questions-v1-speed) |

**Evaluation.** The one pre-registered run on a locked test set (Phase 5, 2026-12-29, application commit `6e745dd`) failed: it missed 4 of 6 targets. The checker caught 77 of 82 problems on synthetic material and 46 of 63 on the owner's own documents and recordings. It flagged 15 of 40 and 29 of 113 correct statements. The main cause of the synthetic false flags, quotations with bold Markdown, has since been fixed ([analysis](evals/phase5/ANALYSIS.md), [D-043](docs/DECISIONS.md#d-043-post-evaluation-fixes-for-v01)). The locked set can be run only once, so no later change has been re-measured on it. Labels come from construction rules and an AI panel, and no person has checked them. Samples are small. Details: [RESULTS.md](evals/phase5/RESULTS.md) and [ANALYSIS.md](evals/phase5/ANALYSIS.md). The full build and test history is in [JOURNEY.md](docs/JOURNEY.md).

## Quick start (Windows)

**You need:** Windows 10 or 11; an NVIDIA GPU with at least 8 GB of video memory; 16 GB of RAM; about 15 GB of free disk space; [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) 22 or later. It was developed with an 8 GB GPU and 16 GB of RAM.

1. **Get the code.**

   ```powershell
   git clone https://github.com/Abdul770562/Content-Intelligence-Platform.git
   cd Content-Intelligence-Platform
   ```

2. **Install Ollama and the language model.** Download `ollama-windows-amd64.zip` (version 0.40.22) from the [Ollama releases](https://github.com/ollama/ollama/releases) and extract it to `%LOCALAPPDATA%\Groundwork\ollama`. Then start it in a second terminal and keep that terminal open:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/start-ollama.ps1
   ```

   In the first terminal, download the model (3.3 GB):

   ```powershell
   & "$env:LOCALAPPDATA\Groundwork\ollama\ollama.exe" pull qwen3.5:4b
   ```

3. **Install the Python packages and the checking models.**

   ```powershell
   uv sync --project backend
   powershell -ExecutionPolicy Bypass -File scripts/setup-models.ps1
   uv run --project backend python -c "from faster_whisper import download_model; download_model('base')"
   ```

   `setup-models.ps1` downloads MiniCheck-Flan-T5-Large, the injection classifier and bge-small-en-v1.5, about 4 GB, at pinned revisions. It accepts each model only if its weights match the pinned SHA-256, and it is safe to run again. The last line fetches the speech model for recordings (about 140 MB).

4. **Build the interface.**

   ```powershell
   cd frontend
   npm install
   npm run build
   cd ..
   ```

5. **Start Contigence.**

   ```powershell
   uv run --project backend python -m groundwork
   ```

   Open **http://127.0.0.1:8000**. The server listens on this computer only.

The application itself never downloads anything; models load only from the local caches. To check sentences with Qwen and code alone, set `GROUNDWORK_VERIFIER_MODE=qwen`. The data, meaning the database and your original files, is kept in `data/`, which Git ignores.

## Usage

1. **Add sources** on the New draft page or under Sources: paste text, or upload PDF, DOCX, image or audio files (recordings up to 15 minutes). Mark each one as *I did* (yours) or *Someone else*.
2. **Say what the post should do**, for whom, and on which platform and form. Optionally set the tone, your voice, emojis, hashtags and a word range.
3. **Write the draft** and watch the agent's steps. A run usually takes a few minutes, and you can stop it at any time.
4. **Review the flags.** They are listed most urgent first. Click a sentence to see the passages that back it or disagree, and open them in their source.
5. **Edit, confirm or delete**, then copy the post. Every edit is checked again, and you can confirm a claim about yourself; a fact about the world needs a source.

To learn your voice, add three or more samples of your own writing under **Voice and niche** and choose *Learn my voice*.

## Tech stack

| Component | Choice | Why |
|---|---|---|
| Agent, writer and judge model | Qwen3.5 4B through Ollama 0.40.22 | Strong multi-turn tool use for its size, reads images, and fits an 8 GB GPU with a 16K context ([D-017](docs/DECISIONS.md#d-017-qwen35-4b-on-ollama-with-built-in-tool-calling)) |
| Independent verifier | MiniCheck-Flan-T5-Large, on the CPU | Built to answer the question this project asks (is this sentence supported by this document?), from another model family, and needs no graphics memory ([D-036](docs/DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)) |
| Injection classifier | protectai/deberta-v3-base-prompt-injection-v2 | Permissive licence, not gated; runs only while sources are stored ([D-040](docs/DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)) |
| Embeddings | BAAI/bge-small-en-v1.5 | Small (133 MB) and fast on the CPU; used for word alignment, paragraph breaks, repeats and hashtags ([D-046](docs/DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)) |
| Speech recognition | faster-whisper `base`, on the CPU | About 20 times faster than real time, and leaves the GPU to the language model |
| Agent loop | Hand-written, no framework | Full control of limits, permissions and the trace; the runner is about 400 lines ([D-016](docs/DECISIONS.md#d-016-hand-written-agent-loop)) |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy | The AI and document libraries are in Python; typed boundaries |
| Storage and search | SQLite with FTS5 | One file, no server, keyword search built in ([D-011](docs/DECISIONS.md#d-011-sqlite-and-one-process)) |
| Documents | pypdfium2, python-docx | Permissive licences (PyMuPDF is AGPL) |
| Frontend | React 19, TypeScript, Vite, plain CSS | No UI or router library; hash routing by hand ([D-045](docs/DECISIONS.md#d-045-contigence-interface-sidebar-shell-and-galley-review)) |
| Tests | pytest, Ruff, Playwright with the installed Edge | Offline tests with recorded model replies; no browser download |

The choices and the alternatives considered are in [TECH_STACK.md](docs/TECH_STACK.md).

## Known limitations

- **The checker still accepts some invented or exaggerated sentences**, and it flags some correct ones. Read every sentence before you publish. A flag means "please review", not "this is false".
- **The pre-registered evaluation failed 4 of 6 targets.** Later fixes have been measured only on development material, so they are not proven on new data.
- **One language and one platform.** English only, on Windows with an NVIDIA GPU. Video isn't supported.
- **A 4B model drives the agent.** Runs sometimes end at the step limit, and a draft takes a few minutes.
- **Voice is form only.** Whether drafts sound like their author has not been judged by a person.
- **One local user.** There is no login, so the server must not be exposed beyond this computer.
- **Hashtags lose accented letters.** "Repair café" becomes "#RepairCaf"; the draft flags such a tag for you to confirm or remove.

## Roadmap

- Re-measure the checker on new, unseen test material with labels checked by a person.
- Reduce false flags on real documents and recordings, and raise recall where values are altered.
- Hybrid retrieval and a reranker, if retrieval misses grow ([Step 13](progress.md#next-action)).
- A small verifier trained by distillation (Step 9, deferred).
- More platforms and languages; a packaged installer.

## Development

The tests need no model or GPU. The browser tests use the installed Microsoft Edge, with scripted model replies.

```powershell
cd backend
uv sync
uv run pytest                      # 1,453 backend tests, offline
uv run pytest ../evals             # evaluation material and graders
uv run ruff check
cd ../frontend
npm test                           # builds the interface, then 20 browser tests
npm run dev                        # live reload; needs the app running too
cd ..
uv run --project backend python evals/gate_a/run.py           # agent benchmark; needs Ollama
uv run --project backend python evals/dev/run.py              # development set; needs Ollama and MiniCheck
```

While the app runs, the API is described at <http://127.0.0.1:8000/docs>.

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Components, data flow, agent, verification, storage, API and interface |
| [Journey](docs/JOURNEY.md) | The build history, every evaluation run and what changed because of it |
| [Decisions](docs/DECISIONS.md) | Fifty decisions (D-001 to D-050) and the open questions |
| [Technology stack](docs/TECH_STACK.md) | Choices, candidates and benchmark records |
| [Code map](docs/CODE_MAP.md) | A guided tour of the code |
| [Product specification](docs/PRODUCT_SPEC.md) | Users, workflow and scope |
| [Roadmap](docs/ROADMAP.md) | The original 12-day plan, evaluation and risks |
| [Free-tier constraints](docs/FREE_TIER_CONSTRAINTS.md) | Zero-cost rules and hardware limits |
| [Progress](progress.md) | Current state and remaining work |
| [Claude Code setup](docs/CLAUDE_CODE_SETUP.md) | Development tool record |

## Licences and credits

Contigence is released under the [MIT licence](LICENSE). The models and assets it uses keep their own licences:

| Component | Licence |
|---|---|
| [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) (Alibaba Qwen team) | Apache-2.0 |
| [MiniCheck-Flan-T5-Large](https://huggingface.co/lytang/MiniCheck-Flan-T5-Large) (Liyan Tang et al.) | MIT; base model Flan-T5, Apache-2.0 |
| [deberta-v3-base-prompt-injection-v2](https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2) (Protect AI) | Apache-2.0; base model DeBERTa v3, MIT |
| [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (BAAI) | MIT |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) `base` (SYSTRAN; Whisper by OpenAI) | MIT |
| IBM Plex Sans, IBM Plex Mono, Newsreader fonts | SIL Open Font License 1.1 ([files](frontend/public/fonts)) |
| [unslop](https://heydamir.design/unslop) design skill by Damir Sokolovsky, used to guide the interface design | CC BY 4.0 |
