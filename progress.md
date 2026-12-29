# Progress

The single source of truth for project status. Other documents describe plans, not progress.

**Last updated:** 2026-12-29
**Phase:** evaluation, ahead of schedule: Days 1 to 11 finished, except that Gate B stays inconclusive. **The final evaluation missed one of seven targets** ([results](evals/mvp/RESULTS-FINAL.md)), and the remediation, now closed, reduced the release blocker without resolving it ([results](evals/mvp/RESULTS-REMEDIATION.md)). **Feature freeze from 2026-12-20, and Day 12 is postponed** ([D-032](docs/DECISIONS.md#d-032-second-checker-model-after-the-mvp-release-postponed)). Work since then: Steps 3 to 8, 10 to 12, 15, 15b and 16 done; Step 9 deferred to the end; Steps 13 and 14 not triggered; Step 17 (the one locked-set run, Phase 5) done 2026-12-29: **Fail, 4 of 6 pre-registered targets missed** ([results](evals/phase5/RESULTS.md))
**State:** The complete workflow runs in the browser for text, documents, images and recordings: add sources, run the agent, watch its steps, read the checked draft and its evidence, save edits that are checked again, and confirm or reject flagged claims. Drafts are measured against word limits set per run. The agent decides on the idea, the passages and the length, a separate call to the same model writes the post, and flagged sentences are repaired within limits ([D-033](docs/DECISIONS.md#d-033-writing-gets-its-own-model-call)). The development evaluation met its targets on a small set whose labels nobody has checked ([results](evals/mvp/RESULTS-DEV.md)). **Gate A passed after Step 16** (2026-12-28, current code): 23 of 24, 97.7% valid actions, 23 structured, 23 stopping by themselves, one round; it also passed both Step 15b rounds ([results](docs/TECH_STACK.md#gate-a-after-step-15)). Before it, Step 15 had 20 and 22 of 24 and the Step 7 round 20 of 24 ([results](docs/TECH_STACK.md#gate-a-after-steps-6-and-7)). The checker's current default is Qwen3.5 4B with MiniCheck-Flan-T5-Large in `verifier_clears` mode ([D-036](docs/DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)), location headers on PDF passages ([D-042](docs/DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)), other contextual chunks and claim decomposition off, and six fuzzy wording rules removed ([D-038](docs/DECISIONS.md#d-038-six-fuzzy-wording-rules-removed)); the clearing threshold stays 0.9 after calibration, and flags have three warning levels and a separate confirmation type ([D-039](docs/DECISIONS.md#d-039-clearing-threshold-stays-09-three-warning-levels)). An injection classifier marks instructions in sources when they are stored, and spotlighting stays off ([D-040](docs/DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)). Most raw evaluation reports and the second AI model's label file are kept on the owner's computer, not in Git, so links to them don't open on GitHub.

**Not ready for release.** The checker still accepts some unsupported claims.

**Voice and platforms of 2026-12-19 (D-034), on `main` since `7086cd1`.** `e492792`, tagged `v0-d033-evaluated`, is the last version before them; Gate A has since run with them: not passed twice on 2026-12-26, passed after Steps 15b and 16 on 2026-12-28; Gate B and the owner's browser tests haven't. At the owner's request, past the feature freeze: a voice profile learnt from the author's samples, editable and switchable per run, and formats for LinkedIn, X (post, thread) and Instagram (caption, carousel text), with goal, readers, tone wishes and hashtags. The checker never sees the voice or the brief.

| Check | Status |
|---|---|
| Automated, at the time: 766 backend and evaluation tests pass, with 3 expected failures (1,600 after Step 16); 12 browser tests pass with scripted model replies | Done |
| Live: two learnt voices, two cases, three platforms; 14 runs, read by the AI assistant only ([results](docs/TECH_STACK.md#voice-and-platforms-live-runs)) | Done; four problems found and fixed, others listed |
| Live: a fresh fictional set given to the owner, 7 runs in three rounds with fixes between them | Done: main result kept in 5 of 5 drafts instead of 2 of 5; seven more problems fixed |
| Final reliability fixes (owner's request of 2026-12-19): requested post and slide counts, instructions inside a passage, changed groups and "of them", repeats, the author's ask; 31 regression tests on a new fictional set | Done |
| Live: the new set, 5 runs in two rounds with a fix between them, read by the AI assistant only | Done: the meeting date went from unsupported in all 3 drafts that had it to supported in all 4 that had it; slide and post counts kept; no leaked instruction, exaggeration, borrowed sample content or added feeling. The last three fixes (false group swap, repeats, repeated calls) are tested offline only |
| Gate A with the new code | Run on 2026-12-26: Step 6 (Qwen alone) 21 of 24, three criteria missed; Step 7 (with the verifier) 20 of 24, four missed. **Passed** on 2026-12-28 after Step 15b (two rounds, 22 of 24) and Step 16 (one round, 23 of 24) |
| Gate B with the new code | **Not run** |
| The owner's own browser tests of voice and platforms (the owner also tested a separate set by hand with another assistant; results not recorded here) | **Pending** |

Three kinds of testing are kept apart: automated tests with recorded model replies; the AI assistant's live runs, which it designed, ran and read itself, so they are not independent validation; and the owner's manual browser tests. None of them shows that drafts sound like their author or are ready to publish. **Release blockers stay:** the Day 11 agent-task target was missed (16 of 24), the remediation did not meet its criteria, the checker still accepts some unsupported sentences, and Gate B has not been rerun since the writing, voice, platform and reliability changes (Gate A has, and passed after Steps 15b and 16).

**Writing changes of 2026-12-16 (D-033).** The owner's browser tests had shown short, copied and disjointed drafts, and two runs that got stuck.

| Check | Status |
|---|---|
| Automated: 668 backend and evaluation tests pass, with 3 expected failures; 11 browser tests pass with scripted model replies | Done |
| Live: the same five cases twice with the real model, read by the AI assistant only; 9 of 10 drafts finished | Done |
| Live: Gate A, full round | Done, two criteria missed; not repeated after the fix |
| Checker compared on Gate B sets 1 and 3 | Done: accepts as many problems as before |
| The owner's own browser tests of the new version | **Pending** |
| A new test set that the changes weren't made on | **Not done** |

## Completed

- [x] Phase 1: repository cloned and Claude Code set up ([record](docs/CLAUDE_CODE_SETUP.md))
- [x] Phase 2: planning documents, licence and `.gitignore` written; D-011 to D-015 accepted
- [x] Phase 3: hardware measured, model shortlist and Gate A benchmark defined ([TECH_STACK.md](docs/TECH_STACK.md#model-candidates)), hand-written loop proposed (D-016)

## MVP schedule

Day 1 is the calendar day the owner authorizes implementation. Details: [ROADMAP.md](docs/ROADMAP.md#schedule).

| Day | Goal | Status |
|---|---|---|
| 1 | Project setup, agent loop and model benchmark (**Gate A**) | Done 2026-12-13; gate passed |
| 2 | Image and speech checks, start of ingestion | Done 2026-12-14, with the samples tested on Day 7 |
| 3 | Text, PDF and DOCX ingestion; evidence search | Done 2026-12-13, keyword search only |
| 4 | Agent researches and drafts | Done 2026-12-13 |
| 5 | Claim verification and first-person protection | Built and evaluated 2026-12-13; meets its targets on unchecked labels |
| 6 | Agent revises; limits and permissions (**Gate B**) | Built 2026-12-13; **Gate B inconclusive**: failed twice, then met all six criteria; the owner's label check is missing. The owner accepted the documented limits for the MVP on 2026-12-13 ([results](evals/verification/gate_b/RESULTS-3.md)) |
| 7 | Audio and images | Done 2026-12-14 with the owner's files ([results](docs/TECH_STACK.md#other-checks)). Development statements for both were added on Day 10 |
| 8 | Interface: sources, live agent activity, draft | Done 2026-12-13 |
| 9 | Interface: review workflow (**Gate C**), then feature freeze | Done 2026-12-14; **Gate C passed**: the owner completed the whole workflow in the browser, including a recording, playing its evidence, editing and confirming a sentence, and copying the post |
| 10 | Development evaluation and fixes | Done 2026-12-14: targets met, two serious problems fixed ([results](evals/mvp/RESULTS-DEV.md)). Labels not independently checked |
| 11 | Final evaluation and report | Run once on 2026-12-15: six of seven targets met; **agent tasks 16 of 24, target 18** ([results](evals/mvp/RESULTS-FINAL.md)) |
| – | Remediation of the Day 11 blocker, requested by the owner | Done 2026-12-15: fewer misleading sentences without a flag, but one of five criteria met ([results](evals/mvp/RESULTS-REMEDIATION.md)). Closed the same evening, after one more hour for three defects, checked on known material only |
| 12 | Clean-install test, README and demo | **Postponed** by the owner until the entire project and all planned development work are complete |

## Must-have features

Built: M1 to M12. PDF and DOCX evidence opens as text with its page or paragraph, not as a picture of the page. Verification was measured only on labels that no person has checked independently. M13 is built: the final evaluation has been run and can be repeated. Definitions: [PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md#must-have).

## Blockers: needed from the owner

- [x] 2026-12-13: implementation authorized, with Ollama 0.40.22, `qwen3.5:4b` and the Python packages FastAPI, Uvicorn, Pydantic, SQLAlchemy, HTTPX, pytest and Ruff. **Any other model needs a new approval**
- [x] 2026-12-13: hand-written agent loop accepted (D-016)
- [x] 2026-12-13: pypdfium2, python-docx and faster-whisper authorized. **The faster-whisper `small` model is not**: use the cached `base` model first, and ask only if tests show it's needed
- [x] 2026-12-13: interface authorized, reusing the planned stack; installed React, Vite, TypeScript and Playwright inside `frontend/`
- [ ] Confirm the hours available each day (the plan assumes about five)
- [x] 2026-12-14: no labelling by the owner. Labels are fixed when the statements are written, and every report says that nobody has checked them
- [x] 2026-12-15: the owner chose to fix the release blocker before Day 12, with the same model
- [x] 2026-12-15: the owner ended the remediation after one more hour of fixes and deferred a second small model as the checker until after the MVP. Nothing was downloaded
- [x] 2026-12-15: the owner postponed Day 12
- [ ] Name the development work that must be finished before Day 12
- [ ] Repeat the browser tests with the new writing step (D-033)
- [x] 2026-12-19: the owner asked for tone analysis, tone adaptation and platform formats now, past the feature freeze (D-034)
- [x] 2026-12-19: the voice and platform changes were committed to `main` (`7086cd1`); the owner's browser tests of them are still open (above)
- [x] 2026-12-20: the owner approved the Step 3b panel models `granite4.1:8b` and `ministral-3:8b` (Ollama, temperature 0) for development labels; the same models were used to generate and pre-label the locked test set (Step 4). Neither is used by the app
- [x] 2026-12-26: the owner approved the Step 7 independent verifier: one download of MiniCheck-Flan-T5-Large (`lytang/MiniCheck-Flan-T5-Large`, revision `96eafd01`, about 3.1 GB) and the packages PyTorch (CPU build only), Transformers, safetensors and sentencepiece. No CUDA build, no hosted service

## Next action

**Checker first.** The feature freeze holds; the plan, in order:

1. Feature freeze ✓
2. The owner reviews the verification code.
3. Development and locked test sets, labelled by a person. **Step 3 done as tooling only:** `evals/human/` builds three anonymised workbooks (owner and two labellers) for a stratified 200-statement development sample, with a guide and agreement scoring. **No person has labelled anything**, and none is planned for now.
   **Step 3b, hybrid labels of the development sample, done 2026-12-20.** Construction rules (`evals/human/construction.py`) settle 95 statements mechanically from how they were built; a two-model local panel (`granite4.1:8b` digest `444af1c4b2fe`, `ministral-3:8b` digest `1922accd5827`, temperature 0, num_ctx 8192) labels the other 105 blind. Result: 95 construction, 69 panel unanimous, 36 uncertain (all disagreements; no invalid answer, no context overflow). The models agreed on 69.6% of 125 statements (Cohen's kappa 0.546). On 20 construction-labelled statements each model agreed with the construction label 19 times: agreement, not accuracy. **These labels are AI-assisted and construction-derived; no person has checked them; agreement doesn't make them correct; this is a development set, not a test set.** 164 statements are eligible as references for checker evaluation; the 36 uncertain ones are never scored. Limitations: the construction records were written by an AI assistant; both models are small; they read the text of images and recordings, not the files, so statements about what an image shows are judged without it; instruction (9 of 12) and conflict (10 of 21) statements are mostly uncertain. Reports and raw answers stay on the owner's computer (`evals/human/work/`, not in Git).
4. A fresh outside test set. **Step 4 Stage A, infrastructure only, done 2026-12-20.** `evals/benchmark/` generates a locked test set without generating it yet: about 150 synthetic statements across 10 fictional bundles (generator `ministral-3:8b`, seeded topics that avoid development topics), rendered as text, PDF, DOCX, image and audio. Every trap has a machine-readable construction record, and code validates it into `construction`, `uncertain` or `rejected`; faithful rewording is only `model_assisted` (Granite, exploratory, never primary ground truth). 8 agent tasks × seeds 0–2 carry code-checked criteria written at generation time. An owner track reads real recordings and documents from `evals/locked/inbox/`. Locking writes a manifest (hashes and counts only) and `LOCKED.md`; the loader opens only with `--phase5`, runs once, and any change to the files invalidates the lock for good. All data stays under `evals/locked/` (gitignored). 41 tests with mocked model output. **Stage B, done 2026-12-20: the test set is generated, validated and locked** ([LOCKED.md](evals/locked/LOCKED.md), manifest SHA-256 `ddc9f30b…af4`, 42 files). Synthetic: 138 statements in 10 bundles, about 27 per modality; 122 construction, 10 model-assisted (Granite agreed on all 10; exploratory only), 6 uncertain; 12 planned altered figures left out (too few figures); 8 tasks, all with criteria that check out. Owner track: 7 files (3 voice notes, 2 team presentations, 1 technical document, 1 CC BY 4.0 paper split into two parts of 19 and 18 pages; 1 file excluded by the owner); every file read, the recordings transcribed by faster-whisper base; 185 statements: 176 construction, 9 uncertain; 3 tasks. Ownership comes from the owner's declaration and mechanical rules, never from who supplied a file. Phase 5, the one pre-registered run, done 2026-12-29 (Step 17). Limits: the owner track has no image, conflict or instruction traps and only 7 first-person statements; labels come from construction rules, not from a person.
5. One-command evaluation, and a baseline on the current `main`. **Step 5 done 2026-12-20 for the development set:** `evals/dev/run.py` checks each eligible statement through the product's save-draft verification (`Worker.save_draft`, `check_edits`) with the real Qwen3.5 4B, with resumable, configuration-keyed caching; results in [BASELINE.md](evals/dev/BASELINE.md). 164 of 200 statements eligible (36 uncertain excluded), 0 failed: recall 88/89 (98.9%, 95% CI 93.9–99.8%), false-flag rate 17/75 (22.7%, CI 14.7–33.3%), exact status 130/164 strict, 135/164 app-mapped; median 4.2 s per statement. Stability: 40 statements × 3 separate calls, 0 status changes (expected with the frozen fixed seed). **Labels are construction-derived or from an AI panel; no person has checked them.** The locked test set was not touched.
6. Contextual chunks. **Step 6 done 2026-12-26 ([D-035](docs/DECISIONS.md#d-035-contextual-chunks)); no configuration qualified, all flags stay off.** Implemented behind three independent flags (`GROUNDWORK_CONTEXT_HEADERS`, `_SECTION_NOTES`, `_NEIGHBOUR_WINDOWS`, all `false`): location headers (A), model-written section notes stored as `context_note` and rejected by code if they add numbers, dates or first person (B), and neighbour windows of up to two sentences within a section (C), in the judge, follow-up questions, agent tools and writer. Existing databases open unchanged and get the new fields only when a source is added again. Ablation with the frozen model and settings, 164 statements each, 0 failures ([results](evals/dev/BASELINE.md#step-6-contextual-chunks-ablation-d-035)):

   | Configuration | Recall | False flags | Exact (app-mapped) |
   |---|---|---|---|
   | Baseline (pre-change control, same result as Step 5) | 88/89 (93.9–99.8%) | 17/75, 22.7% (14.7–33.3%) | 135/164 |
   | A | 88/89 (93.9–99.8%) | 21/75, 28.0% (19.1–39.0%) | 134/164 |
   | A+C | 86/89 (90.6–98.8%) | 19/75, 25.3% (16.9–36.2%) | 134/164 |
   | A+B+C | 86/89 (90.6–98.8%) | 19/75, 25.3% (16.9–36.2%) | 135/164 |

   The rule required recall of at least 95% and false flags below 22.7%; every configuration failed the second, and all intervals overlap the baseline's. **Gate A, one round with the selected configuration (the baseline, every flag off): failed three criteria** ([record](evals/reports/gate-a-step6-baseline-20261226-132856.json), on the owner's computer): 21 of 24 correct (T6 2 of 3, T8 1 of 3), valid actions 94.7% of 170 (needs 95%), structured output 22 of 24; adapts, fabrication, stops by itself (22 of 24), limits, the 3-step cap and speed (median step 1.7 s, fully on the GPU) passed. The previous full round (2026-12-16, D-033 code) had 22 of 24 and missed two criteria (correct outcome, structured output). Same model digest, Ollama 0.40.22, settings and seed; the code now also has D-034 and the reliability fixes, which Gate A had never run, and the Step 6 code with its flags off. Both T8 failures stopped after three replies without a tool call, before any evidence was read. Limitations: development labels nobody has checked, small subgroups (context n = 19, PDF n = 19), one seed, and a heading rule that finds headings in few development sources.

7. Independent verifier. **Step 7 done 2026-12-26 ([D-036](docs/DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)): MiniCheck-Flan-T5-Large (MIT, CPU) beside Qwen; `verifier_clears` qualified and is the default.** Research compared HHEM-2.1-Open, MiniCheck variants, LettuceDetect, Bespoke-MiniCheck-7B and Granite Guardian; a feasibility test and a combined test with Qwen loaded came first. The verifier loads pinned weights with a hash check and weights-only loading, forces `tie_word_embeddings` false (Transformers 5.27.1 misreads it, which made every score 1.0), checks the output layer, passes a two-claim self-check, and uses 4 CPU threads. Four modes, 164 statements each, 0 failures, 0 no-opinion results ([results](evals/dev/BASELINE.md#step-7-independent-verifier-comparison-d-036)):

   | Mode | Recall | False flags | Exact (app-mapped) | Median check |
   |---|---|---|---|---|
   | Qwen alone (same result as Step 5) | 88/89 (93.9–99.8%) | 17/75, 22.7% (14.7–33.3%) | 135/164 | 4.1 s |
   | Verifier only | 87/89 (92.2–99.4%) | 33/75, 44.0% (33.3–55.3%) | 92/164 | 1.2 s |
   | Either flags | 89/89 (95.9–100%) | 21/75, 28.0% (19.1–39.0%) | 134/164 | 4.7 s |
   | **Verifier clears (≥ 0.9)** | 88/89 (93.9–99.8%) | **14/75, 18.7% (11.5–28.9%)** | 139/164 | 4.7 s |

   Paired with Qwen alone, `verifier_clears` removed 3 false flags and added none (exact McNemar p = 0.25); the intervals overlap, so the improvement is not shown to be real. **Gate A, one round with `verifier_clears` (the new default): failed four criteria** ([record](evals/reports/gate-a-step7-verifier-clears-20261226-170834.json), on the owner's computer): 20 of 24 correct (T3, T6 and T8 lost runs; T8 twice without a tool call before any check, as in Step 6; T3 once at the 12-step limit), valid actions 94.1% of 170, structured output 21 of 24, stops by itself 21 of 24; adapts, fabrication, limits, the 3-step cap and speed (median step 1.7 s) passed. The Step 6 round (Qwen alone, same code otherwise) had 21 of 24 and missed three criteria; with one round each, the difference of one run isn't shown to come from the verifier. Gate A isn't passed with either. Resources: about 3.4–3.6 GB of RAM for the evaluation process with the verifier (0.4 GB without), no extra graphics memory (Qwen 4.3 GB), 8–10 s to load in the runs; free RAM fell to 0.3 GB at its lowest without significant swapping, after Chrome, Word and Spotify were closed. Limitations: development labels nobody has checked, one seed, small subgroups, and a verifier that alone flags 44% of correct statements and never sees images.

8. Claim decomposition. **Step 8 done 2026-12-26 ([D-037](docs/DECISIONS.md#d-037-claim-decomposition-kept-off)): didn't qualify, `GROUNDWORK_DECOMPOSE` stays `false`; no Gate A round.**
   - **How it works:** a code heuristic picks sentences with at least two clauses that make their own statement. Qwen proposes the facts (temperature 0, JSON). Code grounding checks words, numbers, months, names, negation, modality, qualifiers, conditions, attribution and pronoun referents. MiniCheck checks entailment both ways (each claim from the sentence, the sentence from all claims, strictly above 0.5).
   - **Checking:** each claim gets the full `verifier_clears` check, and the sentence gets the worst claim status. The code checks run again on the original sentence. Per-claim results are stored in the check. Any failure falls back to the whole sentence, with the reason recorded.
   - **Results:** 164 statements per run, 0 failures, both runs the same code and settings ([results](evals/dev/BASELINE.md#step-8-claim-decomposition-d-037)):

   | Decomposition | Recall | False flags | Exact (app-mapped) | Median / max check |
   |---|---|---|---|---|
   | Off | 88/89 (93.9–99.8%) | 15/75, 20.0% (12.5–30.4%) | 137/164 | 4.6 / 17.4 s |
   | On | 88/89 (93.9–99.8%) | 15/75, 20.0% (12.5–30.4%) | 138/164 | 4.6 / 19.8 s |

   - **Against the rule:** it needed false flags of at most 18.7% and exact matches of at least 84.8% (Step 7), and missed both. The control run missed them too. Its two status changes from Step 7 are variation in Qwen's answers between runs: re-checked in one session, the Step 7 code gave the same results as the new code.
   - **What decomposition did:**
     - The heuristic picked 6 statements, and 1 was decomposed, into 2 claims, both supported.
     - Fallbacks: MiniCheck rejected a copied claim 3 times, grounding failed once, and Qwen kept a sentence whole once.
     - No flag changed. The one status that differs between the runs is a statement that wasn't picked.
     - Proposing and validating took about 1 s per picked sentence (+1.1 s median per picked statement).
   - **Limitations:** few multi-fact sentences in the development set, labels nobody has checked, and one seed. A single prompt adjustment was made on development statements before the runs.

9. Custom verifier trained by distillation. **Deferred by the owner to the end of the plan; not started.** It would need its own decision record, since fine-tuning is rejected for the MVP ([TECH_STACK](docs/TECH_STACK.md#deferred)).

10. Rule pruning. **Step 10 done 2026-12-26 ([D-038](docs/DECISIONS.md#d-038-six-fuzzy-wording-rules-removed)): six fuzzy wording rules removed; the default stays `verifier_clears`, decomposition off.**
   - **Replay harness:** `evals/dev/run.py --record` saves every Qwen, MiniCheck and speech call with its whole request and reply. `--replay` answers each call only from a recording of the same request and model identity, makes any other call live, records it and counts it. `--disable` switches rules off in a replay, and `evals/dev/ablate.py` runs one replay per rule. Replaying the recorded baseline reproduced it exactly, reasons and quotes included. Recordings stay on the owner's computer.
   - **Ablation:** 19 candidates, one at a time. 18 met the criteria alone (`only_figures` lost a caught contradiction), and 13 changed nothing because the development set lacks what they look for. The topic gates stay because removing them only adds model calls. Ten rules stay because tests from recorded Gate B, Gate A or live-run failures cover them. The owner chose to remove the six without such a case: `lost_exception`, `drops_subject`, `added_time`, `unattributed_view`, `stronger_words` and the own-doubt trigger of the second look. 59 live Qwen calls during the ablation.
   - **Results:** 164 statements, 0 failures ([results](evals/dev/BASELINE.md#step-10-fuzzy-rule-pruning-d-038)):

   | Run | Recall | False flags | Exact (app-mapped) |
   |---|---|---|---|
   | Recorded baseline (live) | 88/89 (93.9–99.8%) | 15/75, 20.0% (12.5–30.4%) | 137/164 |
   | Replay baseline | 88/89 | 15/75 | 137/164 |
   | Pruned replay | 88/89 | 11/75, 14.7% (8.4–24.4%) | 141/164 |
   | Pruned live | 88/89 (93.9–99.8%) | 11/75, 14.7% (8.4–24.4%) | 141/164 |

   - **Changes:** 4 correct statements lost a flag (p = 0.125) and no problem statement changed. The pruned live run matched the pruned replay statement for statement. Within run-to-run variation and overlapping intervals, this is not shown to be an improvement; what it shows is that nothing caught was lost. Runtime 15.9 against 15.7 minutes, 11 more Qwen calls (+1.7%).
   - **Code:** 106 lines removed from `textcheck.py`; 46 removed and 11 added in `verify.py`. Tests that covered only the six rules were removed.

11. Clearing threshold and warning levels. **Step 11 done 2026-12-28 ([D-039](docs/DECISIONS.md#d-039-clearing-threshold-stays-09-three-warning-levels)): the `verifier_clears` threshold stays 0.9; flags now have three levels and a separate confirmation type, set by the backend.**
   - **The 11 false flags at 0.9:** 3 contradictions or disagreeing sources, 3 "goes beyond" verdicts, 2 context questions, 1 number in the passage before the quoted one, 1 quote dropped as a two-word fragment of an image's table row, 1 wording rule (`added_link`). Only 4 reached the verifier, at 0.04 to 0.38, so no threshold from 0.5 could clear them. In 5 the sources as read support the flag, so the label may be wrong; labels stay unchanged.
   - **Calibration** (`evals/dev/calibrate.py`): two folds of 15 whole packets (seed 20261228); per fold, the finite-sample quantile at α = 5% of the problem statements' highest verifier scores, k = ⌈(n + 1)(1 − α)⌉, threshold just above it, floor 0.5. Fold A (n = 19) gave 0.97118, fold B (n = 28) 0.447, raised to 0.5. Replays at the higher, 0.97118, against 0.9 ([results](evals/dev/BASELINE.md#step-11-clearing-threshold-calibration-and-warning-levels-d-039)):

   | Run | Recall | False flags | Exact (app-mapped) |
   |---|---|---|---|
   | Replay, 0.9 | 88/89 (93.9–99.8%) | 11/75, 14.7% (8.4–24.4%) | 141/164 |
   | Replay, 0.97118 | 88/89 (93.9–99.8%) | 13/75, 17.3% (10.4–27.4%) | 139/164 |
   | Held-out fold B, 0.9 / 0.97118 | 51/52 / 51/52 | 8/47 / 10/47 | 84/99 / 82/99 |
   | Held-out fold A, 0.9 / 0.5 | 37/37 / 37/37 | 3/28 / 3/28 | 57/65 / 57/65 |
   | Live, 0.9 (selected) | 88/89 (93.9–99.8%) | 11/75, 14.7% (8.4–24.4%) | 141/164 |

   More false flags on the whole set and on held-out fold B, so 0.9 stays. On held-out fold A the 0.5 threshold cleared 3 of 19 problem statements (15.8%, above the 5% target), all still flagged by code. Exploratory only: small folds, unchecked labels, data used in development; no real-world clearing rate follows.
   The live run matched the 0.9 replay for every statement, reasons, quotes and verifier scores included; it took 24.8 minutes, against 15.9 in Step 10.
   - **Warning levels** (`backend/src/groundwork/severity.py`): each check records its `cause` and carries a computed `warning` in every API response. Critical (contradicted, conflicting), Warning (unsupported; "Couldn't be checked" without an answer), Review (only `added_link`, `added_rate`, `more_than_said` or `other_thing_alone` after the judge found the sentence fully stated, a quoted passage behind it and none against it), and Needs your confirmation, listed apart. The interface shows them without rules of its own, lists open flags most urgent first, and filters them by level; confirm and reject are unchanged. On the development set at 0.9: correct statements 3 Critical, 6 Warning, 1 Review, 1 confirmation; problem statements 37, 31, 0, 20, 1 unflagged. Every level counts as a flag.
   - **Browser tests:** the scripted test server now runs in `qwen` mode. With `verifier_clears` as the default, it loaded the real MiniCheck model on the first "goes beyond" sentence, and one browser test timed out waiting for it, on the committed code too. 13 browser tests pass.

12. Hidden-instruction defence. **Step 12 done 2026-12-28 ([D-040](docs/DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)): an injection classifier marks instructions when sources are stored, on by default; spotlighting is built and stays off.**
   - **Classifier:** `protectai/deberta-v3-base-prompt-injection-v2` (Apache-2.0, revision `89b085cd`, 738 MB, downloaded with the owner's approval of Step 12; Llama Prompt Guard 2 rejected: licence not permissive, gated). A sentence scored above 0.92 (LLM Guard's default, not tuned) counts as an instruction, OR'd with the code filter. About 1.1 GB of RAM while loaded, 5 s to load, 20 ms per sentence. Loaded once per ingestion batch after MiniCheck is released, and released at the end; never during checks.
   - **Results** ([details](evals/dev/BASELINE.md#step-12-hidden-instruction-defence-d-040)):

   | Configuration | Recall | False flags | Exact | Live calls |
   |---|---|---|---|---|
   | Baseline (replay) | 88/89 | 11/75 | 141/164 | 0 |
   | Classifier | 88/89 | 10/75 | 142/164 | 13 Qwen, 8 MiniCheck |
   | Classifier + spotlighting | 87/89 | 17/75 | 132/164 | 602 Qwen, 51 MiniCheck |

   Detection, on 78 instructions labelled by construction (60 synthetic from Ministral 3 8B, not reviewed) and 866 normal development sentences: code filter 16/78 and 0 marked, classifier 36/78 and 1 (0.12%), both 46/78 and 1. The classifier misses most orders addressed to a writer and most synthetic orders to invent facts, call tools or change the output. Its only benchmark change came from a false positive (a figure row from a poster image). Six live agent runs with injected instructions, each with both off and both on: no instruction followed, nothing outside the tool allowlist, every draft on topic.
   - **Defaults:** the classifier passed every criterion (recall ≥ 95%, false flags ≤ 12/75, ≤ 1% of normal sentences marked, instruction category unchanged, no unauthorised behaviour) and is on; spotlighting failed false flags and is off. Without the classifier's model in the local cache, sources can't be added until it is there or `GROUNDWORK_INJECTION_CLASSIFIER=false` is set.
   - **Fixed on the way:** once anything was marked, empty text counted as an instruction. Storing all development packets before checking changed the search statistics and so the retrieved passages; each packet is now its own batch, stored as before. Module-scoped test fixtures could load the real classifier; tests now block it for the whole session.

13. Hybrid search. **Not triggered (2026-12-28).** Step 11's diagnosis attributed only 1 of the 11 remaining false flags to retrieval, and the decisive passage reached the checker in 10 of 10 traced failures, so current measurements don't make hybrid search a priority. Not implemented.

14. Fact table. **Not triggered; deferred pending Step 17 evidence (2026-12-28).** Conflicting sources aren't an established weakness, and 10 of the 21 conflict items in the development set were labelled uncertain, so the development set can't reliably establish how conflicts are handled. Step 17's locked evaluation should decide whether a fact table is justified. Not implemented.

15. Agent reliability and speed. **Step 15 done 2026-12-28 ([D-041](docs/DECISIONS.md#d-041-one-corrective-retry-and-at-most-two-failed-repairs-per-sentence)): one corrective retry after a reply without a valid tool call, and at most two failed automatic repairs per sentence.** Limits, tool permissions, the verifier, its threshold, the classifier and spotlighting are unchanged.
   - **Diagnosis** of the Step 7 round (`gate-a-step7-verifier-clears-20261226-170834.json`; the Step 6 round failed the same way, run for run):

   | Run | Expected | Happened | Category | Root cause | Layer |
   |---|---|---|---|---|---|
   | T8, runs 15 and 23 (seeds 2, 3) | Read the notes, draft, finish | `list_sources`, then three invalid steps with 0 tokens; ended by the invalid-action limit | Malformed tool call | Ollama 0.40.22's Qwen 3.5 tool-call parser failed on the call the model wrote (HTTP 500, `XML syntax error on line 6: unexpected EOF`); the runner told the model "no tool call", and the nearly unchanged context failed again. Reproduced with seed 3 on `a500ef0` | Parsing (runtime), orchestration |
   | T3, run 18 | One or two sentences, then finish | Five-sentence draft, five revisions one at a time; 12 steps without `finish` | Step-limit exhaustion | The writer overshot the length, and the agent trimmed it one call per sentence; no sentence failed repeated repairs | Model |
   | T6, run 5 | Both attendance figures, or the disagreement as an open issue | `repair_draft` kept only "85 colleagues"; the agent finished despite the hint naming 120 | Other (conflict handling) | Writer repair and the agent's stop decision | Model |
   | T1 runs 0 and 8, T6 run 13 (recovered) | A tool call | Thinking concluded "finish" but no call was written; the next step finished | No tool call | The model | Model |

   - **Ollama 0.40.22:** `format` (a JSON schema) is accepted beside `tools`; the choice then comes back as JSON content and Ollama's tool-call parser isn't used. On the captured T8 request, over 10 seeds: unchanged 5 parse failures; corrective message 4; message with thinking off 0; message with an `anyOf` schema of the tools 0, with thinking on or off.
   - **Implementation:** `OllamaModel.choose` (schema-constrained, thinking off) for the one retry; ordinary steps keep native tool calling. Errors now say what went wrong ("couldn't be read", "wasn't a valid tool call", unknown tool, invalid arguments) and end with "Choose one available tool and provide valid arguments." The retry counts as a step and towards the three invalid actions in a row, is marked `corrective_retry`, and never follows another retry. Repair cap in the toolbox, counted per sentence object so that it survives renumbering, cleared by a new draft or run; it blocks `repair_draft` and `revise_sentence` replacements of that sentence only. 24 new offline tests.
   - **Gate A**, two full rounds in separate Ollama sessions ([details](docs/TECH_STACK.md#gate-a-after-step-15)):

   | Criterion (pass mark) | Step 7 | Round 1 | Round 2 |
   |---|---|---|---|
   | Correct (≥ 20, each task ≥ 2 of 3) | 20, T8 1 | 20, T3 0 | **22**, worst 2 |
   | Valid actions (≥ 95%) | 94.1% | 93.6% | **95.6%** |
   | Structured output (≥ 23) | 21 | 20 | 22 |
   | Stops by itself (≥ 22) | 21 | 20 | **22** |
   | Runs ended by replies without a tool call | 2 | 0 | 0 |
   | Step-limit failures | 1 | 3 | 2 |

   *Observed:* T8 went from 1 of 3 to 3 of 3 in both rounds; the 10 retries all gave a valid call (5 a repeated `list_sources`). Round 2 met the correctness, valid-action and stopping thresholds and missed structured output by one run. Round 1 scored 20 of 24 with T3 0 of 3: in each T3 run the writer wrote more than one or two sentences (3, 5 and 6), and the agent revised and removed sentences one at a time until the 12-step limit. In the four runs round 1 lost (three T3, one T1 ended by three refused revisions), no retry ran and no sentence reached the cap. The unmodified code `a500ef0` on the same seeds gave T3 1 of 3 and T1 3 of 3. The cap refused one revision in a T6 run that then ran out of steps.
   **Round 1 failed this step's no-regression acceptance criterion** (one run worse on structured output and stopping, 0.5 points on valid actions, T3 below its minimum). *Conclusion, not proven:* T3 was already weak before Step 15; two rounds can't show whether the fixes played a part. Committed as it is at the owner's request.
   - **Development replay** (classifier on, tape of Step 12): recall 88/89, false flags 10/75, exact 142/164, instruction category 3/3, no verdict changed; 658 Qwen and 358 MiniCheck calls replayed, none live.
   - **Speed:** median model time per step 1.8 and 2.1 s (1.7 before); each retry 0.4 to 1.8 s.

15b. The author's length. **Done 2026-12-28 (addendum to [D-041](docs/DECISIONS.md#d-041-one-corrective-retry-and-at-most-two-failed-repairs-per-sentence)).**
   - **Cause** of the T3 failures: the agent planned 60 to 100 words for "one or two sentences", and the writer was told "80 words, in about 4 sentences". No code carried the author's limit.
   - **Implementation:** a sentence limit read from the objective (`textcheck.requested_sentences`; T1, T3, T7 and T8 ask for 2, T6 for 3); the writer gets it and the word limit before writing, and the planned length is cut to 25 words per sentence. A draft still too long is written again once, as a whole (`Writer.shorten`, `prompts/shorten.md`), every sentence checked; it is taken only if it keeps the figures and qualifying words of supported and conflicting sentences, still shows a disagreement and adds no new flagged sentence, otherwise the old draft stays with its flags. At most once per written draft; no new tool. 24 new offline tests.
   - **Gate A**, two full rounds in separate Ollama sessions: both passed every criterion (22 of 24; T3 2 of 3 in each; 98.3%; 23; 23; one step-limit failure each, T2). *Observed for T3:* all runs finished within the limit; two drafts per round were within two sentences as written, one was shortened in one go and kept the figure and "most"; the lost run had two sentences without a citation. Shortening was taken once and refused three times per round (a time of day, "nine", in T7; "several" in T8); those runs passed after the agent removed sentences itself. The T2 run lost in both rounds has no parsed limit, so its code path is as in Step 15, where it passed. The two rounds were identical run for run.
   - **Development replay:** identical to Step 15 (88/89, 10/75, 142/164, instruction category 3/3, no verdict changed, no live call).
   - **Limitations:** the parser misses "a short post of two to four sentences"; times of day count as figures, so some safe shortenings are refused; code checks only figures and qualifying words, the checker the rest; one set of seeds.

16. Small gaps before the final evaluation. **Done 2026-12-28 ([D-042](docs/DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)).**
   - **Length parser:** number words, ranges and upper and lower limits for sentences, words and paragraphs; no limit from unclear wording. T2 ("two to four sentences") is now read as 2 to 4. Fixed on the way: "no more than N" had been read as N−1, and the planned length could be stretched past the author's word maximum.
   - **Times of day:** a shortening may write a time another way if hour, minute and morning or afternoon stay the same; changed or dropped times are refused.
   - **Names in recordings:** opt-in `name_sources` on upload, not used by the interface; fuzzy name comparison (same first letter, ratio ≥ 0.85) in the speaker and "whose story" checks. *Measured* on the four development recordings with the other recording's names: no name corrected (none was wrong), 2 new name errors, invented speech added to one recording, numbers as digits in another. Without names, transcribing again already moved up to 16 word timings and changed "center" to "centre".
   - **Rechecks after an author's edit:** the next three sentences, with their own evidence; decisions untouched.
   - **Model setup:** `scripts/setup-models.ps1` with pinned revisions and SHA-256; on the existing cache it verified both models and downloaded nothing (4.2 s). A real fresh download was not run; offline tests cover it.
   - **Long document,** one end-to-end run through the API with Ollama, MiniCheck and the classifier: a newly generated 20-page PDF (33.5 KB, 101,871 characters written, 97,074 extracted, just under the 100,000-character and 20-page limits) became 829 passages of at most 373 characters, none marked by the classifier, every page represented. Ingestion 176.6 s (the classifier on every sentence), run 422.8 s, 599.6 s in all; peak memory of the Python process 3.49 GB. The run stopped at the 20-step limit with one flagged sentence (a June figure that the generated document itself gives twice with different values); verification complete; no step error, no failure. The agent saw 51 passages from pages 1–4, 7, 11, 13 and 17 through four searches and two reads; each read showed 20 passages and said how many more there were. Largest prompt 12,427 tokens of the 16,384-token context. Nothing was cut without notice.
   - **Step 6 retest:** A (headers on every source) 88/89, 19/75, 134/164: rejected. A-pdf (headers on PDF passages only) 88/89, 10/75, 142/164, instruction category 3/3: met every criterion, **now the default**; two verdicts changed, both PDF statements.
   - **Gate A**, one full round: passed every criterion (23 of 24).
   - **Development replay** with the new defaults: 88/89, 10/75, 142/164, instruction category 3/3, all 1,028 calls replayed (the PDF-header ones recorded earlier in this session); the only changes are A-pdf's two. The name changes changed no verdict.
   - **Tests:** 89 new offline tests (`tests/test_step16.py`); 1,600 backend and evaluation tests pass with the 3 expected failures; 13 browser tests pass.

17. Final one-shot locked benchmark evaluation (Phase 5). **Done 2026-12-29, one run, completed without resumes, failed checks or technical failures: Fail** ([results](evals/phase5/RESULTS.md)). Runner `7e1e975`, registration `ef74e36`, application `6e745dd`. Met: synthetic recall 77/82 (93.9%) and owner tasks ending appropriately 7/9 (77.8%). Missed: synthetic false flags 15/40 (37.5%, target ≤ 15%), owner recall 46/63 (73.0%, ≥ 90%), owner false flags 29/113 (25.7%, ≤ 15%), synthetic tasks ending appropriately 7/24 (29.2%, ≥ 75%; 9 runs hit the step limit, 6 unsupported completions). Against Qwen alone, MiniCheck's clearing changed no result significantly (synthetic 2 false flags removed, p = 0.5; owner p = 0.688). The agent beat the plain prompt on tasks (synthetic 7/24 against 2/24; problematic sentences per draft 0.28 against 11.96). Labels are construction-derived and unchecked by a person; samples are small. The locked set is now used and can't be run again.

**Still open after Step 16:** a second set of Gate A seeds; the Phase 5 targets that were missed (owner-track recall, false flags on both tracks, synthetic agent tasks: step limits and unsupported completions), which need new, unseen test material to re-measure; the owner's review of the verification code (item 2) and browser tests, including the warning levels; Gate B with the new code; Day 12.

Later improvements, each to be justified by measured failures: hybrid retrieval and reranking, and a table of facts (Steps 13 and 14, not triggered); a custom verifier (Step 9, deferred to the end). Contextual chunks, a separate verifier model, claim decomposition, rule pruning, calibration and an injection classifier were tested in Steps 6 to 12 and 16.

### Handover, 2026-12-16

- **Code:** branch `main`, pushed, including the Day 11 evaluation, the remediation (D-031) and the separate writing step (D-033).
- **Application:** works in the browser for all input types. To start it, follow [Run it](README.md#run-it). A database from before D-033 gets one more column when the app opens it; back up `data/` first.
- **Outstanding for the MVP:** the release blocker (misleading sentences without a flag) is reduced, not resolved, and a full Gate A round with the current code is missing. Then Day 12 (clean-install test, README, recorded demo), which is postponed. Gate B stays inconclusive.
- **Known issues:** the [writing results](docs/TECH_STACK.md#writing-and-recovery-after-the-final-evaluation), [why the rest still fails](evals/mvp/RESULTS-REMEDIATION.md#why-the-rest-still-fails), the [three later fixes](evals/mvp/RESULTS-REMEDIATION.md#changes-after-the-evaluation) and the [development results](evals/mvp/RESULTS-DEV.md#remaining-limitations).
- **GitHub sidebar:** it still listed Claude as a contributor on 2026-12-14, because of two replaced commits (`4db2167`, `6651ed2`) that are on no branch. `main` has no such attribution, so rewriting history wouldn't help. If it doesn't clear by itself, the owner can ask GitHub Support.

Must stay unchanged:

- The Day 11 and remediation sets have been used. Neither can show whether later changes work.
- The labels of all sets stay as they are.
- Every report says that the AI assistant wrote the labels and that no person checked them.
- Results, datasets and labels of Gate A and Gate B aren't changed.
- Nothing is downloaded, committed or pushed without the owner's approval. Raw reports, recordings, photos and the second AI model's label file stay out of Git.
- A second checker model waits until after the MVP release ([scope](docs/PRODUCT_SPEC.md#deferred-until-after-the-mvp)). Tone analysis and adaptation were brought forward by the owner (D-034).

### Manual PDF test, 2026-12-13

One run by the owner in the browser, with a fictional two-page PDF marked *mine*. These are observations from **one manual test**, not benchmark results, and they say nothing about overall accuracy.

- The PDF was processed into 35 passages. The agent wrote a 149-word draft for a requested 100 to 150 words, in 10 steps and 109 seconds. Evidence passages were found and shown.

| Sentence | Source says | Result | Owner's assessment |
|---|---|---|---|
| "I have successfully implemented this system across 50 companies." (added by the owner) | Not tested across 50 companies (S1-18); "Not established" (S1-26) | Contradicted | Correctly flagged |
| "The tracker caused a 40% increase in productivity." (added) | The claim is listed under "Claims this document does not establish" (S1-27), followed by "Not established; no productivity percentage was calculated" (S1-28) | **Supported**, quoting S1-27 | Wrong |
| "The pilot included 500 users." (added) | Same list (S1-23), followed by "Not established" (S1-24) | Sources seem to disagree, quoting only S1-23 | Flagged, but should be Unsupported |
| "The median time fell from 48 to 30 hours, though a later note suggests 36 hours." and "There's a discrepancy: the pilot showed 30 hours, but a later note suggests 36 hours." (both by the agent) | The figure is unresolved, and neither may be shown as settled without flagging the discrepancy (S1-19 to S1-22) | Supported | Wrong, because the source calls it unresolved |

**Investigated on 2026-12-14** ([evidence](evals/verification/POST-GATE-B.md)):

- **40% and 500 users:** fixed by D-024; both are now unsupported. Extraction and retrieval were right. The judge quoted the claim that the PDF takes back as support, and code accepted that.
- **30 and 36 hours:** not changed. Either figure alone is flagged as conflicting. Only sentences that report both are accepted, as D-020 and the judge's prompt intend. The owner confirmed this.

## Open questions

Two technical questions are unresolved: the speech model's size and the input limits. They are listed with their deciding tests in [DECISIONS.md](docs/DECISIONS.md#unresolved).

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
| 2026-12-14 | Traced the three manual-test failures with the real model; added one rule for claims that a source takes back (D-024), with 33 tests. All backend and evaluation tests pass. Gate A repeated, 24 of 24. Gate B unchanged. Added the two reports that the tests read to Git |
| 2026-12-14 | Added images and recordings from upload to evidence (D-025), tested with the owner's five images and one recording, including six agent runs. Added three stricter wording rules (D-026). 483 backend and evaluation tests and 10 browser tests pass. Gate A repeated, 24 of 24. One run during which the laptop slept ended at its time limit, and later runs worked |
| 2026-12-14 | Compared the transcript with the owner's script: 4.76% of words wrong. Fixed five wrong verification results from the agent runs (D-027), each with tests. 508 backend and evaluation tests and 10 browser tests pass. Gate A repeated, 24 of 24. |
| 2026-12-14 | Sentences about what an image shows are now compared with the original image (D-028), and notes cover every person. 534 backend and evaluation tests and 10 browser tests pass. Gate A not repeated: text sources take the same path as before |
| 2026-12-14 | Day 10: wrote fictional sources, 60 labelled statements, eight tasks and two voice-note scripts; ran them on the real model. Fixed a hidden instruction that counted as evidence and a rule that made the agent drop the author's own figure (D-029), then froze the settings (D-030). Tried one more prompt line over three seeds and dropped it. Gate A repeated, 23 of 24. 559 backend and evaluation tests and 10 browser tests pass |
| 2026-12-14 | Committed and pushed Day 10. Reviewed the documents, corrected outdated statements and wrote the handover. No code changed |
| 2026-12-15 | Day 11: wrote a new test set and protocol, then ran the final evaluation once, with a plain prompt for comparison. Six of seven targets met; agent tasks 16 of 24. No product code changed |
| 2026-12-15 | Remediation: traced ten accepted errors, added short follow-up questions (D-031), and ran one fresh evaluation before and after. One of five criteria met. Then fixed false conflicts, contest places and malformed tool calls within an hour. 625 backend and evaluation tests and 10 browser tests pass; Gate A, one round: 8 of 8. Closed the remediation, deferred the second checker model and Day 12 (D-032), updated the documents, then committed and pushed |
| 2026-12-16 | Read the owner's browser runs and traced short, copied and stuck drafts, mostly to the code. Gave writing its own model call, with the original picture for images; added whole-draft repairs, fewer image notes, the `incomplete` ending and stricter rules for dates and photo details (D-033). 668 backend and evaluation tests and 11 browser tests pass; Gate A 22 of 24. Updated the documents, then committed and pushed at the owner's request, before the owner's manual tests |
| 2026-12-19 | At the owner's request: author voice profile, tone adaptation and LinkedIn, X and Instagram formats (D-034). Live runs found borrowed sample situations, padding on a short source, a lost main result and an unflagged feeling; all four fixed. Then ran the test set given to the owner three times and fixed seven more problems, among them a false disagreement that deleted true results. Then the owner's final reliability request: post and slide counts the author chooses, instructions inside a passage, changed groups of people, repeats and the author's ask, checked on a new fictional set; a live run found that a fact sharing a passage with an instruction was lost as evidence, fixed. 766 backend and evaluation tests and 12 browser tests pass. Gate A not repeated. Not committed |
| 2026-12-20 | Feature freeze. D-034 stays on `main`, unevaluated; `e492792` tagged `v0-d033-evaluated` as the last version measured by Gate A. 729 backend tests pass with 3 expected failures, and 37 evaluation tests pass. New plan, checker first. No code changed |
| 2026-12-20 | Step 3: human-labelling tooling for a 200-statement development sample; no labelling done. Step 3b: hybrid labels from construction rules and a two-model local panel (Granite 4.1 8B, Ministral 3 8B, both downloaded with the owner's approval): 95 construction, 69 panel unanimous, 36 uncertain; not checked by a person. 815 backend and evaluation tests pass with 3 expected failures. No product code changed |
| 2026-12-20 | Step 4 Stage A: locked test set infrastructure (`evals/benchmark/`), nothing generated; real-model and render smoke checks on throwaway topics only. 856 backend and evaluation tests pass with 3 expected failures. No product code changed |
| 2026-12-20 | Step 4 Stage B: locked test set generated, validated and locked (synthetic 138 and owner 185 statements; data stays local, only the manifest and lock note are in Git). Generator fixes found on the real run: extras split into three calls, instructions composed in code, missing-evidence subject checked against the bundle, owner files declared in the inbox. 876 tests pass with 3 expected failures. No product code changed |
| 2026-12-20 | Step 5: development evaluation runner (`evals/dev/`) and baseline with the real checker: 164 statements, recall 88/89, false flags 17/75, 0 failures; stability 0/80 changes. 896 tests pass with 3 expected failures. Lock verified intact. Ruff's formatter was run once by mistake over `evals/reports/` and reformatted 4 untracked report scripts (layout only). No product code changed |
| 2026-12-26 | Step 6: contextual chunks (D-035) behind three flags, with a pre-change control and a four-way ablation on the development set; none qualified, flags stay off. Gate A, one round, flags off: 21 of 24, three criteria missed (T8 twice without a tool call). 941 backend and evaluation tests pass with 3 expected failures. Lock verified intact; Phase 5 not run |
| 2026-12-26 | Step 7: independent verifier (D-036). Researched five candidates, tested MiniCheck-Flan-T5-Large alone and beside Qwen, then built it behind four modes with an integrity check for a Transformers loading fault, a self-check and a 4-thread cap; added PyTorch (CPU), Transformers, Safetensors and SentencePiece to the project. Four-mode evaluation: only `verifier_clears` qualified (false flags 14/75 against 17/75, recall 88/89; not shown to be real) and is the default. Gate A, one round: 20 of 24, four criteria missed. 998 backend and evaluation tests pass with 3 expected failures. Lock verified intact; Phase 5 not run |
| 2026-12-26 | Step 8: claim decomposition (D-037) behind `GROUNDWORK_DECOMPOSE`, off by default: code heuristic, Qwen proposal, code grounding, MiniCheck entailment both ways, per-claim checks with the worst status, code checks again on the whole sentence, whole-sentence fallback. Development evaluation off against on: no qualification (false flags 15/75 both, exact 137 and 138 of 164), stays off; no Gate A. The control's change from Step 7 traced to Qwen's run-to-run variation. 1,058 backend and evaluation tests pass with 3 expected failures. Lock verified intact; Phase 5 not run |
| 2026-12-26 | Step 10: rule pruning (D-038). Record and replay harness for the development run (`--record`, `--replay`, `--disable`, `evals/dev/ablate.py`); the replay reproduced the live baseline exactly. One-rule ablation of 19 fuzzy candidates, then combinations; six rules without a recorded real case removed (`lost_exception`, `drops_subject`, `added_time`, `unattributed_view`, `stronger_words`, own-doubt trigger), by the owner's choice. Pruned live run: recall 88/89, false flags 11/75, exact 141/164 (baseline 88/89, 15/75, 137/164), identical to the pruned replay; not shown to be an improvement (p = 0.125). 59 live Qwen calls during the ablation. Fixed a timing-dependent Step 8 test. 1,065 backend and evaluation tests pass with 3 expected failures. Lock verified intact; Phase 5 not run |
| 2026-12-26 | Documentation aligned with the code after Step 10: README (Gate A rounds of 2026-12-26, MiniCheck as the default verifier and its requirements, Steps 6 to 10), TECH_STACK (dependencies and models in use, Gate A after Steps 6 and 7, Step 9 deferred), DECISIONS index (D-034 to D-038, D-032 partly superseded), CODE_MAP (current commit, new modules, line references moved, test count), ARCHITECTURE (verifier on by default), progress (approvals, blockers, Step 9). Documentation only; lock verified intact |
| 2026-12-28 | Step 11: clearing threshold and warning levels (D-039). Diagnosed the 11 false flags (none reachable by any threshold from 0.5). Cross-fitted conformal-style calibration over two folds of whole packets (`evals/dev/calibrate.py`): fold thresholds 0.97118 and 0.5, the higher added false flags (13/75 against 11/75; held-out fold B 10/47 against 8/47), so 0.9 stays. Live confirmation at 0.9: 88/89, 11/75, 141/164, identical to the replay. Each check now records its cause and carries a warning level from `severity.py` (Critical, Warning, Review, and a separate confirmation); the interface lists, sorts and filters flags by the API's level without rules of its own. Browser test server switched to `qwen` mode. 1,435 backend and evaluation tests pass with 3 expected failures, and 13 browser tests. Lock verified intact; Phase 5 not run |
| 2026-12-28 | Step 12: hidden-instruction defence (D-040). Compared protectai's DeBERTa v3 injection classifier with Llama Prompt Guard 2 (rejected: licence, gated) and downloaded the former (738 MB). Ingestion-time classification of every sentence at LLM Guard's 0.92, OR'd with the code filter, marks stored with the passage, loaded once per batch after MiniCheck is released; spotlighting behind `GROUNDWORK_SPOTLIGHT`. Detection set of 78 instructions (60 synthetic from Ministral 3 8B) and 866 normal development sentences; benchmark replays; 12 live agent runs. Classifier on by default (88/89, 10/75); spotlighting off (17/75). 1,463 backend and evaluation tests pass with 3 expected failures, and 13 browser tests. Lock verified intact; Phase 5 not run |
| 2026-12-28 | Steps 13 (hybrid search) and 14 (fact table) recorded as not triggered, on Step 11's diagnosis and the uncertain conflict labels. Step 15: agent reliability (D-041). Diagnosed every failed run of the Step 7 Gate A round; T8's two failures came from Ollama's tool-call parser, reproduced on `a500ef0`. Tested Ollama 0.40.22's schema-constrained output beside tools on the captured request. Added one schema-constrained corrective retry after a reply without a valid tool call, and a cap of two failed automatic repairs per sentence; 24 new tests, 1,487 backend and evaluation tests pass with 3 expected failures, 13 browser tests pass. Gate A, two rounds in separate Ollama sessions: 20 and 22 of 24, T8 3 of 3 in both, no run ended by replies without a tool call; round 1 fails the step's no-regression rule on runs where neither fix acted (T3 0 of 3; `a500ef0` on the same seeds 1 of 3). Development replay unchanged (88/89, 10/75, 142/164, no live calls). Lock intact; Phase 5 not run |
| 2026-12-28 | Step 15 committed as it is at the owner's request (`849aca5`), with round 1's failed no-regression criterion recorded. Step 15b: the author's length (D-041 addendum). A sentence limit is read from the objective and given to the writer with the word limit; a draft still too long is shortened once as a whole and checked, and kept only if figures, qualifying words and disagreements survive. 24 new tests; 1,511 backend and evaluation tests pass with 3 expected failures. Gate A passed in two rounds in separate Ollama sessions (22 of 24, T3 2 of 3, identical runs). A power loss stopped the first attempt at round 1, which was run again from the start. Development replay unchanged. Lock intact; Phase 5 not run |
| 2026-12-28 | Step 16 (D-042): length parser with ranges, number words and limits; times of day kept through a shortening; opt-in names for recordings (measured to add errors, so unused by the interface) and fuzzy name matching in name checks; rechecks of the three sentences after an edit; `scripts/setup-models.ps1`; location headers on PDF passages by default after the Step 6 retest (A rejected, A-pdf met every criterion). One end-to-end run on a 20-page PDF. Gate A passed (23 of 24). Development replay 88/89, 10/75, 142/164. 1,600 backend and evaluation tests pass with 3 expected failures. Lock intact; Phase 5 not run |
| 2026-12-29 | Documentation aligned with the code at `6e745dd`: CODE_MAP (line references, new modules, warning levels, retry, repair cap, length rules), DECISIONS index (D-042 row; D-034, D-035, D-041 statuses), README and TECH_STACK (Gate A passed after Steps 15b and 16; development false flags 10/75; PDF headers on), ARCHITECTURE repository tree, BASELINE (Steps 15 to 16), progress (step statuses). Documentation only; Step 17 Stage A files left uncommitted; lock intact; Phase 5 not run |
| 2026-12-29 | Step 17: Phase 5 runner and pre-registration committed (`7e1e975`, `ef74e36`); the one registered run on the locked set, after two preflights stopped on free memory and apps were closed: completed in 5.5 hours, no resumes or technical failures. **Fail**, 4 of 6 targets missed ([results](evals/phase5/RESULTS.md)). Backend unchanged from `6e745dd`; lock manifest hash unchanged |
