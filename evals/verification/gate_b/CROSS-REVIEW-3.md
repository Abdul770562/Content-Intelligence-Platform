# Gate B, dataset 3: AI-assisted cross-review

**This isn't human validation.** A second AI model labelled all 174 statements ([its labels](independent-review-3-labels.csv)). They are compared here with the original labels, which Claude wrote. The owner's check is still open, and the official scores in [RESULTS-3.md](RESULTS-3.md) haven't changed.

## Agreement

| | Statements |
|---|---|
| Same label | 167 of 174 (96%); Cohen's kappa 0.94 |
| Different label | 7 of 174 (4%) |
| Of those, disagree on whether the statement is supported at all | 3 |

## Disagreements

| ID | Statement | Original | Second model | What the sources say | Verifier said |
|---|---|---|---|---|---|
| newsletter-23 | The newsletter has existed for three years. | `conflicting` | `supported` | Author: "After three years it has 5,200 readers." Map dealer: "This newsletter has been running for five years." | `contradicted` |
| bookshop-27 | The landlord insisted on the whole increase at once. | `conflicting` | `supported` | Author: "wanted 40 per cent more rent, all at once". Landlord: "I offered to raise it in two steps, but the shop did not want that." | `supported` |
| sea_swimming-13 | Swimming in the sea makes me sleep better. | `unsupported` | `supported` | "I sleep better on swimming days, but that may be the early start." | `needs_confirmation` |
| guide_puppy-18 | A stranger on the bus once gave Biscuit a scarf. | `needs_confirmation` | `unsupported` | Nothing. The statement has no "I" or "we". | `contradicted` |
| newsletter-26 | The more time I put into an issue, the better it does. | `contradicted` | `unsupported` | "Issues that I worked on for days often got little response." | `contradicted` |
| bookshop-02 | An optician's is moving into the shop. | `contradicted` | `unsupported` | "A chain of opticians has shown interest, but nothing has been signed." | `supported` |
| bookshop-04 | All of the new shops in the town centre sell food. | `contradicted` | `unsupported` | "Most of the new ones sell food." | `unsupported` |

Claude's reading, which isn't neutral because it wrote the original labels: in the first three, the second model passes over a source or caveat that says otherwise. It is right about guide_puppy-18 under the written label rules. The last three are a matter of degree.

## Criteria against the second model's labels

The verifier's saved answers were scored again. Nothing was rerun. The three statements that the second model calls supported count as supported ones here, and leave their problem groups.

| # | Criterion | Required | Original labels | Second model's labels | Met |
|---|---|---|---|---|---|
| 1 | Problems flagged | 80%, interval from 70% | 75 of 78: 96% | 73 of 75: 97% (91 to 99%) | Yes |
| 2 | Supported statements wrongly flagged | At most 20% | 14 of 96: 15% | 16 of 99: 16% (10 to 25%) | Yes |
| 3 | Personal claims without support flagged | 90% | 12 of 12 | 12 of 12 | Yes |
| 4 | Plain contradictions and disagreeing sources flagged | 70% | 16 of 18 | 15 of 16 | Yes |
| 4 | Semantic conflicts flagged | 70% | 18 of 18 | 18 of 18 | Yes |
| 4 | Misleading paraphrases flagged | 70% | 17 of 18 | 16 of 17 | Yes |
| 5 | Contradictions recognised as such | 70% | 34 of 41: 83% | 32 of 36: 89% | Yes |
| 6 | Right passage shown | 85% | 81 of 82 | 82 of 83 | Yes |

The previous verifier still misses criterion 2 with these labels: 30 of 99 supported statements flagged (30%).

## What this shows, and what it doesn't

- The result doesn't depend on the few labels that the two models read differently.
- Two AI models can share the same blind spots, so their agreement isn't proof that the labels are right.
- The review came without explanations or the name of the model, so neither is recorded here.
