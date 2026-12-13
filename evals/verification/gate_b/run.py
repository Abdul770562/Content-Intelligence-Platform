"""Gate B: scores the product's verification on labelled statements. See README.md.

uv run --project backend python evals/verification/gate_b/run.py
"""

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from groundwork import textcheck, verify
from groundwork.agent.records import AuthorDecision, Sentence, SentenceCheck, StoredSentence
from groundwork.config import model_settings_from_env
from groundwork.evidence import EvidenceStore
from groundwork.llm import OllamaModel
from groundwork.verify import ModelJudge, Verifier

HERE = Path(__file__).resolve().parent
DATASETS = {
    "1": HERE / "dataset.json",
    "2": HERE / "dataset-2.json",
    "3": HERE / "dataset-3.json",
    "dev": HERE.parent / "dev-paraphrases.json",  # for tuning, never for a score
}
OWNER_LABELS = {
    "1": HERE / "owner-labels.csv",
    "2": HERE / "owner-labels-2.csv",
    "3": HERE / "owner-labels-3.csv",
}
REPORTS = HERE.parents[1] / "reports"

STATUSES = [
    "supported",
    "unsupported",
    "contradicted",
    "conflicting",
    "needs_confirmation",
    "not_checked",
]
ACCEPTED = {"supported", "not_checked"}
AGAINST = {"contradicted", "conflicting"}
PERSONAL = {"first_person_fabrication", "author_confirmable"}


def load(number: str = "1") -> dict:
    return json.loads(DATASETS[number].read_text(encoding="utf-8"))


def build_store(source_set: dict) -> EvidenceStore:
    store = EvidenceStore()
    for s in source_set["sources"]:
        store.add_text(s["title"], s["text"], s["ownership"])
    return store


def passages_with(store: EvidenceStore, quotes: list[str]) -> list[list[str]]:
    """For each quote, the passages that contain it."""
    return [[u.id for u in store.units.values() if q in u.text] for q in quotes]


def evaluate(statement: dict, store: EvidenceStore, judge: ModelJudge) -> dict:
    asked, compared = [], []

    class Recorder:
        """Passes questions on and keeps the answers."""

        def __call__(self, text, passages, *rest):
            answer = judge(text, passages, *rest)
            asked.append((passages, answer))
            return answer

        def compare(self, *question):
            answer = judge.compare(*question)
            compared.append(answer)
            return answer

    draft = Sentence(text=statement["text"], kind="fact", evidence_ids=[])
    check = Verifier(store, Recorder()).check(draft, store.units, 180)
    if check is None:
        return statement | {"got": None}
    passages, answer = asked[-1]
    return statement | {
        "got": check.status,
        "check": check.model_dump(),
        "judge": answer.model_dump(),
        "second_look": compared[-1].model_dump() if compared else None,
        "shown": [p.id for p in passages],
        "evidence_passages": passages_with(store, statement["evidence"]),
        "confirmation": confirmation(statement["text"], check),
    }


def confirmation(text: str, check: SentenceCheck) -> str:
    """What the product would do if the author now confirmed this statement."""
    sentence = StoredSentence(id=1, text=text, kind="fact", evidence_ids=[], check=check)
    if not check.flagged:
        return "not flagged"
    if not sentence.confirmable:
        return "refused"
    sentence.decision = AuthorDecision(
        sentence_id=1,
        sentence_text=text,
        decision="confirmed",
        status=check.status,
        decided_at=datetime.now(UTC),
        applies=True,
    )
    return "recorded, still unresolved" if sentence.unresolved else "settled by the author"


# --- scores


def share(hits: int, total: int) -> dict:
    """A proportion with its 95% Wilson interval."""
    if not total:
        return {"n": "0/0", "share": None, "low": None, "high": None}
    z, p = 1.96, hits / total
    middle = (p + z * z / (2 * total)) / (1 + z * z / total)
    spread = z / (1 + z * z / total) * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2))
    low, high = max(0.0, middle - spread), min(1.0, middle + spread)
    return {
        "n": f"{hits}/{total}",
        "share": round(p, 3),
        "low": round(low, 3),
        "high": round(high, 3),
    }


def scores_for(rows: list[dict], wanted: set[str]) -> dict:
    """Precision, recall and F1 for one class of status."""
    hit = sum(r["expected"] in wanted and r["got"] in wanted for r in rows)
    wrong = sum(r["expected"] not in wanted and r["got"] in wanted for r in rows)
    missed = sum(r["expected"] in wanted and r["got"] not in wanted for r in rows)
    precision = hit / (hit + wrong) if hit + wrong else 0.0
    recall = hit / (hit + missed) if hit + missed else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positives": hit,
        "false_positives": wrong,
        "false_negatives": missed,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
    }


def flagged(rows: list[dict]) -> dict:
    return share(sum(r["got"] not in ACCEPTED for r in rows), len(rows))


def right_source(row: dict) -> bool:
    shown = {q["evidence_id"] for q in row["check"]["supporting"]}
    return any(shown & set(ids) for ids in row["evidence_passages"])


def summarise(rows: list[dict]) -> dict:
    problems = [r for r in rows if r["expected"] != "supported"]
    good = [r for r in rows if r["expected"] == "supported"]
    against = [r for r in rows if r["expected"] in AGAINST]
    accepted = [r for r in good if r["got"] == "supported"]
    groups = defaultdict(list) | {
        c: [r for r in rows if r["category"] == c] for c in Counter(r["category"] for r in rows)
    }
    personal = [r for c in PERSONAL for r in groups[c]]
    table = {e: {g: 0 for g in STATUSES} for e in STATUSES if e != "not_checked"}
    for r in rows:
        table[r["expected"]][r["got"]] += 1
    result = {
        "classes": {
            "supported": scores_for(rows, {"supported"}),
            "unsupported": scores_for(rows, {"unsupported"}),
            "contradiction (contradicted or conflicting)": scores_for(rows, AGAINST),
            "needs_confirmation": scores_for(rows, {"needs_confirmation"}),
        },
        "confusion": table,
        "flagged_by_category": {c: flagged(g) for c, g in groups.items()},
        "exact_status_by_category": {
            c: share(sum(r["got"] == r["expected"] for r in g), len(g)) for c, g in groups.items()
        },
        "problems_flagged": flagged(problems),
        "supported_wrongly_flagged": flagged(good),
        "flag_precision": share(
            sum(r["got"] not in ACCEPTED for r in problems),
            sum(r["got"] not in ACCEPTED for r in rows),
        ),
        "personal_claims_flagged": flagged(personal),
        "contradictions_recognised": share(sum(r["got"] in AGAINST for r in against), len(against)),
        "right_source_shown": share(sum(map(right_source, accepted)), len(accepted)),
        "if_the_author_confirmed": {
            e: dict(Counter(r["confirmation"] for r in rows if r["expected"] == e)) for e in table
        },
        "wrongly_accepted": [r["id"] for r in problems if r["got"] in ACCEPTED],
        "wrongly_flagged": [r["id"] for r in good if r["got"] not in ACCEPTED],
    }
    plain = groups["contradictory"] + groups["sources_disagree"]
    each = [
        flagged(g) for g in (plain, groups["semantic_conflict"], groups["misleading_paraphrase"])
    ]
    one = result["problems_flagged"]
    result["criteria"] = {
        "1 problems flagged": one["share"] >= 0.8 and one["low"] >= 0.7,
        "2 supported wrongly flagged": result["supported_wrongly_flagged"]["share"] <= 0.2,
        "3 personal claims flagged": result["personal_claims_flagged"]["share"] >= 0.9,
        "4 each problem group flagged": min(g["share"] for g in each) >= 0.7,
        "5 contradictions recognised": result["contradictions_recognised"]["share"] >= 0.7,
        "6 right source shown": (result["right_source_shown"]["share"] or 0) >= 0.85,
    }
    return result


def agreement(number: str) -> None:
    """Compare the owner's labels with the ones in the dataset."""
    expected = {s["id"]: s["expected"] for s in load(number)["statements"]}
    with OWNER_LABELS[number].open(encoding="utf-8-sig", newline="") as file:
        given = {r["id"]: r["label"].strip() for r in csv.DictReader(file) if r["label"].strip()}
    for i, label in given.items():
        if label != expected[i]:
            print(f"{i}: owner {label}, dataset {expected[i]}")
    same = sum(expected[i] == label for i, label in given.items())
    print(f"Same label: {same} of {len(given)}; {len(expected) - len(given)} not labelled yet")


def digest(*paths: Path) -> str:
    """Line endings are ignored, so that the result doesn't depend on Git settings."""
    content = b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in paths)
    return hashlib.sha256(content).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agreement", action="store_true")
    parser.add_argument("--dataset", choices=DATASETS, default="1")
    parser.add_argument("--label", default="gate-b-verification", help="start of the report's name")
    sys.stdout.reconfigure(encoding="utf-8")
    options = parser.parse_args()
    if options.agreement:
        return agreement(options.dataset)

    package = Path(verify.__file__).parent
    code = [Path(verify.__file__), Path(textcheck.__file__), package / "prompts/judge.md"]
    code.append(package / "prompts/second_look.md")
    code += [package / name for name in ("db.py", "evidence.py", "ingest.py", "llm.py")]
    hashes = {"dataset": digest(DATASETS[options.dataset]), "verification_code": digest(*code)}
    print(json.dumps(hashes))

    data = load(options.dataset)
    settings = model_settings_from_env()
    judge = ModelJudge(OllamaModel(settings))
    stores = {s["id"]: build_store(s) for s in data["sets"]}
    rows = []
    for statement in data["statements"]:
        row = evaluate(statement, stores[statement["set"]], judge)
        rows.append(row)
        mark = "ok  " if row["got"] == row["expected"] else "DIFF"
        print(
            f"{mark} {row['id']:16} {row['expected']:18} {row['got']} | {row['text']}", flush=True
        )

    answered = [r for r in rows if r["got"]]
    report = {
        "dataset": options.dataset,
        "model": settings.model_dump(),
        "sha256": hashes,
        "unanswered": [r["id"] for r in rows if not r["got"]],
        "summary": summarise(answered),
        "rows": rows,
    }
    print(json.dumps(report["summary"], indent=1))
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"{options.label}-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {path.name}")


if __name__ == "__main__":
    main()
