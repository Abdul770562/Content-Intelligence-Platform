# Architecture

The design of the MVP. All of it is built: text, PDF, DOCX, image and audio ingestion, SQLite storage, the agent loop with six tools, verification, revision, author decisions, length limits, the HTTP API and the interface for these ([status](../progress.md)). Items marked **unresolved** are tracked in [DECISIONS.md](DECISIONS.md#unresolved).

## Overview

One Python process, one database file and a local model runtime.

```mermaid
flowchart LR
  UI["React app"] -->|"REST, polling"| API["FastAPI"]
  API --> ING["Ingestion"]
  API --> RUN["Agent runner<br/>limits, permissions, trace"]
  RUN <--> LLM["Local model runtime"]
  RUN --> TOOLS["Tools"]
  TOOLS --> VER["Verification"]
  ING --> DB[("SQLite")]
  TOOLS --> DB
  VER --> DB
  VER <--> LLM
  RUN --> DB
```

Three parts have different jobs:

| Part | Who decides | Why |
|---|---|---|
| Ingestion | Code | Extracting text is the same job every time |
| **Content work: research, drafting, revising** | **The agent** | The right next step depends on what the evidence shows |
| Limits, permissions, final verification | Code | The agent must not be able to bypass them |

## Ingestion

Runs once when a source is added, before any agent run.

| Input | Method | Location kept |
|---|---|---|
| Text | Split by paragraph | Character range |
| PDF | Extract selectable text | Page and character range |
| DOCX | Extract paragraphs | Paragraph number |
| Audio | Speech recognition in English with timestamps | Start and end time |
| Image | Read visible text and write a description, stored separately | The whole image |

Every input becomes **evidence units** of one to a few sentences, each with an ID, a location and the source's ownership (*mine* or *someone else's*). Everything after this works the same way for all file types.

Units from images and recordings also carry a kind, which the agent and the author see ([D-025](DECISIONS.md#d-025-the-agents-model-reads-images-whisper-base-hears-recordings)):

| Kind | Content | Can support a fact alone? |
|---|---|---|
| `visible_text` | Words read from an image | Yes |
| `speech` | Words heard in a recording | Yes |
| `ai_description` | The model's notes on what can be seen, and label and value pairs it read from a chart | No. They lead to the image, and the sentence is compared with the image itself |

The notes cover every person and the main objects. The model is told not to name people, jobs or feelings, and puts guesses in a separate field that isn't stored. Code drops descriptions with digits, and label and value pairs that aren't both in the visible text. A unit says what a source contains, not that it is true. The file's content must match its type, and nothing in a file can open another file or address.

## The agent

### Loop

```mermaid
flowchart TB
  START["Objective and source list"] --> CTX["Build context from saved state"]
  CTX --> MODEL["Model chooses one action"]
  MODEL --> GUARD{"Allowed, valid and<br/>within limits?"}
  GUARD -->|no| OBS["Record the result"]
  GUARD -->|yes| TOOL["Run the tool"] --> OBS
  OBS --> LIMIT{"Limit reached?"}
  LIMIT -->|no| CTX
  LIMIT -->|yes| GATE
  GUARD -->|finish| GATE["Final verification in code"]
  GATE --> END["Draft, statuses and stop reason"]
```

The model picks every action from the current state. It can search several times, read further, skip a source, redraft, or stop because the evidence is too weak. No code sets the order.

### Tools

| Tool | Purpose | Changes data? |
|---|---|---|
| `list_sources` | Titles, types, ownership and length of this run's sources | No |
| `search_evidence` | Find evidence units, optionally by source or ownership | No |
| `read_source` | Read around a location for context | No |
| `save_draft` | Save the whole draft with types and evidence IDs, and return each sentence's check | This run's draft only |
| `revise_sentence` | Replace or remove one sentence, and return its new check | This run's draft only |
| `finish` | End with a summary and any gaps found | Ends the run |

The list may shrink if testing shows a small model works better with fewer tools.

### Permissions

- Tools are an allowlist with validated arguments. Unknown tools and invalid arguments are refused, and the refusal is returned to the model.
- A reply that the runtime can't read, such as a malformed tool call, counts as an invalid action. The model can try again.
- Tools see only the sources chosen for the run, by ID. They don't accept file paths.
- `save_draft` and `revise_sentence` reject evidence IDs that weren't retrieved in this run.
- No tool can run commands, use the network, delete or edit sources, change ownership, alter a verification result, or confirm a claim for the author.

### Limits

Frozen after the development evaluation ([D-030](DECISIONS.md#d-030-settings-frozen-for-the-final-evaluation)). They live in configuration and are enforced by the runner, outside the model.

| Limit | Value |
|---|---|
| Steps per run | 20 |
| Evidence searches | 8 |
| Draft saves | 4 |
| Revisions | 6 per run, 2 per sentence |
| Invalid actions in a row | 3 |
| Total time | 10 minutes |
| One model call | 90 seconds |
| One tool result shown to the model | About 1,500 tokens |
| Runs at the same time | 1 |

Repeating an identical call returns a notice instead of running again, and still counts as a step.

Final verification has its own time allowance, so a run that uses all its time is still checked. Any sentence that can't be checked is shown as unsupported, never as supported.

### Stop reasons

| Reason | What the author sees |
|---|---|
| `completed` | Draft with no open flags |
| `completed_with_flags` | Draft with flagged sentences to resolve |
| `insufficient_evidence` | What is missing, and no forced draft |
| `limit_reached` | The latest draft, if any, with its flags and the limit that was hit |
| `cancelled` | The run up to that point |
| `failed` | The error, with no substitute content |

### Context management

Ollama's documentation [recommends at least 64K tokens for agents](https://docs.ollama.com/context-length) but defaults to 4K on GPUs with less than 24 GB, and the development GPU has 8 GB.

The design therefore doesn't rely on an ever-growing conversation. At each step the runner rebuilds the conversation from the run record: the objective, the current draft, remaining limits and the newest results in full. When these no longer fit, older results shrink to their evidence IDs, and the agent may repeat the call. This worked in [Gate A](TECH_STACK.md#gate-a-result) on short sources, and in the [development evaluation](../evals/mvp/RESULTS-DEV.md) on a 10-page PDF; longer ones are untested.

### Framework

A small hand-written loop ([D-016](DECISIONS.md#d-016-hand-written-agent-loop)). No agent framework is used.

## Verification

Code checks every sentence when the agent saves or revises it, and again makes sure nothing is unchecked when the run ends ([D-019](DECISIONS.md#d-019-checks-happen-on-every-save)). The agent can't skip this. Text holding several sentences is split, so each gets its own check. Each sentence is checked without trusting the agent's citations, labels or summary:

1. **Check the citations.** Each must be a passage the trace shows was retrieved in this run. Otherwise the sentence is flagged.
2. **Search again.** Code searches every source separately, so that a long source can't hide a short one that disagrees. It adds the cited passages and those beside each match, and drops any that only tell someone what to write ([D-029](DECISIONS.md#d-029-fixes-from-the-development-evaluation)).
3. **Judge.** The model compares the sentence with the passages in writing, lists those that contradict or support it, copying the exact words, and then gives one verdict. Only "fully stated" can lead to support. It isn't told who wrote the sentence or what was cited.
4. **Check the judge in code.** Copied words must really be in that passage, or the finding is dropped. A claim that the source only mentions and then takes back, such as "500 users. Not established.", doesn't count as support ([D-024](DECISIONS.md#d-024-a-claim-that-its-source-takes-back-isnt-support)).
5. **Look again where it's doubtful.** If the judge finds no contradiction but says the sentence claims more than its support, the model compares the two twice more. Only if both answers find nothing but other wording does the sentence go on to the checks below. The same happens if the judge accepts a sentence that lacks a condition or caveat from the source ([D-022](DECISIONS.md#d-022-a-second-look-before-a-flag)).
6. **Surface conflicts.** Any contradiction flags the sentence, even when other passages support it.
7. **Compare in code.** Every number and direct quotation must be in the supporting passages. In a first-person sentence, a figure from someone else's source counts only if that part of the sentence says who reports it ([D-029](DECISIONS.md#d-029-fixes-from-the-development-evaluation)). One end of a range such as "30–36" isn't enough, and a figure that the next passage says another report puts differently is conflicting ([D-026](DECISIONS.md#d-026-three-wording-rules-from-the-first-real-files)). A passage that gives another number for the same thing counts against the sentence. A sentence that loses a word of doubt, such as "may", or states what the source only supposes ("if the class had 8 pupils"), isn't supported. Nor is one that names a person whom the source only calls "I", adds a rate such as "per week", denies what the source leaves open, or says "alone" about something else ([D-027](DECISIONS.md#d-027-three-more-wording-rules-and-one-false-conflict-less)).
8. **Look at the image.** If only notes about an image bear on a sentence, the model compares the sentence with the original image, without the notes ([D-028](DECISIONS.md#d-028-sentences-about-an-image-are-compared-with-the-image)). What can be seen is supported, what can't is unsupported, and a wrong count, colour or place is contradicted. Code refuses jobs, relationships, feelings and origins that aren't written in the image, whatever the model answers. Text in an image is judged as text. If the image can't be compared, the author is asked.
9. **Apply the ownership rule.** A sentence with first-person wording needs support from a *mine* source, and an image never shows who "I" is. No label from a model can exempt it.
10. **Ask follow-up questions** ([D-031](DECISIONS.md#d-031-short-follow-up-questions-before-a-sentence-is-accepted)). Each asks the model one thing, and none can clear a flag:
    - *Instruction:* does a quoted passage state something, or tell a writer what to say? In the second case the sentence is judged again without it.
    - *Other sources:* does another passage give another answer about the same thing? Code picks the passages, and the model compares them one at a time. Another period or occasion isn't a conflict: unless the sentence names the same occasion, the passage must still disagree once the model is told what it is about.
    - *Context:* would a reader connect the sentence with what its source is about? This takes the draft's previous three sentences into account, so a change also rechecks what follows it.

A sentence is left unchecked only if the agent and the judge both call it an opinion or similar, and code finds no number, quotation or first-person wording in it. If the judge fails twice or time runs out, the sentence is unsupported.

Code can downgrade a "supported" result but never upgrade one. The agent and the judge use the same model, so they may share blind spots ([D-030](DECISIONS.md#d-030-settings-frozen-for-the-final-evaluation)). The code checks and the labelled evaluation exist to limit and measure that. A separate checker model isn't part of the MVP ([D-032](DECISIONS.md#d-032-second-checker-model-after-the-mvp-release-postponed)).

The judge can answer the same question differently, even at temperature 0, depending on what the model processed before. Known weaknesses ([measured](../evals/verification/gate_b/RESULTS-3.md)): about one correct sentence in seven is still flagged, mostly for using other words than the source. The judge sometimes sees a contradiction in an unrelated figure. The second look can clear a sentence whose contradiction the judge missed. Search matches words, not meaning, so a conflict worded very differently can be missed. Sentences with several facts, and correct calculations such as "twice as long", can be flagged wrongly. The follow-up questions still miss about half of the sentences that lost their context, and can still take a different occasion for a conflict ([remediation](../evals/mvp/RESULTS-REMEDIATION.md#why-the-rest-still-fails)).

### Revision

The agent sees each flagged sentence with its reason and the passages behind it. It decides whether to search further, revise, remove or leave the sentence for the author. Code makes sure that a revision can't talk its way past a check:

- New text is checked from scratch, and also against the passages that contradicted the old wording.
- Findings about a text last for the whole run. Citing other passages can't clear a contradiction, and a passage that didn't support the text can't start to. Only evidence not judged before can help.
- Calling a claim an opinion doesn't avoid its check.
- A revision that would replace a passing sentence with a flagged one isn't applied.
- Sentences still flagged at the end stay flagged, and the run ends as `completed_with_flags`.

### Author decisions

The author can confirm or reject a flagged sentence ([D-020](DECISIONS.md#d-020-author-decisions-are-kept-apart-from-checks)). The decision is stored next to the check and never changes it.

| Check | Author confirms | Result |
|---|---|---|
| Needs confirmation, or a first-person claim without support | Allowed | Settled. The check stays as it was, and the sentence counts as confirmed by the author, not as supported |
| First-person claim that a source contradicts | Recorded | Still unresolved |
| Any other flagged sentence | Refused | Edit it, delete it or add a source |

A rejected sentence stays unresolved until it is edited or removed. A decision covers only the exact text the author saw. If the sentence changes, the decision stops applying for good, even if the old wording comes back. All decisions stay in the record.

### Length and readiness

Each run has optional minimum and maximum word counts, set when it starts. The default belongs to the output format, in configuration. The agent is told the limits and sees the word count after each save. Nothing is cut or padded by code.

A draft is *ready* when every sentence is checked and settled and the length fits. This is worked out from the current text each time it is read. It says nothing about whether the agent met the objective; the stop reason does.

## Observability

Every run is stored step by step and shown as a timeline while it runs and afterwards:

- the action, its arguments and the model's short stated reason
- the result, evidence IDs and any refusal
- verification statuses, reasons and copied passages
- time, token counts, model name and settings
- remaining limits and the stop reason

The stated reason is text the model writes. It helps with debugging but doesn't prove how the model reached the action.

## Data model

| Table | Key contents |
|---|---|
| `source` | Title, type, ownership, file name, content hash, full extracted text, details |
| `evidence` | Source, text, kind, location. The ID, such as `S2-14`, is the source and the passage's position, and never changes |
| `run` | Objective, sources, limits, word limits, model settings, stop reason |
| `step` | Run, order, action, arguments, stated reason, result, time, tokens, error |
| `sentence` | Run, order, text, type, cited evidence |
| `revision` | Run, who made the change, old and new text, old status, new check, whether it was applied |
| `author_decision` | Run, sentence, exact text, decision, check status at the time, when, whether it still applies |
| `verification` | Exact text checked, status, reasons, supporting and conflicting quotes |

Original files are kept next to the database under generated names, in `data/`, which Git ignores. Adding the same file again returns the existing source.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Report whether the local model is ready |
| `POST /sources/file`, `POST /sources/text` | Add a file (the request body is the file) or pasted text |
| `GET /sources`, `GET /sources/{id}` | List sources; read one with its passages and locations |
| `GET /sources/{id}/file` | The original image or recording. Other file types are refused |
| `POST /runs`, `GET /runs/{id}` | Start a run, optionally with `word_limits`; read its progress and outcome |
| `GET /runs/{id}/steps` | Read the trace, optionally only steps after a given one |
| `GET /runs/{id}/revisions` | Read every change by the agent or the author |
| `POST /runs/{id}/cancel` | Stop a run |
| `GET /runs/{id}/draft`, `PUT /runs/{id}/draft` | Read the draft with its checks, decisions, length and readiness; save the author's version |
| `GET /sentences/{id}/evidence` | Read a sentence with the author's decision and, separately, the passages that support or contradict it |
| `POST /sentences/{id}/decision` | Confirm or reject a flagged sentence |
| `GET /runs/{id}/decisions` | Read every decision, including those that no longer apply |
| Planned | Preview a page, picture or recording |

After the agent finishes, the author's edits go straight to verification and don't restart the agent. Only new or changed sentences are checked.

## Interface

The built interface is served by the same process as the API, so there is one address and no cross-origin access. In development, Vite passes API requests on.

- It asks for the run every second until the run has ended and no check is pending.
- It holds no rules of its own. Which sentences are unresolved, whether a sentence may be confirmed (`confirmable`) and whether the draft is ready all come from the API.
- Each status has its own wording. Flags say "Please review" and name the kind: no support found, a source may say otherwise, sources seem to disagree, or needs your confirmation. The checker's reason is labelled as possibly wrong, and the passages can be opened in their source.
- The list of recent drafts is kept in the browser, because the API has no list of runs.

## Background work

Ingestion and agent runs use one background thread, one job at a time, with progress saved in SQLite. The interface polls. If the server restarts, unfinished runs are marked failed, and waiting checks of author edits are resumed. This suits one local user only.

## Security and privacy

- The server listens on `127.0.0.1` only. There is no login, so it must not be exposed. Requests with another host name, or from a web page that isn't local, are refused.
- Source material stays on the computer: no hosted model is used.
- Source text is untrusted data. Because the agent has tools, hidden instructions in a source could influence its choices. The permissions above limit the effect to this run's draft, and final verification still applies. The judge never sees passages that only tell someone what to write. Tests include a source with hidden instructions.
- Uploads have type and size limits and generated file names. No endpoint accepts a path on the computer.

## Repository

```text
backend/
  src/groundwork/
    agent/  prompts/  api.py  service.py  db.py  ingest.py  media.py  evidence.py  verify.py  followup.py  textcheck.py  llm.py  config.py
  tests/
frontend/         src/  e2e/
evals/            gate_a/  verification/  mvp/  reports/
scripts/          start-ollama.ps1
docs/
```

## Why one agent

The tasks share one context, one set of tools and one draft. Separate agents would add model calls, memory use and handovers on a laptop GPU, with no requirement that calls for them. Verification is kept independent by code, not by a second agent.
