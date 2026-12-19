# Groundwork

Turn your own notes, documents, images and recordings into publishable content, without invented facts or made-up personal experiences.

> **Status: early development.** The agent reads text, PDF and DOCX files, images and English recordings, decides what a post should be about, has it written in a separate step, has each sentence checked and repairs what fails. You can edit the result and confirm personal claims. This works in the browser on your own computer, and the agent passed its first [benchmark](docs/TECH_STACK.md#gate-a-result). With the newer writing step it [missed two of the benchmark's criteria](docs/TECH_STACK.md#writing-and-recovery-after-the-final-evaluation) in the last full round, when sources disagreed; that case passed after a fix, but the whole benchmark hasn't been repeated. Images and recordings have been tested on only a few files; the original is shown or played beside each passage so that you can compare. **Checking still makes mistakes.** In the largest [test](evals/verification/gate_b/RESULTS-3.md), on text, it caught 75 of 78 problem statements and wrongly flagged 14 of 96 correct ones. In the smaller [development evaluation](evals/mvp/RESULTS-DEV.md), with all input types except DOCX, it caught 32 of 32 and wrongly flagged 3 of 28, but 3 of 143 sentences in the agent's drafts were misleading without a flag. In the [final evaluation](evals/mvp/RESULTS-FINAL.md), on new material, it caught 31 of 32 and wrongly flagged 7 of 28, but **7 of the agent's 18 drafts had a misleading sentence without a flag**, so the target for agent tasks was missed. [Fixes](evals/mvp/RESULTS-REMEDIATION.md) since then reduced such sentences from 11 to 3 in 24 runs on other new material, but the checker wrongly flagged about one correct statement in four, missed about half of the sentences taken out of their context, and the criteria for these fixes weren't met. Later changes, including the separate writing step, have only been checked on material that was already known. Posts are now longer and keep more details, but **the checker still accepts some invented or exaggerated sentences**. Until this improves, read every sentence yourself before you publish. No person has independently checked the labels of any of these tests. A flag means "please review", not "this is false", and a sentence without a flag can still be wrong. Author voice profiles and LinkedIn, X and Instagram formats were added after the final evaluation. They have automated tests and the AI assistant's own live runs, but neither benchmark has been repeated with them, and no person has judged whether drafts sound like their author. The project isn't ready for release: the release is postponed, and a separate model as the checker is planned for after the MVP. The next two sections describe the intended product. Current state: [progress.md](progress.md).

## The problem

AI writing tools are fast, but they can publish invented facts and invented experiences ("Last week a client told me...") under your name. Checking every line by hand removes the time they save.

Groundwork is for creators, influencers and professionals who publish under their own name and already have source material.

## How it is intended to work

1. Add sources, and mark each as yours or someone else's.
2. Say what the content should be about.
3. An agent investigates your sources, has the content written and each claim checked, and repairs what fails. You can watch each step.
4. Click a sentence to open the page, image or moment in a recording that supports it.
5. Edit, confirm or delete anything flagged, then copy the result.

"I" and "we" statements get extra care: they must come from your own material or be confirmed by you. When your sources don't support something, Groundwork should say so instead of filling the gap.

## Planned MVP

| Area | Plan |
|---|---|
| Input | Text, PDF, DOCX, images and audio |
| Output | LinkedIn post, X post or thread, Instagram caption or carousel text; optionally in the author's voice, learnt from their own writing (built, see [progress](progress.md)) |
| Agent | One autonomous agent that chooses its tools, with limits on steps, time and permissions |
| Trust | Source links, claim verification, first-person protection |
| Transparency | A record of every agent action, tool call, piece of evidence and verification result |
| Quality | Automated tests and a published evaluation, including failures |

Not in the MVP: video, publishing to social networks, scheduling, analytics, accounts and web research. The full scope is in the [product specification](docs/PRODUCT_SPEC.md#scope).

## Planned technology

Python and FastAPI, with React, TypeScript and Vite for the interface. Open-source models run on your own computer, with no paid services. The agent is a small hand-written loop using Qwen3.5 4B through Ollama. It also reads images. faster-whisper turns recordings into text.

## Run it

Recordings also need the faster-whisper `base` model in the local Hugging Face cache; Groundwork never downloads it.

Needs Windows, [uv](https://docs.astral.sh/uv/), Node.js, and an NVIDIA GPU with Ollama and `qwen3.5:4b`. `start-ollama.ps1` expects the Ollama standalone zip extracted to `%LOCALAPPDATA%\Groundwork\ollama`.

```powershell
cd frontend
npm install
npm run build
cd ..
powershell -ExecutionPolicy Bypass -File scripts/start-ollama.ps1   # in a second terminal, keep it open
uv run --project backend python -m groundwork
```

Then open http://127.0.0.1:8000. Add your notes, files, images or recordings (up to 15 minutes), say what the post should be about and start a draft; it takes a few minutes. Click any sentence to see the evidence behind its result.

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
| [Claude Code setup](docs/CLAUDE_CODE_SETUP.md) | Development tool record |

## Licence

[MIT](LICENSE)
