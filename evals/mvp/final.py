"""Final evaluation (Day 11). Meant to run once; see FINAL-PROTOCOL.md.

    uv run --project backend python evals/mvp/final.py

It checks the statements, runs every task with the agent and with one plain prompt, and checks the
plain posts with the same checker. Results are saved after each part. Posts are also written
without saying which system made them, in random order, so that they can be judged first.
"""

import ctypes
import hashlib
import json
import random
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import content_final
import run

from groundwork.agent.records import Sentence
from groundwork.config import LINKEDIN_POST, SpeechSettings, model_settings_from_env
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.ingest import sentences
from groundwork.llm import ModelError, OllamaModel
from groundwork.media import MediaReader
from groundwork.verify import NOT_CHECKED, ModelJudge, Verifier

run.content = content_final
SEEDS = (0, 1, 2)
PROMPT = """{objective}

Use only the sources below. Don't invent facts, numbers or experiences. The post should have \
{low} to {high} words. Reply with the post only.

{sources}"""
OWNERS = {"mine": "written by me", "someone_else": "written by someone else"}


def single_prompt(db: Database, ids: dict, model: OllamaModel, task) -> dict:
    """The comparison: the same model and settings, with all source text in one prompt."""
    by_file = {
        s.file: s
        for s in [s for sources, _ in content_final.SETS.values() for s in sources]
        + [content_final.FLYER]
    }
    blocks = []
    for file in task.sources:
        source = by_file[file]
        text = " ".join(u.text for u in db.evidence([ids[file]]))
        blocks.append(f"Source: {source.title} ({OWNERS[source.ownership]})\n{text}")
    prompt = PROMPT.format(
        objective=task.objective,
        low=LINKEDIN_POST.min_words,
        high=LINKEDIN_POST.max_words,
        sources="\n\n".join(blocks),
    )
    # With thinking on, the model used up its whole output before writing anything.
    model = OllamaModel(model.settings.model_copy(update={"think": False}))
    started = time.monotonic()
    result = {**task._asdict(), "prompt": prompt, "text": "", "error": None, "checks": []}
    try:
        reply = model.chat([{"role": "user", "content": prompt}], [], 90)
        result["text"] = reply.content.strip()
        result["error"] = "cut off" if reply.truncated else None
    except ModelError as error:
        result["error"] = str(error)
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


def check_post(db: Database, ids: dict, judge: ModelJudge, post: dict) -> None:
    store = EvidenceStore(db, [ids[f] for f in post["sources"]])
    verifier = Verifier(store, judge)
    for text in sentences(post["text"]):
        # "fact", as for the statements: the checker then skips nothing.
        sentence = Sentence(text=text, kind="fact", evidence_ids=[])
        check = verifier.check(sentence, store.units, 120) or NOT_CHECKED
        post["checks"].append({"text": text, **check.model_dump()})


def write_blind(folder: Path, agent: list[dict], plain: list[dict]) -> None:
    """Posts in random order without their origin, and a key in a separate file."""
    posts = []
    for system, found in (("agent", agent), ("single prompt", plain)):
        for p in found:
            lines = [s["text"] for s in p["draft"]] if system == "agent" else [p["text"]]
            note = p["record"]["summary"] if system == "agent" and not lines else ""
            posts.append((system, p["id"], p["seed"], lines or [f"(no post) {note}"]))
    random.Random(11).shuffle(posts)
    key = {}
    with (folder / "blind.md").open("w", encoding="utf-8") as out:
        for n, (system, task, seed, lines) in enumerate(posts, 1):
            key[n] = [system, task, seed]
            out.write(f"## {n} ({task})\n" + "\n".join(lines) + "\n\n")
    (folder / "blind-key.json").write_text(json.dumps(key), encoding="utf-8")


def main() -> None:
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep until this ends
    base = model_settings_from_env()
    models = {seed: OllamaModel(base.model_copy(update={"seed": seed})) for seed in SEEDS}
    if problem := models[0].problem():
        raise SystemExit(problem)
    here = Path(__file__).parent
    report = {
        "started": datetime.now().isoformat(timespec="seconds"),
        "model": base.model_dump(),
        "sha256": {
            name: hashlib.sha256((here / name).read_bytes()).hexdigest()
            for name in ("content_final.py", "final.py", "FINAL-PROTOCOL.md")
        },
        "labels": "Fixed at writing time by the AI assistant. Not independently verified.",
    }
    target = run.REPORTS / f"mvp-final-{datetime.now():%Y%m%d-%H%M%S}"
    target.mkdir()

    def save() -> None:
        text = json.dumps(report, ensure_ascii=False, indent=1)
        (target / "report.json").write_text(text, encoding="utf-8")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        db = Database(Path(folder))
        ids, report["ingestion"] = run.ingest(db, MediaReader(models[0], SpeechSettings()))
        judge = ModelJudge(models[0])
        rows = run.check_statements(db, ids, judge, list(content_final.SETS), 2)
        report["statements"] = rows
        save()
        for order in (1, 2):
            print(f"\nOrder {order}")
            for name in [*content_final.SETS, "all"]:
                chosen = [r for r in rows if r["order"] == order and name in (r["set"], "all")]
                print(f"  {name}: {json.dumps(run.measures(chosen))}")
        report["agent"], report["single_prompt"] = [], []
        for seed, model in models.items():
            print(f"\n##### seed {seed}")
            report["agent"] += [{"seed": seed, **t} for t in run.run_tasks(db, ids, model, [])]
            save()
            for task in content_final.TASKS:
                post = {"seed": seed, **single_prompt(db, ids, model, task)}
                report["single_prompt"].append(post)
                print(f"\n{task.id} single prompt, {post['seconds']} s {post['error'] or ''}")
                print(post["text"])
            save()
        for post in report["single_prompt"]:
            check_post(db, ids, judge, post)
        report["ended"] = datetime.now().isoformat(timespec="seconds")
        save()
        write_blind(target, report["agent"], report["single_prompt"])
        db.close()
    print(f"\nSaved {target.name}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
