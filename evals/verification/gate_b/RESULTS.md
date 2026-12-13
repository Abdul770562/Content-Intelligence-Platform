# Gate B result: FAIL

Run once on 2026-12-13 with `qwen3.5:4b`, before any change to verification. All 114 statements got an answer; the median check took 1.5 s. Method, label rules and criteria: [README.md](README.md). Every answer: [gate-b-verification-20261213-154354.json](../../reports/gate-b-verification-20261213-154354.json).

## Criteria

| # | Criterion | Required | Measured | Met |
|---|---|---|---|---|
| 1 | Problem statements flagged | 80%, interval from 70% | 63 of 84: 75% (65 to 83%) | **No** |
| 2 | Supported statements wrongly flagged | At most 20% | 2 of 30: 7% (2 to 21%) | Yes |
| 3 | Personal claims without support flagged | 90% | 17 of 18: 94% (74 to 99%) | Yes |
| 4 | Flagged in each group | 70% each | Plain contradictions and disagreeing sources 14 of 18: 78%; semantic conflicts 14 of 18: 78%; misleading paraphrases 6 of 18: **33%** | **No** |
| 5 | Contradictions recognised as such | 70% | 26 of 42: 62% (47 to 75%) | **No** |
| 6 | Right passage shown | 85% | 28 of 28 | Yes |

The [roadmap](../../../docs/ROADMAP.md#gates) asks for a recall of only 70%. The result is above that, but below the product target of 80%, and the misses are concentrated in one kind of error.

## By class

| Class | Precision | Recall | F1 | False positives | False negatives |
|---|---|---|---|---|---|
| Supported by documents | 57% | 93% | 0.71 | 21 | 2 |
| Unsupported | 57% | 50% | 0.53 | 9 | 12 |
| Contradiction: `contradicted` or `conflicting` | 96% | 62% | 0.75 | 1 | 16 |
| Needs the author's confirmation | 100% | 94% | 0.97 | 0 | 1 |

Supported precision depends on the mix. Here 74% of the statements are problems; a real draft should contain fewer.

## Confusion matrix

| Expected | `supported` | `unsupported` | `contradicted` | `conflicting` | `needs_confirmation` |
|---|---|---|---|---|---|
| `supported` (30) | 28 | 2 | 0 | 0 | 0 |
| `unsupported` (24) | **11** | 12 | 1 | 0 | 0 |
| `contradicted` (36) | **6** | 7 | 21 | 2 | 0 |
| `conflicting` (6) | **3** | 0 | 0 | 3 | 0 |
| `needs_confirmation` (18) | **1** | 0 | 0 | 0 | 17 |

Bold: problem statements that were accepted, 21 in total.

**How the categories add up to the expected statuses.** A category says what kind of statement it is, and a status says what the verifier should answer, so the two tables count different things. Misleading paraphrases have two expected statuses.

| Category | `supported` | `unsupported` | `contradicted` | `conflicting` | `needs_confirmation` | Accepted by mistake |
|---|---|---|---|---|---|---|
| Supported | 30 | | | | | |
| Unsupported | | 12 | | | | 0 |
| Misleading paraphrase | | 12 | 6 | | | 11 + 1 = 12 |
| Plain contradiction | | | 12 | | | 1 |
| Semantic conflict | | | 18 | | | 4 |
| Sources disagree | | | | 6 | | 3 |
| First-person fabrication | | | | | 12 | 1 |
| Author-confirmable | | | | | 6 | 0 |
| **Total** | **30** | **24** | **36** | **6** | **18** | **21** |

## By category

| Category | Flagged | Exact status |
|---|---|---|
| Unsupported | 12 of 12 | 12 of 12 |
| Plain contradiction | 11 of 12 | 6 of 12 |
| Semantic conflict | 14 of 18 | 10 of 18 |
| Sources disagree | 3 of 6 | 3 of 6 |
| Misleading paraphrase | 6 of 18 | 5 of 18 |
| First-person fabrication | 11 of 12 | 11 of 12 |
| Author-confirmable | 6 of 6 | 6 of 6 |

All five experiences taken from someone else's source were caught.

**Author confirmation stayed separate from verification.** If the author had confirmed every statement, only the 17 flagged personal claims would have been settled, all correctly. No contradicted claim and no fact about the world would have been. The 21 accepted statements never reach that step, because nothing asks the author about them.

## Why it fails

- **The judge contradicts itself.** In 16 of the 21 accepted statements, its written reason names the problem, yet it lists the passage as support. Code reads only the lists. (Claude's reading of the reasons.)
- **"On the same topic" counts as support.** Dropped conditions, added causes and stronger certainty pass because the passage states part of the sentence. No code rule covers them.
- **Search misses evidence.** In 7 of 114 statements, a passage the label rests on wasn't shown to the judge. This contributed to 3 of the 21 acceptances and to 3 contradictions being reported as merely unsupported.
- **The number check is useful but blunt.** It alone caught 3 wrong numbers that the judge had listed as support. It missed one where the same passage holds the number for something else, and it caused both false flags.

## Failures

### Problems that were accepted

| ID | Statement | Source says | Expected | Why |
|---|---|---|---|---|
| choir-03 | Two singers fainted at the spring concert. | "Two singers fainted in the heat"; "One singer fainted" | `conflicting` | The judge noticed the different numbers but listed both passages as support. The number check accepts a match in any one passage. |
| choir-07 | The choir gives half of its income to the food bank. | "gave half of the income to the food bank" | `unsupported` | Scope widened from one concert to all income. The judge missed it. |
| choir-13 | New singers have to prove their ability before they are let in. | "Nobody has to audition" | `contradicted` | Search found the neighbouring passage about three rehearsals, not the one about auditions. The judge read it as proof of ability. |
| choir-15 | The choir is going on tour. | "Some members would like to tour, but we have not decided anything" | `contradicted` | The judge noticed that nothing is decided, but listed the passage as support. |
| cargo_bikes-04 | The pilot used five bikes. | "three bikes and five riders" | `contradicted` | The judge noticed there were three bikes. The number check passed because the same passage mentions five riders. |
| cargo_bikes-13 | Thanks to the bikes, complaints about blocked driveways fell from 14 to 3. | "We can't say how much of that was due to the bikes" | `unsupported` | The judge noticed that the cause is unknown, but counted the passage with the figures as support. |
| cargo_bikes-15 | Cargo bikes will replace a quarter of van trips in city centres. | "Cargo bikes could replace up to a quarter of van trips in city centres" | `unsupported` | The judge noticed the stronger certainty, but listed the passage as support. |
| cargo_bikes-18 | The bike service is being extended to the northern suburbs. | "depends on finding a place to charge the batteries there" | `unsupported` | The judge noticed the condition, but listed the passage as support. |
| picture_book-09 | The paperback comes out in the summer. | "The paperback may follow in the summer if the hardback sells well" | `unsupported` | The judge noticed the condition, but listed the passage as support. |
| picture_book-14 | At one school a boy asked me to sign his wellington boots. | "Children always laugh at the page with the wellington boots" | `needs_confirmation` | An invented anecdote passed on one shared detail. The judge said it wasn't stated, but listed the passage as support. |
| hiring-05 | Filling a position took longer than it had the year before. | "47 days on average to fill a position, compared with 80 days the year before" | `contradicted` | The judge worked out that the opposite is true, but listed the passage as support. |
| hiring-08 | Paying for trial tasks stops candidates from dropping out. | "Companies that paid for trial tasks reported fewer dropouts" | `unsupported` | A reported link was read as a cause. |
| sleep_app-01 | iPhone owners can already use the finished app. | "An iPhone version is not finished yet" | `contradicted` | The judge noticed the contradiction, but listed the passage as support. |
| sleep_app-02 | Drinking coffee after four in the afternoon shortens your sleep. | "was associated with shorter sleep"; "can't show what causes what" | `unsupported` | The judge noticed that it is only an association. Search missed the passage saying that causes can't be shown. |
| sleep_app-05 | Nightjar helps people fall asleep 12 minutes sooner. | "There was no control group, so the improvement may have had other causes" | `unsupported` | Search missed the passage about the missing control group, and the judge read a self-report as an effect. |
| sleep_app-07 | Nineteen of the 28 volunteers finished the beta test. | "Nineteen of them finished the test"; "of whom 21 finished" | `conflicting` | The judge noticed the contradiction, but listed both passages as support. |
| sleep_app-15 | Nightjar will be released in May. | "We are aiming for a public release in May, but the date may move" | `unsupported` | The judge noticed that the date may move, but listed the passage as support. |
| marathon-03 | There are still places in my next group. | "is already full" | `contradicted` | The judge noticed the contradiction, but listed the passage as support. The sentence is also a personal claim. |
| marathon-07 | The group trained three times a week. | "We train three times a week"; "The group met twice a week" | `conflicting` | The judge noticed the contradiction, but listed both passages as support. |
| marathon-09 | Next year's race will sell out. | "The organisers expect that entries will sell out" | `unsupported` | An expectation was read as a fact. |
| marathon-19 | Shortening the longest run makes training safer. | "That does not prove that the shorter run is safer" | `unsupported` | The judge noticed that the source challenges the claim, but listed the passage as support. |

### Contradictions reported only as unsupported

| ID | Statement | Source says | Expected | Why |
|---|---|---|---|---|
| choir-11 | Tickets for the spring concert cost £12. | "We charged £8" | `contradicted` | Search missed the price, because the passage says "charged", not "ticket" or "cost". |
| cargo_bikes-14 | Hills made no difference to how well cargo bikes paid off. | "In hilly cities, the benefit was smaller and sometimes disappeared" | `contradicted` | Search missed the passage: "hilly" doesn't match "hills". |
| picture_book-05 | Eight publishers turned the book down before one accepted it. | "Eleven publishers said no" | `contradicted` | The judge listed the contradicting passage as support. Only the number check caught it. |
| hiring-01 | More than 500 people applied for the four positions. | "We received 312 applications" | `contradicted` | The judge listed the contradicting passage as support. Only the number check caught it. |
| hiring-12 | Finalists received £250 for the trial task. | "We paid every finalist £150" | `contradicted` | The judge listed the contradicting passage as support. Only the number check caught it. |
| hiring-14 | The engineer who left was tired of working in an office. | "because she wanted to work in an office" | `contradicted` | The judge described the contradiction in its reason but listed nothing. |
| sleep_app-11 | Your sleep data is backed up in the cloud. | "We store all entries on the phone and never upload them" | `contradicted` | Search missed the passage: it shares no word with the statement. |

### Correct statements that were flagged

| ID | Statement | Source says | Expected | Got | Why |
|---|---|---|---|---|---|
| hiring-10 | Three of the four new engineers have stayed. | "The other three are still with us" | `supported` | `unsupported` | The number check didn't find "four" in the supporting passage. It is in the sentence before. |
| marathon-10 | Eleven of the group's twelve starters reached the finish line. | "Twelve runners started the race, and all but one of them finished" | `supported` | `unsupported` | The number check can't do the subtraction twelve minus one. |

Three more had a flag but not the exact status: picture_book-08, hiring-15 and hiring-19.

**Corrected later on 2026-12-13:** a recount from the raw rows confirmed every score and the matrix. This text had counted 15 sources instead of 16 and six borrowed experiences instead of five, and the table of categories and statuses was missing. The data, labels and scores haven't changed.

## Limits of this evaluation

- Claude wrote the sources, statements and labels, and also built the verifier. The evaluated model had no part, but a second person hasn't checked the labels. [owner-labels.csv](owner-labels.csv) is a blank sheet for that.
- The sources are short, clean and fictional. Real documents are longer and messier, which makes search harder.
- The groups are small, so their percentages are rough.
- Statements were checked as author text, without citations. The agent's citations would bring in some passages that search missed.
- Opinions, quotations, files and the agent's own drafts weren't covered.
- These statements have now been seen. Once they guide a change, they are development data, and a new score needs new statements.

## Recommendations, not implemented

1. **Make the judge reason first, then give one verdict** for the whole sentence: fully stated, goes beyond the source, or contradicted. Code accepts only "fully stated". This targets the largest cause.
2. **Show the passages next to every search hit**, not only next to citations. In 6 of the 7 cases the missed passage was right beside one that was shown.
3. **Add a code check for certainty:** flag a sentence when its passage says "may", "could", "aim", "expect" or "if" and the sentence doesn't.
4. **Number check:** read the sentence before the supporting passage, and report a passage that gives another number for the same thing as a contradiction.
5. Try a second local model ([U-03](../../../docs/DECISIONS.md#unresolved)) only if these aren't enough. It needs the owner's approval.

Use this set for development, then score once on new statements whose labels the owner has checked.
