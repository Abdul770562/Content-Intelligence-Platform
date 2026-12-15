"""Development evaluation: labelled statements against the checker, and tasks for the agent.

Run from the repository root, with Ollama started by scripts/start-ollama.ps1:
    uv run --project backend python evals/mvp/run.py [--only statements|tasks] [--orders 2]
        [--sets text,pdf] [--tasks D1,D6] [--label name]

Files are read by the same code as in the app. A script can't judge whether a draft is good, so
every draft must also be read before its task counts as ended appropriately.
"""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import content

from groundwork.agent.records import Sentence, SentenceCheck
from groundwork.config import LINKEDIN_POST, SpeechSettings, model_settings_from_env
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.llm import OllamaModel
from groundwork.media import MediaReader
from groundwork.service import run_task
from groundwork.verify import NOT_CHECKED, ModelJudge, Verifier

HERE = Path(__file__).parent
REPORTS = HERE.parent / "reports"
PROBLEMS = ("altered", "invented")


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.lower()))


def shows(check: SentenceCheck, evidence: str, store: EvidenceStore) -> bool:
    """True if the supporting passages have most of the words that decide the label."""
    if evidence == "(picture)":
        return any(store.units[q.evidence_id].kind == "ai_description" for q in check.supporting)
    wanted = words(evidence)
    # Together, because a poster's lines, or a chart's labels and values, are separate passages.
    shown = words(" ".join(store.units[q.evidence_id].text for q in check.supporting))
    return len(wanted & shown) >= 0.7 * len(wanted)


def ingest(db: Database, media: MediaReader) -> tuple[dict[str, str], list[dict]]:
    ids, log = {}, []
    for source in [s for sources, _ in content.SETS.values() for s in sources] + [content.FLYER]:
        data = (HERE / getattr(content, "FOLDER", "sources") / source.file).read_bytes()
        started = time.monotonic()
        stored = db.add_file(data, source.file, source.ownership, source.title, media)
        ids[source.file] = stored.id
        passages = [u.model_dump(exclude_none=True) for u in db.evidence([stored.id])]
        seconds = round(time.monotonic() - started, 1)
        log.append({"file": source.file, "id": stored.id, "seconds": seconds, "passages": passages})
        print(f"{stored.id} {source.file}: {len(passages)} passages, {seconds} s")
    return ids, log


def check_statements(db: Database, ids: dict, judge: ModelJudge, sets: list[str], orders: int):
    rows = []
    for order in range(orders):
        items = [(name, n) for name in sets for n in range(len(content.SETS[name][1]))]
        for name, n in items[:: -1 if order % 2 else 1]:
            sources, statements = content.SETS[name]
            statement = statements[n]
            store = EvidenceStore(db, [ids[s.file] for s in sources])
            # Like a sentence that the author typed: no citations, and a new verifier.
            sentence = Sentence(text=statement.text, kind="fact", evidence_ids=[])
            check = Verifier(store, judge).check(sentence, store.units, 120) or NOT_CHECKED
            good = check.flagged == (statement.kind in PROBLEMS)
            rows.append(
                {
                    "set": name,
                    "number": n + 1,
                    "order": order + 1,
                    **statement._asdict(),
                    "correct": good,
                    "right_source": shows(check, statement.evidence, store),
                    "check": check.model_dump(),
                }
            )
            if not good:
                why = " ".join(check.reasons)[:200]
                print(f"WRONG {name}-{n + 1} {statement.kind}: {check.status} | {statement.text}")
                print(f"      {why}")
    return rows


def share(rows: list[dict], condition) -> str:
    hits = sum(map(condition, rows))
    return f"{hits}/{len(rows)} = {hits / len(rows):.0%}" if rows else "none"


def measures(rows: list[dict]) -> dict[str, str]:
    def flagged(row):
        return SentenceCheck(**row["check"]).flagged

    problems = [r for r in rows if r["kind"] in PROBLEMS]
    fine = [r for r in rows if r["kind"] not in PROBLEMS]
    return {
        "problems flagged (recall)": share(problems, flagged),
        "flags that are correct (precision)": share(
            [r for r in rows if flagged(r)], lambda r: r["kind"] in PROBLEMS
        ),
        "correct statements flagged": share(fine, flagged),
        "invented first-person flagged": share(
            [r for r in rows if r["kind"] == "invented"], flagged
        ),
        "supported with the right source": share(
            [r for r in fine if not flagged(r)], lambda r: r["right_source"]
        ),
    }


def run_tasks(db: Database, ids: dict, model: OllamaModel, wanted: list[str]) -> list[dict]:
    results = []
    for task in content.TASKS:
        if wanted and task.id not in wanted:
            continue
        sources = [ids[file] for file in task.sources]
        run_id = run_task(
            db, task.objective, sources, model, ModelJudge(model), word_limits=LINKEDIN_POST
        )
        record = db.run(run_id)
        draft = [s.model_dump() for s in db.draft(run_id)]
        results.append({**task._asdict(), "record": record.model_dump(mode="json"), "draft": draft})
        tools = Counter(s.tool for s in record.steps)
        print(f"\n{task.id} {task.type}: {task.objective}")
        print(
            f"  {record.stop_reason} {record.seconds:.0f} s, {len(record.steps)} steps", dict(tools)
        )
        print(f"  summary: {record.summary} {record.open_issues}")
        for s in draft:
            check = s["check"]
            print(f"  [{check['status']}] {s['text']} {' '.join(check['reasons'])[:160]}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["statements", "tasks"])
    parser.add_argument("--orders", type=int, default=1)
    parser.add_argument("--sets", default=",".join(content.SETS))
    parser.add_argument("--tasks", default="")
    parser.add_argument("--seed", type=int, default=0, help="other seeds give other drafts")
    parser.add_argument("--label", default="mvp-dev")
    options = parser.parse_args()

    settings = model_settings_from_env().model_copy(update={"seed": options.seed})
    model = OllamaModel(settings)
    if problem := model.problem():
        raise SystemExit(problem)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        db = Database(Path(folder))
        ids, log = ingest(db, MediaReader(model, SpeechSettings()))
        rows, tasks = [], []
        if options.only != "tasks":
            sets = options.sets.split(",")
            rows = check_statements(db, ids, ModelJudge(model), sets, options.orders)
            for order in range(1, options.orders + 1):
                print(f"\nOrder {order}")
                for name in [*sets, "all"]:
                    chosen = [r for r in rows if r["order"] == order and name in (r["set"], "all")]
                    print(f"  {name}: {json.dumps(measures(chosen))}")
        if options.only != "statements":
            tasks = run_tasks(db, ids, model, [t for t in options.tasks.split(",") if t])
        db.close()

    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    report = {
        "label": options.label,
        "commit": commit.strip(),
        "content_sha256": hashlib.sha256((HERE / "content.py").read_bytes()).hexdigest(),
        "model": settings.model_dump(),
        "labels": "Fixed at writing time by the AI assistant. Not independently verified.",
        "sources": log,
        "statements": rows,
        "tasks": tasks,
    }
    target = REPORTS / f"{options.label}-{datetime.now():%Y%m%d-%H%M%S}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nSaved {target.name}")


if __name__ == "__main__":
    main()
