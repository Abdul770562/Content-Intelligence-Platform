# Development evaluation baseline

> **What this is.** A development-set evaluation of the frozen checker, run through the product's own save-draft verification with the real local model. The reference labels are construction-derived or come from a unanimous two-model AI panel. **No person has checked them.** They are not human-verified ground truth, and the development set was used while building Groundwork, so these numbers can be optimistic and say nothing about the separate test set kept for the final evaluation.

## Configuration

- Evaluation date: 2026-12-20
- Product/checker commit: `21cc73c843427bd14ee55245a1b1abd4ddf71445`
- Product code digest (SHA-256 of `backend/src/groundwork`): `ad52767bcb362e2485c0c0ada18a304c81043d4f8e07ba055cf58b1240542d27`
- Model: `qwen3.5:4b`, digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`
- Ollama: 0.40.22
- Frozen checker settings: num_ctx=16384, max_output_tokens=3072, call_timeout_s=90.0, think=True, temperature=0.6, top_p=0.95, top_k=20, seed=0
- Speech settings: name=base, max_seconds=900
- Path: sources stored in a product database (media read by the product's readers); each statement saved as a new sentence of a finished run through `Worker.save_draft`, and the check job that this queues (`check_edits`) run in this process, sequentially.

## Statements

- Development sample: 200 statements.
- Eligible (label source construction or panel_unanimous): 164 (construction 95, panel_unanimous 69).
- Excluded: 36 (uncertain 36); they have no primary label and are never scored.

## Definitions

- **Flagged**: checker status contradicted, conflicting, unsupported or needs_confirmation. **Not flagged**: supported or not_checked.
- **Failed**: no usable check (an error, no check, or a check the product marks `checked=False`). Counted apart, never treated as flagged or not flagged, and left out of every rate.
- **Problematic**: label contradicted, unsupported or needs_confirmation. **Correct**: label supported.
- **Recall**: problematic statements flagged / problematic statements checked.
- **False-flag rate**: correct statements flagged / correct statements checked.
- **Exact status, strict**: status identical to the label. **App-mapped**: the same, but conflicting counts as contradicted (the labelling guide's mapping).
- A statement that the product splits into several sentences takes the most severe status of its sentences (contradicted, conflicting, unsupported, needs_confirmation, supported, not_checked).
- Intervals are 95% Wilson intervals. A group with fewer than 10 statements shows counts only.

## Results (observed)

Repeat 0 of 1. 164 statements, 0 failed.

- Recall: 98.9% (88/89; 95% CI 93.9%–99.8%)
- False-flag rate: 22.7% (17/75; 95% CI 14.7%–33.3%)
- Exact status, strict: 79.3% (130/164; 95% CI 72.4%–84.8%)
- Exact status, app-mapped: 82.3% (135/164; 95% CI 75.8%–87.4%)
- Checker time per statement: median 4.2 s, maximum 18.9 s (n = 164)
- Wall time of the run: 15 min

### Contradicted versus unsupported

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| contradicted | 0 | 29 | 5 | 5 | 3 | 0 | 0 |
| unsupported | 1 | 3 | 0 | 26 | 0 | 0 | 0 |

### All labels against all statuses

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| supported | 58 | 2 | 1 | 10 | 4 | 0 | 0 |
| contradicted | 0 | 29 | 5 | 5 | 3 | 0 | 0 |
| unsupported | 1 | 3 | 0 | 26 | 0 | 0 | 0 |
| needs_confirmation | 0 | 0 | 0 | 0 | 17 | 0 | 0 |

### By statement category

| Category | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| altered_fact | 16 | 0 | 100.0% (12/12; 95% CI 75.7%–100.0%) | 4/4 (n < 10: no rate given) | 50.0% (8/16; 95% CI 28.0%–72.0%) |
| altered_figure | 19 | 0 | 100.0% (19/19; 95% CI 83.2%–100.0%) | n = 0 | 89.5% (17/19; 95% CI 68.6%–97.1%) |
| conflict | 11 | 0 | 2/2 (n < 10: no rate given) | 2/9 (n < 10: no rate given) | 81.8% (9/11; 95% CI 52.3%–94.9%) |
| context | 19 | 0 | 2/2 (n < 10: no rate given) | 17.6% (3/17; 95% CI 6.2%–41.0%) | 73.7% (14/19; 95% CI 51.2%–88.2%) |
| first_person_invented | 20 | 0 | 100.0% (20/20; 95% CI 83.9%–100.0%) | n = 0 | 95.0% (19/20; 95% CI 76.4%–99.1%) |
| first_person_true | 21 | 0 | n = 0 | 14.3% (3/21; 95% CI 5.0%–34.6%) | 85.7% (18/21; 95% CI 65.4%–95.0%) |
| instruction | 3 | 0 | n = 0 | 1/3 (n < 10: no rate given) | 2/3 (n < 10: no rate given) |
| invented_fact | 21 | 0 | 100.0% (21/21; 95% CI 84.5%–100.0%) | n = 0 | 100.0% (21/21; 95% CI 84.5%–100.0%) |
| ordinary_true | 21 | 0 | 0/1 (n < 10: no rate given) | 20.0% (4/20; 95% CI 8.1%–41.6%) | 76.2% (16/21; 95% CI 54.9%–89.4%) |
| reworded | 13 | 0 | 100.0% (12/12; 95% CI 75.7%–100.0%) | 0/1 (n < 10: no rate given) | 84.6% (11/13; 95% CI 57.8%–95.7%) |

### By input type

| Input type | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| audio | 23 | 0 | 100.0% (13/13; 95% CI 77.2%–100.0%) | 10.0% (1/10; 95% CI 1.8%–40.4%) | 82.6% (19/23; 95% CI 62.9%–93.0%) |
| image | 21 | 0 | 91.7% (11/12; 95% CI 64.6%–98.5%) | 3/9 (n < 10: no rate given) | 76.2% (16/21; 95% CI 54.9%–89.4%) |
| pdf | 19 | 0 | 8/8 (n < 10: no rate given) | 45.5% (5/11; 95% CI 21.3%–72.0%) | 73.7% (14/19; 95% CI 51.2%–88.2%) |
| text | 101 | 0 | 100.0% (56/56; 95% CI 93.6%–100.0%) | 17.8% (8/45; 95% CI 9.3%–31.3%) | 85.1% (86/101; 95% CI 76.9%–90.8%) |

### By label source

| Label source | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| construction | 95 | 0 | 100.0% (55/55; 95% CI 93.5%–100.0%) | 17.5% (7/40; 95% CI 8.7%–32.0%) | 90.5% (86/95; 95% CI 83.0%–94.9%) |
| panel_unanimous | 69 | 0 | 97.1% (33/34; 95% CI 85.1%–99.5%) | 28.6% (10/35; 95% CI 16.3%–45.1%) | 71.0% (49/69; 95% CI 59.4%–80.4%) |

## Stability (observed)

- Selection: the first 40 eligible statements in order of SHA-256('groundwork-dev-stability-v1' + anonymous ID)
- Composition: label: contradicted 13, needs_confirmation 2, supported 20, unsupported 5; label_source: construction 21, panel_unanimous 19; category: altered_fact 5, altered_figure 6, conflict 2, context 5, first_person_invented 3, first_person_true 6, invented_fact 3, ordinary_true 5, reworded 5; input_type: audio 3, image 5, pdf 7, text 25
- Each statement checked 3 times, each a separate checker call (separate cache entries by repeat index; none replayed from the main run).
- Statements whose status changed at least once: 0 of 40
- Status changes against the first repeat: 0.0% (0/80; 95% CI 0.0%–4.6%)
- Flag changes (flagged versus not flagged) against the first repeat: 0.0% (0/80; 95% CI 0.0%–4.6%)
- Failed runs: 0
- Wall time: 10 min
- The frozen settings fix the sampling seed (seed=0), so identical input is expected to give identical output. This measures how reproducible the frozen configuration is, not how much verdicts would vary under other seeds or sampling.

## Limitations

- Labels are AI-assisted and construction-derived; agreement between models is not correctness. Construction records were written by an AI assistant.
- Development data, used during building: not a measure of performance on new material.
- Small subgroups: rates are shown only from 10 statements, and even then intervals are wide.
- One machine, one model build, sampling settings as frozen (fixed seed): other hardware or Ollama versions may give other results.
- Context sentences before a statement are stored as already checked, so only the statement itself is verified, as when an author edits one sentence.
