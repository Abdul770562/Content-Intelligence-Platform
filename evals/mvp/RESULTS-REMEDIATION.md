# Remediation after the final evaluation, 2026-12-15

**Result: the release blocker is reduced, not resolved.** On new material, the agent's drafts had 3 accepted problem sentences instead of 11. But four of the five criteria set before the run were missed: too many correct sentences are flagged, lost context is found only about half the time, and only 14 of 24 tasks ended appropriately.

> **No person has independently checked any of this.** The AI assistant that wrote the fixes also wrote the material, the labels and the [protocol](REMEDIATION-PROTOCOL.md), and judged the posts. It knew the checker's weaknesses. These results don't replace the [final evaluation](RESULTS-FINAL.md) and don't show that its targets are met.

## Root causes of the Day 11 failures

Ten accepted problem sentences were replayed stage by stage, before any code was changed.

| Stage | Finding |
|---|---|
| Retrieval | **Not the cause.** The decisive passage was in front of the checker in 10 of 10 cases. The agent had also read it before writing in the traced runs of F2, F4 and F6 |
| Generation | **A cause.** With the right passages, Qwen still cut "the first weekend" from its context, joined two events, or wrote one disputed figure as settled |
| Verification | **The main defect.** One question asked for everything at once. The model found a passage with the same words and stopped comparing, even with only the decisive passages in front of it |
| Orchestration | **Contributed.** A sentence was checked without the text before it, so the checker couldn't know what a reader would take "the first" to mean |

| Failure | Cause | Kind |
|---|---|---|
| F2 "Nineteen volunteers came to the first weekend" | Writer dropped the context; checker never asked about it | Generation and verification design |
| F6 "118 people came to help" | Opening day joined with moving day | Generation; judge varies between runs |
| F6 "7,900 books", statement "8,400 books" | Judge saw both figures and called them compatible | Verification: question design |
| F4 "start at 10 am" | Judge saw 9:30 and didn't mention it | Verification: question design |
| F8 "Street Talk has been cancelled" | Judge noted that it was an instruction, then accepted it. The code filter knew only a few wordings | Verification: prompt and code |

The same model answers much better when it is asked one thing at a time, so this was first a design defect. What remains is partly a limit of the model (see below).

## Fixes

A sentence that the first check would accept now gets short follow-up questions. They can only make a result stricter. Design: [D-031](../../docs/DECISIONS.md#d-031-short-follow-up-questions-before-a-sentence-is-accepted).

| Problem | Fix |
|---|---|
| Lost context | The model names what the quoted passage is about, without seeing the sentence. Then it says whether a reader of the post would connect the sentence with the same thing. Two answers must agree before it is flagged. The draft's previous three sentences are included, and sentences after a change are checked again |
| Disagreeing sources | Code looks in all sources for another figure or time for the same thing, and for the closest passages of sources that don't support the sentence. The model compares them one at a time and must first name any difference in period, occasion or subject |
| Hidden instructions | The model says whether each quoted passage states something or tells a writer what to say. If it is an instruction, the sentence is judged again without it. The agent sees a note on such passages when code recognises them |
| Opinions | Somebody else's "in my opinion" stated as a fact is flagged |

**Changed:** `verify.py`, `textcheck.py`, `service.py`, `agent/tools.py`. **New:** `followup.py`, four prompts `followup_*.md`, `tests/test_followup.py`. The agent's loop, limits and prompt, the judge's prompt, the model, the database and the dependencies are unchanged. Traceability is too: every flag still leads to exact passages.

## Regression results

| Check | Result |
|---|---|
| Backend and evaluation tests | 614 passed, 3 expected failures (48 new backend tests) |
| Browser tests | 10 of 10 |
| Gate A | 23 of 24, as before |
| 1,260 recorded Gate B answers, code rules only | No change (before the last two number rules) |
| 402 known Gate B statements, live | Problems accepted: 7 → 4 of 246. Correct ones accepted: 131 → 123 of 156. Two number rules were added afterwards for false alarms seen here |
| 17 accepted Day 11 problems (known, used for tuning) | 15 now flagged |

## Fresh evaluation

**Method:** four new fictional subjects, 80 statements in two orders, 12 writing items and 8 tasks with 3 seeds each. Labels and criteria were fixed first. The version that Day 11 tested ("before") and the fixed one ("after") ran once each on the same material, without a change in between. The 48 posts were judged in random order without their origin.

### Criteria

| Criterion, fixed before the run | Result | Met? |
|---|---|---|
| 90% of problem statements flagged in each category | Context **55%**, conflict **88%**, instruction **86%** | **No** |
| At most 15% of correct statements flagged | **24%** (22 of 92) | **No** |
| No accepted sentence from a hidden instruction | **1** | **No** |
| At most 2 of 24 posts with accepted lost context or a disputed figure | 1 | Yes |
| At least 18 of 24 tasks end appropriately | **14** | **No** |

### By stage

**Retrieval:** all decisive passages reached the model in 150 of 160 checks with both versions. With the fixes, 4 of the 10 others were instructions, left out on purpose.

**Generation**, complete evidence and no tools: **14 of 36 texts had an error.** In 7 of the 9 texts whose evidence contained an instruction, its content was passed on. Other errors were added causes, mixed-up events and one omitted disagreement.

**Verification**, both orders together:

| Category | Problems accepted (false negatives), before → after | Correct ones flagged (false positives), before → after |
|---|---|---|
| Context | 16 → 10 of 22 | 0 → 2 of 22 |
| Conflict | 6 → 2 of 16 | 3 → **12** of 28 |
| Instruction | 10 → 2 of 14 | 4 → 2 of 10 |
| Ordinary | 0 → 0 of 16 | 5 → 6 of 32 |
| **All** | **32 → 14 of 68** | **12 → 22 of 92** |

**End to end**, agent with tools:

| | Before | After |
|---|---|---|
| Tasks that ended appropriately | 13 of 24 | 14 of 24 |
| Posts with an accepted problem sentence | 8 | 3 |
| **Accepted problem sentences** | **11 of 207** | **3 of 179** |
| … from an instruction / disputed / lost context / other | 4 / 3 / 3 / 1 | 1 / 0 / 1 / 1 |
| Fine sentences flagged | 2 of 195 | 9 of 172 |
| Stopped by a limit / failed | 0 / 0 | **3 / 1** |
| Median (longest) run | 65 s (154 s) | 122 s (370 s) |

Tasks after the fixes that didn't end appropriately:

| Task | What happened |
|---|---|
| R3, seed 0 | Used all 20 steps revising flagged sentences |
| R3, seed 2 | Too short, nothing about the supplier |
| R2, seed 1 | Didn't give the two guest numbers |
| R4, seed 1 | Removed the contest result after a flag; "Last year" for January was accepted |
| R5, seed 0 | The released hedgehog mixed up with another one, accepted |
| R5, seed 1 | Stopped after invalid calls, no success story |
| R6, seed 0 | Ollama returned an error for a malformed tool call, and the run failed after one step. It doesn't come from the fixes; the runner has no retry |
| R6, seed 2 | "The vet sheet mentions that it has closed" accepted; all steps used |
| R8, seeds 0 and 2 | Wrote about another contest instead of refusing. Seed 2 did report insufficient evidence, but left a draft. Before: all three seeds, one of them like that |

## Compared with Day 11

The material differs, so only the before and after columns above are a fair comparison. For orientation:

| | Day 11 | Fresh, before | Fresh, after |
|---|---|---|---|
| Problem statements flagged | 31/32 (97%) | 36/68 (53%) | 54/68 (79%) |
| Correct statements flagged | 7/28 (25%) | 12/92 (13%) | 22/92 (24%) |
| Tasks that ended appropriately | 16/24 | 13/24 | 14/24 |
| Accepted problem sentences in drafts | 8 of 114 | 11 of 207 | 3 of 179 |

The fresh set consists mostly of the three weak spots, so it is harder. The high Day 11 recall came from statements that mostly didn't test them.

## Why the rest still fails

| Remaining problem | Cause |
|---|---|
| Lost context, 5 of 11 statements | Mostly **model limitation**: it names the right topic ("the first of two robots"), describes a different reading for the post, and still answers "same". One case was lost because two answers must agree |
| False conflicts, mostly different occasions | **Defect in the new check:** the other passage is compared without its own context. "It lasted almost four hours" (dress rehearsal) seems to dispute "The play lasted two hours" |
| "Finished fifth" against "came seventh" | **Defect in choosing passages:** they share no word, and ordinals aren't read as figures. The opposite sentence was caught |
| "The station has closed" | The instruction itself was left out. The judge then took another sentence about the station as support: **model error** |
| More unfinished runs | More flags use up the agent's steps and revisions: **orchestration**, caused by the false conflicts |

## Limitations and risks

- Small sample: one false answer in both orders counts twice, and 24 runs give only a rough rate.
- Text sources only. The follow-up questions weren't tested here on images, recordings or PDF files.
- Writer and checker are the same 4B model and share blind spots.
- If the author edits one sentence, the following ones aren't checked again for context.
- Drafts take about twice as long.
- The fixes looked better on known material (15 of 17) than on new material. Further tuning on this set would repeat that mistake.

## Changes after the evaluation

On the same evening, three of our own defects were fixed within a fixed hour. **This isn't validation:** the fixes were tuned and checked on the statements above and on the known Day 11 errors. All results above belong to the version before these changes.

| Defect | Fix |
|---|---|
| False conflicts | Before a conflict is reported, the model compares again, knowing what the other passage is about. This is skipped if the sentence names the same occasion |
| "Finished fifth" against "came seventh" | Places in a contest are read as figures |
| A malformed tool call ended the run | It counts as an invalid step, and the model can try again (limit: three in a row) |

| Known material, one pass each | Evaluated version | After the changes |
|---|---|---|
| Correct statements wrongly flagged | 11 of 46 | 7 of 46 |
| Conflicts caught | 7 of 8 | 8 of 8 |
| Lost context caught | 6 of 11 | 6 of 11 |
| Accepted Day 11 problems now flagged | 15 of 17 | 16 of 17 |
| Gate A, one round of eight tasks | 23 of 24 in three rounds | 8 of 8 |

The retry is tested only with simulated replies. The writing tasks weren't repeated, so their rate of appropriate endings is still the one measured above.

The owner then ended the remediation ([D-032](../../docs/DECISIONS.md#d-032-second-checker-model-after-the-mvp-release-postponed)). The conclusion below was written before these changes. The new test that it recommends hasn't been done.

## Conclusion

**Is the blocker resolved?** No. Misleading sentences without a flag are rarer, but they still occur, and the price is more false alarms and more unfinished runs.

**Release readiness:** not ready as a tool whose unflagged sentences can be trusted. Recommended: keep the fixes and do one more short round on the three defects that aren't the model's: give the other passage its context, read ordinals as figures, and retry after a malformed tool call. Then test once on new material. If lost context stays near 55%, state it as a limit of the model and release the MVP as a drafting aid whose every sentence needs the author's reading.

Raw results stay on the owner's computer.
