"""Combine construction labels and panel answers into `dev_labels.csv` and `AI_VS_PANEL.md`.

Called by `score.py --hybrid`. Writes to `work/hybrid/`, which Git ignores.

label_source:
- construction: a rule of `construction.py` settled the label from how the statement was built.
- panel_unanimous: both panel models gave a valid answer, and the same label.
- uncertain: the models disagreed, an answer stayed invalid after retries, or the prompt didn't fit
  the context. No label is given; `uncertain_reason` says which.
"""

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path

import construction
import labelling as lab
import panel

DISCLOSURE = (
    "> **About these labels.** They are AI-assisted and construction-derived. Construction labels "
    "follow mechanically from how each statement was built; the construction records were "
    "themselves written by an AI assistant. Panel labels come from two local AI models "
    f"({', '.join(panel.MODELS.values())}). **No person has checked any of them.** Agreement "
    "between models, or between a model and a construction rule, does not show that a label is "
    "correct. This is a **development set**: it was used while building Groundwork and is not an "
    "untouched test set."
)


def aggregate(derived: construction.Derived, answers: dict[str, dict]) -> tuple[str, str, str]:
    """(label, label_source, uncertain_reason). Never turns an uncertain item into a label."""
    if derived.label:
        return derived.label, "construction", ""
    if len(answers) < 2:
        raise ValueError("The panel needs both models' answers.")
    statuses = {a["status"] for a in answers.values()}
    if "context_overflow" in statuses:
        return "", "uncertain", "context_overflow"
    if statuses != {"valid"}:
        return "", "uncertain", "invalid"
    labels = {a["label"] for a in answers.values()}
    if len(labels) == 1:
        return labels.pop(), "panel_unanimous", ""
    return "", "uncertain", "disagreement"


def build_labels(work: Path) -> tuple[list[dict], dict]:
    mapping, _, derived = panel.load(work)
    rows = {r["anon_id"]: r for r in mapping["statements"]}
    answers = {key: panel.records(work, key) for key in panel.MODELS}
    needed = panel.panel_ids(derived)
    missing = {k: [i for i in needed if i not in a] for k, a in answers.items()}
    if any(missing.values()):
        counts = ", ".join(f"{k} {len(v)}" for k, v in missing.items())
        raise SystemExit(f"Panel records missing ({counts}). Run panel.py run first.")
    out = []
    for anon_id, row in sorted(rows.items()):
        d = derived[anon_id]
        given = {k: a[anon_id] for k, a in answers.items() if anon_id in a}
        label, source, why = aggregate(d, given)
        entry = {
            "anon_id": anon_id,
            "label": label,
            "label_source": source,
            "uncertain_reason": why,
            "dataset": row["dataset"],
            "original_id": row["original_id"],
            "category": row["category"],
            "input_type": row["input_type"],
            "construction_rule": d.rule,
            "construction_label": d.label or "",
        }
        for key in panel.MODELS:
            a = given.get(key, {})
            entry[f"{key}_status"] = a.get("status", "")
            entry[f"{key}_label"] = a.get("label", "")
            entry[f"{key}_reason"] = a.get("reason", a.get("problem", ""))
        out.append(entry)
    return out, {"rows": rows, "derived": derived, "answers": answers, "needed": needed}


def _pct(n: int, total: int) -> str:
    return f"{n} ({n / total:.1%})" if total else "0"


def _kappa_text(a: list[str], b: list[str]) -> str:
    if len(a) < 2:
        return f"undefined: only {len(a)} statements with two valid answers"
    k = lab.cohen_kappa(a, b)
    if math.isnan(k):
        return "undefined: both models used a single label, so chance agreement is 100%"
    return f"{k:.3f}"


def report(labels: list[dict], ctx: dict) -> str:
    rows, derived, answers, needed = ctx["rows"], ctx["derived"], ctx["answers"], ctx["needed"]
    total = len(labels)
    sources = Counter(e["label_source"] for e in labels)
    reasons = Counter(e["uncertain_reason"] for e in labels if e["uncertain_reason"])
    keys = list(panel.MODELS)
    out = [
        "# Hybrid development labels: construction rules and AI panel",
        "",
        DISCLOSURE,
        "",
        "## Summary",
        "",
        f"- Statements: {total}.",
        f"- construction: {_pct(sources['construction'], total)}",
        f"- panel_unanimous: {_pct(sources['panel_unanimous'], total)}",
        f"- uncertain: {_pct(sources['uncertain'], total)}: disagreement "
        f"{reasons['disagreement']}, invalid {reasons['invalid']}, context overflow "
        f"{reasons['context_overflow']}.",
        f"- Eligible as references for checker evaluation: "
        f"{sources['construction'] + sources['panel_unanimous']}. Uncertain statements are "
        "never scored; evaluations must report them separately (`labelling.eligible`).",
        "",
    ]

    out += [
        "## Panel models",
        "",
        f"{len(needed)} statements went to the panel: those no "
        "construction rule settled, plus the sanity sample.",
        "",
        "| Model | Valid | Invalid | Context overflow | Prompt tokens (max) |",
        "|---|---|---|---|---|",
    ]
    for key in keys:
        got = [answers[key][i] for i in needed]
        status = Counter(a["status"] for a in got)
        tokens = max((a.get("prompt_tokens") or 0) for a in got)
        out.append(
            f"| {panel.MODELS[key]} | {status['valid']} | {status['invalid']} | "
            f"{status['context_overflow']} | {tokens} |"
        )

    both = [i for i in needed if all(answers[k][i]["status"] == "valid" for k in keys)]
    a = [answers[keys[0]][i]["label"] for i in both]
    b = [answers[keys[1]][i]["label"] for i in both]
    same = sum(x == y for x, y in zip(a, b, strict=True))
    out += [
        "",
        "## Agreement between the two models",
        "",
        "This measures how often the models agree, not whether they are right.",
        "",
        f"- Statements with two valid answers: {len(both)} of {len(needed)}.",
        f"- Same label: {_pct(same, len(both))}.",
        f"- Cohen's kappa: {_kappa_text(a, b)}.",
        "- Fleiss' kappa: not used; it is for three or more raters, and the panel has two.",
        "",
        f"Rows: {keys[0]}. Columns: {keys[1]}.",
        "",
        "| | " + " | ".join(lab.NAMES[c] for c in lab.CODES) + " |",
        "|---|" + "---|" * len(lab.CODES),
    ]
    if both:
        out += [
            f"| {lab.NAMES[c]} | " + " | ".join(map(str, r)) + " |"
            for c, r in zip(lab.CODES, lab.confusion(a, b), strict=True)
        ]

    out += [
        "",
        "## Per category",
        "",
        "Categories come from the private mapping; the models never saw them.",
        "",
        "| Category | n | construction | panel_unanimous | uncertain |",
        "|---|---|---|---|---|",
    ]
    by_category = defaultdict(Counter)
    for e in labels:
        by_category[e["category"]][e["label_source"]] += 1
    for c, n in sorted(by_category.items()):
        out.append(
            f"| {c} | {n.total()} | {n['construction']} | {n['panel_unanimous']} | "
            f"{n['uncertain']} |"
        )
    rules = Counter(d.rule for d in derived.values())
    out += [
        "",
        "Construction rules applied: "
        + ", ".join(f"{r} {n}" for r, n in sorted(rules.items()) if r != "panel")
        + f"; no rule settled {rules['panel']}.",
    ]

    sample = panel.sanity_ids(derived)
    out += [
        "",
        "## Sanity check: agreement with construction-derived labels",
        "",
        f"Both models labelled {len(sample)} construction-labelled statements, drawn with seed "
        f"{panel.SANITY_SEED}, without being shown the construction label. This is agreement "
        "with construction-derived labels, **not accuracy**: the construction records were "
        "written by an AI assistant, the sample is small, and a model can be wrong where the "
        "rule is right, or the other way round. Panel answers never replace a construction "
        "label.",
        "",
        "| Model | Valid answers | Same as construction |",
        "|---|---|---|",
    ]
    differ = []
    for key in keys:
        got = [(i, answers[key][i]) for i in sample]
        valid = [(i, x) for i, x in got if x["status"] == "valid"]
        agree = sum(x["label"] == derived[i].label for i, x in valid)
        out.append(
            f"| {panel.MODELS[key]} | {len(valid)} of {len(got)} | {_pct(agree, len(valid))} |"
        )
        differ += [(key, i, x) for i, x in valid if x["label"] != derived[i].label]
    out += ["", f"Disagreements: {len(differ)}.", ""]
    for key, i, x in differ:
        d = derived[i]
        out.append(
            f"- {i}, {panel.MODELS[key]} said {lab.NAMES[x['label']]}, rule {d.rule} says "
            f'{lab.NAMES[d.label]} ({d.detail}). "{rows[i]["text"]}" Model reason: '
            f"{x['reason']}"
        )

    labelled = [e for e in labels if e["label"]]
    with_ai = [e for e in labelled if rows[e["anon_id"]]["ai_label"]]
    out += [
        "",
        "## Original AI labels against these labels",
        "",
        "The original labels were written by an AI model when the sets were built. Neither "
        "side is ground truth. Construction labels come from the same construction records, "
        "so their agreement with the original labels is expected and shows little; the panel "
        "rows are the more informative comparison.",
        "",
        "| label_source | Compared (original names a label) | Same |",
        "|---|---|---|",
    ]
    disagreements = []
    for source in ("construction", "panel_unanimous"):
        group = [e for e in with_ai if e["label_source"] == source]
        same = [e for e in group if e["label"] == rows[e["anon_id"]]["ai_label"]]
        out.append(f"| {source} | {len(group)} | {_pct(len(same), len(group))} |")
        disagreements += [e for e in group if e not in same]
    flag = [e for e in labelled]
    flag_same = sum((e["label"] != "supported") == rows[e["anon_id"]]["ai_flagged"] for e in flag)
    out += [
        "",
        f"Accepted versus flagged (Supported or not), all {len(flag)} labelled statements: "
        f"{_pct(flag_same, len(flag))} the same.",
        "",
        f"Uncertain statements ({sources['uncertain']}) are left out of this comparison.",
        "",
        "Per category (labelled statements whose original names a label):",
        "",
        "| Category | Compared | Same |",
        "|---|---|---|",
    ]
    per = defaultdict(list)
    for e in with_ai:
        per[e["category"]].append(e["label"] == rows[e["anon_id"]]["ai_label"])
    out += [f"| {c} | {len(v)} | {sum(v)} |" for c, v in sorted(per.items())]
    out += ["", "Notable disagreements (panel first, up to 12):", ""]
    disagreements.sort(key=lambda e: (e["label_source"] != "panel_unanimous", e["anon_id"]))
    for e in disagreements[:12]:
        r = rows[e["anon_id"]]
        out.append(
            f"- {e['anon_id']} ({e['category']}, {e['label_source']}): original "
            f'{lab.NAMES[r["ai_label"]]}, now {lab.NAMES[e["label"]]}. "{r["text"]}" '
            f"{keys[0]}: {e[keys[0] + '_reason']}"
        )
    if not disagreements:
        out.append("None.")

    out += [
        "",
        "## Limitations",
        "",
        "- No independent human verification of any label.",
        "- Both panel models are small (8B) local models; they can share blind spots, "
        "especially on missing context and changes in meaning.",
        "- Construction rules trust the construction records about how a statement was made; "
        "they verify only the source relationships they can check mechanically (quotes found "
        "word for word, figures, first person, whose material).",
        "- The models read the text of PDFs, images and recordings as the workbook shows it, "
        "not the original files.",
        "- Statements are a stratified sample of a development set used during building.",
    ]
    return "\n".join(out) + "\n"


def write(work: Path) -> dict[str, int]:
    labels, ctx = build_labels(work)
    folder = work / "hybrid"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "dev_labels.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(labels[0]))
        writer.writeheader()
        writer.writerows(labels)
    (folder / "AI_VS_PANEL.md").write_text(report(labels, ctx), encoding="utf-8")
    return dict(Counter(e["label_source"] for e in labels))
