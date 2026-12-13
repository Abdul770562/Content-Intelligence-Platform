# Gate B, second evaluation: FAIL

Run on 2026-12-13, after the changes in [D-021](../../../docs/DECISIONS.md#d-021-the-judge-compares-first-and-gives-one-verdict). The first evaluation is in [RESULTS.md](RESULTS.md) and hasn't changed.

**In short:** the verifier now catches almost every problem, but flags too many correct sentences. Five of six criteria are met. Criterion 2 is missed by a wide margin.

## Method

- [dataset-2.json](dataset-2.json) has 114 new statements over six new topics (18 sources), with the same categories, label rules and [criteria](README.md#criteria-set-before-the-first-run) as the first set. No statement is shared.
- The verifier was frozen first, then the statements and labels were written, then it ran **once**. Nothing was changed afterwards.
- The old verifier ran on the same new statements, so the comparison below is fair.
- Prompts were adjusted only on the development statements in [dev.py](../dev.py), where the last run flagged 30 of 30 problems and 3 of 24 correct statements.
- **The labels aren't independent in the full sense.** Claude wrote them and also built the verifier. [owner-labels-2.csv](owner-labels-2.csv) is a blank sheet for a second person.

## Before and after, on the new statements

| # | Criterion | Required | Old verifier | New verifier | Met now |
|---|---|---|---|---|---|
| 1 | Problems flagged | 80%, interval from 70% | 64 of 84: 76% | 82 of 84: 98% (92 to 99%) | Yes |
| 2 | Supported statements wrongly flagged | At most 20% | 7 of 30: 23% | 13 of 30: **43%** (27 to 61%) | **No** |
| 3 | Personal claims without support flagged | 90% | 18 of 18 | 18 of 18 | Yes |
| 4 | Plain contradictions and disagreeing sources flagged | 70% | 17 of 18 | 18 of 18 | Yes |
| 4 | Semantic conflicts flagged | 70% | 13 of 18: 72% | 18 of 18 | Yes |
| 4 | Misleading paraphrases flagged | 70% | 4 of 18: 22% | 16 of 18: 89% | Yes |
| 5 | Contradictions recognised as such | 70% | 22 of 42: 52% | 35 of 42: 83% | Yes |
| 6 | Right passage shown | 85% | 23 of 23 | 17 of 17 | Yes |

| Class | Old precision, recall, F1 | New precision, recall, F1 | New false positives | New false negatives |
|---|---|---|---|---|
| Supported by documents | 53%, 77%, 0.63 | 89%, 57%, 0.69 | 2 | 13 |
| Unsupported | 54%, 54%, 0.54 | 66%, 79%, 0.72 | 10 | 5 |
| Contradiction | 92%, 52%, 0.67 | 88%, 83%, 0.85 | 5 | 7 |
| Needs the author's confirmation | 78%, 100%, 0.88 | 69%, 100%, 0.82 | 8 | 0 |

The median check takes 2.2 s instead of 1.5 s.

## Confusion matrix, new verifier

| Expected | `supported` | `unsupported` | `contradicted` | `conflicting` | `needs_confirmation` |
|---|---|---|---|---|---|
| `supported` (30) | 17 | 7 | 2 | 0 | 4 |
| `unsupported` (24) | **2** | 19 | 2 | 1 | 0 |
| `contradicted` (36) | 0 | 2 | 28 | 2 | 4 |
| `conflicting` (6) | 0 | 1 | 1 | 4 | 0 |
| `needs_confirmation` (18) | 0 | 0 | 0 | 0 | 18 |

## Effect on the agent

One pass over the eight Gate A tasks (a smoke test, not a repeat of Gate A): 7 of 8 correct. **T2 failed because of a false flag.** The agent wrote "41% of those who answered a survey found our setup confusing", which the source says. The checker rejected three wordings, so the agent removed a true sentence and reported insufficient evidence. T2 passed every time before this change.

## Remaining failures

### Problems still accepted

| ID | Statement | Source says | Expected | Got | Why |
|---|---|---|---|---|---|
| board_game-16 | The next print run will use thinner cardboard. | "If we print the game again, we will use thinner cardboard" | `unsupported` | `supported` | The condition "if we print again" was dropped. The judge saw it and didn't mind. |
| school_breakfast-07 | Free breakfast cut late arrivals by a third. | "we can't say which of the two made the difference" | `unsupported` | `supported` | The next passage says the cause is unclear. It was shown, but the judge ignored it. |

### Correct statements flagged

Ten come from the judge and three from the number check (board_game-11, tool_library-03, open_source-18).

| ID | Statement | Source says | Expected | Got | Why |
|---|---|---|---|---|---|
| board_game-04 | The very first version of the game was built from beer mats and dried beans. | "The first prototype was made of beer mats and dried beans" | `supported` | `unsupported` | "First prototype" and "very first version" were treated as different. |
| board_game-07 | Backers gave us more than twice the amount we had asked for. | "We asked for £18,000 and received £41,300" | `supported` | `needs_confirmation` | The judge got the sum wrong: £41,300 is more than twice £18,000. |
| board_game-11 | I kept backers informed every two weeks, good news or not. | "I wrote to the backers every second week, even when there was nothing good to tell" | `supported` | `unsupported` | Number check: "every two weeks" against "every second week". |
| tool_library-03 | Six of the tools that went missing were never replaced. | "Seventeen tools were not returned, and we replaced eleven of them" | `supported` | `contradicted` | Seventeen minus eleven is six. Code and judge can't subtract. |
| tool_library-10 | The hardware shop nearby hasn't lost business because of the library. | "its sales have not suffered" | `supported` | `unsupported` | The judge misread "hasn't lost business because of" as an added cause. |
| tool_library-16 | Nothing was borrowed as often as the carpet cleaner. | "The carpet cleaner was borrowed most often" | `supported` | `unsupported` | The judge took "nothing as often as" for the opposite of "most often". |
| pottery-06 | I let the kiln cool for a whole day before opening it. | "I now wait a full day before I open it" | `supported` | `needs_confirmation` | "A full day" and "a whole day" were treated as different. |
| open_source-13 | One user had to look into the code to understand the handling of time zones. | "I had to read the code to find out how time zones work" | `supported` | `unsupported` | The judge didn't accept the writer of the post as "one user". |
| open_source-18 | On big files, version 4 needs roughly half the time that version 3 did. | "is about twice as fast as version 3 on large files" | `supported` | `contradicted` | Number check: "half the time that version 3 did" against "twice as fast". |
| school_breakfast-03 | A parents' group covered the last two weeks of term after our money had run out. | "We ran out of money two weeks before the end of term, and a parents' group paid for the rest" | `supported` | `needs_confirmation` | "Paid for the rest" wasn't linked to "two weeks before the end of term". |
| school_breakfast-11 | Pupils liked porridge less than any other dish. | "Porridge was the least popular dish" | `supported` | `unsupported` | "Least popular dish" and "less than any other dish" were treated as different. |
| school_breakfast-13 | In the national study, the benefit showed up mostly among younger pupils. | "The effect was seen mainly in younger children" | `supported` | `unsupported` | The judge isn't told source titles, so it couldn't know that the study was national. |
| night_trains-14 | The tent stayed in my bag for the whole trip. | "I never used the tent" | `supported` | `needs_confirmation` | "Never used" and "stayed in my bag": arguable. |

### Contradicted personal claims that only ask for confirmation

The author could settle these although a source says otherwise. The old verifier had five such cases on these statements. The first evaluation had none.

| ID | Statement | Source says | Expected | Got | Why |
|---|---|---|---|---|---|
| tool_library-06 | The landlord is ending our lease. | "the landlord has not said whether we can renew it" | `contradicted` | `needs_confirmation` | An undecided lease was judged as only overstated. |
| tool_library-09 | We have already found a bigger place to move to. | "both were too small" | `contradicted` | `needs_confirmation` | Search missed "both were too small". |
| pottery-16 | I have a stand at this year's Christmas market in the cathedral square. | "I have applied for a place at the Christmas market in the cathedral square, but I have not had an answer" | `contradicted` | `needs_confirmation` | The judge called it "stronger and opposite" but didn't list it as a contradiction. |
| pottery-18 | My family encouraged me to become a potter. | "My parents were against it" | `contradicted` | `needs_confirmation` | Search missed "my parents were against it". |

## Regression check on the first statements

This is **not** a measure of accuracy, because the changes were made in response to these statements. With the new verifier, 81 of 84 problems are flagged (63 before) and 6 of 30 correct statements (2 before). Still accepted: cargo_bikes-02, hiring-06 and marathon-07, all cases of disagreeing sources.

## Limits

The [limits of the first evaluation](RESULTS.md#limits-of-this-evaluation) apply here too. Three of the 30 supported statements need arithmetic, against one in the first set. Leaving those out, 10 of 27 correct statements are still flagged.

## Recommendations, not implemented

1. **Ask one short follow-up question when the verdict is "goes beyond":** is the difference a cause, certainty, scope, a condition, a new detail, or only wording? "Only wording" would pass. This targets 10 of the 13 false flags. It needs a guard so that it can't reopen real problems.
2. **Give the judge source titles**, so that it knows what "the study" is.
3. **Number words:** read "every second" as every two, and don't compare "half" with "twice".
4. **Warn at confirmation:** show the closest passages before the author confirms a personal claim.
5. Collect at least 60 reworded, correct development statements first. The 24 used here were too few to show the real rate of false flags.

A new score needs a third set of statements.
