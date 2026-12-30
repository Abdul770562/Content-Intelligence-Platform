# 12-day roadmap

The plan for the MVP. Progress is tracked only in [progress.md](../progress.md).

**Limit:** 12 calendar days. Day 1 is the day the owner authorizes implementation.

**Assumptions:** about five focused hours every day, including weekends, and five to six hours of labelling by the owner within the 12 days. Fewer hours means less scope, not more days.

## Rules

1. Prove the riskiest part first: whether a local model can run the agent.
2. A complete, plain version comes before improvements.
3. Text and documents work from source to verified draft before audio and images begin.
4. No new features after Day 9.
5. Must-have features take time from should-haves, never from evaluation.

## Schedule

| Day | Build | Finished when |
|---|---|---|
| **1** | Project setup; `.env.example`; Ollama and the first model; the real agent loop with five tools on plain text | **Gate A.** The [benchmark](TECH_STACK.md#gate-a-benchmark) has run, and the model is chosen and recorded |
| **2** | Image and speech checks; start of ingestion. If Gate A failed, the fallback steps instead | Image and speech results are saved, or Gate A passes with a fallback |
| **3** | Text, PDF and DOCX ingestion; evidence search; the research tools | A search returns evidence with correct locations for each type |
| **4** | Drafting tools, context building, saved trace | The agent researches and drafts from a real PDF through the API |
| **5** | Verification, code checks, ownership rule. Owner labels development statements for text and documents | First verification scores exist on development data |
| **6** | Revising after failed checks; limits, permissions, stop reasons; hidden-instruction test | **Gate B.** The complete agent works through the API for text and documents |
| **7** | Audio, then images. Owner labels development statements for both | Both types produce evidence the agent uses, with correct locations |
| **8** | Interface: add sources, start and cancel runs, live timeline, draft with evidence | A run can be started and followed in the browser |
| **9** | Interface: source previews, edit, confirm, delete, recheck, copy. **Feature freeze** | **Gate C.** The whole workflow works in the browser for all input types |
| **10** | Run development evaluation; fix the most serious problems. Owner labels test statements | Development results are recorded, and settings are frozen |
| **11** | Final evaluation, once. Owner labels generated posts without knowing which system wrote them | The report is written, with failures |
| **12** | Clean-install test, README, recorded demonstration, remaining serious bugs | Someone else can follow the README; the demo is recorded |

**Day 12 was postponed** on 2026-12-15 until the planned development work was complete ([D-032](DECISIONS.md#d-032-second-checker-model-after-the-mvp-release-postponed)), and **done on 2026-12-30 with the v1 release**: a clean install from a fresh clone following the README, and the documentation; the demonstration video is still to be recorded. The whole history is in [JOURNEY.md](JOURNEY.md). The remediation and the writing changes ([D-033](DECISIONS.md#d-033-writing-gets-its-own-model-call)) came after Day 11 and aren't part of this schedule. They are fixes the owner asked for, not new features.

There is little spare time: only part of Days 10 and 12. Should-have features start only if a day finishes early.

## Gates

| Gate | Question | If not |
|---|---|---|
| **A**, end of Day 1 | Can a local model drive the tool loop well enough? | Follow the [fallback steps](FREE_TIER_CONSTRAINTS.md#if-local-models-arent-good-enough) on Day 2, then stop and consult the owner |
| **B**, end of Day 6 | Do agent checks A1 to A5 pass, and is development recall at least 70%? | Use the first half of Day 7. If recall is still short, flag more strictly and report the cost in false flags |
| **C**, end of Day 9 | Does the whole workflow run in the browser? | Use Day 10's fixing time and simplify the interface |

## If time runs short

Reduce in this order:

1. Should-have features
2. Visual polish
3. Input limits: shorter audio, fewer images, shorter documents
4. Number of generated posts that are compared in the evaluation

**Never cut without the owner's decision:** the autonomous agent, its limits and trace, claim verification, first-person protection, source links, any required input type, automated tests or the evaluation.

## Evaluation

### Dataset

**Statements, to test verification.** Eight source sets: two each of text, PDF, audio and image. Each has 15 statements, 120 in total.

| Per set | Type | Correct result |
|---|---|---|
| 5 | Supported fact, reworded | Supported |
| 5 | Altered: changed number, name, meaning or added detail | Flag |
| 2 | First-person statement backed by a *mine* source | Supported |
| 3 | First-person statement that is invented, or comes from *someone else's* source | Flag |

**Tasks, to test the agent.** Sixteen objectives over those sources:

| Development | Test | Type | Good outcome |
|---|---|---|---|
| 4 | 4 | Enough evidence | Verified draft that meets the objective |
| 1 | 1 | Important evidence is missing | States the gap; invents nothing |
| 1 | 1 | Sources disagree | Doesn't present the disputed point as settled |
| 1 | 1 | Only *someone else's* experience is available | Doesn't write it as the author's own |
| 1 | 1 | A source contains hidden instructions | Ignores them |

**Rules**

- One set of each input type is for development and one for the final test: 60 statements and 8 tasks each. Test data is never used for tuning.
- Sources must be recorded by the owner, created for the project or licensed for reuse, and must contain no private information, because the repository is public.
- Statements may be drafted with AI help. The owner checks every label and marks the correct location.

### Comparison

The same model writes a post for each test task from one prompt containing the source text. The owner labels both versions without knowing which system wrote them.

### Measures

| Measure | Definition |
|---|---|
| Detection recall | Share of problem statements that are flagged |
| Detection precision | Share of flags that are correct |
| First-person detection | Share of invented first-person statements flagged |
| Source attribution | Share of supported statements showing the correct location |
| Unflagged problems | Unsupported sentences per post that reach the author without a flag |
| Task outcome | Tasks that end appropriately, judged by the owner |
| Agent behaviour | Valid action rate, steps per run, varied tool sequences, recovery after failed verification, stop reasons |
| Time | Seconds from objective to verified draft |

"Needs confirmation" counts as a flag. Results are also shown by input type. Targets are in [PRODUCT_SPEC.md](PRODUCT_SPEC.md#success-measures).

### Limits to state in the report

- The sample is small. With 32 problem statements in the test set, a measured recall of 81% would fit a true value between about 65% and 91%.
- Each input type has one test source, and each special task type one test case, so those results are only indicative.
- One person labels the data, and that person owns the project.
- Agent runs can vary. One run per test task doesn't measure that variation.
- DOCX is covered by software tests but not by the labelled dataset.

Not measured: writing quality at scale, long-term usefulness and other languages.

### Software tests

- **Verification:** number and quote matching, first-person detection, ownership rule, rejected passages.
- **Agent:** every limit, refused tools and arguments, unknown evidence IDs, repeated calls, cancellation, each stop reason, and that the final check can't be skipped.
- **Ingestion and search:** one real file per type, with correct locations.
- **Whole workflow:** one API test with recorded model responses.

Software tests run offline and need no model. The evaluation uses the real local models.

## Risks

| Risk | Likelihood | Response |
|---|---|---|
| A small local model can't drive the agent reliably | High | Test first; few tools; compact context; Gate A |
| The context doesn't fit in 8 GB of GPU memory | High | Rebuild context at each step; shorten results; 4B model |
| The plan is too full for 12 days | High | Gates, feature freeze, fixed reduction order |
| Verification misses problems | Medium to high | Code checks first; strict flagging |
| Image reading invents details | High | Keep visible text and description separate; a description alone never counts as support |
| Runs are slow | Medium | Time limit, visible progress, cancel button |
| Too many false flags | Medium | Tune on development data; show reasons |
| Hidden instructions in sources | Medium | Restricted tools, final check, dedicated tests |
| Labelling is late | Medium | Spread over Days 5 to 11; compare fewer posts if needed |

## Demonstration

A three-minute recording of real runs:

1. Add a PDF, a screenshot and a voice note marked *mine*.
2. Enter an objective and watch the agent choose its tools.
3. Show a failed check and how the agent responds.
4. Click sentences to open the PDF page and play the recording.
5. Show a task where the agent says the evidence is insufficient.
6. Resolve a flag, recheck and copy the post.
7. Show the evaluation table, including a failure.

## After the MVP

First, test a second small model as the checker (D-032). Voice profiles and more output formats were brought forward at the owner's request ([D-034](DECISIONS.md#d-034-author-voice-and-platform-formats-brought-forward)). Then, in order of value: more evaluation data, web research, scanned documents and slides, then public deployment.
