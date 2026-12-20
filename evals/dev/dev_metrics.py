"""Metrics for the development evaluation, and the BASELINE.md report. No model, no files.

Definitions, fixed before any result was seen:

- Labels (construction or AI panel): supported, contradicted, unsupported, needs_confirmation.
- Checker statuses: supported, contradicted, conflicting, unsupported, needs_confirmation,
  not_checked; plus `failed` here when the checker gave no usable check (an exception, a missing
  check, or a check with checked=False, which the product stores as "unsupported").
- Flagged: a completed check whose status is contradicted, conflicting, unsupported or
  needs_confirmation. Not flagged: supported or not_checked. A failure is neither: it is counted
  separately and left out of every rate.
- Problematic: label contradicted, unsupported or needs_confirmation. Correct: label supported.
- Recall: problematic statements flagged / problematic statements completed.
- False-flag rate: correct statements flagged / correct statements completed.
- Exact status, strict: checker status == label. Exact status, app-mapped: the same, except that
  `conflicting` counts as `contradicted`, as the labelling guide maps it. Both are reported.
- Contradicted versus unsupported: the label (contradicted or unsupported) against every checker
  status, with contradicted and conflicting kept apart.
"""

import math
import statistics
from collections import Counter, defaultdict

LABELS = ["supported", "contradicted", "unsupported", "needs_confirmation"]
STATUSES = [
    "supported",
    "contradicted",
    "conflicting",
    "unsupported",
    "needs_confirmation",
    "not_checked",
    "failed",
]
FLAGGED = {"contradicted", "conflicting", "unsupported", "needs_confirmation"}
NOT_FLAGGED = {"supported", "not_checked"}
PROBLEMATIC = {"contradicted", "unsupported", "needs_confirmation"}
APP_MAPPED = {"conflicting": "contradicted"}
MIN_N = 10  # below this, a subgroup shows counts only, never a percentage


def wilson(hits: int, total: int, z: float = 1.96) -> dict:
    """A proportion with its 95% Wilson score interval."""
    if total <= 0:
        return {"hits": hits, "n": total, "rate": None, "low": None, "high": None}
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z / (1 + z * z / total) * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2))
    return {
        "hits": hits,
        "n": total,
        "rate": p,
        "low": max(0.0, centre - half),
        "high": min(1.0, centre + half),
    }


def flagged(status: str) -> bool:
    if status == "failed":
        raise ValueError("A failed check is neither flagged nor not flagged.")
    return status in FLAGGED


def exact(label: str, status: str, mapped: bool) -> bool:
    return (APP_MAPPED.get(status, status) if mapped else status) == label


def core(rows: list[dict]) -> dict:
    """Rates over completed checks; failures counted apart. Rows: label, status."""
    done = [r for r in rows if r["status"] != "failed"]
    problems = [r for r in done if r["label"] in PROBLEMATIC]
    correct = [r for r in done if r["label"] == "supported"]
    return {
        "statements": len(rows),
        "failed": len(rows) - len(done),
        "recall": wilson(sum(flagged(r["status"]) for r in problems), len(problems)),
        "false_flag_rate": wilson(sum(flagged(r["status"]) for r in correct), len(correct)),
        "exact_strict": wilson(sum(exact(r["label"], r["status"], False) for r in done), len(done)),
        "exact_app_mapped": wilson(
            sum(exact(r["label"], r["status"], True) for r in done), len(done)
        ),
    }


def confusion(rows: list[dict], labels: list[str] = LABELS) -> dict[str, dict[str, int]]:
    table = {label: dict.fromkeys(STATUSES, 0) for label in labels}
    for r in rows:
        if r["label"] in table:
            table[r["label"]][r["status"]] += 1
    return table


def breakdown(rows: list[dict], field: str) -> dict[str, dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r[field]].append(r)
    return {name: core(group) for name, group in sorted(groups.items())}


def timing(seconds: list[float]) -> dict:
    if not seconds:
        return {"n": 0, "median": None, "max": None}
    return {"n": len(seconds), "median": statistics.median(seconds), "max": max(seconds)}


def summarise(rows: list[dict]) -> dict:
    """Rows: label, label_source, category, input_type, status, seconds."""
    return {
        "overall": core(rows),
        "by_category": breakdown(rows, "category"),
        "by_input_type": breakdown(rows, "input_type"),
        "by_label_source": breakdown(rows, "label_source"),
        "confusion": confusion(rows),
        "contradicted_vs_unsupported": confusion(rows, ["contradicted", "unsupported"]),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "seconds": timing([r["seconds"] for r in rows if r.get("seconds") is not None]),
    }


def stability(runs: dict[str, list[str]]) -> dict:
    """runs: statement -> statuses in repeat order. A change is a repeat whose status differs from
    the first repeat's; failures count as their own status here, and are also reported apart."""
    changes = sum(s != statuses[0] for statuses in runs.values() for s in statuses[1:])
    compared = sum(len(statuses) - 1 for statuses in runs.values())
    return {
        "statements": len(runs),
        "repeats": sorted({len(s) for s in runs.values()}),
        "changed_at_least_once": sum(len(set(s)) > 1 for s in runs.values()),
        "verdict_changes": wilson(changes, compared),
        "flag_changes": wilson(
            sum(_flag(s) != _flag(statuses[0]) for statuses in runs.values() for s in statuses[1:]),
            compared,
        ),
        "failed_runs": sum(s == "failed" for statuses in runs.values() for s in statuses),
    }


def _flag(status: str) -> str:
    return "failed" if status == "failed" else str(flagged(status))


# --- the report


def rate(m: dict) -> str:
    if m["n"] == 0:
        return "n = 0"
    if m["n"] < MIN_N:
        return f"{m['hits']}/{m['n']} (n < {MIN_N}: no rate given)"
    return f"{m['rate']:.1%} ({m['hits']}/{m['n']}; 95% CI {m['low']:.1%}–{m['high']:.1%})"


def _group_table(groups: dict[str, dict], name: str) -> list[str]:
    lines = [
        f"| {name} | Statements | Failed | Recall | False-flag rate | Exact (app-mapped) |",
        "|---|---|---|---|---|---|",
    ]
    for key, m in groups.items():
        lines.append(
            f"| {key} | {m['statements']} | {m['failed']} | {rate(m['recall'])} | "
            f"{rate(m['false_flag_rate'])} | {rate(m['exact_app_mapped'])} |"
        )
    return lines


def _confusion_table(table: dict[str, dict[str, int]]) -> list[str]:
    lines = [
        "| Label \\ checker | " + " | ".join(STATUSES) + " |",
        "|---" * (len(STATUSES) + 1) + "|",
    ]
    for label, row in table.items():
        lines.append(f"| {label} | " + " | ".join(str(row[s]) for s in STATUSES) + " |")
    return lines


def report(meta: dict, main: dict | None, stable: dict | None) -> str:
    out = [
        "# Development evaluation baseline",
        "",
        "> **What this is.** A development-set evaluation of the frozen checker, run through the "
        "product's own save-draft verification with the real local model. The reference labels "
        "are construction-derived or come from a unanimous two-model AI panel. **No person has "
        "checked them.** They are not human-verified ground truth, and the development set was "
        "used while building Groundwork, so these numbers can be optimistic and say nothing about "
        "the separate test set kept for the final evaluation.",
        "",
        "## Configuration",
        "",
        f"- Evaluation date: {meta['date']}",
        f"- Product/checker commit: `{meta['commit']}`"
        + (" (with uncommitted changes)" if meta.get("dirty") else ""),
        f"- Product code digest (SHA-256 of `backend/src/groundwork`): `{meta['code_digest']}`",
        f"- Model: `{meta['model']}`, digest `{meta['model_digest']}`",
        f"- Ollama: {meta['ollama_version']}",
        f"- Frozen checker settings: {', '.join(f'{k}={v}' for k, v in meta['settings'].items())}",
        f"- Speech settings: {', '.join(f'{k}={v}' for k, v in meta['speech'].items())}",
        "- Path: sources stored in a product database (media read by the product's readers); "
        "each statement saved as a new sentence of a finished run through `Worker.save_draft`, "
        "and the check job that this queues (`check_edits`) run in this process, sequentially.",
        "",
        "## Statements",
        "",
        f"- Development sample: {meta['sample']} statements.",
        f"- Eligible (label source construction or panel_unanimous): {meta['eligible']} "
        f"({', '.join(f'{k} {v}' for k, v in meta['eligible_by_source'].items())}).",
        f"- Excluded: {meta['excluded']} "
        f"({', '.join(f'{k} {v}' for k, v in meta['excluded_by_source'].items()) or 'none'}); "
        "they have no primary label and are never scored.",
        "",
        "## Definitions",
        "",
        "- **Flagged**: checker status contradicted, conflicting, unsupported or "
        "needs_confirmation. **Not flagged**: supported or not_checked.",
        "- **Failed**: no usable check (an error, no check, or a check the product marks "
        "`checked=False`). Counted apart, never treated as flagged or not flagged, and left out of "
        "every rate.",
        "- **Problematic**: label contradicted, unsupported or needs_confirmation. **Correct**: "
        "label supported.",
        "- **Recall**: problematic statements flagged / problematic statements checked.",
        "- **False-flag rate**: correct statements flagged / correct statements checked.",
        "- **Exact status, strict**: status identical to the label. **App-mapped**: the same, "
        "but conflicting counts as contradicted (the labelling guide's mapping).",
        "- A statement that the product splits into several sentences takes the most severe "
        "status of its sentences (contradicted, conflicting, unsupported, needs_confirmation, "
        "supported, not_checked).",
        f"- Intervals are 95% Wilson intervals. A group with fewer than {MIN_N} statements shows "
        "counts only.",
    ]
    if main:
        o = main["overall"]
        out += [
            "",
            "## Results (observed)",
            "",
            f"Repeat {main['repeat']} of {main['repeats']}. {o['statements']} statements, "
            f"{o['failed']} failed.",
            "",
            f"- Recall: {rate(o['recall'])}",
            f"- False-flag rate: {rate(o['false_flag_rate'])}",
            f"- Exact status, strict: {rate(o['exact_strict'])}",
            f"- Exact status, app-mapped: {rate(o['exact_app_mapped'])}",
            f"- Checker time per statement: median {main['seconds']['median']:.1f} s, maximum "
            f"{main['seconds']['max']:.1f} s (n = {main['seconds']['n']})",
            f"- Wall time of the run: {main['wall_seconds'] / 60:.0f} min",
            "",
            "### Contradicted versus unsupported",
            "",
            *_confusion_table(main["contradicted_vs_unsupported"]),
            "",
            "### All labels against all statuses",
            "",
            *_confusion_table(main["confusion"]),
            "",
            "### By statement category",
            "",
            *_group_table(main["by_category"], "Category"),
            "",
            "### By input type",
            "",
            *_group_table(main["by_input_type"], "Input type"),
            "",
            "### By label source",
            "",
            *_group_table(main["by_label_source"], "Label source"),
        ]
    if stable:
        s = stable["result"]
        out += [
            "",
            "## Stability (observed)",
            "",
            f"- Selection: {stable['selection']}",
            f"- Composition: {stable['composition']}",
            f"- Each statement checked {stable['repeats']} times, each a separate checker call "
            "(separate cache entries by repeat index; none replayed from the main run).",
            f"- Statements whose status changed at least once: {s['changed_at_least_once']} of "
            f"{s['statements']}",
            f"- Status changes against the first repeat: {rate(s['verdict_changes'])}",
            f"- Flag changes (flagged versus not flagged) against the first repeat: "
            f"{rate(s['flag_changes'])}",
            f"- Failed runs: {s['failed_runs']}",
            f"- Wall time: {stable['wall_seconds'] / 60:.0f} min",
        ]
        if meta["settings"].get("seed") is not None:
            out.append(
                "- The frozen settings fix the sampling seed "
                f"(seed={meta['settings']['seed']}), so "
                "identical input is expected to give identical output. This measures how "
                "reproducible the frozen configuration is, not how much verdicts would vary under "
                "other seeds or sampling."
            )
    out += [
        "",
        "## Limitations",
        "",
        "- Labels are AI-assisted and construction-derived; agreement between models is not "
        "correctness. Construction records were written by an AI assistant.",
        "- Development data, used during building: not a measure of performance on new material.",
        "- Small subgroups: rates are shown only from "
        f"{MIN_N} statements, and even then intervals are wide.",
        "- One machine, one model build, sampling settings as frozen (fixed seed): other hardware "
        "or Ollama versions may give other results.",
        "- Context sentences before a statement are stored as already checked, so only the "
        "statement itself is verified, as when an author edits one sentence.",
    ]
    return "\n".join(out) + "\n"
