"""Score the three filled workbooks, prepare adjudication, then write the final labels.

Run from the repository root, after `build.py`:

    uv run --project backend python evals/human/score.py           # agreement + disagreements.xlsx
    uv run --project backend python evals/human/score.py --final   # after adjudication

Reads `work/returned/{owner,labeller-1,labeller-2}.xlsx` and `work/private/mapping.json`.
Writes to `work/scores/`, which Git ignores:
- `AGREEMENT.md`: Cohen's kappa per pair, Fleiss' kappa, agreement per category, confusion matrices.
- `disagreements.xlsx`: every statement without three equal valid labels, for adjudication. Never
  overwritten once it exists.
- with `--hybrid` instead: labels from construction rules and the AI panel (`hybrid.py`),
  written to `work/hybrid/`. No human workbook is read.
- with `--final`: `dev_labels.csv` (final labels, with every person's label and note kept),
  `ADJUDICATION.md` (which guide rules the disagreements came down to) and `AI_VS_HUMAN.md`.

The returned workbooks are only read, never changed.
"""

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import labelling as lab  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Font  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

WORK = HERE / "work"
THRESHOLD = 0.7
ADJUDICATION_HEADERS = [
    "ID",
    "Statement",
    "Earlier in the post",
    "Sources",
    "Owner",
    "Owner notes",
    "Labeller 1",
    "Labeller 1 notes",
    "Labeller 2",
    "Labeller 2 notes",
    "Adjudicated label",
    "Guide rule at issue",
    "Reason",
]
RULE_MENTION = re.compile(r"\bR([1-9])\b")


class Round(NamedTuple):
    mapping: dict
    rows: dict[str, dict]  # anon ID -> mapping row
    people: dict[str, lab.Labels]
    complete: list[str]  # IDs with three valid labels
    disputed: list[str]  # IDs without three equal valid labels


def fmt(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value:.3f}"


def load(work: Path) -> Round:
    source = work / "private" / "mapping.json"
    if not source.is_file():
        raise SystemExit(f"No {source}. Run build.py first.")
    mapping = json.loads(source.read_text(encoding="utf-8"))
    rows = {r["anon_id"]: r for r in mapping["statements"]}
    ids = sorted(rows)
    people = {}
    for person in lab.WORKBOOKS:
        path = work / "returned" / f"{person}.xlsx"
        if not path.is_file():
            raise SystemExit(f"Missing {path.name} in {path.parent}.")
        people[person] = lab.read_labels(path, ids)
    complete = [i for i in ids if all(people[p].labels[i] for p in lab.WORKBOOKS)]
    disputed = [
        i
        for i in ids
        if len({people[p].labels[i] for p in lab.WORKBOOKS}) != 1 or not people["owner"].labels[i]
    ]
    return Round(mapping, rows, people, complete, disputed)


def agreement(r: Round) -> dict:
    """All the numbers of AGREEMENT.md, over the statements with three valid labels."""
    ids = r.complete
    labels = {p: [r.people[p].labels[i] for i in ids] for p in lab.WORKBOOKS}
    pairs = [(a, b) for n, a in enumerate(lab.WORKBOOKS) for b in lab.WORKBOOKS[n + 1 :]]
    result: dict = {"n": len(ids), "pairs": {}, "categories": {}}
    if not ids:
        return result
    for a, b in pairs:
        result["pairs"][(a, b)] = {
            "kappa": lab.cohen_kappa(labels[a], labels[b]),
            "agree": sum(x == y for x, y in zip(labels[a], labels[b], strict=True)) / len(ids),
            "matrix": lab.confusion(labels[a], labels[b]),
        }
    ratings = [[r.people[p].labels[i] for p in lab.WORKBOOKS] for i in ids]
    result["fleiss"] = lab.fleiss_kappa(lab.category_counts(ratings))
    result["unanimous"] = sum(len(set(x)) == 1 for x in ratings) / len(ids)
    result["distribution"] = {p: Counter(labels[p]) for p in lab.WORKBOOKS}
    by_category = defaultdict(list)
    for i, rating in zip(ids, ratings, strict=True):
        by_category[r.rows[i]["category"]].append(rating)
    for category, group in sorted(by_category.items()):
        result["categories"][category] = {
            "n": len(group),
            "unanimous": sum(len(set(x)) == 1 for x in group) / len(group),
            "fleiss": lab.fleiss_kappa(lab.category_counts(group)),
        }
    return result


def rule_mentions(r: Round, ids: list[str]) -> Counter:
    found = Counter()
    for i in ids:
        for p in lab.WORKBOOKS:
            note = r.people[p].notes[i]
            found.update(f"R{n}" for n in set(RULE_MENTION.findall(note)))
            if note.upper().startswith("AMBIGUOUS"):
                found["AMBIGUOUS"] += 1
    return found


def _listed(invalid: dict[str, str]) -> str:
    return ", ".join(f"{k}={v!r}" for k, v in invalid.items()) or "-"


def agreement_report(r: Round, a: dict) -> str:
    out = ["# Agreement between the three labellers", ""]
    problems = []
    for p in lab.WORKBOOKS:
        got = r.people[p]
        if got.missing or got.invalid:
            problems.append(
                f"- {p}: {len(got.missing)} missing ({', '.join(got.missing) or '-'}), "
                f"{len(got.invalid)} invalid ({_listed(got.invalid)})"
            )
    total = len(r.rows)
    out += [
        f"Statements: {total}. With three valid labels: {a['n']}. Left out of the numbers below: "
        f"{total - a['n']}.",
        "",
    ]
    if problems:
        out += ["Missing or invalid labels (these statements go to adjudication):", *problems, ""]
    if not a["n"]:
        return "\n".join([*out, "No statement has three valid labels."])
    fleiss = a["fleiss"]
    if math.isnan(fleiss) or fleiss < THRESHOLD:
        out += [
            f"> **WARNING: Fleiss' kappa is {fmt(fleiss)}, below {THRESHOLD}.** The three people "
            "don't agree well enough for these labels to be used as a reference. Look at the "
            "disagreements and the guide rules behind them before adjudicating, and consider "
            "revising the guide and relabelling.",
            "",
        ]
    out += [
        f"- Fleiss' kappa, three labellers: **{fmt(fleiss)}**",
        f"- All three gave the same label: {a['unanimous']:.1%}",
        "",
        "A kappa measures agreement, not correctness: three people can agree on a wrong label. "
        "The labels become a reference only after adjudication, and their quality depends on the "
        "guide and on the people.",
        "",
        "| Pair | Cohen's kappa | Same label |",
        "|---|---|---|",
    ]
    out += [
        f"| {x} / {y} | {fmt(v['kappa'])} | {v['agree']:.1%} |" for (x, y), v in a["pairs"].items()
    ]
    out += [
        "",
        "## Labels chosen",
        "",
        "| Person | " + " | ".join(lab.NAMES[c] for c in lab.CODES) + " |",
        "|---|" + "---|" * len(lab.CODES),
    ]
    for p, counts in a["distribution"].items():
        out.append(f"| {p} | " + " | ".join(str(counts[c]) for c in lab.CODES) + " |")
    out += [
        "",
        "## Per category",
        "",
        "Categories come from the private mapping; the labellers never saw them.",
        "",
        "| Category | n | All three agree | Fleiss' kappa |",
        "|---|---|---|---|",
    ]
    for c, v in a["categories"].items():
        out.append(f"| {c} | {v['n']} | {v['unanimous']:.1%} | {fmt(v['fleiss'])} |")
    out += [
        "",
        "Small categories give unstable kappas; read them with their n.",
        "",
        "## Confusion matrices",
        "",
    ]
    for (x, y), v in a["pairs"].items():
        out += [
            f"Rows: {x}. Columns: {y}.",
            "",
            "| | " + " | ".join(lab.NAMES[c] for c in lab.CODES) + " |",
            "|---|" + "---|" * len(lab.CODES),
        ]
        out += [
            f"| {lab.NAMES[c]} | " + " | ".join(map(str, row)) + " |"
            for c, row in zip(lab.CODES, v["matrix"], strict=True)
        ]
        out.append("")
    disputed = rule_mentions(r, r.disputed)
    agreed = rule_mentions(r, [i for i in r.rows if i not in set(r.disputed)])
    out += [
        "## Guide rules named in notes",
        "",
        f"How often a rule was named in a note, on the {len(r.disputed)} disputed statements and "
        f"on the {len(r.rows) - len(r.disputed)} others. A rule named often on disputed statements "
        "is a candidate for clearer wording. Adjudication records the rule at issue properly "
        "(ADJUDICATION.md).",
        "",
        "| Rule | Disputed | Others |",
        "|---|---|---|",
    ]
    for rule in sorted(disputed.keys() | agreed.keys()):
        out.append(f"| {rule} | {disputed[rule]} | {agreed[rule]} |")
    return "\n".join(out) + "\n"


def _style(sheet, widths: dict[str, int]) -> None:
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "B2"


def write_disagreements(r: Round, work: Path, path: Path) -> None:
    """The adjudication workbook. It shows what people chose, never the AI labels or categories."""
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Disagreements"
    sheet.append(ADJUDICATION_HEADERS)
    blank = load_workbook(work / "blank" / "owner.xlsx", read_only=True)
    statements = {
        row[0]: row for row in blank[lab.STATEMENTS].iter_rows(min_row=2, values_only=True)
    }
    for i in r.disputed:
        given = []
        for p in lab.WORKBOOKS:
            got = r.people[p]
            code = got.labels[i]
            shown = (
                lab.NAMES[code]
                if code
                else f"(invalid: {got.invalid[i]})"
                if i in got.invalid
                else "(missing)"
            )
            given += [shown, got.notes[i]]
        sheet.append([*statements[i][:4], *given, None, None, None])
    _style(
        sheet,
        dict(zip("ABCDEFGHIJKLM", (7, 50, 35, 8, 14, 30, 14, 30, 14, 30, 24, 12, 40), strict=True)),
    )
    if r.disputed:
        last = len(r.disputed) + 1
        for formula, cells in (
            ('"' + ",".join(lab.LABELS) + '"', f"K2:K{last}"),
            ('"' + ",".join(lab.RULES) + '"', f"L2:L{last}"),
        ):
            check = DataValidation(type="list", formula1=formula, allow_blank=True)
            sheet.add_data_validation(check)
            check.add(cells)
    sources = wb.create_sheet(lab.SOURCES)
    for row in blank[lab.SOURCES].iter_rows(values_only=True):
        sources.append(list(row))
    _style(sources, dict(zip("ABCDEFGH", (8, 7, 16, 13, 30, 14, 90, 20), strict=True)))
    lab.save_workbook(wb, path)


class Decision(NamedTuple):
    label: str
    rule: str
    reason: str


def read_adjudication(path: Path, disputed: list[str]) -> dict[str, Decision]:
    sheet = load_workbook(path, read_only=True, data_only=True)["Disagreements"]
    rows = list(sheet.iter_rows(values_only=True))
    if [str(h) for h in rows[0][: len(ADJUDICATION_HEADERS)]] != ADJUDICATION_HEADERS:
        raise ValueError(f"{path.name}: the columns were changed.")
    decisions, problems = {}, []
    for row in rows[1:]:
        if not row or row[0] is None:
            continue
        sid = str(row[0])
        code = lab.parse_label(row[10]) if row[10] is not None else None
        if not code:
            problems.append(f"{sid}: no valid adjudicated label ({row[10]!r})")
            continue
        decisions[sid] = Decision(code, str(row[11] or "").strip(), str(row[12] or "").strip())
    if set(decisions) != set(disputed) and not problems:
        problems.append(
            f"IDs differ from the disputed statements: {sorted(set(disputed) ^ set(decisions))}"
        )
    if problems:
        raise ValueError(f"{path.name} isn't finished:\n" + "\n".join(problems))
    return decisions


def final_labels(r: Round, decisions: dict[str, Decision]) -> list[dict]:
    out = []
    for i, row in sorted(r.rows.items()):
        entry = {
            "anon_id": i,
            "dataset": row["dataset"],
            "original_id": row["original_id"],
            "category": row["category"],
            "input_type": row["input_type"],
        }
        for p in lab.WORKBOOKS:
            got = r.people[p]
            entry[f"{p}_label"] = got.labels[i] or (
                f"invalid:{got.invalid[i]}" if i in got.invalid else ""
            )
            entry[f"{p}_notes"] = got.notes[i]
        if i in decisions:
            d = decisions[i]
            entry |= {
                "label": d.label,
                "decided_by": "adjudicated",
                "rule": d.rule,
                "reason": d.reason,
            }
        else:
            entry |= {
                "label": r.people["owner"].labels[i],
                "decided_by": "unanimous",
                "rule": "",
                "reason": "",
            }
        out.append(entry)
    return out


def adjudication_report(r: Round, decisions: dict[str, Decision]) -> str:
    rules = Counter(d.rule or "(none given)" for d in decisions.values())
    out = [
        "# Adjudication",
        "",
        f"{len(decisions)} of {len(r.rows)} statements needed adjudication.",
        "",
        "## Guide rules at issue",
        "",
        "The rule the adjudicator named as the cause of each disagreement. The most frequent ones "
        "are where the guide most needs clearer wording or examples.",
        "",
        "| Rule | Statements |",
        "|---|---|",
    ]
    out += [f"| {rule} | {n} |" for rule, n in rules.most_common()]
    moved = Counter()
    for i, d in decisions.items():
        for p in lab.WORKBOOKS:
            given = r.people[p].labels[i]
            if given and given != d.label:
                moved[(lab.NAMES[given], lab.NAMES[d.label])] += 1
    out += [
        "",
        "## Labels changed by adjudication",
        "",
        "| Given | Final | Times |",
        "|---|---|---|",
    ]
    out += [f"| {a} | {b} | {n} |" for (a, b), n in moved.most_common()]
    return "\n".join(out) + "\n"


def ai_report(labels: list[dict], rows: dict[str, dict]) -> str:
    """How the original AI-side labels compare with the final human labels."""
    out = [
        "# Original AI labels against the final human labels",
        "",
        "The original labels were written by an AI model when the evaluation sets were built. "
        "Agreement with them is **not** evidence that either side is correct: where they differ, "
        "the human label is the reference for later evaluations, but it can also be wrong. "
        "Disagreements are worth reading one by one.",
        "",
    ]
    exact = [(e, rows[e["anon_id"]]["ai_label"]) for e in labels if rows[e["anon_id"]]["ai_label"]]
    agree = sum(e["label"] == ai for e, ai in exact)
    flagged = [(e, rows[e["anon_id"]]["ai_flagged"]) for e in labels]
    agree_flag = sum((e["label"] != "supported") == f for e, f in flagged)
    out += [
        f"- Four labels, on the {len(exact)} statements whose original label names one: "
        f"{agree} the same ({agree / len(exact):.1%})."
        if exact
        else "- No four-label comparison possible.",
        f"- Accepted versus flagged (Supported or not), {len(flagged)} statements: "
        f"{agree_flag} the same ({agree_flag / len(flagged):.1%}).",
        "",
        "Some original labels only say that a statement should be flagged, not which label it "
        "should get (MVP 'altered' statements and remediation statements a checker must flag). "
        "They count only in the accepted-versus-flagged comparison.",
        "",
    ]
    review = [(e, rows[e["anon_id"]]["extra"].get("ai_review_label")) for e in labels]
    review = [(e, lab.FROM_APP.get(x, x)) for e, x in review if x]
    if review:
        same = sum(e["label"] == x for e, x in review)
        out += [
            f"- A second AI review (Gate B set 3 only), {len(review)} statements: "
            f"{same} the same ({same / len(review):.1%}).",
            "",
        ]
    out += [
        "## Per category",
        "",
        "| Category | n | Same four-way label | Same accepted/flagged |",
        "|---|---|---|---|",
    ]
    by_category = defaultdict(list)
    for e in labels:
        by_category[e["category"]].append(e)
    for category, group in sorted(by_category.items()):
        four = [
            (e, rows[e["anon_id"]]["ai_label"]) for e in group if rows[e["anon_id"]]["ai_label"]
        ]
        four_text = f"{sum(e['label'] == a for e, a in four)}/{len(four)}" if four else "-"
        flag = sum((e["label"] != "supported") == rows[e["anon_id"]]["ai_flagged"] for e in group)
        out.append(f"| {category} | {len(group)} | {four_text} | {flag}/{len(group)} |")
    kinds = Counter()
    examples = defaultdict(list)
    for e in labels:
        row = rows[e["anon_id"]]
        ai = row["ai_label"] or ("flagged" if row["ai_flagged"] else "supported")
        human = e["label"]
        if (ai == "flagged" and human != "supported") or ai == human:
            continue
        key = (ai, human)
        kinds[key] += 1
        if len(examples[key]) < 3:
            examples[key].append(e | {"text": row["text"]})
    out += ["", "## Most common disagreements", ""]
    if not kinds:
        out.append("None.")
    for (ai, human), n in kinds.most_common():
        out += [f"### AI {ai}, people {human}: {n}", ""]
        out += [
            f'- {e["anon_id"]} ({e["original_id"]}, {e["category"]}): "{e["text"]}"'
            + (f" Reason: {e['reason']}" if e["reason"] else "")
            for e in examples[(ai, human)]
        ]
        out.append("")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--work", type=Path, default=WORK, help="work folder (default: work/)")
    parser.add_argument(
        "--final", action="store_true", help="read the adjudication, write final labels"
    )
    parser.add_argument(
        "--hybrid", action="store_true", help="construction + AI panel labels (no human files)"
    )
    args = parser.parse_args(argv)
    if args.hybrid:
        import hybrid

        counts = hybrid.write(args.work)
        print(f"Wrote dev_labels.csv and AI_VS_PANEL.md to {args.work / 'hybrid'}: {counts}")
        return
    r = load(args.work)
    scores = args.work / "scores"
    scores.mkdir(parents=True, exist_ok=True)
    a = agreement(r)
    (scores / "AGREEMENT.md").write_text(agreement_report(r, a), encoding="utf-8")
    print(
        f"Fleiss' kappa {fmt(a.get('fleiss', math.nan))} on {a['n']} statements; "
        f"{len(r.disputed)} to adjudicate. Report: {scores / 'AGREEMENT.md'}"
    )
    sheet = scores / "disagreements.xlsx"
    if not args.final:
        if sheet.exists():
            print(f"{sheet.name} exists and is left alone. Delete it to make a new one.")
        else:
            write_disagreements(r, args.work, sheet)
            print(f"Adjudicate in {sheet}, then run again with --final.")
        return
    decisions = read_adjudication(sheet, r.disputed) if r.disputed else {}
    labels = final_labels(r, decisions)
    with (scores / "dev_labels.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(labels[0]))
        writer.writeheader()
        writer.writerows(labels)
    (scores / "ADJUDICATION.md").write_text(adjudication_report(r, decisions), encoding="utf-8")
    (scores / "AI_VS_HUMAN.md").write_text(ai_report(labels, r.rows), encoding="utf-8")
    print(f"Wrote dev_labels.csv, ADJUDICATION.md and AI_VS_HUMAN.md to {scores}.")


if __name__ == "__main__":
    main()
