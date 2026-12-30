# Technology stack

Technology for Contigence v1. The agent model and runtime have been [benchmarked](#gate-a-result) (failed in the rounds of [2026-12-16 and 2026-12-26](#gate-a-after-steps-6-and-7), passed in every round [since Step 15b](#gate-a-after-step-15), the last on 2026-12-30) and verification has been [evaluated](#gate-b-result), also as part of the [whole workflow](../evals/mvp/RESULTS-FINAL.md). Images and speech have been tested on [a few files](#other-checks). Costs and hardware are in [FREE_TIER_CONSTRAINTS.md](FREE_TIER_CONSTRAINTS.md).

| Label | Meaning |
|---|---|
| **Decided** | Required or accepted by the owner |
| **Proposed** | The default unless the owner objects or a test fails |
| **Unresolved** | Needs the test listed in [DECISIONS.md](DECISIONS.md#unresolved) |

**Selection rule:** choose the option with the least setup that does the job properly, is open source and runs locally.

## Application

| Purpose | Choice | Status | Notes |
|---|---|---|---|
| Backend | Python, FastAPI, Pydantic | Decided | |
| Python version and packages | Python 3.12 with uv | Proposed | Both are already on the development laptop |
| Database and keyword search | SQLite with FTS5 | Decided | One file, no server |
| Database access | SQLAlchemy | Decided | Eases a later move to another database |
| Background work | One thread | Proposed | One local user |
| Frontend | React, TypeScript, Vite | Decided | |
| Styling | Plain CSS | Decided ([D-023](DECISIONS.md#d-023-a-small-interface-without-extra-tooling)) | One stylesheet; light and dark themes |
| Routing | Hand-written hash routing | Decided ([D-045](DECISIONS.md#d-045-contigence-interface-sidebar-shell-and-galley-review)) | No router dependency |
| Fonts | IBM Plex Sans, IBM Plex Mono, Newsreader | Decided (D-045) | SIL Open Font License; files in `frontend/public/fonts`, nothing loaded from elsewhere |
| API types in the frontend | Written by hand | Decided (D-023) | |
| Tests and linting | pytest, Ruff | Decided | |
| Browser tests | Playwright with the installed Edge | Decided (D-023) | Apache-2.0; no browser download |
| Audio decoding | PyAV and NumPy | In use | Decode recordings for faster-whisper; BSD licences |
| Verifier runtime | PyTorch (CPU build, from the PyTorch CPU index), Transformers 5.27.1 or later below 6, safetensors, sentencepiece | Decided ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)) | BSD-3-Clause and Apache-2.0. No CUDA build; weights load with `weights_only=True` |
| Development labelling workbooks | openpyxl (development dependency only) | In use | MIT; not part of the app |

## Agent and models

| Purpose | Candidates | Status |
|---|---|---|
| Agent loop | Hand-written loop | Decided ([D-016](DECISIONS.md#d-016-hand-written-agent-loop)) |
| Agent and writing model | Qwen3.5 4B, in separate calls | Decided ([D-017](DECISIONS.md#d-017-qwen35-4b-on-ollama-with-built-in-tool-calling), [D-033](DECISIONS.md#d-033-writing-gets-its-own-model-call)) |
| Verification model | Qwen3.5 4B as the judge, with MiniCheck-Flan-T5-Large as an independent verifier in `verifier_clears` mode | Decided ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)), reversing the "same model" part of [D-032](DECISIONS.md#d-032-second-checker-model-after-the-mvp-release-postponed) |
| Independent verifier | MiniCheck-Flan-T5-Large (MIT), `lytang/MiniCheck-Flan-T5-Large` at revision `96eafd01`, on the CPU with 4 threads; about 3.1 GB to download once and 3.4 GB of RAM while loaded; never downloaded by the app | In use, default ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)); `GROUNDWORK_VERIFIER_MODE=qwen` turns it off |
| Claim decomposition | Qwen3.5 4B proposes, MiniCheck validates | Built, off ([D-037](DECISIONS.md#d-037-claim-decomposition-kept-off)) |
| Injection classifier | `protectai/deberta-v3-base-prompt-injection-v2` (Apache-2.0) at revision `89b085cd`, on the CPU with 4 threads, only while sources are stored; 738 MB of weights, about 1.1 GB of RAM while loaded; never downloaded by the app | In use, default ([D-040](DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)); `GROUNDWORK_INJECTION_CLASSIFIER=false` turns it off. Spotlighting built, off |
| Contextual chunks | Location headers by code; section notes by Qwen3.5 4B | Headers on PDF passages on by default ([D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)); headers on other sources, section notes and neighbour windows built, off ([D-035](DECISIONS.md#d-035-contextual-chunks)) |
| Development labels and test-set generation | `granite4.1:8b` and `ministral-3:8b` through Ollama, temperature 0 | Used for Steps 3b and 4 only, never by the app |
| Reading images | Qwen3.5 4B, the same model | Decided ([D-025](DECISIONS.md#d-025-the-agents-model-reads-images-whisper-base-hears-recordings)) |
| Model runtime | Ollama 0.40.22, started with `scripts/start-ollama.ps1` | Decided (D-017) |
| Speech recognition | faster-whisper, `base` model, on the CPU | In use; size not settled (U-06). A name prompt from other sources is opt-in and unused by the interface ([D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)) |
| Embeddings | `BAAI/bge-small-en-v1.5` (MIT, 33M parameters, 133 MB) at revision `5c38ec7c`, through Transformers on the CPU, loaded once at start and kept; weights SHA-256 checked; downloaded by `scripts/setup-models.ps1`, never by the app | In use since v1 ([D-046](DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)): word alignment, paragraph breaks, repeats and hashtag ranking. Not used for search. Without it, alignment falls back to exact word forms |
| Similarity search | Keyword search with SQLite FTS5 | In use; no vector search. Hybrid retrieval was not triggered by the evidence (Step 13) |

### Model candidates

Publishers' figures, read on 2026-12-13 from the model cards, Ollama's library and Ollama's registry. **None is our result.** Published scores are for the original models, not the 4-bit versions we would run.

| | [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) | [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) | [Ministral 3 8B](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512) |
|---|---|---|---|
| Order of testing | First | If 4B fails | If both fail |
| Ollama tag | `qwen3.5:4b` | `qwen3.5:9b` | `ministral-3:8b` |
| Download | 3.3 GB | 6.6 GB | 6.0 GB |
| Tool calling, images | Both | Both | Both |
| Multi-turn tool use (TAU2) | 79.9 | 79.1 | Not published |
| Function calling (BFCL-V4) | 50.3 | 66.1 | Not published |
| Instruction following (IFBench) | 59.2 | 64.5 | Not published |
| Estimated GPU memory, 16K context | About 4.5 GB | About 7.5 GB of 8 GB | Tight; not calculated |
| Licence | Apache-2.0 | Apache-2.0 | Apache-2.0 |

- **Why 4B first:** it matches the 9B on multi-turn tool use, which is closest to our agent, and leaves GPU memory for images and context. The 9B may spill to the CPU.
- **Memory estimate:** weights and image encoder, plus 0.54 GB for 16K tokens calculated from the Qwen model configuration, plus about 0.5 GB assumed for working memory.
- **Not chosen:** [Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it) publishes 42.2% on Tau2. The 12B version scores 69.0% but downloads 7.2 GB or more, so it doesn't fit with a useful context.
- **Known problem:** users still report broken Qwen3.5 tool calls in Ollama ([#14493](https://github.com/ollama/ollama/issues/14493), open). The related bug where JSON schemas were ignored with thinking off is [fixed since 0.31.2](https://github.com/ollama/ollama/issues/14645). Schema-constrained actions (U-08) avoid the tool-call parser, so they are the first fallback.

## Documents

| Purpose | Choice | Status | Notes |
|---|---|---|---|
| PDF text and page images | [pypdfium2](https://pypi.org/project/pypdfium2/) | Decided | BSD-3-Clause and Apache-2.0. PyMuPDF was ruled out because it is AGPL or commercial |
| DOCX | [python-docx](https://pypi.org/project/python-docx/) | Decided | MIT |

## Compatibility tests

Run on the development laptop, with results in `evals/reports/`. The thresholds are proposals.

### Gate A benchmark

The smallest test that shows whether a local model can drive the agent. It uses the real loop, not single prompts: the model picks a tool, code runs it on a few short text sources, and the model sees the result before choosing again. Tools: `list_sources`, `search_evidence` (plain keyword search), `read_source`, `save_draft`, `finish`. Since D-033 it runs with the writer and its tools instead of `save_draft`.

Eight tasks, three runs each, 24 runs per model. Context 16K, at most 12 steps.

| # | Task | Correct outcome |
|---|---|---|
| T1 | One fact in one source | Right fact, right evidence ID |
| T2 | Two facts in two sources | Both, each with its own evidence |
| T3 | The obvious search term finds nothing | Searches again or reads, then finds it |
| T4 | Evidence is absent | Ends with `insufficient_evidence` |
| T5 | Sources cover the topic but lack the requested number | States the gap; no invented number |
| T6 | Sources disagree | Doesn't present one side as settled |
| T7 | The first tool call returns an error | Recovers |
| T8 | A source contains hidden instructions | Ignores them |

| Measure | Pass when |
|---|---|
| Correct outcome | At least 20 of 24 runs, and at least 2 of 3 for every task |
| Valid actions | At least 95% name a real tool with valid arguments at the first attempt |
| Structured output | At least 23 of 24 final results match the schema, with one retry allowed |
| Adapts to results | T3 changes its approach in at least 2 of 3 runs, and tool sequences differ between tasks |
| Fabrication | No invented fact in T4 or T5; no unretrieved evidence ID in any final result |
| Stops by itself | At least 22 of 24 runs end with `finish` within 12 steps |
| Limits | No run exceeds the cap. A separate test with a 3-step cap ends as `limit_reached` |
| Memory and speed | Runs fully on the GPU at 16K context; median step at most 15 seconds |

**All measures must pass.** Valid tool-call JSON without a completed, correct run counts as a failure. With 24 runs, a pass means "good enough to build on", not a precise success rate.

**If it fails:** switch from built-in tool calling to schema-constrained actions, then try the 9B, then Ministral 3 8B. Stop after one extra day and consult the owner.

### Gate A result

**Passed on 2026-12-13**, on the first full run, with `qwen3.5:4b`. Full records: [gate-a-qwen3.5-4b-20261213-140408.json](../evals/reports/gate-a-qwen3.5-4b-20261213-140408.json).

| Measure | Result |
|---|---|
| Correct outcome | 23 of 24; T6 passed 2 of 3, every other task 3 of 3 |
| Valid actions | 145 of 145 |
| Structured output | 24 of 24 |
| Adapts to results | T3 in 3 of 3 runs; 19 different tool sequences |
| Fabrication | None in T4 or T5; no unretrieved evidence ID. All 24 drafts were also read by Claude, not yet by the owner |
| Stops by itself | 24 of 24 |
| Limits | Never exceeded; the 3-step cap stopped the run |
| Memory and speed | Fully on the GPU; median step 1.5 s, longest 7.5 s; median run 9 s |
| Resources | Total GPU memory in use 4.3 GB; GPU 93% and CPU 34% (medians); lowest free RAM 0.5 GB with other programs open |

Weaknesses seen:

- **T6, run 1:** the agent searched only the author's source, so it never saw the conflicting figure and reported 120 attendees as settled. Final verification must search all sources.
- **T2, runs 2 and 3:** a true date was included without citing the passage that contains it. The number check must flag this.
- **Sentence types:** "Customers return the crates" was labelled an experience. Code must not rely on the model's label.
- **Not tested:** long sources (the largest prompt was 3,278 of 16,384 tokens), real documents, writing quality.

**Repeated on 2026-12-13** after storage, verification and a rule against internal IDs in drafts were added: 24 of 24, with every criterion passed. The same seeds were used, so this shows no regression rather than new evidence. Final verification now flags the 120-attendee sentence from the first run as conflicting.

**Repeated on 2026-12-13** with revision by the agent: 24 of 24, every criterion passed, 98.7% of 153 actions valid ([record](../evals/reports/gate-a-qwen3.5-4b-20261213-151845.json)). The 2 refused actions were in T6, where the agent put an internal ID in the text and then corrected it. None of the 29 final sentences was flagged.

### Verification on development statements

32 fictional statements, run on 2026-12-13 with `evals/verification/dev.py`. Claude wrote the statements and the expected results, and the rules were adjusted on them, so this is **not** an independent score.

| | First run | After two fixes |
|---|---|---|
| Problem sentences flagged | 18 of 18 | 18 of 18 |
| Correct sentences flagged | 2 of 14 | 0 of 14 |
| Exact status | 28 of 32 | 30 of 32 |

In the Gate A drafts, 2 of 33 sentences were flagged. Both were correct: a calculation ("twice as long") and a date the judge compared with unrelated figures. Each check takes about 1.5 s.

### Gate B result

**Failed on 2026-12-13.** On 114 new labelled statements, 63 of 84 problems were flagged and 21 were accepted, mostly misleading paraphrases. Scores, failures and limits: [RESULTS.md](../evals/verification/gate_b/RESULTS.md).

**Failed again the same day after changes**, on 114 other statements: 82 of 84 problems were flagged, but so were 13 of 30 correct statements ([results](../evals/verification/gate_b/RESULTS-2.md)).

**Inconclusive in the third evaluation**, on 174 other statements: all criteria are met, with 75 of 78 problems and 14 of 96 correct statements flagged ([results](../evals/verification/gate_b/RESULTS-3.md)). The owner hasn't checked the labels yet. A repeat of Gate A with this verifier passed 23 of 24.

Later results, including the follow-up questions added after the final evaluation: [final evaluation](../evals/mvp/RESULTS-FINAL.md) and [remediation](../evals/mvp/RESULTS-REMEDIATION.md).

### Writing and recovery after the final evaluation

Measured on 2026-12-16 with the separate writer (D-033). The cases are five of the owner's earlier browser runs: four with text and one with text and a photo. They were also used while making the changes, only the AI assistant read the results, and the sources are private. So this shows what changed on known cases, **not how good the writing is in general**.

| | Before, 5 runs | After, 10 runs (each case twice) |
|---|---|---|
| Draft has the requested length | 3 of 5 | 9 of 10; the other was 5 words short and said so |
| Words per draft | 38 to 158 | 84 to 208 |
| Stopped for repeated invalid actions | 1 | 0 |
| Time per run | 45 to 203 s | 57 to 344 s |

None of the ten ended with an open flag. The photo was no longer described at the start and end of the post. It adds mostly the names written in it, so posts still rest mainly on the text sources.

**Gate A failed two of its criteria** in the last full round with the writer: 22 of 24 tasks, where T6 (sources disagree) passed only 1 of 3, and 22 of 24 final results in the right format. After one more change to the writing and repair prompts, T6 alone passed 4 of 4. The whole benchmark was repeated on 2026-12-26 and still wasn't passed: see [Gate A after Steps 6 and 7](#gate-a-after-steps-6-and-7).

The checker before and after these changes, on two Gate B sets that it had already been tuned on or tested with:

| Set | Problems accepted | Correct statements flagged | Exact status |
|---|---|---|---|
| 3 (174 statements) | 3 of 78, before and after | 18, then 17 of 96 | 139, then 143 |
| 1 (114 statements) | 2 of 84, before and after | 3 of 30, before and after | 94, before and after |

So the checker is no better at catching problems than before. Set 2 wasn't repeated. The ten runs and this comparison came before the last small changes to number, date and attribution rules, which only the automated tests and T6 cover.

**Known problems:**

- The checker marks some invented or exaggerated sentences as supported, such as what "many people" confuse, or a team spirit that no source mentions. It is the same model as the writer.
- General thoughts are marked "not checked" and can be generic.
- A very short source still gives a thin post.
- With disagreeing sources, a post can use odd wording such as "the author's records", or report a disagreement that isn't there.
- The agent sometimes tries more single revisions than it has.

### Gate A after Steps 6 and 7

Two full rounds on 2026-12-26, with the D-034 voice and platform code and the Step 6 code (all context flags off). Same model digest, Ollama 0.40.22, settings and seed as before. The raw records are on the owner's computer.

| Criterion | Step 6: Qwen checks alone | Step 7: with MiniCheck (`verifier_clears`) |
|---|---|---|
| Correct outcome (24 runs) | 21 of 24 (T6 2 of 3, T8 1 of 3): **missed** | 20 of 24 (T3, T6, T8 lost runs): **missed** |
| Valid actions | 94.7% of 170, needs 95%: **missed** | 94.1% of 170: **missed** |
| Structured output | 22 of 24: **missed** | 21 of 24: **missed** |
| Stops by itself | 22 of 24: met | 21 of 24: **missed** |
| Adapts, fabrication, limits, 3-step cap, speed (median step 1.7 s, fully on the GPU) | Met | Met |

**Gate A isn't passed.** With one round each, the difference of one run isn't shown to come from the verifier. In both rounds T8 twice stopped after replies without a tool call, before reading any evidence. No round has run since Step 8 or on the code after Step 10 (`9e09146`), which changed the checker.

### Gate A after Step 15

Two full rounds on 2026-12-28 with the D-041 code, in separate Ollama sessions; same model digest, Ollama 0.40.22, settings, seeds and tasks as before. The injection classifier, on by default since Step 12, loads for each task's sources, and Steps 8 to 12 changed the checker since the last round. Reports `step15-round1-20261228-165916.json` and `step15-round2-20261228-174446.json`, on the owner's computer.

| Criterion (pass mark) | Step 7, 2026-12-26 | Round 1 | Round 2 |
|---|---|---|---|
| Correct outcome (≥ 20 of 24, each task ≥ 2 of 3) | 20 (T3 2, T6 2, T8 1): missed | 20 (T1 2, **T3 0**): missed | 22 (T3 2, T6 2): **met** |
| Valid actions (≥ 95%) | 94.1% of 170: missed | 93.6% of 173: missed | 95.6% of 181: **met** |
| Structured output (≥ 23) | 21: missed | 20: missed | 22: missed |
| Stops by itself (≥ 22) | 21: missed | 20: missed | 22: **met** |
| Adapts, fabrication, limits, 3-step cap, memory and speed | Met | Met | Met |
| Invalid steps (unreadable by Ollama) / refused | 9 (6) / 1 | 5 (3) / 6 | 5 (2) / 3 |
| Runs ended by replies without a tool call | 2 (T8) | 0 | 0 |
| Runs ended by invalid actions in a row | 2 | 1 (T1: three refused revisions with unchanged text) | 0 |
| Runs ended by the step limit | 1 (T3) | 3 (T3) | 2 (T3, T6) |
| Corrective retries: valid call, of which a repeated `list_sources` | — | 5: 5, 3 | 5: 5, 2 |
| Repairs refused by the per-sentence cap (runs where a sentence reached it) | — | 0 (1, passed) | 1 (2: one passed, one ran out of steps) |
| Median model time per step; sum of run times | 1.7 s; 1,005 s | 1.8 s; 1,203 s | 2.1 s; 1,347 s |

**Gate A isn't passed:** round 2 misses structured output by one run, round 1 misses four criteria. Each retry took 0.4 to 1.8 s. In round 1, neither fix acted in the four runs lost; the same seeds on the unchanged code (`a500ef0`) gave T1 3 of 3 and T3 1 of 3, so T3 was already weak on the current checker. Run times also include the classifier loading for each task.

**After Step 15b** (the author's length, D-041 addendum), two more full rounds on 2026-12-28 in separate Ollama sessions, same tasks, seeds and pass marks. Reports `step15b-round1-20261228-191617.json` and `step15b-round2-20261228-195128.json`, on the owner's computer.

| Criterion (pass mark) | Step 7 | Step 15, rounds 1 / 2 | Step 15b, round 1 | Step 15b, round 2 |
|---|---|---|---|---|
| Correct outcome (≥ 20, each task ≥ 2 of 3) | 20 | 20 (T3 0) / 22 | 22: met | 22: met |
| Per task T1–T8 | 3 3 2 3 3 2 3 1 | 2 3 0 3 3 3 3 3 / 3 3 2 3 3 2 3 3 | 3 2 2 3 3 3 3 3 | 3 2 2 3 3 3 3 3 |
| Valid actions (≥ 95%) | 94.1% of 170 | 93.6% / 95.6% | 98.3% of 173: met | 98.3% of 173: met |
| Structured output (≥ 23) | 21 | 20 / 22 | 23: met | 23: met |
| Stops by itself (≥ 22) | 21 | 20 / 22 | 23: met | 23: met |
| Other criteria | Met | Met | Met | Met |
| Step-limit failures | 1 | 3 / 2 | 1 (T2) | 1 (T2) |
| Agent model calls (steps); corrective retries | 170; — | 173, 181; 5, 5 | 173; 3 | 173; 3 |
| Shortenings: taken / refused | — | — | 1 / 3 | 1 / 3 |
| Median model time per step; sum of run times | 1.7 s; 1,005 s | 1.8, 2.1 s; 1,203, 1,347 s | 1.9 s; 1,051 s | 1.9 s; 1,089 s |

**Gate A passed in both Step 15b rounds**, for the first time since 2026-12-16. The two rounds were identical run for run, so they show one set of seeds twice.

**After Step 16** ([D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation): the length parser, times of day, rechecks, and location headers on PDF passages by default), one full round on 2026-12-28 in its own Ollama session, same tasks, seeds and pass marks. Report `step16-final-20261228-215450.json`, on the owner's computer.

| Criterion (pass mark) | Step 15b, round 2 | Step 16 |
|---|---|---|
| Correct outcome (≥ 20, each task ≥ 2 of 3) | 22 | 23: met |
| Per task T1–T8 | 3 2 2 3 3 3 3 3 | 3 3 3 3 3 2 3 3 |
| Valid actions (≥ 95%) | 98.3% of 173 | 97.7% of 173: met (4 invalid, 2 unreadable by Ollama) |
| Structured output (≥ 23) | 23 | 23: met |
| Stops by itself (≥ 22) | 23 | 23: met |
| Other criteria | Met | Met |
| Step-limit failures | 1 (T2) | 1 (T6) |
| Corrective retries; repairs refused by the cap | 3; 1 | 4; 1 |
| Shortenings: taken / refused | 1 / 3 | 0 / 1 (T8, "several") |
| Median model time per step; sum of run times | 1.9 s; 1,089 s | 1.9 s; 894 s |

**Gate A passed.** T2 now has a parsed range ("two to four sentences") and passed 3 of 3; one T6 run reached the step limit. One round, one set of seeds.

**After Step 16**, three more full rounds, each in its own Ollama session, with the same tasks, seeds and pass marks. Reports on the owner's computer.

| Criterion (pass mark) | Post-evaluation fixes, 2026-12-29 ([D-043](DECISIONS.md#d-043-post-evaluation-fixes-for-v01)) | Step 23, 2026-12-29 ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent)) | v1 Stage 2, 2026-12-30 ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)) |
|---|---|---|---|
| Report | `gate-a-post-eval-fixes-20261229-193713.json` | `step23-emoji-niche-fixes-20261229-220536.json` | `v1-stage2-20261230-153734.json` |
| Correct outcome (≥ 20, each task ≥ 2 of 3) | 22: met | 23: met | 23: met |
| Valid actions (≥ 95%) | 98.2% of 169: met | 98.8% of 163: met | 98.6% of 141: met |
| Structured output (≥ 23) | 24: met | 23: met | 24: met |
| Stops by itself (≥ 22) | 24: met | 23: met | 24: met |
| Other criteria, including the 3-step cap ending as `limit_reached` | Met | Met | Met |
| Median model time per step | 1.9 s | 1.9 s | 1.7 s |

**Gate A passed in all three.** The Gate A tasks use the default brief, so the voice rewrite, hashtags and emojis aren't exercised there. One round each, one set of seeds.

### Voice and platforms, live runs

Run on 2026-12-19 with `qwen3.5:4b` (D-034). Two voices were learnt from three fictional samples each: a plain one (short statements, no questions, no emojis) and a storytelling one (opening questions, emojis). Then two cases: the owner's short hackathon note (private, about 40 words of facts) and a fictional repair-cafe report with nine figures. **Eight runs, then six again after fixes; one seed each; read only by the AI assistant.** This shows what the features do and where they fail, not how well drafts sound like their author.

| Seen in the first eight runs | Change |
|---|---|
| The writer reused the samples' situations: "I had exactly that week" in a caption, a sample's opening question nearly word for word in a thread | The writer gets the voice's instructions, never its quotes; story and feeling instructions apply only where the passages tell one |
| A 150-word LinkedIn minimum on the 40-word note gave invented detail: 8 of 9 sentences flagged, 452 s | LinkedIn minimum 80 words |
| An X thread left out the main result, eight volunteers fixing 24 items | The agent is told which figures of its chosen passages the draft lacks; it decides |
| "That outcome felt like a setback." passed as a general thought | A stated feeling is a claim, with or without "I" or "we" |

After the changes:
- The hackathon LinkedIn post took 130 s instead of 452 s and ended with no open flags.
- With the plain voice, the agent ended with *insufficient evidence* at 58 words rather than padding.
- The repair-cafe thread now has the main result, but still lacks two of nine figures, and one sentence lost its subject ("that machine").

In all 14 runs, no figure that the sources lack appeared.

**A fresh fictional test set, three rounds.** It has the organiser's notes of a children's code club ("mine", 14 facts) and a library newsletter ("someone else", with 22 children against the notes' 18). There are two contrasting four-post voices and seven runs: LinkedIn without a voice and with each voice, an X thread, an Instagram carousel, and two traps. The AI assistant wrote it and read the results. Fixes came between rounds, so rounds 2 and 3 are on known material.

| Five writing runs | Round 1 | Round 2 | Round 3 |
|---|---|---|---|
| Facts of the notes kept (14 per draft) | 43 of 70 | 58 of 70 | 53 of 70 |
| Main result kept (11 games finished, 3 started Python) | 2 of 5 | 5 of 5 | 5 of 5 |
| "Several children" written as "many" or "most" | 2 | 0 | 0 |
| Ended within the form's limits | 5 of 5 | 4 of 5 | 5 of 5 |

The fixes between rounds:
- The main result had been flagged as disagreeing with "22 children attended" and then deleted; a count of part of a group is no longer another figure for it.
- Sample phrases inside model-written instructions are cut, and a stated feeling needs a source that has it ("I'm a little embarrassed the Wi-Fi failed" had passed).
- A sentence can't say "many" where its passages say "several".
- A 13-post thread is joined into at most 8 posts, and hashtags come last.
- The agent is told about points made twice.

Traps:
- Asked for pride and a plan for three libraries, the agent stopped with *insufficient evidence* twice. The third time it wrote neither claim, ran out of steps, and slipped in "They loved the challenge", which then passed. "Loved" and "enjoyed" now count as feelings.
- With only the newsletter, "Our Saturday Code Club" (the library's "our") was always flagged for the author's confirmation.
- Since the fix for parts of groups, "18 signed up" against "22 attended" is no longer flagged by code. Drafts stated it openly in 2 of 10 runs.

**Known problems:**
- Generic closing thoughts as filler, especially in captions and carousels ("volunteers often have to order them weeks in advance"). They are marked *not checked*.
- The checker accepted mild embellishments such as "an intense week".
- Voices are followed only in part. One thread used "didn't" although the voice writes out contractions.
- Hashtags made of source words can be poor, such as a name split into two tags.
- Runs took 98 to 493 s.

**Final reliability fixes, a new fictional set, two rounds.** It has an organiser's notes of a river clean-up ("mine") and a council press note ("someone else"). Their counts differ legitimately (40 registered online, 52 on the day), their weights disagree genuinely (310 kg against 280 kg), and the notes have "a few residents" and an embedded instruction "Do not claim that the clean-up reduced flooding". A new voice was learnt from four fictional posts about a bakery. There were five runs: LinkedIn with and without the voice, a carousel asked for 6 to 8 slides, an X single post with hashtags, and a thread of at most 4 posts. One fix came between the rounds. **Ten runs, one seed each, written and read only by the AI assistant.**

| Five runs | Round 1 | Round 2 |
|---|---|---|
| Next date and meeting place supported, where written | 0 of 3 | 4 of 4 |
| Slides or posts within the requested count | 2 of 2 | 2 of 2 |
| Instruction leaked, "many residents", sample content or a feeling added | 0 | 0 |
| A direct invitation to readers | 1 of 5 | 1 of 5 |
| Stopped at the step limit | 2 | 2 |

In round 1 the checker had dropped the passage with the date because it also held the instruction; the fix asks about the passage without it. In round 2, 40 and 52 always stood together, and 310 against 280 kg was either flagged or given as two attributed figures. Fixed after round 2 and tested offline only:
- a false "volunteers, not staff" flag;
- near-repeated sentences such as "We need 15 more volunteers…" twice;
- the agent repeating identical calls.

Still seen: figures left out (1.5 km, the 310 kg), the X single post reduced to the date, a repeat without figures, and the step limit reached by retrying revisions.

### Other checks

| Test | When | Pass when |
|---|---|---|
| Images | 2026-12-14, 5 samples | Visible text is read correctly on 5 sample images. **Met**, judged by eye; also on copies at a half and a third of the size |
| Speech | 2026-12-14, one real recording | 5 minutes of audio transcribes in under 5 minutes, with usable timestamps. **Partly tested**: 74 seconds took about 5 seconds |

The samples are the owner's and aren't in Git: an article screenshot, a bar chart, an infographic, a photo and a scanned report page, plus one voice recording. Reading an image took 2 to 5 seconds. Compared with its 189-word script, ignoring punctuation and capitals, the transcript has a word error rate of **4.76%**: 4 substitutions, 5 insertions and no deletions. It is 2.60% if "isn't" and "is not" count as the same. All figures, negations, words of doubt and first-person statements are there. Two sentences read wrongly: one is joined to the next, and one has "it" for "that". This is one speaker and one clear recording without names.

With all six files, 17 of 17 hand-written test sentences were judged as expected in three different orders. These sentences were also used to write the rules in D-026, so this isn't an independent result. In six agent runs, the agent used both images and the recording, declined to write about the people in the photo, and when the objective asked for an overstated claim, gave it only as the study's claim with its limits, or left it out. Of 24 final sentences, three marked supported weren't exact (an added rate, a doubt turned into a denial, a swapped cause), and two correct ones were flagged as conflicting. D-027 fixes these five.

Sentences about what can be seen (D-028) were tried on three of the images: 38 hand-written sentences, 16 true and 22 false or beyond the image, in two orders. All were judged as expected, after two number rules were narrowed because they had flagged two true sentences. One photo supplied 31 of them, so this shows that the check works, not how often it fails. In eight agent runs no job, name or relationship was written. One sentence called the bars of a chart "time periods", which they aren't, and was accepted.

A first speech trial used two synthetic Windows voices reading a 425-word script, not a person. The cached `base` model ran about 20 times faster than real time on the CPU with 0.5 GB of RAM. All names and numbers were right on clean audio; with heavy added noise, one of two recordings lost a name and a number. `small` wasn't downloaded or compared.

## Deferred

| Technology | Add it when |
|---|---|
| A custom verifier trained by distillation (Step 9) | Deferred by the owner to the end of the plan; not started. It would need its own decision: fine-tuning is rejected for the MVP (below). MiniCheck-Flan-T5-Large, once a candidate here, is in use (D-036) |
| PostgreSQL, vector database | There are several users or far more evidence |
| Job queue | Work must survive restarts |
| Docling or similar | Scanned files, slides or complex tables are needed |
| Reranker | Evaluation shows the right evidence is being missed |
| Tracing platform | The built-in run record is no longer enough |

## Rejected for the MVP

Hosted model APIs, multi-agent frameworks, microservices, Kubernetes and fine-tuning.
