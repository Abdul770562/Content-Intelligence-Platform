# Product specification

What Contigence (formerly Groundwork) is and what the MVP includes. Implementation status is in [progress.md](../progress.md). Numbers marked *target* are goals, not results.

## Promise

Contigence is an evidence-grounded content intelligence and generation platform for individual creators, influencers and professionals.

**It helps people turn their own source material into publishable content without inventing facts, experiences or first-person claims.**

## Problem

AI writers can publish invented facts and invented experiences ("Last week a client told me...") under the author's real name. The author either checks every line by hand or takes the risk.

## Users

Individuals who publish under their own name and have source material: notes, documents, recordings, screenshots or slides. Agencies and teams are not targeted in the MVP.

## Workflow

1. **Add sources** and mark each one *mine* or *someone else's*.
2. **State an objective**, such as "why our migration took twice as long".
3. **Watch the agent work.** It searches the sources, judges whether it has enough evidence, has a draft written, gets every sentence checked, and repairs or revises. Every step is visible, and the run can be cancelled.
4. **Review the result.** Click a sentence to open the page, image or moment behind it.
5. **Fix flagged sentences:** edit, confirm as true, or delete. Edited sentences are checked again.
6. **Copy the content.** Unresolved flags trigger a warning first.

If the sources can't support the objective, the agent says what is missing instead of writing around it.

## The agent

The agent is the core of the product, not an optional layer. It must:

- reason about the objective and the available sources
- choose which tool to use next, based on earlier results
- decide whether it needs more evidence
- generate content from the evidence
- verify claims, then revise, remove or re-research what fails
- stop when it is finished, when evidence is insufficient, or when it reaches a limit

### How we will know it is an agent

A fixed sequence with an agent label doesn't qualify. These checks use recorded runs:

| # | Check |
|---|---|
| A1 | The model selects every action. No code defines the order of tool calls |
| A2 | Different tasks lead to different tool sequences |
| A3 | Weak search results lead to another search, a closer read or a stated gap |
| A4 | Failed verification leads to a revision, a removal or more research |
| A5 | A run that reaches a limit stops with a clear reason and keeps its flags |

Code still sets boundaries. For example, it rejects evidence IDs the agent never retrieved and verifies the final draft again. Those are limits on the agent, not a script for it.

## How claims are checked

Each sentence is checked, because sentences are what the author reads and edits.

| Sentence | Rule |
|---|---|
| States a fact | Needs supporting evidence |
| Contains a number or direct quote | Also needs a match, checked in code |
| Claims personal experience ("I", "we", "my client") | Must be supported by a *mine* source, or confirmed by the author |
| Opinion, question or call to action | Labelled "not checked" |

| Status | Meaning |
|---|---|
| Supported | Evidence found and shown |
| Needs confirmation | Personal claim without support from a *mine* source, or something only an image shows: a detail in an "I" or "we" sentence, or one that couldn't be compared with the image |
| Unsupported | No sufficient evidence found |
| Contradicted | Evidence says otherwise |
| Conflicting | Some evidence supports it and some says otherwise |
| Not checked | Opinion, question or call to action |
| Confirmed by author | The author vouched for it; this is recorded and never shown as source evidence |

"Supported" means supported by the author's sources. It doesn't mean the sources are right.

## Scope

### Must have

| # | Feature | Done when |
|---|---|---|
| M1 | Text and documents: pasted text, `.txt`, `.md`, PDF, DOCX | Evidence opens at the right passage, PDF page or DOCX paragraph |
| M2 | Audio | Evidence plays from the right moment |
| M3 | Images | Visible text and a description become separate evidence; the image is shown, and the writer sees it |
| M4 | Evidence traceability | Every supported sentence links to its exact source location |
| M5 | Autonomous agent | Checks A1 to A4 pass on recorded runs |
| M6 | Limits and permissions | Check A5 passes; attempts to exceed a limit or permission are refused in tests |
| M7 | Observable runs | Each action, tool call, piece of evidence and verification result can be inspected during and after a run |
| M8 | Grounded LinkedIn post | Each factual sentence names its evidence; length is checked in code, and a draft of the wrong length isn't called finished |
| M9 | Claim verification | Every sentence has a status and a reason |
| M10 | First-person protection | Unsupported "I" and "we" claims are flagged |
| M11 | Review screen | Edit, confirm, delete, recheck and copy all work |
| M12 | Honest failures | Errors, gaps and reached limits are shown plainly, with no substitute content |
| M13 | Tests and evaluation | Tests pass offline; a labelled dataset and a report can be reproduced with documented commands |

### Should have, only if the must-haves are finished

In this order:

1. The agent can pause to ask the author a question
2. A second output format, such as a short caption
3. Download the content with its evidence as Markdown
4. Pin or exclude evidence before a run
5. Compare the agent with a fixed-sequence version using the same model

### Added at the owner's request after Day 11

Author voice profile learnt from writing samples, editable and switchable per run; formats for LinkedIn, X (post and thread) and Instagram (caption and carousel text), with goal, readers, tone wishes, hashtags and the number of posts or slides ([D-034](DECISIONS.md#d-034-author-voice-and-platform-formats-brought-forward)). Verification is unchanged: the voice and the platform decide how a post reads, never what it may claim.

### Added after the MVP, in v1

An independent second checker model, MiniCheck ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)); three warning levels ([D-039](DECISIONS.md#d-039-clearing-threshold-stays-09-three-warning-levels)); an injection classifier at ingestion ([D-040](DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)); emoji control and a niche vocabulary ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent)); the Contigence interface ([D-045](DECISIONS.md#d-045-contigence-interface-sidebar-shell-and-galley-review)); alignment and a fact graph ([D-046](DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)); the voice as a checked rewrite, hashtags from the sources and paragraphs by code ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)).

### Deferred

Learning from edits, web research, platforms beyond LinkedIn, X and Instagram, scanned PDFs, slide files, speaker identification, languages other than English, login, public deployment, publishing to social networks and video.

### Will not build

Scheduling, engagement prediction, audience analytics, template libraries, a general chatbot, team features and image generation.

## Input limits

Proposed limits that keep processing reliable on a laptop. They may change after testing.

| Input | Supported | Not supported in the MVP |
|---|---|---|
| Text | Pasted text, `.txt`, `.md` | - |
| Documents | PDF up to 20 pages with selectable text; DOCX of similar length | Scanned pages, which are rejected with a message; complex tables may read poorly |
| Audio | Up to 15 minutes, English | Speaker identification |
| Images | Up to 5 per run: screenshots, slides, simple charts | Exact values from unlabelled charts |
| Video | Nothing | Out of scope |

## Success measures

All are *targets*. The method is in [ROADMAP.md](ROADMAP.md#evaluation).

| Measure | Target |
|---|---|
| Problem statements that are flagged (recall) | At least 80% |
| Flags that are correct (precision) | At least 70% |
| Invented first-person statements flagged | At least 90% |
| Supported statements that show the correct source | At least 85% |
| Agent tasks that end appropriately: good draft, or correct refusal | At least 6 of 8 test tasks |
| Runs that exceed a limit or permission | 0 |
| 10-page PDF to verified draft | Under 10 minutes on the development laptop |

## Competitive position

The idea is not unique. [Excerpt](https://dolphinvoice.ai/en/ai-apps/excerpt-1065993) and [CiteVox](https://www.producthunt.com/posts/citevox) advertise linked quotes and cited claims; we have not tested them. Our emphasis is first-person protection, an observable agent, local processing and published error rates.
