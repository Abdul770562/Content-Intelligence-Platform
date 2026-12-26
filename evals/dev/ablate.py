"""Switch fuzzy rules off one at a time in replays of a recorded development run (Step 10, D-038).

    uv run --project backend python evals/dev/ablate.py --tape $TAPE --work $SCRATCH/ablation
    uv run --project backend python evals/dev/ablate.py --tape $TAPE --work $SCRATCH/ablation \\
        --together lost_exception,drops_subject

Each replay runs `run.py --replay` in its own process, so that a switched-off rule and the
in-process caches never carry over. The first replay switches nothing off and is the base. A rule
may go only if, against the base, no problem statement that was flagged loses its flag, the
false-flag count doesn't rise, the exact count doesn't fall and no check fails. `ablation.json`
in the work folder keeps the per-statement changes (anonymous IDs only); the printed table has
counts only.
"""

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dev_metrics as metrics  # noqa: E402
import replay  # noqa: E402

# A unique module name: other evaluation folders have their own run.py.
_spec = importlib.util.spec_from_file_location("dev_run", HERE / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)  # type: ignore[union-attr]


def replayed(tape: Path, work: Path, disabled: list[str]) -> list[dict]:
    if not (work / "main-records.json").exists():
        command = [sys.executable, str(HERE / "run.py"), "--replay", str(tape), "--work", str(work)]
        if disabled:
            command += ["--disable", ",".join(disabled)]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    return json.loads((work / "main-records.json").read_text("utf-8"))


def compare(statements: list[run.Statement], base: list[dict], other: list[dict]) -> dict:
    """Counts against the base replay, and each statement whose status changed."""
    label = {s.anon_id: s.label for s in statements}
    a = {r["anon_id"]: r["status"] for r in base}
    b = {r["anon_id"]: r["status"] for r in other}

    def counts(statuses: dict[str, str]) -> dict:
        done = {i: s for i, s in statuses.items() if s != "failed"}
        problem = [i for i in done if label[i] in metrics.PROBLEMATIC]
        correct = [i for i in done if label[i] == "supported"]
        return {
            "recall": sum(metrics.flagged(done[i]) for i in problem),
            "problem": len(problem),
            "false_flags": sum(metrics.flagged(done[i]) for i in correct),
            "correct": len(correct),
            "exact": sum(metrics.exact(label[i], s, True) for i, s in done.items()),
            "n": len(done),
            "failed": len(statuses) - len(done),
        }

    changes = [
        {"anon_id": i, "label": label[i], "from": a[i], "to": b.get(i, "failed")}
        for i in a
        if a[i] != b.get(i, "failed")
    ]
    lost = [
        c["anon_id"]
        for c in changes
        if c["label"] in metrics.PROBLEMATIC
        and c["from"] != "failed"
        and metrics.flagged(c["from"])
        and (c["to"] == "failed" or not metrics.flagged(c["to"]))
    ]
    return {"base": counts(a), "result": counts(b), "changes": changes, "lost_catches": lost}


def accepted(comparison: dict) -> bool:
    base, result = comparison["base"], comparison["result"]
    return (
        not comparison["lost_catches"]
        and result["failed"] == 0
        and result["recall"] >= base["recall"]
        and result["false_flags"] <= base["false_flags"]
        and result["exact"] >= base["exact"]
    )


def live_calls(work: Path) -> int:
    counts = json.loads((work / "tape-counts.json").read_text("utf-8"))
    return sum(n for kind, n in counts.items() if kind.endswith(" live"))


def row(name: str, comparison: dict, live: int) -> str:
    r = comparison["result"]
    moves = Counter(f"{c['label']}: {c['from']} -> {c['to']}" for c in comparison["changes"])
    shown = "; ".join(f"{k} ({n})" for k, n in sorted(moves.items())) or "none"
    verdict = "removable" if accepted(comparison) else "keep"
    return (
        f"| {name} | {r['recall']}/{r['problem']} | {r['false_flags']}/{r['correct']} "
        f"| {r['exact']}/{r['n']} | {shown} | {live} | {verdict} |"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tape", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--rules", default=",".join(replay.RULES), help="one replay per rule")
    parser.add_argument("--together", action="append", default=[], help="rules off together")
    args = parser.parse_args(argv)
    work = run.guard(args.work)
    statements = run.load_statements()
    base = replayed(args.tape, work / "base", [])
    runs = [([name], name) for name in filter(None, args.rules.split(","))]
    runs += [(sorted(names.split(",")), "together:" + names) for names in args.together]
    out = {}
    print("| Switched off | Recall | False flags | Exact | Status changes | Live calls | Result |")
    print("|---|---|---|---|---|---|---|")
    print(row("nothing (base)", compare(statements, base, base), live_calls(work / "base")))
    for disabled, name in runs:
        short = hashlib.sha256(",".join(disabled).encode()).hexdigest()[:8]
        folder = work / (name if len(disabled) == 1 else f"together-{len(disabled)}-{short}")
        comparison = compare(statements, base, replayed(args.tape, folder, disabled))
        live = live_calls(folder)
        out[name] = comparison | {"live_calls": live, "accepted": accepted(comparison)}
        print(row(name, comparison, out[name]["live_calls"]), flush=True)
    (work / "ablation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
