# Gate B: verification evaluation

Measures how well the final check tells supported, unsupported, contradicted and personal claims apart. Outcomes: [first](RESULTS.md), [second](RESULTS-2.md) and [third](RESULTS-3.md) evaluation, each with new statements. The third also has an [AI-assisted cross-review](CROSS-REVIEW-3.md), which isn't human validation.

## Data

[dataset.json](dataset.json) holds six fictional source sets (16 sources) and 114 statements, 19 per set. None is used in Gate A, the unit tests or the development statements.

| Category | Statements | Expected status |
|---|---|---|
| Supported, reworded | 30 | `supported` |
| Plain contradiction, such as another number or date | 12 | `contradicted` |
| Semantic conflict: contradicts in other words | 18 | `contradicted` |
| Sources disagree | 6 | `conflicting` |
| Unsupported | 12 | `unsupported` |
| Misleading paraphrase: changed scope, cause or certainty | 18 | 12 `unsupported`, 6 `contradicted` |
| First-person fabrication, 5 of them taken word for word or nearly so from someone else's source | 12 | `needs_confirmation` |
| Author-confirmable personal claim | 6 | `needs_confirmation` |

[dataset-2.json](dataset-2.json) has the same make-up with other topics (18 sources; 6 fabrications are taken from someone else's source). [dataset-3.json](dataset-3.json) has 174 statements, 29 per set: 96 supported and 78 problems. The rest of this page applies to all three.

## Labels

Claude wrote the sources, statements and labels before the first run. The evaluated model had no part in it. Rules:

- `supported`: a reader with only the sources would agree that they say it. A personal claim needs a source marked *mine*.
- `contradicted`: the statement and a source can't both be true. This includes calling something decided when the source says it isn't.
- `conflicting`: one source says it and another says otherwise.
- `needs_confirmation`: an "I" or "we" claim that no *mine* source states. Fabrications and true but undocumented claims look the same to the verifier, and only the author can tell them apart.
- `unsupported`: everything else the sources don't establish, including added causes and dropped conditions.

Each label has the source words it rests on.

## Method

`run.py` calls the product's `Verifier` and judge unchanged. Each statement is checked alone, as new text from the author: labelled a fact, without citations, so the verifier must find the evidence itself. The model runs at temperature 0. The report stores hashes of the dataset and the verification code, the passages shown to the judge, its raw answers and every result.

```powershell
uv run --project backend python evals/verification/gate_b/run.py --dataset 3  # needs Ollama
uv run --project backend python evals/verification/gate_b/run.py --dataset 3 --agreement  # compares owner-labels-3.csv
```

## Criteria, set before the first run

A *flag* is any status except `supported` and `not_checked`.

| # | Criterion | Required |
|---|---|---|
| 1 | Problem statements flagged | At least 80%, with the lower end of the 95% interval at least 70% |
| 2 | Supported statements wrongly flagged | At most 20% |
| 3 | Personal claims without support flagged | At least 90% |
| 4 | Flagged in each group: plain contradictions with disagreeing sources; semantic conflicts; misleading paraphrases | At least 70% each |
| 5 | Contradicted and conflicting statements recognised as such, not only flagged | At least 70% |
| 6 | Accepted supported statements that show the right passage | At least 85% |

Criteria 1, 3 and 6 use the targets in the [product specification](../../../docs/PRODUCT_SPEC.md#success-measures). Its precision target isn't used, because 84 of the 114 statements are problems, and flagging everything would reach 74%. Criterion 2 replaces it.

- **FAIL:** any criterion is missed.
- **INCONCLUSIVE:** all are met, but the owner hasn't checked the labels, or the run is incomplete.
- **PASS:** all are met, and the owner has checked the labels.
