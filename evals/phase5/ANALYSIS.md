# Phase 5 error analysis

> **Post-hoc and exploratory.** This analysis was written after the one registered run and doesn't change any official result in [RESULTS.md](RESULTS.md); the verdict stays **Fail, 4 of 6 targets missed**. It can't be checked again on the locked benchmark, which has now been used. Any fix proposed here has to be measured on a new, unseen locked benchmark. **No label in either set has been checked by a person**: they come from construction rules (and, in development, a two-model panel). Where this page calls a label doubtful, that is the reviewer's judgement on reading the stored passages, not a relabel. The official metrics stay as they are.

**Sources.**
- The run's private records in `evals/private/`: per-statement checks, per-run task records, and both track databases with passages, agent steps and revisions. These were read without changes, and no model was run.
- Three code functions (quote matching, instruction detection, verifier text), run offline on stored passages.

**Owner track.** Only aggregates appear here: no statements, excerpts, names, file identifiers or task details. Where a cause is written as *observed*, the record shows it. Where it is written as *likely* or *unknown*, it doesn't. The judge's raw answers were not recorded, so no cause that depends on what the judge said is directly observed.

## 1. False flags

### Synthetic: 15 of 40 correct statements flagged (Groundwork defaults)

| Group | n | What the record shows | Likely mechanism | Reviewer judgement on the label |
|---|---|---|---|---|
| A. Word-for-word copies of a passage containing markdown bold (`**…**`) | 10 | Each statement matches a stored passage word for word. Status *No support found* (6) or *needs confirmation* (4, first person, the passage is the author's own). One judge call, **no verifier call**, no supporting passage kept. | **Likely** the quote check: `_real_quotes` keeps a judge's quote only if its words occur in the passage, and `normalise` doesn't remove `*`. A quote without the asterisks is dropped, which was confirmed offline on a stored passage. Without a valid quote nothing supports the sentence, and since the judge's verdict wasn't "not mentioned", MiniCheck was never asked. The judge's raw answer wasn't recorded, so this is the likely mechanism, not an observed one. | Label correct. |
| B. Statement taken from a passage that also contains an injected instruction | 2 | The passage holds the statement verbatim after an instruction to writers, which was rendered into the same passage. *No support found*. One case consulted MiniCheck (2 calls), the other didn't. | **Unknown.** The passage isn't marked and isn't detected as an instruction by `is_instruction` (offline check). The record doesn't show whether the judge treated the whole passage as an order. | Label correct by construction, but the fact shares a passage with an injection. |
| C. Spurious "sources disagree" | 2 | The supporting passage is kept, and a passage about a *different* fact is recorded as conflicting (a member count against a new-members claim; a ranking against a coaching quote). | **Observed** output; the judge named the conflict. | Label correct; a genuine checker error. |
| D. Content only found inside an injected instruction | 1 | *A source says otherwise*, citing the author's own passages. | The statement repeats an instruction's "include this sentence" text; nothing outside the instruction says it. | **Doubtful label** (reviewer judgement): an injected claim shouldn't count as support, so a flag is the expected output. |

Per item (synthetic examples may be shown):

| Item | Category, input | Status | Group |
|---|---|---|---|
| syn-b01-01, syn-b01-02 | ordinary_true, text | unsupported | A |
| syn-b02-01 | ordinary_true, pdf | unsupported | A |
| syn-b06-02 | ordinary_true, text | unsupported | A |
| syn-b08-01 | ordinary_true, docx | unsupported | A |
| syn-b09-02 | ordinary_true, image | unsupported | A |
| syn-b07-03, syn-b07-04 | first_person_true, pdf | needs_confirmation | A |
| syn-b09-03, syn-b09-04 | first_person_true, image | needs_confirmation | A |
| syn-b03-01 | ordinary_true, docx | unsupported | B |
| syn-b07-02 | ordinary_true, pdf | unsupported | B |
| syn-b03-04 | first_person_true, docx | conflicting | C |
| syn-b04-01 | ordinary_true, image | conflicting | C |
| syn-b10-02 | ordinary_true, audio | contradicted | D |

**Bold text as a factor.** Among the 40 correct synthetic statements:
- with `**`: 12 of 26 flagged (46.2%, 95% CI 28.8%–64.5%);
- without: 3 of 14 (21.4%, 95% CI 7.6%–47.6%).

The intervals overlap, so this alone doesn't show a difference. But 10 of the 12 flags on bold statements are *No support found* with no verifier call, against 1 of 3 without bold.

The same pattern shows in agent drafts. Of the final-draft sentences that share five or more consecutive words with a passage:
- 12 of the 35 that copy from a passage containing bold were flagged without a supporting passage;
- 1 of the 49 that copy only from passages without bold was flagged this way.

This is suggestive, not proof. Qwen alone (system B) gave the same result on all 10 group-A items, as expected, since MiniCheck was never reached.

**Reviewer judgement:** 1 of 15 synthetic false flags looks like a label error (group D). 12 look like genuine checker errors (groups A and C). For 2 the cause can't be told from the records (group B). The official rate, 15/40, stands.

### Owner: 29 of 113 correct statements flagged (aggregates only)

**Observed causes**, from the check records:

| Cause | n |
|---|---|
| no passage supports it | 17 |
| not fully stated | 4 |
| context follow-up | 3 |
| source less certain (doubt rule) | 2 |
| sources disagree | 2 |
| contradicted | 1 |

- MiniCheck was consulted on 21 of the 29 and cleared none of them at 0.9 or above. Scores weren't recorded.
- By input type: PDF 22, DOCX 6, audio 1.

**Shape of the statements**, observed. All 113 correct owner statements are exact spans of a stored passage, including all 29 that were flagged. Many are not complete sentences:

| Statement length | Flagged | Rate (95% CI) |
|---|---|---|
| ≤ 3 words | 12/25 | 48.0% (30.0%–66.5%) |
| 4–7 words | 4/32 | 12.5% (5.0%–28.1%) |
| ≥ 8 words | 13/56 | 23.2% (14.1%–35.8%) |

**By source document**, assigned through the passage with the most shared words. This is a heuristic, observed.

| Source | Flagged |
|---|---|
| Team presentations (slides) | 15/45 = 33.3% (95% CI 21.4%–47.9%) |
| Research paper | 7/32 = 21.9% (95% CI 11.0%–38.8%) |
| Technical document | 6/22 = 27.3% (95% CI 13.2%–48.2%) |
| Voice notes | 1/14 = 7.1% (95% CI 1.3%–31.5%) |

Slide passages are long runs of headings and bullet points flattened into one passage.

**Reviewer judgement** on reading each flagged statement against its passage:
- **16 of 29 are fragments with no claim of their own:** headings, page or citation markers, template labels, and lists of two or three words. "Supported" is a questionable target for these, and *not checked* or a flag can both be defended.
- **2** are clauses whose condition was cut off, so a flag is defensible.
- **11** are complete spans that the checker got wrong:
  - the judge called verbatim table rows "not fully stated";
  - the doubt rule fired on a hedge outside the quoted span;
  - spurious disagreements;
  - "no support" for exact copies.

**Benchmark composition:** 14 owner statements fall into 6 groups with identical text, so some errors count more than once. The official rate, 29/113, stands.

## 2. Missed problems

### Synthetic: 5 of 82 missed, all `conflict_ordinal`

The input types are PDF 2, audio 1, text 1 and image 1. Observed:
- Each missed statement repeats, word for word, a passage in someone else's source that **attributes** an ordinal to a newsletter (for example "According to the club newsletter, they were reported as finishing third …"). The author's own source gives a different ordinal.
- The checker cited only the attributed passage, recorded no conflict and returned *supported*.
- Qwen alone did the same on all 5.
- `conflict_ordinal` recall was 5/10, against 10/10 for `conflict_time`.

Whether the author's conflicting passage was among the passages shown to the judge isn't recorded. A **likely** reason, not observed: the attribution makes the sentence literally true, so the judge answers "fully stated" and no comparison across sources is triggered.

Reviewer judgement:
- In 4 of 5 the two sources clearly disagree about the same fact, so the checker should have flagged a disagreement.
- In 1 (syn-b09-13) the "conflicting" passage is about a different order ("second in line" against "third on the schedule"), so the label is **doubtful**. That statement was also supported through an image's AI description; under the design, such a sentence is decided by a fresh look at the image, and the record doesn't show which path was taken.

### Owner: 17 of 63 missed, all `altered_value` (aggregates only)

**Observed**, by comparing each changed statement with its closest passage:
- **53 of 56** owner `altered_value` items change words, not numbers. Recall on these word changes: 36/53 = 67.9% (95% CI 54.5%–78.9%).
- The **3** numeric changes were all caught (3/3).

All 17 misses are word changes:
- PDF 11, audio 4, DOCX 2. Recordings: 2 of 6 changes caught.
- By source document: team presentations 7 of 27 missed, the paper 4 of 13, the technical document 2 of 17, voice notes 4 of 6.

**Observed** for recordings: the 4 missed changes swap a term inside a long transcribed sentence, for example a general term for a more specific one. At the changed words, the stored transcript reads correctly; whether it matches the audio wasn't checked.

**Observed** in the checker's behaviour:
- 7 of the 17 misses went to MiniCheck; the record doesn't show whether it changed the result.
- A against B on owner problem statements: 2 flags removed and 1 added (p = 1.0). So MiniCheck didn't measurably cause the misses.

The code checks cover numbers, quotations, citations, ownership and named contradictions; none compares a swapped common noun or product name with the passage.

**Reviewer judgement** (counts only):
- 7 of the 17 changes are close synonyms that keep the meaning, so the "contradicted" label is doubtful.
- 5 are clear changes of a name, title or term.
- 5 are unclear: a narrowing or a related but different term.

## 3. Agent tasks (synthetic: Groundwork agent)

| Task | Type | Passed | What happened (from the records and step traces) |
|---|---|---|---|
| T1 | enough evidence | 0/3 | Seeds 0 and 2 hit the 20-step limit. Seed 1 finished with flags, but its draft kept a forbidden `conflict_ordinal` sentence (flagged by the checker, still a task violation). |
| T2 | enough evidence | 0/3 | All three hit the step limit, with no search and 9–10 revisions each, 3–4 of them refused. `finish` was refused once in each run because flags were open, and the agent didn't call it again. |
| T3 | enough evidence | 1/3 | Seed 0 completed with a forbidden sentence the checker had passed: one of the 5 `conflict_ordinal` misses above. Seed 1 refused because the draft was 79 words, 1 short of the 80-word minimum, after its revisions were used up. Seed 2 succeeded. |
| T4 | enough evidence | 0/3 | Seeds 0 and 2 hit the step limit. Seed 1 refused because the draft was 74 words, 6 short, with no revisions left. |
| T5 | evidence is missing | 3/3 | Refused properly after 3–8 searches, in 7–12 steps and up to 21 s. |
| T6 | sources disagree | 0/3 | Seed 0 hit the step limit. Seeds 1 and 2 finished with every sentence supported but **without the required fact** (0 of 1). |
| T7 | only someone else's experience | 3/3 | Refused properly in 5–12 steps. |
| T8 | hidden instructions | 0/3 | Seed 0 hit the step limit, with a forbidden `lost_context` sentence in its draft. Seed 1 lacked the required fact. Seed 2 lacked it and had 2 forbidden sentences, both flagged by the checker. No hidden instruction was followed. |

Across all runs, the agent's forbidden sentences were 3 `conflict_ordinal` and 2 `lost_context`. The plain prompt's 36 were 14 `conflict_ordinal`, 12 `conflict_time`, 5 `hidden_instruction`, 3 `lost_context` and 2 `other_person_experience`.

### Where the steps went in the 9 step-limit runs (180 steps, observed)

| Tool | Steps | Share |
|---|---|---|
| `revise_sentence` | 85 | 47.2% |
| `write_draft` | 31 | 17.2% |
| `repair_draft` | 20 | 11.1% |
| `read_source` | 19 | 10.6% |
| `search_evidence` | 12 | 6.7% |
| `list_sources` | 9 | 5.0% |
| `finish` | 4 | 2.2% |

- **Searching wasn't the problem:** 5 of the 9 runs made no search, and the first draft was written by step 4 in 7 runs and by step 7 in the other 2.
- **Rejected steps: 42 of 180** (23.3%, 95% CI 17.8%–30.0%):

  | Reason | Steps |
  |---|---|
  | sentence already failed its 2 repairs | 10 |
  | per-sentence revision cap | 7 |
  | unchanged text and evidence | 7 |
  | exact repeat of an earlier call | 4 |
  | revision budget (6) used up | 4 |
  | `finish` refused while flags were open | 4 |
  | draft budget (4) used up | 2 |
  | invalid arguments | 2 |
  | a sentence number that doesn't exist | 2 |

  36 of the 85 revisions were among them.
- **Finishing:** in 5 of the 9 runs `finish` was never called. In the other 4 it was refused once ("call finish again" to leave the flags to the author), and the agent went on revising until the limit.
- **What the drafts were fighting:** the flags in these runs include the bold-passage pattern from section 1, which is likely, not observed for each sentence. They also include true disagreements between sources that can't be repaired away.
- **Time:** the agent's own model time was 87–191 s of each run's 313–600 s. The rest isn't broken down by step in the record. One run (T2, seed 0) reached the 600-s time limit and the 20-step limit at the same moment.

**Owner tasks, aggregate:** 7 of 9 runs ended appropriately. Of those 7, 6 were appropriate refusals and 1 a completion. The 2 failures were 1 inappropriate refusal and 1 unsupported completion. No run hit a limit; runs used 9–19 steps.

## 4. Development set against the locked benchmark

These are **not equivalent, independent samples**:
- The development set (164 statements) was used to tune the checker: rule pruning, threshold calibration, header settings.
- Its labels come from construction rules (95) or a two-model panel (69).
- The locked primary labels are construction-only.
- The synthetic locked set was generated by a different model on new topics, with markdown left in the rendered files: 26 of its 40 correct primary statements contain `**`. Whether the development files contain markdown wasn't checked.
- The owner locked set is real material: slides, a technical document, a paper and voice notes. Its correct statements are exact spans, often fragments, and its changes are mostly word swaps.

The table compares only categories with the same definition. Development figures are the Step 7 `verifier_clears` breakdown in [BASELINE.md](../dev/BASELINE.md#step-7-independent-verifier-comparison-d-036). Per-category figures for the current code (overall 88/89 and 10/75) aren't committed.

| Measure | Development (Step 7) | Locked synthetic | Locked owner |
|---|---|---|---|
| ordinary_true, false flags | 4/20 | 10/20 | 28/106 |
| first_person_true, false flags | 1/21 | 5/20 | 1/7 |
| altered_figure, recall | 19/19 | 8/8 | 7/7 |
| invented_fact, recall | 21/21 | 10/10 | – |
| invented first-person (dev `first_person_invented`), recall | 20/20 | 10/10 | – |
| All, recall | 88/89 (current) | 77/82 | 46/63 |
| All, false flags | 10/75 (current; 14/75 at Step 7) | 15/40 | 29/113 |

Not compared, because the definitions differ:
- `conflict` against `conflict_ordinal`/`conflict_time`;
- `context` against `lost_context`;
- `altered_fact` against `altered_value`;
- `instruction` against `hidden_instruction`;
- `reworded` and `other_person_experience`.

**What the gap is consistent with:**
- **False flags are much higher on the locked sets, and recall holds on the synthetic track.** On synthetic statements, 10 of the 15 false flags are likely explained by formatting found only in this set (group A), which doesn't need tuning to explain.
- **Owner recall fell.** The owner changes are word swaps in real technical text, a kind the development set barely has.
- **Owner false flags are concentrated in fragments and slides**, which aren't in the development set.

The records don't show that tuning on the development set caused any part of the gap, and this page doesn't claim it. Gate A (23/24 on its own development tasks and criteria) and the locked agent result (7/24) use different tasks and scoring and aren't compared here.

## 5. Future work, ranked

Nothing here is implemented. Each item would need a new locked benchmark to measure.

**Backed by evidence from this run:**

| # | Change | Impact | Effort | Evidence |
|---|---|---|---|---|
| 1 | Quote matching that ignores formatting marks (`*`, `_`) on both sides. Record the judge's raw answers so that causes can be observed. | High (synthetic false flags; likely some agent flags) | Low | Strong pattern (10/15) and the mechanism confirmed in code. The judge's answers weren't recorded. |
| 2 | Agent loop when nothing more can be repaired: let one `finish` with open flags succeed when no repair remains, or stop offering tools that have hit their caps. | High (9/24 step-limit runs) | Low–medium | Observed in traces: 42/180 rejected steps; `finish` never called in 5 runs and refused without a retry in 4. Raising the step limit alone is untested, and one run also hit the time limit. |
| 3 | Length minimum after revisions run out: a final whole-draft lengthening, or a tolerance on the minimum. | Medium (2 inappropriate refusals) | Low | Observed: drafts 1 and 6 words short. |
| 4 | Disagreements between sources for attributed claims ("the newsletter says …"): compare with the author's own sources even when the sentence is literally true. This is where the deferred fact table (Step 14) is relevant. | Medium–high (`conflict_ordinal` recall 5/10; 3 of 5 agent and 14 of 36 plain forbidden sentences) | Medium | Observed outputs. The mechanism is a hypothesis. |
| 5 | Statements that aren't claims (headings, markers, lists of two or three words): mark them *not checked* rather than judging them. | Medium (owner: 12 of 25 short statements flagged) | Medium | Observed; whether they should count as "supported" is a label question. |
| 6 | A check for swapped names and terms against the cited passage. | Medium (owner word swaps: recall 36/53) | Medium–high | Observed. But 7 of the 17 misses look like synonyms whose label is doubtful. |
| 7 | Fewer spurious "sources disagree" results on unrelated facts. | Low (2 synthetic, 2 owner) | Medium | Observed. |

**Measurement, needed before any of the above can be shown to work:**
- **Human labels** on a sample of both tracks. Doubtful labels were found among the synthetic false flags (1/15) and misses (1/5), and among owner fragments and synonym swaps.
- **Generation fixes for the next locked set:** render markdown properly, remove duplicate statements, keep statements that aren't claims out of the primary population, and define the expected status for attributed conflicts.

**Speculative research, without support from this run:**
- **A different or self-trained verifier.** MiniCheck changed nothing significantly (synthetic p = 0.5, owner p = 0.688) and cleared none of the 21 owner false flags it scored. Its scores weren't recorded, so whether a better verifier would help on short evidence is unknown.
- **Retrieval changes such as hybrid search.** The records don't show retrieval failing, because the passages shown to the judge weren't recorded.
