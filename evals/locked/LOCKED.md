# Locked benchmark

Locked on 2026-12-20. Manifest SHA-256: `ddc9f30b26d7715350d2ab28566a3def76c2a794a193da306b052cb451136af4`

- This benchmark is **not available for development tuning**. Nobody looks at its statements,
  labels, sources or transcripts while Groundwork is being changed.
- It loads only through `evals/benchmark/lock.py` with `--phase5`. Development commands can't
  load it.
- The final evaluation is **one pre-registered run**. If the computer or the model runtime fails,
  only the missing part is resumed, and the report says so.
- **Any change to a benchmark file or to `manifest.json` invalidates the lock.** Phase 5 checks
  every hash first and refuses to run on a mismatch.
- Primary scoring uses only `construction` labels and tasks whose criteria passed their checks.
  Uncertain, rejected and model-assisted items are reported separately, never scored.
- The synthetic and owner-material tracks are reported separately.
- The data stays on the owner's computer, outside Git. Only this file and the manifest
  (hashes and counts) are committed.
