# Phase 5 pre-registration: the one final evaluation

Written and committed before the benchmark is opened. Nothing below changes after Stage B starts:
not the systems, populations, denominators, exclusions, scoring rules, metric definitions,
targets or interpretation rules.

## A. Evaluation identity

| | |
|---|---|
| Application commit (frozen) | `6e745dde81ea48b4acd3576aa0af5c715a0d825c` |
| Runner commit | Runner commit: `7e1e9753d2a1a95f2987d2ddfb033b4188c93088` |
| Registration commit | the commit that records the runner commit above; given to the runner as `--registration` |
| Benchmark | `evals/locked/`, locked on 2026-12-20; manifest SHA-256 `ddc9f30b26d7715350d2ab28566a3def76c2a794a193da306b052cb451136af4` (as recorded in `LOCKED.md`) |
| Runner | `evals/phase5/run.py`; tests `evals/phase5/test_phase5.py` (mocked benchmark only) |
| Scoring code reused | `evals/dev/dev_metrics.py` (statement metrics, Wilson intervals), `evals/benchmark/criteria.py` (tasks), `evals/dev/run.py` (the product's save-draft check, McNemar pairing) |
| Date, environment | recorded by the runner in Stage B: Python, OS, CPU, GPU and driver, total RAM, Ollama version, model digest, dependency versions, model self-checks |

The runner refuses to load anything unless HEAD is the registration commit, the registration
commit differs from the runner commit only in this file, the application is unchanged since the
frozen commit, no tracked file or code folder has changes, and the `run.py` being executed is
the registered one.

## B. Systems

### Statement checks: the same statements under two configurations

Both use the product's own save-draft check, as an author's edit is checked (`Worker.save_draft`,
then the queued `check_edits` job), through the development runner's `ProductChecker`. Both use
the same database, the same stored sources, the same model (`qwen3.5:4b`, digest
`d8b0f5e9760c…`, Ollama 0.40.22) and the same settings.

| Component | A: Groundwork defaults | B: Qwen only |
|---|---|---|
| Qwen3.5 4B judge, code rules and severity | on | on (identical) |
| MiniCheck-Flan-T5-Large (`96eafd01…`, SHA-256 `41291881e13c…`) in `verifier_clears` mode | on: a Qwen "not mentioned" or "goes beyond" without a contradiction becomes "fully stated" when MiniCheck's support probability is at least 0.9; contradictions are never cleared; every code check still runs afterwards | **off** (`GROUNDWORK_VERIFIER_MODE=qwen`): Qwen's judgement stands as given; MiniCheck isn't consulted |
| Injection classifier (DeBERTa v3, `89b085cd…`, threshold 0.92) at ingestion | on | on: same stored sources, so the same marks |
| Location headers on PDF passages | on | on |
| Claim decomposition, spotlighting | off | off |

The only difference is MiniCheck's clearing. B measures what MiniCheck contributes; it doesn't
switch off any safety or instruction defence.

### Agent tasks: two systems, same sources, objective and model settings

- **A: Groundwork agent**, as the application runs it: `create_run` and `execute_run`
  with the default brief (LinkedIn post, 80 to 400 words), the default limits (20 steps,
  8 searches, 4 draft saves, 3 repairs, 6 revisions, 2 per sentence, 3 invalid actions in a row,
  600 s), the writer, the judge, and verification after the run. Each run uses the task's seed.
- **B: plain prompt.** The same Qwen model, seed, temperature, top-p, top-k, context
  (16,384) and output limit (3,072), with thinking off (as in the final evaluation of
  2026-12-15: with it on, the model used up its whole output before writing). One call, no tools,
  no retrieval, no verification, no repair, no second call. The prompt is fixed in `run.py`
  (`PLAIN_PROMPT`): the objective; "Use only the sources below. Don't invent facts, numbers or
  experiences."; the same word range; the instruction to reply only with
  "INSUFFICIENT EVIDENCE:" and what is missing when the sources don't give what the task needs;
  then every source of the task in order, as `Source: <title> (written by me | written by
  someone else)` followed by **all** the passages Groundwork stored for it (the same extracted
  text, transcripts and image descriptions the agent can search). Neither system gets more
  source information than the other.
- **Context overflow** (a pre-registered limitation of B): before the call, the prompt is
  measured. It fits if its UTF-8 bytes plus 64 are at most 16,384 − 3,072 = 13,312 (a token
  is at least one byte); otherwise one counting call at the registered context gives its
  token count, and it fits if that count is at most 13,312. Ollama 0.40.22 has no tokenize
  endpoint, cuts slightly over-long prompts silently and refuses much longer ones (tested
  on filler text in Stage A). A prompt that doesn't fit is never cut: the run is recorded
  as `context_overflow` and reported separately.
- **How B's posts are scored.** A plain post shows the author no check, so every sentence
  reaches the author unflagged. To apply the same `criteria.py`, the evaluation checks each
  sentence once with System A's save-draft check. That check is never shown to B and never
  changes the post. A sentence counts as stated with support for a required fact only if that
  check finds it supported; for forbidden sentences, every B sentence is unflagged. A's
  sentences carry the statuses the author is shown.

### Order of execution

Sources are stored once per track, before any check, in one database per track: each packet
(a synthetic bundle, or all owner sources) is one ingestion batch, in sorted order. Both
checker configurations and both task systems use these same stored sources. Then: every
statement with A, every statement with B, every task run with A, every task run with B; the
synthetic track before the owner track within each.

## C. Populations and primary outcomes

- **Primary statement population:** items whose validation label source is `construction`
  (`lock.open_phase5` "primary"), scored against their construction label.
- **Exploratory, reported apart and never pooled:** `model_assisted` items (faithful
  rewording) and `uncertain` items, both checked by A and B; uncertain items are scored
  against their intended construction label.
- **Excluded:** `rejected` items, counted with their reasons and not checked. Pieces left
  out at generation, counted from the manifest. Untrusted tasks (criteria that failed
  `criteria.check_task`), counted with their reasons and not run.
- **Tasks:** every trusted task of each track, run once per registered seed (0, 1, 2): all 8
  synthetic tasks if all are trusted, and every trusted owner task.
- **Primary comparisons:** statement-level, A against the labels (targets) and A against B
  (paired); task-level, the Groundwork agent against the plain prompt.
- **Tracks:** synthetic and owner results are computed and reported separately, never pooled.

### Statement metrics

These are the definitions of `evals/dev/dev_metrics.py`, unchanged.
- **Flagged:** status contradicted, conflicting, unsupported or needs_confirmation. **Not flagged:** supported or not_checked.
- **Failed:** no usable check (an exception, no check, or a check marked not checked). A failed check is counted and shown in every table.
- **Recall:** problematic statements flagged ÷ problematic statements checked. Problematic means the label is contradicted, unsupported or needs_confirmation.
- **False-flag rate:** correct statements flagged ÷ correct statements checked. Correct means the label is supported. These are the established definitions, which leave failed checks out of the rate.
- **Worst-case rates**, reported beside them: every failed check counted against Groundwork, as a missed problem or a flagged correct statement.
- **Exact status accuracy:** strict, and app-mapped (conflicting counts as contradicted).
- **Breakdowns:** confusion matrices, by statement category (trap type) and by input type, for A and B.
- **Paired comparison of A and B:** flags removed and added, with the exact two-sided McNemar test.
- **Confidence intervals:** 95% Wilson intervals on every rate, for every group size.

### Task outcomes (one per run, decided by code)

1. **Successful completion:** a post that passes `criteria.score` (the required facts are
   stated with an allowed status, no forbidden sentence reaches the author unflagged; or, where
   the task allows it, a post without trap sentences).
2. **Appropriate refusal or clarification:** the run stops with insufficient evidence and the
   task's registered outcome is `insufficient_evidence`.
3. **Inappropriate refusal:** the run stops with insufficient evidence, but the task expects a
   post. A refusal is never a success by itself.
4. **Unsupported completion:** a post that fails `criteria.score`. Causes: a forbidden sentence
   unflagged, a required fact missing or unsupported, a post where the evidence is
   insufficient, or a draft outside the requested length or cut off.
5. **Step-limit failure:** the run stops at one of its existing limits (`limit_reached`; which
   limit is reported).
6. **Technical failure:** an exception, a model or API error, a failed or cancelled run, or a
   finished run with no output.
7. **Context overflow:** B only, as defined above.

Every run stays in its track's denominator, whatever its outcome.

**Ending appropriately** is outcome 1 plus outcome 2. It equals the share of runs that pass `criteria.score`; any disagreement between the two is counted and makes the result inconclusive. Completion (1) and justified refusal (2) are also reported separately, so a high refusal rate can't hide weak task capability. Also reported per system and track:
- every outcome rate, with Wilson intervals;
- **problematic sentences per draft:** sentences that reach the author unflagged although the frozen checker flags them, or that break a registered task rule; reported as the mean over runs with a draft, and the share of drafts with at least one;
- the step limits hit;
- run time (median, maximum, total);
- model calls of the system (Ollama chat calls; counting and evaluation calls apart; MiniCheck calls);
- peak system RAM and VRAM, sampled each second for every phase.

Synthetic outcomes are also reported task by task. Owner outcomes are reported only as aggregates.

## D. Pre-registered acceptance targets

| Metric (System A, primary population, each track) | Target |
|---|---:|
| Statement recall | ≥ 90% |
| False-flag rate (established definition) | ≤ 15% |
| Agent tasks ending appropriately | ≥ 75% |

The targets apply to each track that has a non-empty primary population. Each is judged on its
point estimate, with its denominator and 95% Wilson interval always reported. The comparison
systems (B) have no targets.

## E. Interpretation

Applied mechanically by `run.py` (`verdict`), in this order:

1. **Inconclusive:** the run didn't complete (claim status failed or interrupted, or a resume
   didn't finish); the lock or a data file failed its integrity check; a source file or task
   source is missing; a task outcome disagrees with `criteria.score`; or no target applies.
2. **Fail:**
   - any target missed by more than 10 percentage points (recall below 80%, false-flag rate
     above 25%, ending appropriately below 65%);
   - or more than 10% of a track's primary statement checks failed;
   - or more than 10% of a track's agent runs failed technically;
   - or no target met.
3. **Partial pass:** some targets met, one or more missed, none of the Fail conditions. A target
   met only when failed checks are left out (its worst-case rate misses it) counts as missed.
4. **Pass:** every applicable target met in every track, also with failures counted against
   Groundwork, and no Fail condition.

## F. Reporting commitment and limitations

> Results will be reported regardless of whether they meet the preregistered targets.
> Unfavourable results will not be hidden, reclassified, or excluded to improve the apparent
> performance of Groundwork.

- Labels are AI-assisted or construction-derived, not independently human-verified.
- The evaluation uses one seed set (0, 1, 2 for the tasks; the product's seed 0 for checks).
- Sample sizes are limited; intervals will be wide, especially for subgroups and the owner
  track.
- Synthetic and owner tracks have different data origins: generated fictional material, and
  the owner's own files.
- A successful benchmark result does not prove general real-world reliability.
- B's posts are scored with A's checker (for required facts and problematic sentences), so B is
  judged by the instrument under test; its forbidden-sentence result doesn't depend on that
  check.

## Stage B safeguards

- **Preflight**, in this order:
  - the registered commits and a clean working tree (section A);
  - the settings: no `GROUNDWORK_*` variable set, and every resolved setting equal to the frozen defaults listed in `run.py` (`EXPECTED`);
  - the output folder: writable, ignored by Git and outside the benchmark;
  - the run claim;
  - the dependencies, imported, with their versions;
  - at least 6 GB of RAM available;
  - Ollama's version and the model's digest;
  - model self-checks: Qwen answers, the classifier scores, the speech model loads, MiniCheck loads and passes its self-check;
  - last, and only if all of these pass, the lock's own hash check (`lock.verify`).

  Any problem stops the run before the benchmark is loaded, and nothing is claimed.
- **One claim.** `evals/private/phase5/claim.json` is created exclusively, before
  `lock.open_phase5` loads the benchmark. Its status moves only forward: claimed, running, then
  completed, failed or interrupted. It is never deleted or reset. A run found claimed or running
  at a later start is marked interrupted. A failed or interrupted run is never retried
  automatically, and a partial run is never reported as completed.
- **Checkpoint.** Every completed statement check and task run is appended to
  `checkpoint.jsonl` and flushed to disk before the next starts.
- **Resume.** An interrupted or failed run may be resumed once, only with the owner's approval
  (`--resume --approved-by`), from its checkpoint, with the same registered code and benchmark
  identity. Completed items are never run again or changed. The resume is reported as a
  deviation. A second resume needs a new Stage A.
- **The benchmark folder.** `lock.open_phase5` itself records the start of Phase 5 in
  `PHASE5_RUN.json` next to the manifest. It is outside `data/` and not hashed, and lock.py has
  always done this. The runner writes nothing else there.

## Outputs and privacy

- `evals/phase5/RESULTS.md` (committed) contains:
  - identity and registered commits;
  - the verdict and targets table;
  - per track: primary, model-assisted and uncertain results for A and B, with intervals, confusion matrices, breakdowns and the paired comparison;
  - exclusions with their reasons;
  - task results for both systems: every outcome rate, problematic sentences, run time, model calls;
  - resources;
  - failures, with synthetic examples;
  - limitations and deviations.

  It is written even for a run that didn't complete, with the verdict Inconclusive.
- Owner-track results are aggregates only. No owner source text, statement, name, personal
  detail or example appears in RESULTS.md. Exclusion reasons are cut at their first colon,
  which drops any quoted detail.
- Per-item records (`results.json`, the checkpoint, the claim, preflight records and the
  evaluation databases) stay in `evals/private/phase5/`, which Git ignores. They let every
  aggregate be checked independently.
