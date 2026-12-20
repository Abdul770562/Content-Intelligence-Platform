"""Lock the benchmark, and the only way to load it: Phase 5.

    uv run --project backend python evals/benchmark/lock.py lock             # once, after Stage B
    uv run --project backend python evals/benchmark/lock.py verify --phase5  # hashes only

`lock` writes `manifest.json` (hashes and counts, nothing revealing) and `LOCKED.md`, which records
the manifest's own hash, then makes the data files read-only. `open_phase5` refuses to load
without the Phase 5 flag, checks every hash, and on any difference writes `INVALIDATED`, after
which nothing loads until the owner re-locks deliberately. The first Phase 5 load records the run;
a second fresh start is refused, only a resume of the same run is allowed.
"""

import argparse
import hashlib
import json
import re
import stat
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import spec  # noqa: E402

TRACKS = ("synthetic", "owner")
CODE = [
    "spec.py",
    "generate.py",
    "render.py",
    "validate.py",
    "criteria.py",
    "owner.py",
    "lock.py",
    "../human/construction.py",
]


class LockError(Exception):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_hashes(data: Path) -> dict[str, str]:
    return {p.relative_to(data).as_posix(): sha(p) for p in sorted(data.rglob("*")) if p.is_file()}


def _read(path: Path):
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def _explored(path: Path) -> dict:
    """Counts of the exploratory model checks; they never change a label."""
    found = _read(path)
    if found is None:
        return {"checked": 0}
    return {
        "model": spec.EXPLORER,
        "checked": len(found),
        "agree": sum(x["agrees_with_intended"] for x in found),
        "disagree": sum(x["status"] == "valid" and not x["agrees_with_intended"] for x in found),
        "invalid": sum(x["status"] != "valid" for x in found),
    }


def manifest(root: Path = spec.LOCKED) -> dict:
    data = root / "data"
    out = {
        "files": file_hashes(data),
        "tracks": {},
        "seeds": {
            "topics": spec.TOPIC_SEED,
            "bundles": spec.BUNDLE_SEED,
            "task_seeds": list(spec.TASK_SEEDS),
        },
        "code_sha256": {Path(c).name: sha(HERE / c) for c in CODE if (HERE / c).exists()},
    }
    for track in TRACKS:
        folder = data / track
        items, results = _read(folder / "items.json"), _read(folder / "validation.json")
        if items is None:
            continue
        if results is None:
            raise LockError(f"{track}: not validated")
        tasks = _read(folder / "tasks.json") or []
        checks = _read(folder / "task_checks.json") or {}
        generation = _read(folder / "generation.json") or {}
        out["tracks"][track] = {
            "items": len(items),
            "by_type": dict(Counter(i["trap_type"] for i in items)),
            "by_modality": dict(Counter(i["modality"] for i in items)),
            "label_source": dict(Counter(r["label_source"] for r in results)),
            "uncertain_reasons": dict(
                Counter(
                    x for r in results if r["label_source"] == "uncertain" for x in r["reasons"]
                )
            ),
            "left_out_at_generation": len(generation.get("left_out", [])),
            "tasks": len(tasks),
            "tasks_trusted": sum(not checks.get(t["id"]) for t in tasks),
            "exploratory": _explored(folder / "exploratory.json"),
            "generator": {
                "model": generation.get("model"),
                "digest": generation.get("model_digest"),
            },
        }
    return out


def lock(root: Path = spec.LOCKED) -> str:
    note, path = root / "LOCKED.md", root / "manifest.json"
    if path.exists() or note.exists():
        raise LockError("Already locked. A new lock needs the owner's decision and new data.")
    body = json.dumps(manifest(root), indent=1, sort_keys=True) + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")
    digest = sha(path)
    note.write_text(
        LOCKED_TEXT.format(digest=digest, date=datetime.now(UTC).date()),
        encoding="utf-8",
        newline="\n",
    )
    for file in (root / "data").rglob("*"):
        if file.is_file():
            file.chmod(stat.S_IREAD)
    return digest


def verify(phase5: bool, root: Path = spec.LOCKED) -> dict:
    if not phase5:
        raise LockError("The locked benchmark loads only in Phase 5, with --phase5.")
    invalid = root / "INVALIDATED"
    if invalid.exists():
        raise LockError("The lock was invalidated: " + invalid.read_text("utf-8").strip())
    note, path = root / "LOCKED.md", root / "manifest.json"
    if not (note.exists() and path.exists()):
        raise LockError("The benchmark isn't locked.")
    recorded = re.search(r"Manifest SHA-256: `([0-9a-f]{64})`", note.read_text("utf-8"))
    problems = []
    if not recorded or recorded.group(1) != sha(path):
        problems.append("manifest.json differs from the hash in LOCKED.md")
    saved = json.loads(path.read_text("utf-8"))
    now = file_hashes(root / "data")
    changed = sorted(k for k in saved["files"].keys() & now.keys() if saved["files"][k] != now[k])
    lost, added = saved["files"].keys() - now.keys(), now.keys() - saved["files"].keys()
    if changed or lost or added:
        problems.append(f"{len(changed)} changed, {len(lost)} missing, {len(added)} added files")
    if problems:
        invalid.write_text(
            "; ".join(problems) + f" (found {datetime.now(UTC):%Y-%m-%d})\n", encoding="utf-8"
        )
        raise LockError("Lock invalidated: " + "; ".join(problems))
    return saved


def open_phase5(phase5: bool, resume: bool = False, root: Path = spec.LOCKED) -> dict:
    """The benchmark for the one pre-registered Phase 5 run, split for scoring.

    Primary ground truth is `construction` items and trusted tasks only. Uncertain, rejected and
    model-assisted items are returned separately, so reports can count them, never score them.
    """
    saved = verify(phase5, root)
    run = root / "PHASE5_RUN.json"
    if run.exists() and not resume:
        raise LockError("Phase 5 has already started. Only --resume of the same run is allowed.")
    if not run.exists():
        run.write_text(
            json.dumps(
                {
                    "started": datetime.now(UTC).isoformat(timespec="seconds"),
                    "manifest_sha256": sha(root / "manifest.json"),
                }
            ),
            encoding="utf-8",
        )
    out = {"manifest": saved, "tracks": {}}
    for track in saved["tracks"]:
        folder = root / "data" / track
        items = {i["id"]: i for i in json.loads((folder / "items.json").read_text("utf-8"))}
        results = json.loads((folder / "validation.json").read_text("utf-8"))
        tasks = _read(folder / "tasks.json") or []
        checks = _read(folder / "task_checks.json") or {}
        split: dict[str, list] = {
            "construction": [],
            "uncertain": [],
            "model_assisted": [],
            "rejected": [],
        }
        for r in results:
            split[r["label_source"]].append(items.get(r["id"], {}) | {"validation": r})
        out["tracks"][track] = {
            "primary": split["construction"],
            "uncertain": split["uncertain"],
            "model_assisted": split["model_assisted"],
            "rejected": split["rejected"],
            "tasks": [t for t in tasks if not checks.get(t["id"])],
            "untrusted_tasks": [t for t in tasks if checks.get(t["id"])],
            "sources": json.loads((folder / "sources.json").read_text("utf-8")),
            "files": folder / "files",
        }
    return out


LOCKED_TEXT = """# Locked benchmark

Locked on {date}. Manifest SHA-256: `{digest}`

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
"""


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["lock", "verify"])
    parser.add_argument("--phase5", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "lock":
            print("Locked. Manifest SHA-256:", lock())
        else:
            saved = verify(args.phase5)
            print(f"Lock intact: {len(saved['files'])} files match the manifest.")
    except LockError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
