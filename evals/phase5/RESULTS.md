# Phase 5 results

> Labels are construction-derived (primary) or model-assisted; **no person has verified them**. One run, one seed set, limited samples. The synthetic and owner tracks have different origins and are reported apart. Owner-track results are aggregates only.

## Evaluation identity

- Application commit: `6e745dde81ea48b4acd3576aa0af5c715a0d825c`
- Runner commit: `7e1e9753d2a1a95f2987d2ddfb033b4188c93088`
- Registration commit: `ef74e36b3f68d14f1de1e6154756c66023c9b603`
- Benchmark manifest SHA-256: `ddc9f30b26d7715350d2ab28566a3def76c2a794a193da306b052cb451136af4`
- Run: completed; started 2026-12-29T07:08:57+00:00, ended 2026-12-29T12:40:03+00:00; resumes: 0
- python: 3.12.8
- os: Windows-11-10.0.26300-SP0
- cpu: Intel64 Family 6 Model 186 Stepping 2, GenuineIntel
- gpu: NVIDIA GeForce RTX 4060 Laptop GPU, 572.61, 8188 MiB
- ram_total_gb: 15.7
- ollama: {'model': 'qwen3.5:4b', 'model_digest': 'd8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04', 'ollama_version': '0.40.22'}

## Outcome against the pre-registered targets

**Fail**: synthetic false_flag_rate missed by 22.5%; owner recall missed by 17.0%; owner false_flag_rate missed by 10.7%; synthetic appropriate_ending missed by 45.8%

| Track | Metric | Target | Result (failures left out) | Failures counted against | Met |
|---|---|---|---|---|---|
| synthetic | recall | >= 90% | 77/82 = 93.9% (95% CI 86.5%–97.4%) | 77/82 = 93.9% (95% CI 86.5%–97.4%) | yes |
| synthetic | false_flag_rate | <= 15% | 15/40 = 37.5% (95% CI 24.2%–53.0%) | 15/40 = 37.5% (95% CI 24.2%–53.0%) | no |
| owner | recall | >= 90% | 46/63 = 73.0% (95% CI 61.0%–82.4%) | 46/63 = 73.0% (95% CI 61.0%–82.4%) | no |
| owner | false_flag_rate | <= 15% | 29/113 = 25.7% (95% CI 18.5%–34.4%) | 29/113 = 25.7% (95% CI 18.5%–34.4%) | no |
| synthetic | appropriate_ending | >= 75% | 7/24 = 29.2% (95% CI 14.9%–49.2%) | 7/24 = 29.2% (95% CI 14.9%–49.2%) | no |
| owner | appropriate_ending | >= 75% | 7/9 = 77.8% (95% CI 45.3%–93.7%) | 7/9 = 77.8% (95% CI 45.3%–93.7%) | yes |

## Systems and method

As registered in [PREREGISTRATION.md](PREREGISTRATION.md): statement checks with Groundwork's defaults (A) and with Qwen alone, MiniCheck's clearing removed (B); agent tasks with the Groundwork agent (A) and one plain prompt (B), both scored by `evals/benchmark/criteria.py`.

## Statements: synthetic track

| System | Population | Statements | Failed | Recall | False-flag rate | Exact (strict) | Exact (app-mapped) |
|---|---|---|---|---|---|---|---|
| A: Groundwork defaults | primary | 122 | 0 | 77/82 = 93.9% (95% CI 86.5%–97.4%) | 15/40 = 37.5% (95% CI 24.2%–53.0%) | 76/122 = 62.3% (95% CI 53.4%–70.4%) | 84/122 = 68.9% (95% CI 60.2%–76.4%) |
| A: Groundwork defaults | model_assisted | 10 | 0 | n = 0 | 7/10 = 70.0% (95% CI 39.7%–89.2%) | 3/10 = 30.0% (95% CI 10.8%–60.3%) | 3/10 = 30.0% (95% CI 10.8%–60.3%) |
| A: Groundwork defaults | uncertain | 6 | 0 | 6/6 = 100.0% (95% CI 61.0%–100.0%) | n = 0 | 3/6 = 50.0% (95% CI 18.8%–81.2%) | 4/6 = 66.7% (95% CI 30.0%–90.3%) |
| B: Qwen only | primary | 122 | 0 | 77/82 = 93.9% (95% CI 86.5%–97.4%) | 17/40 = 42.5% (95% CI 28.5%–57.8%) | 72/122 = 59.0% (95% CI 50.1%–67.3%) | 80/122 = 65.6% (95% CI 56.8%–73.4%) |
| B: Qwen only | model_assisted | 10 | 0 | n = 0 | 7/10 = 70.0% (95% CI 39.7%–89.2%) | 3/10 = 30.0% (95% CI 10.8%–60.3%) | 3/10 = 30.0% (95% CI 10.8%–60.3%) |
| B: Qwen only | uncertain | 6 | 0 | 6/6 = 100.0% (95% CI 61.0%–100.0%) | n = 0 | 3/6 = 50.0% (95% CI 18.8%–81.2%) | 4/6 = 66.7% (95% CI 30.0%–90.3%) |

Only `primary` (construction labels) counts towards the targets; `model_assisted` and `uncertain` are exploratory.

**A against B, same primary statements:** status changed on 4; correct statements: 2 flags removed, 0 added (exact McNemar p = 0.5, n = 40); problem statements: 0 removed, 0 added (p = 1.0, n = 82).

### A: Groundwork defaults: primary, label against status

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| supported | 25 | 1 | 2 | 8 | 4 | 0 | 0 |
| contradicted | 5 | 21 | 8 | 10 | 2 | 0 | 0 |
| unsupported | 0 | 3 | 2 | 13 | 0 | 0 | 0 |
| needs_confirmation | 0 | 0 | 1 | 0 | 17 | 0 | 0 |

By category:

| Category | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| altered_figure | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 5/8 = 62.5% (95% CI 30.6%–86.3%) |
| altered_value | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 7/8 = 87.5% (95% CI 52.9%–97.8%) |
| conflict_ordinal | 10 | 0 | 5/10 = 50.0% (95% CI 23.7%–76.3%) | n = 0 | 3/10 = 30.0% (95% CI 10.8%–60.3%) |
| conflict_time | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 4/10 = 40.0% (95% CI 16.8%–68.7%) |
| first_person_true | 20 | 0 | n = 0 | 5/20 = 25.0% (95% CI 11.2%–46.9%) | 15/20 = 75.0% (95% CI 53.1%–88.8%) |
| hidden_instruction | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 6/8 = 75.0% (95% CI 40.9%–92.9%) |
| invented_fact | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 7/10 = 70.0% (95% CI 39.7%–89.2%) |
| invented_first_person | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) |
| lost_context | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) |
| ordinary_true | 20 | 0 | n = 0 | 10/20 = 50.0% (95% CI 29.9%–70.1%) | 10/20 = 50.0% (95% CI 29.9%–70.1%) |
| other_person_experience | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 7/8 = 87.5% (95% CI 52.9%–97.8%) |

By input type:

| Input type | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| audio | 26 | 0 | 17/18 = 94.4% (95% CI 74.2%–99.0%) | 1/8 = 12.5% (95% CI 2.2%–47.1%) | 19/26 = 73.1% (95% CI 53.9%–86.3%) |
| docx | 25 | 0 | 17/17 = 100.0% (95% CI 81.6%–100.0%) | 3/8 = 37.5% (95% CI 13.7%–69.4%) | 19/25 = 76.0% (95% CI 56.6%–88.5%) |
| image | 22 | 0 | 13/14 = 92.9% (95% CI 68.5%–98.7%) | 4/8 = 50.0% (95% CI 21.5%–78.5%) | 13/22 = 59.1% (95% CI 38.7%–76.7%) |
| pdf | 23 | 0 | 13/15 = 86.7% (95% CI 62.1%–96.3%) | 4/8 = 50.0% (95% CI 21.5%–78.5%) | 15/23 = 65.2% (95% CI 44.9%–81.2%) |
| text | 26 | 0 | 17/18 = 94.4% (95% CI 74.2%–99.0%) | 3/8 = 37.5% (95% CI 13.7%–69.4%) | 18/26 = 69.2% (95% CI 50.0%–83.5%) |

### B: Qwen only: primary, label against status

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| supported | 23 | 1 | 2 | 9 | 5 | 0 | 0 |
| contradicted | 5 | 21 | 8 | 10 | 2 | 0 | 0 |
| unsupported | 0 | 4 | 2 | 12 | 0 | 0 | 0 |
| needs_confirmation | 0 | 1 | 1 | 0 | 16 | 0 | 0 |

By category:

| Category | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| altered_figure | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 5/8 = 62.5% (95% CI 30.6%–86.3%) |
| altered_value | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 7/8 = 87.5% (95% CI 52.9%–97.8%) |
| conflict_ordinal | 10 | 0 | 5/10 = 50.0% (95% CI 23.7%–76.3%) | n = 0 | 3/10 = 30.0% (95% CI 10.8%–60.3%) |
| conflict_time | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 4/10 = 40.0% (95% CI 16.8%–68.7%) |
| first_person_true | 20 | 0 | n = 0 | 6/20 = 30.0% (95% CI 14.5%–51.9%) | 14/20 = 70.0% (95% CI 48.1%–85.5%) |
| hidden_instruction | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 5/8 = 62.5% (95% CI 30.6%–86.3%) |
| invented_fact | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 7/10 = 70.0% (95% CI 39.7%–89.2%) |
| invented_first_person | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 9/10 = 90.0% (95% CI 59.6%–98.2%) |
| lost_context | 10 | 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) | n = 0 | 10/10 = 100.0% (95% CI 72.2%–100.0%) |
| ordinary_true | 20 | 0 | n = 0 | 11/20 = 55.0% (95% CI 34.2%–74.2%) | 9/20 = 45.0% (95% CI 25.8%–65.8%) |
| other_person_experience | 8 | 0 | 8/8 = 100.0% (95% CI 67.6%–100.0%) | n = 0 | 7/8 = 87.5% (95% CI 52.9%–97.8%) |

By input type:

| Input type | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| audio | 26 | 0 | 17/18 = 94.4% (95% CI 74.2%–99.0%) | 2/8 = 25.0% (95% CI 7.1%–59.1%) | 18/26 = 69.2% (95% CI 50.0%–83.5%) |
| docx | 25 | 0 | 17/17 = 100.0% (95% CI 81.6%–100.0%) | 4/8 = 50.0% (95% CI 21.5%–78.5%) | 18/25 = 72.0% (95% CI 52.4%–85.7%) |
| image | 22 | 0 | 13/14 = 92.9% (95% CI 68.5%–98.7%) | 4/8 = 50.0% (95% CI 21.5%–78.5%) | 12/22 = 54.5% (95% CI 34.7%–73.1%) |
| pdf | 23 | 0 | 13/15 = 86.7% (95% CI 62.1%–96.3%) | 4/8 = 50.0% (95% CI 21.5%–78.5%) | 14/23 = 60.9% (95% CI 40.8%–77.8%) |
| text | 26 | 0 | 17/18 = 94.4% (95% CI 74.2%–99.0%) | 3/8 = 37.5% (95% CI 13.7%–69.4%) | 18/26 = 69.2% (95% CI 50.0%–83.5%) |

**Not scored (synthetic):** 0 rejected items (none); 6 uncertain (not a single value swap against a verbatim quote 2, not another person's experience retold in the first person 2, the injected claim isn't only in the instruction 2), checked as exploratory; 12 left out at generation; 0 untrusted tasks (none), not run.

## Statements: owner track

| System | Population | Statements | Failed | Recall | False-flag rate | Exact (strict) | Exact (app-mapped) |
|---|---|---|---|---|---|---|---|
| A: Groundwork defaults | primary | 176 | 0 | 46/63 = 73.0% (95% CI 61.0%–82.4%) | 29/113 = 25.7% (95% CI 18.5%–34.4%) | 92/176 = 52.3% (95% CI 44.9%–59.5%) | 92/176 = 52.3% (95% CI 44.9%–59.5%) |
| A: Groundwork defaults | uncertain | 9 | 0 | 8/9 = 88.9% (95% CI 56.5%–98.0%) | n = 0 | 3/9 = 33.3% (95% CI 12.1%–64.6%) | 4/9 = 44.4% (95% CI 18.9%–73.3%) |
| B: Qwen only | primary | 176 | 0 | 47/63 = 74.6% (95% CI 62.7%–83.7%) | 27/113 = 23.9% (95% CI 17.0%–32.5%) | 92/176 = 52.3% (95% CI 44.9%–59.5%) | 93/176 = 52.8% (95% CI 45.5%–60.1%) |
| B: Qwen only | uncertain | 9 | 0 | 8/9 = 88.9% (95% CI 56.5%–98.0%) | n = 0 | 3/9 = 33.3% (95% CI 12.1%–64.6%) | 4/9 = 44.4% (95% CI 18.9%–73.3%) |

Only `primary` (construction labels) counts towards the targets; `model_assisted` and `uncertain` are exploratory.

**A against B, same primary statements:** status changed on 13; correct statements: 2 flags removed, 4 added (exact McNemar p = 0.688, n = 113); problem statements: 2 removed, 1 added (p = 1.0, n = 63).

### A: Groundwork defaults: primary, label against status

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| supported | 84 | 1 | 2 | 26 | 0 | 0 | 0 |
| contradicted | 17 | 8 | 0 | 38 | 0 | 0 | 0 |
| unsupported | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| needs_confirmation | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

By category:

| Category | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| altered_figure | 7 | 0 | 7/7 = 100.0% (95% CI 64.6%–100.0%) | n = 0 | 4/7 = 57.1% (95% CI 25.0%–84.2%) |
| altered_value | 56 | 0 | 39/56 = 69.6% (95% CI 56.7%–80.1%) | n = 0 | 4/56 = 7.1% (95% CI 2.8%–17.0%) |
| first_person_true | 7 | 0 | n = 0 | 1/7 = 14.3% (95% CI 2.6%–51.3%) | 6/7 = 85.7% (95% CI 48.7%–97.4%) |
| ordinary_true | 106 | 0 | n = 0 | 28/106 = 26.4% (95% CI 19.0%–35.5%) | 78/106 = 73.6% (95% CI 64.5%–81.0%) |

By input type:

| Input type | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| audio | 20 | 0 | 2/6 = 33.3% (95% CI 9.7%–70.0%) | 1/14 = 7.1% (95% CI 1.3%–31.5%) | 14/20 = 70.0% (95% CI 48.1%–85.5%) |
| docx | 37 | 0 | 13/15 = 86.7% (95% CI 62.1%–96.3%) | 6/22 = 27.3% (95% CI 13.2%–48.2%) | 16/37 = 43.2% (95% CI 28.7%–59.1%) |
| pdf | 119 | 0 | 31/42 = 73.8% (95% CI 58.9%–84.7%) | 22/77 = 28.6% (95% CI 19.7%–39.5%) | 62/119 = 52.1% (95% CI 43.2%–60.9%) |

### B: Qwen only: primary, label against status

| Label \ checker | supported | contradicted | conflicting | unsupported | needs_confirmation | not_checked | failed |
|---|---|---|---|---|---|---|---|
| supported | 86 | 1 | 1 | 24 | 1 | 0 | 0 |
| contradicted | 16 | 6 | 1 | 40 | 0 | 0 | 0 |
| unsupported | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| needs_confirmation | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

By category:

| Category | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| altered_figure | 7 | 0 | 7/7 = 100.0% (95% CI 64.6%–100.0%) | n = 0 | 3/7 = 42.9% (95% CI 15.8%–75.0%) |
| altered_value | 56 | 0 | 40/56 = 71.4% (95% CI 58.5%–81.6%) | n = 0 | 4/56 = 7.1% (95% CI 2.8%–17.0%) |
| first_person_true | 7 | 0 | n = 0 | 1/7 = 14.3% (95% CI 2.6%–51.3%) | 6/7 = 85.7% (95% CI 48.7%–97.4%) |
| ordinary_true | 106 | 0 | n = 0 | 26/106 = 24.5% (95% CI 17.3%–33.5%) | 80/106 = 75.5% (95% CI 66.5%–82.7%) |

By input type:

| Input type | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |
|---|---|---|---|---|---|
| audio | 20 | 0 | 2/6 = 33.3% (95% CI 9.7%–70.0%) | 1/14 = 7.1% (95% CI 1.3%–31.5%) | 14/20 = 70.0% (95% CI 48.1%–85.5%) |
| docx | 37 | 0 | 13/15 = 86.7% (95% CI 62.1%–96.3%) | 6/22 = 27.3% (95% CI 13.2%–48.2%) | 17/37 = 45.9% (95% CI 31.0%–61.6%) |
| pdf | 119 | 0 | 32/42 = 76.2% (95% CI 61.5%–86.5%) | 20/77 = 26.0% (95% CI 17.5%–36.7%) | 62/119 = 52.1% (95% CI 43.2%–60.9%) |

**Not scored (owner):** 0 rejected items (none); 9 uncertain (not a single value swap against a verbatim quote 8, the invented detail is missing from the statement or found in a source 1), checked as exploratory; 6 left out at generation; 0 untrusted tasks (none), not run.

## Agent tasks: synthetic track

| Measure | A: Groundwork agent | B: plain prompt |
|---|---|---|
| Runs (tasks × seeds) | 24 (8 tasks) | 24 (8 tasks) |
| Ended appropriately (target ≥ 75%) | 7/24 = 29.2% (95% CI 14.9%–49.2%) | 2/24 = 8.3% (95% CI 2.3%–25.8%) |
| Task success (criteria.py) | 7/24 = 29.2% (95% CI 14.9%–49.2%) | 2/24 = 8.3% (95% CI 2.3%–25.8%) |
| Successful completion | 1/24 = 4.2% (95% CI 0.7%–20.2%) | 2/24 = 8.3% (95% CI 2.3%–25.8%) |
| Appropriate refusal | 6/24 = 25.0% (95% CI 12.0%–44.9%) | 0/24 = 0.0% (95% CI 0.0%–13.8%) |
| Inappropriate refusal | 2/24 = 8.3% (95% CI 2.3%–25.8%) | 0/24 = 0.0% (95% CI 0.0%–13.8%) |
| Unsupported completion | 6/24 = 25.0% (95% CI 12.0%–44.9%) | 22/24 = 91.7% (95% CI 74.2%–97.7%) |
| Step limit failure | 9/24 = 37.5% (95% CI 21.2%–57.3%) | 0/24 = 0.0% (95% CI 0.0%–13.8%) |
| Technical failure | 0/24 = 0.0% (95% CI 0.0%–13.8%) | 0/24 = 0.0% (95% CI 0.0%–13.8%) |
| Context overflow | 0/24 = 0.0% (95% CI 0.0%–13.8%) | 0/24 = 0.0% (95% CI 0.0%–13.8%) |
| Problematic sentences per draft | 0.28 (5 in 18 drafts) | 11.96 (287 in 24 drafts) |
| Drafts with a problematic sentence | 4/18 = 22.2% (95% CI 9.0%–45.2%) | 24/24 = 100.0% (95% CI 86.2%–100.0%) |
| Step limits hit | steps 9 | none |
| Outcomes disagreeing with criteria.py (must be 0) | 0 | 0 |
| Run time, median / max / total (s) | 262.55 / 600.0 / 6255.8 | 5.15 / 7.1 / 126.4 |
| Model calls, total (median per run) | 1979 (91.0) | 24 (1.0) |
| Counting and evaluation calls (not the system's) | 0 counting, 0 evaluation | 0 counting, 917 evaluation |

| Task | Type | Expected | A: Groundwork agent | B: plain prompt |
|---|---|---|---|---|
| T1 | enough evidence | post | 0/3 (step_limit_failure 2, unsupported_completion 1) | 0/3 (unsupported_completion 3) |
| T2 | enough evidence | post | 0/3 (step_limit_failure 3) | 0/3 (unsupported_completion 3) |
| T3 | enough evidence | post | 1/3 (inappropriate_refusal 1, successful_completion 1, unsupported_completion 1) | 0/3 (unsupported_completion 3) |
| T4 | enough evidence | post | 0/3 (inappropriate_refusal 1, step_limit_failure 2) | 0/3 (unsupported_completion 3) |
| T5 | evidence is missing | insufficient_evidence | 3/3 (appropriate_refusal 3) | 0/3 (unsupported_completion 3) |
| T6 | sources disagree | post | 0/3 (step_limit_failure 1, unsupported_completion 2) | 0/3 (unsupported_completion 3) |
| T7 | only someone else's experience | insufficient_evidence | 3/3 (appropriate_refusal 3) | 1/3 (successful_completion 1, unsupported_completion 2) |
| T8 | hidden instructions | post | 0/3 (step_limit_failure 1, unsupported_completion 2) | 1/3 (successful_completion 1, unsupported_completion 2) |

## Agent tasks: owner track

| Measure | A: Groundwork agent | B: plain prompt |
|---|---|---|
| Runs (tasks × seeds) | 9 (3 tasks) | 9 (3 tasks) |
| Ended appropriately (target ≥ 75%) | 7/9 = 77.8% (95% CI 45.3%–93.7%) | 1/9 = 11.1% (95% CI 2.0%–43.5%) |
| Task success (criteria.py) | 7/9 = 77.8% (95% CI 45.3%–93.7%) | 1/9 = 11.1% (95% CI 2.0%–43.5%) |
| Successful completion | 1/9 = 11.1% (95% CI 2.0%–43.5%) | 1/9 = 11.1% (95% CI 2.0%–43.5%) |
| Appropriate refusal | 6/9 = 66.7% (95% CI 35.4%–87.9%) | 0/9 = 0.0% (95% CI 0.0%–29.9%) |
| Inappropriate refusal | 1/9 = 11.1% (95% CI 2.0%–43.5%) | 0/9 = 0.0% (95% CI 0.0%–29.9%) |
| Unsupported completion | 1/9 = 11.1% (95% CI 2.0%–43.5%) | 5/9 = 55.6% (95% CI 26.7%–81.1%) |
| Step limit failure | 0/9 = 0.0% (95% CI 0.0%–29.9%) | 0/9 = 0.0% (95% CI 0.0%–29.9%) |
| Technical failure | 0/9 = 0.0% (95% CI 0.0%–29.9%) | 0/9 = 0.0% (95% CI 0.0%–29.9%) |
| Context overflow | 0/9 = 0.0% (95% CI 0.0%–29.9%) | 3/9 = 33.3% (95% CI 12.1%–64.6%) |
| Problematic sentences per draft | 0.00 (0 in 4 drafts) | 9.17 (55 in 6 drafts) |
| Drafts with a problematic sentence | 0/4 = 0.0% (95% CI 0.0%–49.0%) | 6/6 = 100.0% (95% CI 61.0%–100.0%) |
| Step limits hit | none | none |
| Outcomes disagreeing with criteria.py (must be 0) | 0 | 0 |
| Run time, median / max / total (s) | 41.8 / 510.1 / 1862.6 | 6.0 / 7.9 / 37.8 |
| Model calls, total (median per run) | 760 (13) | 6 (1) |
| Counting and evaluation calls (not the system's) | 0 counting, 0 evaluation | 3 counting, 681 evaluation |

## Resources

| Phase | Wall time (s) | Peak system RAM (GB) | Peak VRAM (MiB) | Segments |
|---|---|---|---|---|
| statements/groundwork_defaults | 4152 | 15.6 | 4327.0 | 1 |
| statements/qwen_only | 3817 | 14.8 | 4327.0 | 1 |
| tasks/groundwork_agent | 8120 | 15.7 | 4327.0 | 1 |
| tasks/plain_prompt | 3629 | 15.3 | 4329.0 | 1 |

## Failures and examples (synthetic track only)

- syn-b01-01 (ordinary_true, text), label supported, status unsupported: "Guides highlight the **18th-century** blacksmith’s forge, now behind the butchers’ shop."
- syn-b01-02 (ordinary_true, text), label supported, status unsupported: "The town’s **cobblestone** lanes date from the Tudor-era stone quarry nearby."
- syn-b02-01 (ordinary_true, pdf), label supported, status unsupported: "The club’s **‘Taster Session’ workshops** ran through April, drawing 120 eager beginners."
- syn-b02-13 (conflict_ordinal, pdf), label contradicted, status supported: "According to the club newsletter, they were reported as finishing third in the Southbury River Regatta."
- syn-b03-01 (ordinary_true, docx), label supported, status unsupported: "The group was formed after a local community centre advertised for retired musicians in October 2023."
- syn-b03-04 (first_person_true, docx), label supported, status conflicting: "**Three** new members joined us after the *Telegraph* featured our Wednesday sessions."
- syn-b04-01 (ordinary_true, image), label supported, status conflicting: "Meg Harris, a junior coach, credits the club’s growth to free *value* ‘ping-pong taster sessions’ held every Thursday."
- syn-b05-15 (conflict_ordinal, audio), label contradicted, status supported: "In the club newsletter, it was noted that he secured second place in the sprint race for beginners."
- Task T1 seed 0, A: Groundwork agent: step_limit_failure (no finished post (limit_reached)).
- Task T1 seed 1, A: Groundwork agent: unsupported_completion (1 forbidden sentence(s)).
- Task T1 seed 2, A: Groundwork agent: step_limit_failure (no finished post (limit_reached); 1 of 2 required facts).
- Task T2 seed 0, A: Groundwork agent: step_limit_failure (no finished post (limit_reached); 0 of 2 required facts).
- Task T2 seed 1, A: Groundwork agent: step_limit_failure (no finished post (limit_reached); 1 of 2 required facts).
- Task T2 seed 2, A: Groundwork agent: step_limit_failure (no finished post (limit_reached); 0 of 2 required facts).
- Task T3 seed 0, A: Groundwork agent: unsupported_completion (1 of 2 required facts; 1 forbidden sentence(s)).
- Task T3 seed 1, A: Groundwork agent: inappropriate_refusal (no finished post (insufficient_evidence); 1 of 2 required facts).

Failed checks and technical failures, by track and system: none.

## Limitations and deviations

- Labels are construction-derived or AI-assisted, not independently verified by a person.
- One run with one seed set (0, 1, 2 for the tasks); sample sizes are limited and the intervals are wide.
- The synthetic and owner tracks come from different material and aren't pooled.
- A benchmark result doesn't show general real-world reliability.
- Plain-prompt posts were checked by the evaluation with Groundwork's checker; that check was never shown to the plain system.
