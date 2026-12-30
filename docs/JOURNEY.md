# Journey

How Contigence was built, from the first commit on 2026-12-13 to the v1 release on 2026-12-30: every phase, every evaluation run, and what changed because of each. Contigence was called Groundwork until 2026-12-30, so earlier records use that name.

Decisions are numbered D-001 to D-050 and described in full in [DECISIONS.md](DECISIONS.md); this document tells the story around them. Raw evaluation reports named here are in `evals/reports/`. Most of them stay on the owner's computer and are not in Git, so their names are given as plain text. Reports and result files in Git are linked.

## At a glance

| Date | Phase | Commits | Decisions | Main result |
|---|---|---|---|---|
| 2026-12-13 | [Planning](#1-planning) | `63b2368` | D-001 to D-017 | Scope, design, model shortlist, Gate A defined |
| 2026-12-13 to 12-14 | [MVP build, Days 1 to 9](#2-mvp-build-days-1-to-9) | `fda98ea` to `3072324` | D-018 to D-028 | Agent, checker, all input types, interface; Gate A passed, Gate B inconclusive, Gate C passed |
| 2026-12-14 to 12-15 | [Development and final evaluation](#3-development-and-final-evaluation-days-10-and-11) | `bd72e1b` to `68315b4` | D-029 to D-032 | 6 of 7 final targets met; remediation reduced unflagged problems from 11 to 3 |
| 2026-12-16 to 12-19 | [A separate writer, voice and platforms](#4-a-separate-writer-voice-and-platforms) | `e492792` to `dde93d1` | D-033, D-034 | Fuller posts; LinkedIn, X and Instagram; voice profiles |
| 2026-12-20 | [Feature freeze and evaluation infrastructure](#5-feature-freeze-and-evaluation-infrastructure) | `39f2294` to `233053a` | none | Development labels, a locked test set, a one-command baseline |
| 2026-12-26 to 12-28 | [Checker and agent improvements, Steps 6 to 16](#6-checker-and-agent-improvements-steps-6-to-16) | `3d8e4b6` to `59085fe` | D-035 to D-042 | Independent verifier, warning levels, injection classifier, agent retries; Gate A passing again |
| 2026-12-29 | [Phase 5: the pre-registered evaluation](#7-phase-5-the-pre-registered-evaluation) | `7e1e975` to `1ac247b` | none | One locked run: Fail, 4 of 6 targets missed; tag `v0.1-evaluated` |
| 2026-12-29 | [Post-evaluation fixes and Step 23](#8-post-evaluation-fixes-and-step-23) | `27c5e96`, `81fa759` | D-043, D-044 | Main false-flag cause fixed; personal settings isolated |
| 2026-12-30 | [The Contigence interface](#9-the-contigence-interface) | `4c2ea9e`, `8abedae` | D-045 | New interface and name |
| 2026-12-30 | [Manual tests and v1](#10-manual-tests-r1-to-r7-and-v1) | `6a63c55` to `efcd909` | D-046 to D-050 | 19 issues: 13 fixed, 6 partly; median draft 216 s |
| 2026-12-30 | [Release](#11-release) | this documentation | none | `v1.0.0` |

## 1. Planning

**2026-12-13, commit `63b2368`.** Three short phases came before any code.

- **Phase 1:** the empty repository was cloned and the development tools set up ([CLAUDE_CODE_SETUP.md](CLAUDE_CODE_SETUP.md)).
- **Phase 2:** the product specification, architecture, roadmap, constraints, MIT licence and `.gitignore` were written. The owner accepted D-001 to D-010: evidence-grounded content from the author's own sources, a genuine autonomous agent, one agent, Python and React, local models only, 12 days, four input types and no video, a clean code base. D-011 to D-015 followed after review: SQLite in one process, whole-sentence verification, final verification in code, no login, and LinkedIn first.
- **Phase 3:** the laptop was measured (8 GB GPU, 16 GB RAM), three models were shortlisted from their published scores, and the **Gate A** benchmark was defined. It has eight agent tasks, three runs each, and eight criteria that must all pass ([TECH_STACK.md](TECH_STACK.md#gate-a-benchmark)). A hand-written loop was proposed instead of a framework (D-016).

The plan set three gates: **A**, can a local model drive the agent; **B**, does verification catch problems; **C**, can the owner complete the workflow in the browser.

## 2. MVP build, Days 1 to 9

**2026-12-13 to 2026-12-14, commits `fda98ea`, `cf16713`, `6784be3`, `3072324`.** The schedule is in [progress.md](../progress.md#mvp-schedule).

**Day 1: the agent and Gate A.** Ollama 0.40.22 and `qwen3.5:4b` were installed, and the loop, tools, limits, records and tests were built. Gate A passed on its first full round: 23 of 24, 145 of 145 valid actions. It was repeated four times that day as storage, verification and agent revision were added: 24 of 24 each time. Qwen3.5 4B with built-in tool calling was accepted (D-017).

**Days 3 to 5: ingestion, drafting and verification.** Text, PDF and DOCX ingestion, keyword search with SQLite FTS5, drafting and the first checker were built. The judge is the same model with thinking off, checked by code; sources that disagree get their own status (D-018). Checks happen on every save (D-019), and author decisions are kept apart from checks (D-020). On 32 development statements the checker flagged 18 of 18 problems and, after two fixes, 0 of 14 correct sentences.

**Day 6: Gate B.** 114 labelled statements were written, then the unchanged verifier ran once.

| Round | Change before it | Problems caught | Correct statements flagged | Verdict |
|---|---|---|---|---|
| [Gate B 1](../evals/verification/gate_b/RESULTS.md) | none | 63 of 84 (75%); misleading paraphrases 6 of 18 | 2 of 30 | Fail |
| [Gate B 2](../evals/verification/gate_b/RESULTS-2.md) | The judge compares first, then gives one verdict (D-021) | 82 of 84 (98%) | 13 of 30 (43%) | Fail |
| [Gate B 3](../evals/verification/gate_b/RESULTS-3.md) | A second look before a flag (D-022) | 75 of 78 (96%) | 14 of 96 (15%) | Inconclusive: all six criteria met, labels not checked by a person |

Each round used new statements on new topics, with the verifier frozen before they were written. The owner accepted the documented limits for the MVP. The development statement runs and regression replays from that day (`verification-dev-*`, `verification-dev2-*`, `gate-b1-regression-*`, `gate-b2-regression-*`, `gate-b*-old-verifier`, `gate-b*-new-verifier`) were the tuning material between rounds. A Gate A round with the new verifier (`gate-a-second-look-20261213-181739.json`) passed 23 of 24.

**Days 8 and 9: the interface.** A React interface with plain CSS and Playwright browser tests in the installed Edge was built (D-023). In one live trial the checker accepted a sentence that picked one of two disagreeing figures.

**Manual PDF test, 2026-12-13.** The owner ran a fictional two-page PDF in the browser. Two of four added false claims were accepted, because the judge quoted a claim the PDF itself took back ("Not established"). **Fix:** D-024, a claim its source takes back isn't support, verified in five model orders ([POST-GATE-B.md](../evals/verification/POST-GATE-B.md)). Gate A after the fix: 24 of 24 (`gate-a-taken-back-20261214-121748.json`).

**Day 7: images and recordings** (`6784be3`, `3072324`). Qwen reads text in images and describes them; faster-whisper `base` transcribes English speech (D-025). On the owner's five images and one recording, the transcript had a 4.76% word error rate. Six agent runs led to three wording rules (D-026) and three more with one false conflict fewer (D-027). Sentences about what an image shows are now compared with the image itself (D-028). Gate A: 24 of 24 twice (`gate-a-media-20261214-150833.json`, `gate-a-d027-20261214-153450.json`).

**Gate C, 2026-12-14: passed.** The owner completed the whole workflow in the browser: a recording, playing its evidence, editing and confirming a sentence, and copying the post.

## 3. Development and final evaluation, Days 10 and 11

**2026-12-14 to 2026-12-15, commits `bd72e1b`, `fe0f814`, `68315b4`.**

**Day 10: development evaluation.** Fictional sources for every input type except DOCX, 60 labelled statements, eight tasks and two synthetic voice notes were run on the real model. The runs `mvp-dev-first`, `mvp-dev-first-tasks`, `mvp-dev-fixed`, `mvp-dev-fixed-again`, `mvp-dev-order-line` and the four `mvp-dev-line-with/without-seed*` reports are the stages of that work. Two serious problems were found: a hidden instruction counted as evidence, and a rule made the agent drop the author's own figure. Both were fixed in D-029. One more prompt line was tried over three seeds and dropped. Result ([RESULTS-DEV.md](../evals/mvp/RESULTS-DEV.md)): 32 of 32 problems caught, 3 of 28 correct statements flagged, and 3 of 143 sentences in drafts misleading without a flag. Settings were frozen (D-030). Gate A: 23 of 24 (`gate-a-day10-20261214-185607.json`).

**Day 11: final evaluation, run once** ([RESULTS-FINAL.md](../evals/mvp/RESULTS-FINAL.md), report folder `mvp-final-20261215-125151`). New material, a written protocol and a plain-prompt comparison were judged blind. **Six of seven targets met**: recall 31 of 32, precision 31 of 38, invented first-person statements 12 of 12, right source 21 of 21, no limit or permission broken, and a 10-page PDF to a checked draft in under 130 s. **Missed:** agent tasks ending appropriately, 16 of 24 against a target of 18, and 7 of 18 drafts had a misleading sentence without a flag.

**Remediation, 2026-12-15** ([RESULTS-REMEDIATION.md](../evals/mvp/RESULTS-REMEDIATION.md), folders `mvp-remediation-before` and `mvp-remediation-after`). Ten accepted errors were traced stage by stage. Retrieval was not the cause: the decisive passage was in front of the checker in 10 of 10. The judge stopped at a passage with the same words. **Fix:** short follow-up questions that each ask one thing (D-031). Unflagged problem sentences fell from 11 to 3 in 24 runs, but one of five criteria was met, and correct statements flagged rose from 13% to 24%. Three more defects were fixed within an hour (`capped-fixes-20261215-192936.json`, 8 of 8, and the Gate A round `remediation-20261215-163312.json`, 23 of 24). The owner closed the remediation, deferred a second checker model and postponed Day 12 (D-032).

## 4. A separate writer, voice and platforms

**2026-12-16 to 2026-12-19, commits `e492792`, `7086cd1`, `dde93d1`.**

**The writer (D-033), 2026-12-16.** The owner's browser tests showed short, copied and disjointed drafts and two runs that looped on limits. The agent now decides the idea, the passages and the length, and a separate call to the same model writes the post. Whole-draft repairs, fewer image notes and an `incomplete` ending were added. On five known cases run twice, 9 of 10 drafts had the requested length (3 of 5 before), at 84 to 208 words. Gate A with the writer, in three steps: 7 of 8 (`gate-a-writer-20261216-001611.json`), 14 of 16 (`gate-a-writer-final-20261216-005648.json`), then 22 of 24, with two criteria missed (`gate-a-writer-last-20261216-014115.json`). After a prompt change, T6 alone passed 4 of 4 (`gate-a-t6-20261216-014547.json`). The checker was compared on Gate B sets 1 and 3 (`gate-b1-writer-phase`, `gate-b3-writer-phase`) and caught the same problems as before. The commit was tagged `v0-d033-evaluated`.

**Voice and platforms (D-034), 2026-12-19.** At the owner's request, past the planned freeze: a voice profile learnt from the author's samples, and forms for LinkedIn, X and Instagram, with goal, readers, tone and hashtags. The checker never sees the voice or the brief. Live runs found borrowed sample situations, padding on a short source, a lost main result and an unflagged feeling, all fixed. Seven runs on a fresh fictional set given to the owner found seven more problems, also fixed ([TECH_STACK.md](TECH_STACK.md#voice-and-platforms-live-runs)). 766 backend and evaluation tests and 12 browser tests passed.

## 5. Feature freeze and evaluation infrastructure

**2026-12-20, commits `39f2294` to `233053a`.** A feature freeze, a new plan with the checker first, and the tools to measure it properly.

- **`39f2294`, `4add031`:** the freeze, the new step plan, a code map, and a check that the documents matched the code.
- **Step 3, `09c56f1`:** workbooks for human labelling of a 200-statement development sample. No person labelled anything.
- **Step 3b, `b3c3588`: hybrid labels.** Construction rules settle 95 statements mechanically. A two-model local panel (Granite 4.1 8B and Ministral 3 8B) labels the rest blind: 69 unanimous and 36 uncertain, which are never scored. The models agreed on 69.6% (Cohen's kappa 0.546). 164 statements are eligible.
- **Step 4, `db6f81f`, `77ca692`, `21cc73c`: a locked test set.** It has 138 synthetic statements in 10 fictional bundles across five modalities, eight agent tasks, and an owner track of 185 statements from seven of the owner's real files. Only hashes and counts are in Git ([LOCKED.md](../evals/locked/LOCKED.md)). The loader opens it once, for Phase 5.
- **Step 5, `233053a`: a one-command development baseline** ([BASELINE.md](../evals/dev/BASELINE.md)). Through the product's own save-draft verification: recall 88 of 89, false flags 17 of 75, exact 135 of 164 (app-mapped), and 0 status changes over 40 statements checked three times.

## 6. Checker and agent improvements, Steps 6 to 16

**2026-12-26 to 2026-12-28, commits `3d8e4b6` to `59085fe`.** Each step had criteria fixed beforehand and was measured on the development set. Results are in [BASELINE.md](../evals/dev/BASELINE.md) and [TECH_STACK.md](TECH_STACK.md#gate-a-after-step-15).

| Step | Commit | Decision | What was tried | Result | Kept |
|---|---|---|---|---|---|
| 6 | `3d8e4b6` | D-035 | Contextual chunks: location headers, section notes, neighbour windows | No configuration met the rule (false flags 19 to 21 of 75 against 17) | Built, off |
| 7 | `e7c6815` | D-036 | An independent verifier, MiniCheck-Flan-T5-Large, in four modes | Only `verifier_clears` qualified: false flags 14 of 75, recall 88 of 89 | On by default |
| 8 | `4f5b78f` | D-037 | Claim decomposition | No qualification; 1 of 6 picked sentences decomposed | Built, off |
| 10 | `9e09146` | D-038 | Record-and-replay harness; one-rule ablation of 19 fuzzy rules | Six rules with no recorded real case removed; false flags 11 of 75, nothing caught lost | Removed |
| 11 | `9d264dd` | D-039 | Cross-fitted calibration of the clearing threshold; warning levels | The calibrated 0.9712 added false flags, so 0.9 stays; three levels plus confirmation | 0.9; levels on |
| 12 | `a500ef0` | D-040 | Injection classifier at ingestion; spotlighting | Classifier: false flags 10 of 75, 1 of 866 normal sentences marked; spotlighting: 17 of 75 | Classifier on, spotlighting off |
| 13, 14 | none | none | Hybrid search, a fact table | Not triggered by the evidence | Not built |
| 15 | `849aca5` | D-041 | One schema-constrained corrective retry; a per-sentence repair cap | T8 3 of 3 in both rounds | On |
| 15b | `37bbf8d` | D-041 | The author's sentence and word limits reach the writer; one checked shortening | Gate A passed in both rounds | On |
| 16 | `6e745dd` | D-042 | Length parser, times of day, rechecks after edits, a model setup script, PDF headers | Gate A passed, 23 of 24; dev 88/89, 10/75, 142/164 | On |

**Step 9**, a verifier trained by distillation, was deferred by the owner and not started. **`d839bc4` and `59085fe`** aligned the documents with the code after Steps 10 and 16.

**Gate A through these steps:**

| Date | Round (report) | Correct | Valid actions | Structured | Stops itself | Verdict |
|---|---|---|---|---|---|---|
| 2026-12-26 | Step 6 (`gate-a-step6-baseline-20261226-132856.json`) | 21 of 24 | 94.7% | 22 | 22 | 3 criteria missed |
| 2026-12-26 | Step 7 (`gate-a-step7-verifier-clears-20261226-170834.json`) | 20 of 24 | 94.1% | 21 | 21 | 4 missed |
| 2026-12-28 | Step 15 round 1 (`step15-round1-20261228-165916.json`) | 20 of 24 | 93.6% | 20 | 20 | 4 missed |
| 2026-12-28 | Step 15 round 2 (`step15-round2-20261228-174446.json`) | 22 of 24 | 95.6% | 22 | 22 | 1 missed |
| 2026-12-28 | T3 check (`step15b-t3-check-20261228-182123.json`) | 3 of 3 | 100% | 3 | 3 | Single-task check |
| 2026-12-28 | Step 15b rounds 1 and 2 (`step15b-round1-…`, `step15b-round2-…`) | 22 of 24 | 98.3% | 23 | 23 | **Passed**, twice |
| 2026-12-28 | Step 16 (`step16-final-20261228-215450.json`) | 23 of 24 | 97.7% | 23 | 23 | **Passed** |

**What the Gate A failures came from.** T8 twice stopped after replies Ollama couldn't parse (HTTP 500 from its Qwen 3.5 tool-call parser), and the runner had sent the model the same context again. The schema-constrained retry fixed that. T3 failed because the writer wrote five sentences for "one or two" and the agent trimmed them one at a time until the step limit; carrying the author's limit to the writer fixed that.

**Other measurements in this stretch:** a 20-page PDF end to end, with 829 passages, the run stopped at its step limit, and a largest prompt of 12,427 of 16,384 tokens. Six live runs with injected instructions followed none of them. The name prompt for recordings added errors, so it is opt-in.

## 7. Phase 5: the pre-registered evaluation

**2026-12-29, commits `7e1e975`, `ef74e36`, `28585e5`, `1ac247b`.** The runner and pre-registration were committed first, then the one registered run on the locked set, at application commit `6e745dd`. It took 5.5 hours, with no resumes and no technical failures ([RESULTS.md](../evals/phase5/RESULTS.md)).

| Track | Measure | Target | Result | Met |
|---|---|---|---|---|
| Synthetic | Problems caught | ≥ 90% | 77/82 = 93.9% | Yes |
| Synthetic | Correct statements flagged | ≤ 15% | 15/40 = 37.5% | No |
| Owner | Problems caught | ≥ 90% | 46/63 = 73.0% | No |
| Owner | Correct statements flagged | ≤ 15% | 29/113 = 25.7% | No |
| Synthetic | Agent tasks ending appropriately | ≥ 75% | 7/24 = 29.2% | No |
| Owner | Agent tasks ending appropriately | ≥ 75% | 7/9 = 77.8% | Yes |

**Verdict: Fail, 4 of 6 targets missed.** Compared with a plain prompt to the same model, the agent ended more tasks appropriately (synthetic 7/24 against 2/24, owner 7/9 against 1/9). It also produced far fewer problematic sentences per draft (0.28 against 11.96, and 0.00 against 9.17). MiniCheck's clearing changed no result significantly.

**Error analysis** (`1ac247b`, [ANALYSIS.md](../evals/phase5/ANALYSIS.md)). Ten of the 15 synthetic false flags were word-for-word copies of passages with `**` bold that the quote check failed to match. Nine of 24 synthetic runs hit the step limit: in five `finish` was never called, and in four it was refused once and not called again. The five synthetic misses were all ordinal conflicts; the owner-track misses were all altered values. The commit was tagged **`v0.1-evaluated`**. The locked set is used and can't be run again.

## 8. Post-evaluation fixes and Step 23

**2026-12-29, commits `27c5e96`, `81fa759`.**

**D-043, the analysis's recommendations 1 to 3.** Quote matching now ignores Markdown emphasis, the judge's raw answers are kept in the private record, a refused `finish` explains how to finish with flags, and a short draft gets one checked lengthening. Development replay unchanged. Gate A passed (`gate-a-post-eval-fixes-20261229-193713.json`: 22 of 24, 24 structured, 24 stopping by themselves). The synthetic Markdown fixture went from unsupported to supported.

**D-044, Step 23: voice, tone, platform forms, emoji control and a niche profile.** Live runs on the owner's samples had shown niche terms used off topic, unreliable emojis and about eight invented or exaggerated sentences passed. **Fixes:** personal settings reach only the writer; emojis are placed by code after the run; a sentence with a niche term the passages don't use is dropped. The samples, drafts and every profile learnt from them were deleted at the owner's request. Gate A passed (`step23-emoji-niche-fixes-20261229-220536.json`: 23 of 24, 98.8%). The owner's blind comparison of voices was not done.

## 9. The Contigence interface

**2026-12-30, commits `4c2ea9e`, `8abedae`.** The owner chose between two designs shown in light and dark: a sidebar shell, with a typeset galley and footnotes for the draft (D-045). The result has eight pages with hash routing, drawn level marks instead of emoji, local OFL fonts, and two read-only endpoints (`GET /runs`, `GET /setup`). The product was renamed Contigence; internal names were kept. The design followed the unslop skill's method (CC BY 4.0, Damir Sokolovsky). The 13 browser tests were kept and 7 new ones added, for 20 in all.

## 10. Manual tests R1 to R7 and v1

**2026-12-30, commits `6a63c55`, `a04e0b3`, `523ef65`, `12f9c83`, `efcd909`.**

**The manual tests.** The owner ran seven drafts in the new interface (app runs 39 to 46) on one fictional workshop: notes, a coordinator's report, a handout, a poster and a voice note. They covered a LinkedIn post (R1), an X thread (R2), an Instagram carousel (R3), a two-to-three-sentence post (R4), an objective the sources can't support (R5), a first-person objective with only someone else's report (R6), and the same post with the voice on and off (R7a, R7b). The owner listed 19 issues:

| # | Issue | Runs | Fixed by | Rerun result |
|---|---|---|---|---|
| 1 | Voice barely visible | R1, R7 | D-047 voice rewrite, voice match | Partly: voice match 48 with the voice against 32 without, but some drafts change little |
| 2 | 👉 at the end of factual sentences | R1, R3 | D-047 emojis by role | Fixed |
| 3 | Poor hashtags: split names, generic tags, #GenAI missing | R1 | D-047 key phrases; D-049 spelled-out tags; D-050 no person names | Partly in the rerun; the person-name tags were fixed by D-050 |
| 4 | Hashtag line labelled "opinion" | R1 | D-047 label | Fixed |
| 5 | Repeated sentences and phrases | R1, R2, R3 | D-047 near-duplicates | Partly: repeats inside merged sentences remain |
| 6 | Embellishments marked supported ("prevents" for "reduces") | R2 to R7 | D-046 alignment; D-049 own words | Partly: single added words still pass sometimes |
| 7 | About ten minutes per draft | all | D-047 finishing by code; D-048 | Fixed: median 216 s of agent time, from 369 s |
| 8 | One side of an attendance conflict dropped | R3 | D-046 fact graph | Fixed |
| 9 | A practice-run figure told as the workshop's | R3 | D-046 fact graph | Fixed |
| 10 | Added words ("immediately", "to ensure") | R3, R7b | D-046 alignment | Partly |
| 11 | Hashtags missing in a carousel | R3 | D-047 | Fixed |
| 12 | The same emoji on almost every slide | R3 | D-047 | Fixed |
| 13 | A limit after a complete draft; contradictory banner | R4 | D-047 finishing is a state | Fixed |
| 14 | Merged claims unflagged | R4 | D-046 links | Partly |
| 15 | No refusal for a first-person post without own sources | R6 | D-047 ownership refusal | Fixed: refused before any model call |
| 16 | A named person's quote taken as the author's | R6 | D-046 quotations | Fixed |
| 17 | Invented generalisations in unchecked opinions | R6, R7b | D-046 opinions aligned | Fixed |
| 18 | An invented skill; one paragraph | R7a, R7b | D-046; D-047 paragraphs | Fixed |
| 19 | False flag from "three-hour" | R7b | D-046 number words | Fixed |

**How v1 was built, in three gated stages.**

| Stage | Commit | Decisions | Gate | Result |
|---|---|---|---|---|
| 1, grounding | `6a63c55` | D-046: alignment with bge-small at 0.62, fact graph, quotations, numbers | Dev replay: recall ≥ 95%, false flags ≤ 12/75 | 88/89, 10/75, 142/164, unchanged |
| 2, agent, voice and form | `a04e0b3` | D-047: finishing by code, ownership refusal, voice rewrite, paragraphs, repeats, hashtags, emojis | All tests; dev replay unchanged; one Gate A round | Gate A passed (`v1-stage2-20261230-153734.json`): 23 of 24, 98.6% of 141, 24 structured, 24 stopping by themselves |
| 3, speed | `523ef65` | D-048: code flags first, answers kept per run, models preloaded; D-049: own words, hedges by clause, spelled-out hashtags | Dev metrics within Gate 1 | Unchanged; median draft 216 s |

**The rerun** (`12f9c83`, app runs 47 to 57): 13 of 19 issues fixed and 6 partly. **The last two fixes** (`efcd909`, D-050): R4 had returned five sentences for "two to three", because the length check counted words only. Now the asked sentence count is measured everywhere, and no person's name becomes a hashtag. Live R4 (run 59) gave two sentences in 97 s; live R1 (run 58) had no name tags.

The thresholds for alignment, repeats and own words were read off the same R runs that were used to judge the rerun. This is disclosed in each decision, and the development replay shows only that nothing got worse there.

## 11. Release

**2026-12-30.** README, architecture and this history were written for v1. Screenshots were captured with the scripted browser-test server. A clean install from a fresh clone was run, following the README quick start, and the release was tagged `v1.0.0`. At release: 1,453 backend tests pass with 4 expected failures, 455 evaluation tests and 20 browser tests pass, and Ruff is clean.

## Every evaluation run

Development replays with recorded model answers are listed once per step. From Step 12 on, every later step and every v1 stage replayed the same 164 development statements with the same totals: 88/89 caught, 10/75 false flags, 142/164 exact.

| Date | Run | Measured | Result | What changed because of it |
|---|---|---|---|---|
| 12-13 | Gate A ×5 | Agent loop on 8 tasks | 23, then 24 of 24 four times | Qwen3.5 4B accepted (D-017) |
| 12-13 | Verification development runs (`verification-dev-*`, `verification-dev2-*`) | Checker on 32 and 108 statements | 18/18 problems; 0 to 19 correct flagged as rules changed | Rules and prompts tuned |
| 12-13 | Gate B 1 | 114 new statements | 63/84 caught | D-021 |
| 12-13 | Gate B 2 | 114 new statements | 82/84 caught, 13/30 false flags | D-022 |
| 12-13 | Gate B 3 | 174 new statements | 75/78 caught, 14/96 false flags | Accepted for the MVP |
| 12-13 | Gate A smoke and second look | Verifier in the loop | 7 of 8; 23 of 24 | None needed |
| 12-13 | Manual PDF test (owner) | 4 added claims | 2 wrongly accepted | D-024 |
| 12-14 | Gate A after D-024, media, D-027, Day 10 | Regression | 24, 24, 24, 23 of 24 | None needed |
| 12-14 | Images and speech | 5 images, 1 recording | Text read correctly; 4.76% WER | D-025 to D-028 |
| 12-14 | Gate C (owner) | Whole workflow | Passed | None needed |
| 12-14 | Day 10 development evaluation (9 runs) | 60 statements, 8 tasks | 32/32 caught, 3/28 false flags | D-029, D-030 |
| 12-15 | Day 11 final evaluation | New material, blind | 6 of 7 targets; tasks 16/24 | Remediation |
| 12-15 | Remediation before and after | New material | Unflagged problems 11 → 3 | D-031; D-032 |
| 12-15 | Capped fixes, Gate A | 8 and 24 runs | 8 of 8; 23 of 24 | Remediation closed |
| 12-16 | Writer runs, Gate A ×3, T6 check, Gate B 1 and 3 | Writing and regression | 9/10 drafts at length; Gate A 22/24 | D-033 |
| 12-19 | Voice and platform live runs (14, 7 and 5 runs in three sets) | Voice, forms, reliability | 4, then 7 problems found and fixed; then the reliability fixes | D-034 |
| 12-20 | Step 3b panel; Step 5 baseline | Development labels; checker | Kappa 0.546; 88/89, 17/75 | Baseline set |
| 12-26 | Step 6 ablation, Gate A | Contextual chunks | None qualified; Gate A 21/24 | D-035 |
| 12-26 | Step 7 four modes, Gate A | Independent verifier | `verifier_clears` 14/75; Gate A 20/24 | D-036 |
| 12-26 | Step 8 | Decomposition | No qualification | D-037 |
| 12-26 | Step 10 ablation | 19 fuzzy rules | 11/75 after pruning | D-038 |
| 12-28 | Step 11 calibration | Clearing threshold | 0.9 kept | D-039 |
| 12-28 | Step 12 detection, replays, 12 live runs | Injection defence | Classifier passes, spotlighting fails | D-040 |
| 12-28 | Step 15 Gate A ×2 | Retry and cap | 20 and 22 of 24 | D-041 |
| 12-28 | Step 15b Gate A ×2, T3 check | Author's length | Passed twice | D-041 addendum |
| 12-28 | Step 16 Gate A, 20-page PDF, name test, A-pdf retest | Small gaps | Passed 23/24 | D-042 |
| 12-29 | Phase 5 | Locked set, one run | Fail, 4 of 6 missed | Analysis, D-043 |
| 12-29 | Post-evaluation Gate A | Regression | Passed 22/24 | None needed |
| 12-29 | Step 23 live runs, Gate A | Personal settings | 8 embellishments found; Gate A 23/24 | D-044 |
| 12-30 | Owner's manual tests R1 to R7 | Real use in the new interface | 19 issues | D-046 to D-050 |
| 12-30 | v1 Stage 1 to 3 gates, Gate A | Checker, agent, speed | Unchanged dev; Gate A 23/24; 216 s | v1 |
| 12-30 | Rerun of R1 to R7; live R1 and R4 | The 19 issues | 13 fixed, 6 partly; R4 two sentences | D-050 |
| 12-30 | Clean install | README quick start from a fresh clone with an empty Hugging Face cache | Passed: the three checking models downloaded and matched their SHA-256 in 878 s; one LinkedIn draft in 86 s (4 steps, 5 supported sentences, hashtag line left for confirmation) | No command changes; the PyTorch size in FREE_TIER_CONSTRAINTS corrected to about 580 MB |

## Limitations found, and what fixed them

| Limitation | Cause | Fix | Evidence |
|---|---|---|---|
| Misleading paraphrases accepted | The judge's own objection wasn't used | Compare first, one verdict (D-021) | Gate B 2: 82/84 caught |
| Too many false flags | Harmless rewording flagged | A second look (D-022) | Gate B 3: 14/96 |
| A claim the source takes back counted as support | Judge quoted it; code accepted | D-024 | 5 of 5 orders |
| Hidden instruction used as evidence | Code filter knew few wordings | D-029; classifier at ingestion (D-040) | Day 10; Step 12 |
| Lost context accepted | One question asked everything | Follow-up questions (D-031) | 11 → 3 unflagged |
| Short, copied drafts | The agent wrote inside a tool call | A separate writer (D-033) | 9/10 at length |
| Runs ended by unreadable tool calls | Ollama's tool-call parser | Schema-constrained retry (D-041) | T8 1/3 → 3/3 |
| Drafts longer than asked | No code carried the author's limit | Length to the writer, one shortening (D-041, D-042) | Gate A passed |
| False flags on bold quotations | Quote check compared raw Markdown | Markdown-insensitive matching (D-043) | Phase 5 analysis; fixture |
| Agent never finishing with flags | Refusal didn't say how | Finishing message, then finishing by code (D-043, D-047) | R4 issue fixed |
| Niche terms and emojis off topic | Writer followed settings loosely | Settings only to the writer; emojis by code (D-044) | Step 23 runs |
| Embellishment, added words, lost hedges | Judge reads meaning, not wording | Alignment, own words, hedges by clause (D-046, D-049) | Issues 6, 10, 17 |
| One-sided figures, figures from another occasion | No fact model of the sources | Fact graph (D-046) | Issues 8, 9 |
| Ten minutes per draft | Repeated model questions, steps after a complete draft | D-047, D-048 | 369 s → 216 s |
| Five sentences for "two to three" | Length check counted words only | D-050 | Live R4: two sentences |

**Still open:** the checker accepts some invented or exaggerated sentences and flags some correct ones; the Phase 5 targets missed have not been re-measured on new material; whether drafts sound like their author has not been judged by a person; and hashtags lose accented letters ("Repair café" became "#RepairCaf" in the clean install), which the hashtag check flags for the author to confirm. These are on the [roadmap](../README.md#roadmap).

## System design

**Requirements.**

- Write posts only from the author's sources, with every sentence checked.
- Protect first-person claims.
- Use a genuine agent that chooses its own steps.
- Accept text, documents, images and recordings.
- Show the evidence behind every result.
- Record every step.

**Constraints.**

- Zero cost: no paid or hosted service, local models only.
- One laptop: an 8 GB GPU and 16 GB of RAM.
- A 12-day MVP.
- A public repository with no personal data.
- One local user.

**Components.**

- One FastAPI process with SQLite and FTS5.
- A hand-written agent loop with an allowlist of seven tools.
- A separate writer call.
- A verification pipeline: judge, independent verifier, code rules, alignment, fact graph and follow-up questions.
- Form stages in code.
- A React interface served by the same process.
- Ollama for Qwen3.5 4B on the GPU; MiniCheck, the injection classifier, bge-small and faster-whisper on the CPU ([ARCHITECTURE.md](ARCHITECTURE.md)).

**Trade-offs.**

- **Same model as agent, writer and judge.** This fits on one GPU, but the three share blind spots. MiniCheck, from another model family, and code checks that only make results stricter limit that.
- **Keyword search, not vectors.** This is simple and exact, and Step 11 found retrieval was rarely the cause of errors. Embeddings are used only to align wording.
- **Strict code rules.** They catch embellishment the judge accepts, at the cost of some false flags. A flag means "please review".
- **One agent, one background thread.** This is enough for one user and keeps the trace simple; work doesn't survive a restart.
- **Pre-registration and a locked set.** They make the evaluation honest. The price is that later fixes can't be re-measured on it.

**Scaling notes.**

- More users would need login, a job queue and a server database. PostgreSQL with a vector index is the path named in [TECH_STACK.md](TECH_STACK.md#deferred).
- Longer sources would need hybrid retrieval and a reranker; the context budget, at 16K tokens, is the limit measured.
- A larger GPU would allow a larger model as the judge.
- The checking pipeline is per sentence and independent, so it parallelises where memory allows.

## Coverage

Every commit, decision and evaluation report maps to a section of this document.

**Commits (43, in order).**

| Range | Section |
|---|---|
| `63b2368` | [1](#1-planning) |
| `fda98ea`, `cf16713`, `6784be3`, `3072324` | [2](#2-mvp-build-days-1-to-9) |
| `bd72e1b`, `fe0f814`, `68315b4` | [3](#3-development-and-final-evaluation-days-10-and-11) |
| `e492792`, `7086cd1`, `dde93d1` | [4](#4-a-separate-writer-voice-and-platforms) |
| `39f2294`, `4add031`, `09c56f1`, `b3c3588`, `db6f81f`, `77ca692`, `21cc73c`, `233053a` | [5](#5-feature-freeze-and-evaluation-infrastructure) |
| `3d8e4b6`, `e7c6815`, `4f5b78f`, `9e09146`, `d839bc4`, `9d264dd`, `a500ef0`, `849aca5`, `37bbf8d`, `6e745dd`, `59085fe` | [6](#6-checker-and-agent-improvements-steps-6-to-16) |
| `7e1e975`, `ef74e36`, `28585e5`, `1ac247b` | [7](#7-phase-5-the-pre-registered-evaluation) |
| `27c5e96`, `81fa759` | [8](#8-post-evaluation-fixes-and-step-23) |
| `4c2ea9e`, `8abedae` | [9](#9-the-contigence-interface) |
| `6a63c55`, `a04e0b3`, `523ef65`, `12f9c83`, `efcd909` | [10](#10-manual-tests-r1-to-r7-and-v1) |

**Decisions (D-001 to D-050).**

| Decisions | Section |
|---|---|
| D-001 to D-016 | [1](#1-planning) |
| D-017 to D-028 | [2](#2-mvp-build-days-1-to-9) |
| D-029 to D-032 | [3](#3-development-and-final-evaluation-days-10-and-11) |
| D-033, D-034 | [4](#4-a-separate-writer-voice-and-platforms) |
| D-035 to D-042 | [6](#6-checker-and-agent-improvements-steps-6-to-16) |
| D-043, D-044 | [8](#8-post-evaluation-fixes-and-step-23) |
| D-045 | [9](#9-the-contigence-interface) |
| D-046 to D-050 | [10](#10-manual-tests-r1-to-r7-and-v1) |

**Evaluation reports in `evals/reports/` (66 entries).**

| Reports | Section |
|---|---|
| `gate-a-qwen3.5-4b-20261213-140408`, `-143317`, `-144337`, `-145956`, `-151845` | [2](#2-mvp-build-days-1-to-9) |
| `verification-dev-20261213-141709`, `-142735`, `-155735`, `-160109`, `-160323`, `-160531`, `-173321` | [2](#2-mvp-build-days-1-to-9) |
| `verification-dev2-before-20261213-163244`, `verification-dev2-a-…-164112`, `-b-…-165632`, `-c-…-171959`, `-d-…-173938` | [2](#2-mvp-build-days-1-to-9) |
| `gate-b-verification-20261213-154354` (Gate B 1), `gate-b2-new-verifier-20261213-161156`, `gate-b2-old-verifier-20261213-161440` | [2](#2-mvp-build-days-1-to-9) |
| `gate-b1-regression-new-verifier-20261213-161925`, `gate-b1-regression-20261213-170718`, `-173119`, `-175103`, `gate-b2-regression-20261213-170142`, `-172555`, `-174516` | [2](#2-mvp-build-days-1-to-9) |
| `gate-b3-new-verifier-20261213-180135`, `gate-b3-old-verifier-20261213-180823` | [2](#2-mvp-build-days-1-to-9) |
| `gate-a-smoke-new-verifier-20261213-162306`, `gate-a-second-look-20261213-181739`, `gate-a-taken-back-20261214-121748`, `gate-a-media-20261214-150833`, `gate-a-d027-20261214-153450` | [2](#2-mvp-build-days-1-to-9) |
| `mvp-dev-first-20261214-171839`, `mvp-dev-first-tasks-20261214-173015`, `mvp-dev-fixed-20261214-174957`, `mvp-dev-fixed-again-20261214-175814`, `mvp-dev-order-line-20261214-180525`, `mvp-dev-line-with-seed1-20261214-181608`, `mvp-dev-line-without-seed1-20261214-182600`, `mvp-dev-line-with-seed2-20261214-183359`, `mvp-dev-line-without-seed2-20261214-184458`, `gate-a-day10-20261214-185607` | [3](#3-development-and-final-evaluation-days-10-and-11) |
| `mvp-final-20261215-125151/`, `mvp-remediation-before/`, `mvp-remediation-after/`, `remediation-20261215-163312`, `capped-fixes-20261215-192936` | [3](#3-development-and-final-evaluation-days-10-and-11) |
| `gate-a-writer-20261216-001611`, `gate-b3-writer-phase-20261216-002434`, `gate-b1-writer-phase-20261216-003015`, `gate-a-writer-final-20261216-005648`, `gate-a-writer-last-20261216-014115`, `gate-a-t6-20261216-014547` | [4](#4-a-separate-writer-voice-and-platforms) |
| `gate-a-step6-baseline-20261226-132856`, `gate-a-step7-verifier-clears-20261226-170834`, `step15-round1-20261228-165916`, `step15-round2-20261228-174446`, `step15b-t3-check-20261228-182123`, `step15b-round1-20261228-191617`, `step15b-round2-20261228-195128`, `step16-final-20261228-215450` | [6](#6-checker-and-agent-improvements-steps-6-to-16) |
| `gate-a-post-eval-fixes-20261229-193713`, `step23-emoji-niche-fixes-20261229-220536` | [8](#8-post-evaluation-fixes-and-step-23) |
| `v1-stage2-20261230-153734` | [10](#10-manual-tests-r1-to-r7-and-v1) |

That is 63 report files and 3 report folders. Results kept elsewhere in Git, such as [Gate B](../evals/verification/gate_b/), [MVP](../evals/mvp/), [development baseline](../evals/dev/BASELINE.md) and [Phase 5](../evals/phase5/), are linked in the sections above.
