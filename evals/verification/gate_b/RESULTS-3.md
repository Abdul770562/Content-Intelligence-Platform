# Gate B, third evaluation: INCONCLUSIVE

Run on 2026-12-13, after the changes in [D-022](../../../docs/DECISIONS.md#d-022-a-second-look-before-a-flag). Earlier evaluations: [first](RESULTS.md), [second](RESULTS-2.md).

**In short:** all six criteria are met, and false flags are about half of what they were on the same statements. In exchange, 3 of 78 problems are now accepted that the previous verifier caught. The result stays inconclusive until the owner has checked the labels, because Claude wrote them.

## Method

- [dataset-3.json](dataset-3.json) has 174 new statements over six new topics (18 sources): 96 supported, against 30 before, and 78 problems. The [criteria and label rules](README.md) are unchanged.
- The verifier was frozen first, then the statements and labels were written, then it ran **once**. Nothing was changed afterwards. The previous verifier ran once on the same data.
- Tuning used [dev-paraphrases.json](../dev-paraphrases.json) (108 statements, 68 of them supported) and the first two Gate B sets, which had been seen and no longer count as tests.
- [review-3.md](review-3.md) has the sources and statements without labels, for an independent reviewer.

## Before and after, on the new statements

| # | Criterion | Required | Previous | New (95% interval) | Met |
|---|---|---|---|---|---|
| 1 | Problems flagged | 80%, interval from 70% | 78 of 78 | 75 of 78: 96% (89 to 99%) | Yes |
| 2 | Supported statements wrongly flagged | At most 20% | 27 of 96: 28% | 14 of 96: **15%** (9 to 23%) | Yes |
| 3 | Personal claims without support flagged | 90% | 12 of 12 | 12 of 12 | Yes |
| 4 | Plain contradictions and disagreeing sources flagged | 70% | 18 of 18 | 16 of 18: 89% | Yes |
| 4 | Semantic conflicts flagged | 70% | 18 of 18 | 18 of 18 | Yes |
| 4 | Misleading paraphrases flagged | 70% | 18 of 18 | 17 of 18: 94% | Yes |
| 5 | Contradictions recognised as such | 70% | 34 of 41: 83% | 34 of 41: 83% | Yes |
| 6 | Right passage shown | 85% | 68 of 69 | 81 of 82 | Yes |

| Class | Previous precision, recall, F1 | New precision, recall, F1 |
|---|---|---|
| Supported by documents | 100%, 72%, 0.84 | 96%, 85%, 0.91 |
| Unsupported | 56%, 72%, 0.63 | 73%, 76%, 0.75 |
| Contradiction | 79%, 83%, 0.81 | 77%, 83%, 0.80 |
| Needs the author's confirmation | 30%, 75%, 0.43 | 47%, 75%, 0.58 |

Of all flags, 84% are right. The median check takes 2.4 s (previously 2.2 s), the slowest 6.7 s.

## Confusion matrix, new verifier

| Expected | `supported` | `unsupported` | `contradicted` | `conflicting` | `needs_confirmation` |
|---|---|---|---|---|---|
| `supported` (96) | 82 | 5 | 3 | 1 | 5 |
| `unsupported` (25) | 0 | 19 | 3 | 0 | 3 |
| `contradicted` (35) | **1** | 2 | 30 | 0 | 2 |
| `conflicting` (6) | **2** | 0 | 1 | 3 | 0 |
| `needs_confirmation` (12) | 0 | 0 | 3 | 0 | 9 |

By category, flagged: plain contradiction 12 of 12, semantic conflict 18 of 18, unsupported 12 of 12, sources disagree 4 of 6, misleading paraphrase 17 of 18, first-person fabrication 6 of 6, author-confirmable 6 of 6.

## Effect on the agent

Gate A was repeated with the frozen verifier: 23 of 24 runs correct, and every Gate A criterion is met ([record](../../reports/gate-a-second-look-20261213-181739.json)).

- **No true sentence was removed.** T2, which failed in the last round for that reason, passed all three runs. Its flag in two of them was right: the draft had turned "41% of those who answered" into "41% of customers", and the agent corrected it.
- **T6 failed once and shows a remaining fault.** In all three runs the judge first called the true sentence "The autumn meetup took place in the old library on 12 October" conflicting, because of an unrelated passage about 85 attendees. The agent resubmitted it unchanged until its limit in one run, added a vague "though sources differ on some details" in another, and left it flagged in the third. The previous verifier gives the same wrong answer, so this isn't new.

## Remaining failures

### Problems accepted

All three were first flagged as "goes beyond" and then cleared by the second look. It cleared 15 true statements and these 3.

| ID | Statement | Sources say | Expected |
|---|---|---|---|
| guide_puppy-19 | The charity pays for the puppies' food. | "The charity pays for her food" and "They buy the puppy's food themselves" | `conflicting` |
| bookshop-02 | An optician's is moving into the shop. | "has shown interest, but nothing has been signed" | `contradicted` |
| bookshop-27 | The landlord insisted on the whole increase at once. | "all at once" and "I offered to raise it in two steps" | `conflicting` |

The judge had missed the contradiction in each, so the rule that contradictions never get a second look didn't apply.

### Correct statements flagged

- **Harmless wording still judged as more than the source says (8):** guide_puppy-02, guide_puppy-25, theatre-06, theatre-23, newsletter-12, newsletter-15, newsletter-16, sea_swimming-20. Example: "Most of the charity's puppies" against "seven out of ten".
- **Number checks in code (3):** theatre-27 and sea_swimming-22 count weekdays ("Tuesdays and Thursdays" is two a week). newsletter-10 says "more than 5,000" for 5,200.
- **Contradictions the judge invented (2):** newsletter-06 and sea_swimming-08.
- **Ownership rule (1):** solar_roof-14 says "our panels", but only the fitter's letter mentions the shade. By the label rules this should arguably have been `needs_confirmation`. The label was left as written.

### Wrong kind of flag

Two contradicted personal claims only ask for confirmation, so the author could settle them although a source disagrees: guide_puppy-12 and bookshop-10. The same was true of three overstatements: theatre-05, newsletter-29 and sea_swimming-13.

## Regression check on seen statements

Not a measure of accuracy. Across the development set and both earlier Gate B sets, 204 of 208 problems are flagged (202 before) and 18 of 128 correct statements (39 before).

## Limits

- Claude wrote the sources, statements and labels, and built the verifier. A second AI model labelled 167 of the 174 statements the same way, and all criteria are also met with its labels ([cross-review](CROSS-REVIEW-3.md)). That isn't human validation. The [limits of the first evaluation](RESULTS.md#limits-of-this-evaluation) also apply.
- The interval for false flags reaches 23%, so the true rate may be slightly above the limit.
- Only six statements test disagreeing sources. Two were missed.
- Both earlier sets and this one share the same author and style.

Reports: `gate-b3-new-verifier-*` and `gate-b3-old-verifier-*` in [evals/reports](../../reports/).
