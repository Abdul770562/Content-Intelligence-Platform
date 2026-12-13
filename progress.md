# Progress

The single source of truth for project status. Other documents describe plans, not progress.

**Last updated:** 2026-12-13
**Phase:** implementation, ahead of schedule: Days 1, 3, 4 and 8 finished, most of Days 5, 6 and 9
**State:** The complete text and document workflow runs in the browser: add sources, run the agent, watch its steps, read the checked draft and its evidence, save edits that are checked again, and confirm or reject flagged claims. Drafts are measured against word limits set per run. The agent revises flagged sentences within limits. Images and audio are missing. The verifier is frozen. Gate A last passed 23 of 24. The raw evaluation reports and the second AI model's label file are kept on the owner's computer, not in Git, so links to them don't open on GitHub.

## Completed

- [x] Phase 1: repository cloned and Claude Code set up ([record](docs/CLAUDE_CODE_SETUP.md))
- [x] Phase 2: planning documents, licence and `.gitignore` written; D-011 to D-015 accepted
- [x] Phase 3: hardware measured, model shortlist and Gate A benchmark defined ([TECH_STACK.md](docs/TECH_STACK.md#model-candidates)), hand-written loop proposed (D-016)

## MVP schedule

Day 1 is the calendar day the owner authorizes implementation. Details: [ROADMAP.md](docs/ROADMAP.md#schedule).

| Day | Goal | Status |
|---|---|---|
| 1 | Project setup, agent loop and model benchmark (**Gate A**) | Done 2026-12-13; gate passed |
| 2 | Image and speech checks, start of ingestion | Ingestion done; speech tried on synthetic audio; images waiting for samples |
| 3 | Text, PDF and DOCX ingestion; evidence search | Done 2026-12-13, keyword search only |
| 4 | Agent researches and drafts | Done 2026-12-13 |
| 5 | Claim verification and first-person protection | Built and evaluated 2026-12-13; meets its targets on unchecked labels |
| 6 | Agent revises; limits and permissions (**Gate B**) | Built 2026-12-13; **Gate B inconclusive**: failed twice, then met all six criteria; the owner's label check is missing. The owner accepted the documented limits for the MVP on 2026-12-13 ([results](evals/verification/gate_b/RESULTS-3.md)) |
| 7 | Audio and images | Not started |
| 8 | Interface: sources, live agent activity, draft | Done 2026-12-13 |
| 9 | Interface: review workflow (**Gate C**), then feature freeze | Review workflow done 2026-12-13 for text and documents; **Gate C open**: it needs images and audio |
| 10 | Development evaluation and fixes | Not started |
| 11 | Final evaluation and report | Not started |
| 12 | Clean-install test, README and demo | Not started |

## Must-have features

Built for text and documents: M1, M4 to M12. PDF and DOCX evidence opens as text with its page or paragraph, not as a picture of the page. Verification awaits the owner's label check in Gate B. Partly built: M13, whose final evaluation is planned for Day 11. Not started: M2 and M3. Definitions: [PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md#must-have).

## Blockers: needed from the owner

- [x] 2026-12-13: implementation authorized, with Ollama 0.40.22, `qwen3.5:4b` and the Python packages FastAPI, Uvicorn, Pydantic, SQLAlchemy, HTTPX, pytest and Ruff. **Any other model needs a new approval**
- [x] 2026-12-13: hand-written agent loop accepted (D-016)
- [x] 2026-12-13: pypdfium2, python-docx and faster-whisper authorized. **The faster-whisper `small` model is not**: use the cached `base` model first, and ask only if tests show it's needed
- [x] 2026-12-13: interface authorized, reusing the planned stack; installed React, Vite, TypeScript and Playwright inside `frontend/`
- [ ] Confirm the hours available each day (the plan assumes about five)
- [ ] By Day 5: set aside five to six hours for labelling, spread over Days 5 to 11
- [ ] By Day 5: provide or choose test sources that can be published, including two voice notes

## Next action

Investigate the manual-test results below, one at a time, before changing anything. The verifier is still frozen: any change to it needs the owner's go-ahead and new test statements. After that, Day 7: images and audio, which need the samples below.

### Manual PDF test, 2026-12-13

One run by the owner in the browser, with a fictional two-page PDF marked *mine*. These are observations from **one manual test**, not benchmark results, and they say nothing about overall accuracy.

- The PDF was processed into 35 passages. The agent wrote a 149-word draft for a requested 100 to 150 words, in 10 steps and 109 seconds. Evidence passages were found and shown.

| Sentence | Source says | Result | Owner's assessment |
|---|---|---|---|
| "I have successfully implemented this system across 50 companies." (added by the owner) | Not tested across 50 companies (S1-18); "Not established" (S1-26) | Contradicted | Correctly flagged |
| "The tracker caused a 40% increase in productivity." (added) | The claim is listed under "Claims this document does not establish" (S1-27), followed by "Not established; no productivity percentage was calculated" (S1-28) | **Supported**, quoting S1-27 | Wrong |
| "The pilot included 500 users." (added) | Same list (S1-23), followed by "Not established" (S1-24) | Sources seem to disagree, quoting only S1-23 | Flagged, but should be Unsupported |
| "The median time fell from 48 to 30 hours, though a later note suggests 36 hours." and "There's a discrepancy: the pilot showed 30 hours, but a later note suggests 36 hours." (both by the agent) | The figure is unresolved, and neither may be shown as settled without flagging the discrepancy (S1-19 to S1-22) | Supported | Wrong, because the source calls it unresolved |

To settle for the last row: both sentences mention the two figures, and the judge's prompt tells it to accept a sentence that reports a disagreement. Neither says that the figure is unresolved.

Where to look, all in `backend/src/groundwork/` unless noted:

| Step | Place |
|---|---|
| Source | Source S1 and run 1 in the local `data/` folder, which isn't in Git |
| Extraction | `ingest.py`: `_read_pdf`, `split_passages` |
| Retrieval | `evidence.py`: `EvidenceStore.search`; `verify.py`: `find_passages`, `_remarks_after` |
| Prompts | `prompts/judge.md`, `prompts/second_look.md` |
| Model answer | `verify.py`: `Judgement`, `ModelJudge`; `llm.py`: `OllamaModel.ask_json` |
| Classification | `verify.py`: `Verifier.check`, `_look_again`, `_keep_earlier`, `decide`, `_other_amount`; `textcheck.py`: `lost_doubt`, `lost_limit`, `is_remark` |
| Labels on screen | `frontend/src/status.ts`: `viewOf`; `frontend/src/Inspector.tsx` |

The app stores the judge's quotes and the final status, but not its reason or verdict for an accepted sentence. Asking the judge again (temperature 0) is needed to see them.

Waiting for the owner: the labels in `evals/verification/gate_b/owner-labels-3.csv` (a partial check, starting with the disagreements in the [cross-review](evals/verification/gate_b/CROSS-REVIEW-3.md), is already useful); five sample images and a real five-minute recording, both safe to publish.

## Open questions

Six technical questions are unresolved. They are listed with their deciding tests in [DECISIONS.md](docs/DECISIONS.md#unresolved).

## Session log

| Date | Work |
|---|---|
| 2026-12-13 | Phase 1: cloned the empty repository; installed and checked Claude Code tools |
| 2026-12-13 | Phase 2: wrote the project documents, licence and `.gitignore`. Plan set to a 12-day MVP with a mandatory autonomous agent and local models only |
| 2026-12-13 | Phase 3: measured the hardware, shortlisted models, defined the Gate A benchmark, recommended a hand-written loop. Nothing installed or run |
| 2026-12-13 | Day 1: installed Ollama and `qwen3.5:4b`; built the agent loop, tools, limits, records and tests; ran Gate A once, passed 23 of 24 |
| 2026-12-13 | Added SQLite storage, PDF and DOCX ingestion and final verification; Gate A repeated, 24 of 24; tried the cached speech model on synthetic audio |
| 2026-12-13 | Added bounded revision by the agent and the HTTP API. Live trials exposed three faults, now fixed and tested: a conflict cleared by changing only the citations, two sentences sharing one check, and lists sent as text. Gate A repeated, 24 of 24 |
| 2026-12-13 | Added the author's confirm and reject decisions, word limits per run and draft readiness, all through the API. One live trial with the real model |
| 2026-12-13 | Gate B: wrote 114 labelled statements and criteria, then ran the unchanged verifier once. Failed: 75% of problems flagged, misleading paraphrases 33% |
| 2026-12-13 | Changed the judge, evidence search and number check (D-021); scored once on 114 new statements. Problems flagged rose from 76% to 98%, false flags from 23% to 43%. Gate B still fails |
| 2026-12-13 | Added a second look before a flag (D-022); scored once on 174 new statements. False flags fell from 28% to 15%, accepted problems rose from 0 to 3 of 78. All criteria met; inconclusive until the owner checks the labels. A second AI model agreed on 167 labels |
| 2026-12-13 | Built the interface for the whole text and document workflow, with nine browser tests (D-023). One live trial with the real model: 12 steps, 119 seconds. In that trial the checker accepted one added sentence that chose one of two disagreeing figures ("140 visitors", where the author's notes say about 200) |
| 2026-12-13 | The owner tested the PDF workflow by hand in the browser; results are under [Next action](#manual-pdf-test-2026-12-13). Documents checked against the code, with small corrections. No code changed |
