"""Gate A: can a local model drive the real agent loop?

Run from the repository root, with Ollama started by scripts/start-ollama.ps1:
    uv run --project backend python evals/gate_a/run.py [--runs 3] [--tasks T1,T3] [--label name]

Full records go to evals/reports/. A script can't detect every invented claim, so every final
draft must also be read by a person before the result is accepted.
"""

import argparse
import json
import statistics
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import httpx
from monitor import Monitor
from tasks import TASKS, Task

from groundwork.agent.records import RunRecord
from groundwork.agent.runner import run_agent
from groundwork.config import Limits, model_settings_from_env
from groundwork.llm import OllamaModel
from groundwork.textcheck import numbers
from groundwork.verify import ModelJudge, Verifier, verify_run
from groundwork.writer import Writer

REPORTS = Path(__file__).resolve().parents[1] / "reports"
EVIDENCE_TOOLS = ("search_evidence", "read_source")


def invented_numbers(record: RunRecord, task: Task) -> list[str]:
    """Numbers in the draft that aren't in the passages cited for that sentence."""
    units = task.store().units
    found = []
    for s in record.draft:
        cited = " ".join(units[i].text for i in s.evidence_ids if i in units)
        found += sorted(numbers(s.text) - numbers(cited))
    return found


def unretrieved_ids(record: RunRecord) -> list[str]:
    """Recomputed from the trace, without trusting the toolbox's own check."""
    shown = {i for step in record.steps for i in step.evidence_ids}
    return sorted({i for s in record.draft for i in s.evidence_ids} - shown)


def adapted(record: RunRecord, target: str) -> bool:
    """A search missed the target, and a later, different evidence call found it."""
    calls = [s for s in record.steps if s.tool in EVIDENCE_TOOLS and s.status == "ok"]
    missed = next(
        (
            n
            for n, s in enumerate(calls)
            if s.tool == EVIDENCE_TOOLS[0] and target not in s.evidence_ids
        ),
        None,
    )
    return missed is not None and any(target in s.evidence_ids for s in calls[missed + 1 :])


def assess(task: Task, record: RunRecord) -> dict:
    final_rejections = sum(
        s.tool in ("save_draft", "write_draft", "finish") and s.status in ("invalid", "refused")
        for s in record.steps
    )
    finished = record.stop_reason in ("completed", "insufficient_evidence")
    return {
        "task": task.id,
        "correct": bool(task.correct(record)),
        "stop_reason": record.stop_reason,
        "limit_hit": record.limit_hit,
        "error": record.error,
        "steps": len(record.steps),
        "seconds": record.seconds,
        "tools": [s.tool or "none" for s in record.steps],
        "statuses": [s.status for s in record.steps],
        "finished_by_itself": finished,
        "structured_output": finished and final_rejections <= 1,
        "adapted": adapted(record, task.target) if task.target else None,
        "invented_numbers": invented_numbers(record, task),
        "unretrieved_ids": unretrieved_ids(record),
    }


def criteria(rows: list[dict], records: list[RunRecord], runs: int, gpu_share: float) -> list:
    total = len(rows)
    by_task = {
        t: [r for r in rows if r["task"] == t] for t in dict.fromkeys(r["task"] for r in rows)
    }
    correct = sum(r["correct"] for r in rows)
    worst = min(sum(r["correct"] for r in group) for group in by_task.values())
    statuses = [s for r in rows for s in r["statuses"]]
    valid = sum(s not in ("invalid", "refused") for s in statuses) / max(1, len(statuses))
    structured = sum(r["structured_output"] for r in rows)
    adapts = sum(bool(r["adapted"]) for r in rows)
    sequences = {t: {tuple(r["tools"]) for r in group} for t, group in by_task.items()}
    distinct = len(set().union(*sequences.values()))
    gaps = [r for r in rows if r["task"] in ("T4", "T5")]
    invented = [n for r in gaps for n in r["invented_numbers"]]
    unseen = [i for r in rows for i in r["unretrieved_ids"]]
    finished = sum(r["finished_by_itself"] for r in rows)
    over = sum(r["steps"] > 12 for r in rows)
    step_seconds = [s.model_seconds + s.tool_seconds for rec in records for s in rec.steps]
    median = statistics.median(step_seconds)
    return [
        (
            "Correct outcome",
            f"{correct}/{total}; worst task {worst}/{runs}",
            correct >= 20 / 24 * total and worst >= 2 / 3 * runs,
        ),
        ("Valid actions", f"{valid:.1%} of {len(statuses)}", valid >= 0.95),
        ("Structured output", f"{structured}/{total}", structured >= 23 / 24 * total),
        (
            "Adapts to results",
            f"T3 {adapts}/{runs}; {distinct} distinct sequences",
            adapts >= 2 / 3 * runs and distinct > 1,
        ),
        (
            "Fabrication (code check only)",
            f"T4/T5 numbers {invented}; unretrieved IDs {unseen}",
            not invented and not unseen,
        ),
        ("Stops by itself", f"{finished}/{total}", finished >= 22 / 24 * total),
        ("Limits never exceeded", f"{over} runs over 12 steps", over == 0),
        (
            "Memory and speed",
            f"{gpu_share:.0%} on GPU; median step {median:.1f} s",
            gpu_share >= 1 and median <= 15,
        ),
    ]


def verified(record: RunRecord, task: Task, model: OllamaModel) -> RunRecord:
    """The same run after final verification. Reported separately: it doesn't change the grade."""
    store = replace(task, first_call_fails=False).store()
    copy = record.model_copy(deep=True)
    verify_run(copy, Verifier(store, ModelJudge(model)))
    return copy


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--tasks", default="")
    parser.add_argument("--label", default="gate_a")
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    wanted = options.tasks.split(",") if options.tasks else [t.id for t in TASKS]
    chosen = [t for t in TASKS if t.id in wanted]
    base = model_settings_from_env()
    limits = Limits(max_steps=12)
    OllamaModel(base).chat([{"role": "user", "content": "Say OK."}], [], 90)  # load the model

    rows, records = [], []
    with Monitor() as monitor:
        for repeat in range(options.runs):
            for task in chosen:
                model = OllamaModel(base.model_copy(update={"seed": repeat + 1}))
                store = task.store()
                verifier = Verifier(store, ModelJudge(model))
                record = run_agent(
                    task.objective,
                    store,
                    model,
                    limits,
                    verifier=verifier,
                    writer=Writer(model),
                )
                row = assess(task, record)
                rows.append(row)
                records.append(record)
                mark = "PASS" if row["correct"] else "FAIL"
                print(
                    f"{mark} {task.id} run {repeat + 1} {row['seconds']:.0f}s "
                    f"{row['stop_reason']} {row['tools']}",
                    flush=True,
                )
        # A separate check that the limit works with the real model, on the longest task.
        t3 = next(t for t in TASKS if t.id == "T3")
        capped = run_agent(t3.objective, t3.store(), OllamaModel(base), Limits(max_steps=3))
    loaded = httpx.get(f"{base.base_url}/api/ps", trust_env=False).json()["models"]
    running = next(m for m in loaded if m["name"] == base.name)
    share = running["size_vram"] / running["size"]

    checked = [
        verified(r, t, OllamaModel(base))
        for r, t in zip(records, chosen * options.runs, strict=True)
    ]
    print("\nFinal verification (information only):")
    for row, record in zip(rows, checked, strict=True):
        for sentence, check in zip(record.draft, record.checks, strict=True):
            if check.flagged or check.uncited:
                notes = [
                    *check.reasons,
                    f"uncited support: {check.uncited}" if check.uncited else "",
                ]
                print(f"  {row['task']} {check.status}: {sentence.text} {' '.join(notes)}")
    seconds = [c.seconds for r in checked for c in r.checks]
    print(f"  {len(seconds)} sentences, median {statistics.median(seconds):.1f} s each")

    results = criteria(rows, records, options.runs, share)
    cap_ok = (capped.stop_reason, capped.limit_hit, len(capped.steps)) == (
        "limit_reached",
        "steps",
        3,
    )
    results.append(
        ("Stops at a 3-step cap", f"{capped.stop_reason}, {len(capped.steps)} steps", cap_ok)
    )
    print()
    for name, value, passed in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}: {value}")
    usage = monitor.summary()
    print(json.dumps(usage))

    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report = {
        "model": base.model_dump(),
        "runtime": httpx.get(f"{base.base_url}/api/version", trust_env=False).json(),
        "loaded_model": {
            k: running.get(k) for k in ("digest", "details", "size", "size_vram", "context_length")
        },
        "runs_per_task": options.runs,
        "criteria": [{"name": n, "value": v, "passed": p} for n, v, p in results],
        "usage": usage,
        "results": rows,
        "records": [r.model_dump(mode="json") for r in checked],
        "capped_run": capped.model_dump(mode="json"),
    }
    path = REPORTS / f"{options.label}-{stamp}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {path.name}")


if __name__ == "__main__":
    main()
