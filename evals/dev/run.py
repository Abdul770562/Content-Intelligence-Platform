"""Development-set evaluation of the frozen checker, with the real local model (Step 5).

    uv run --project backend python evals/dev/run.py                 # every eligible statement
    uv run --project backend python evals/dev/run.py --repeats 3
    uv run --project backend python evals/dev/run.py --stability     # 40 statements, 3 times

Statements come from the hybrid-labelled development sample (`evals/human/work/`); only those
whose label source is construction or panel_unanimous are scored, the rest are counted. Each is
checked the way the product checks a sentence the author saved: its packet's sources are stored in
a product database (files read by the product's own readers), a finished run holds the context
sentences, `Worker.save_draft` saves the statement as a new sentence, and the check job that this
queues runs here, in this thread. One model call at a time.

Results are cached per statement under `evals/dev/work/` (Git ignores it), keyed by the statement,
its packet, the product code digest, the model digest, the Ollama version, the settings, the mode
and the repeat index. A failed check is recorded and tried again on the next invocation; it is
never counted as a result. Nothing under `evals/locked/` is ever read or written: every path goes
through `guard`, which refuses it. Only counts are printed.

Step 6 ablation (D-035): `--context NAME` checks with one of the contextual-chunk configurations
(`off`, `A`, `A+C`, `A+B+C`) in its own database; the flags are part of every cache key, and the
run writes its summary to its work folder without touching `BASELINE.md`.

    uv run --project backend python evals/dev/run.py --context A --work evals/dev/work/step6/A
    uv run --project backend python evals/dev/run.py --step6-report   # BASELINE.md, Step 6 part

Step 7 (D-036): `--verifier MODE` checks with one of the independent-verifier modes (`qwen`,
`verifier_only`, `either_flags`, `verifier_clears`); the mode, the verifier's model and its
thresholds are part of every cache key, and the summary also records the verifier's load time,
no-opinion counts and the process's memory and CPU use.

    uv run --project backend python evals/dev/run.py --verifier either_flags \
        --work evals/dev/work/step7/either_flags
    uv run --project backend python evals/dev/run.py --step7-report   # BASELINE.md, Step 7 part

Step 8 (D-037): `--decompose` checks with claim decomposition on; whether it is on, the prompt and
the rules' version are part of every cache key. The report adds the statements the heuristic picks,
how many were decomposed, the fallbacks by kind (never their text) and the extra time.

    uv run --project backend python evals/dev/run.py --decompose --work evals/dev/work/step8/on
    uv run --project backend python evals/dev/run.py --step8-report   # BASELINE.md, Step 8 part

Step 10 (D-038): `--record FOLDER` saves every model call of the run with its whole request and
reply (`replay.py`); `--replay FOLDER` checks again from those calls without the models, making
live only a call that isn't recorded, and `--disable RULE,...` switches fuzzy rules off in a
replay. Neither writes BASELINE.md; keep the folders and `--work` outside the repository.

    uv run --project backend python evals/dev/run.py --record $TAPE --work $SCRATCH/recorded
    uv run --project backend python evals/dev/run.py --replay $TAPE --work $SCRATCH/x \
        --disable added_time

Step 11 (D-039): `--clear-threshold P` sets the probability at which the independent verifier
clears a sentence in verifier_clears mode (0.9 unless given, never below 0.5); it keys every
result. In that mode, without decomposition, each record keeps `clear_scores`: the verifier's
support probability every time it was asked whether to clear the statement (None for no opinion).
`calibrate.py` uses them.

    uv run --project backend python evals/dev/run.py --replay $TAPE --work $SCRATCH/t \
        --clear-threshold 0.95

Step 12 (D-040): the injection classifier is on by default; `--no-classifier` and
`--classifier` set it. With it on, sources are stored in a database of their own. Each packet's
sources are one ingestion batch, stored when the packet's first statement is checked, as
without it (storing all packets first would change the search statistics, and with them what is
retrieved). `--spotlight` marks source text in every prompt. Both settings in effect key every
result.
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
ROOT = EVALS.parent
LOCKED = EVALS / "locked"
WORK = HERE / "work"
MAPPING = EVALS / "human" / "work" / "private" / "mapping.json"
LABELS = EVALS / "human" / "work" / "hybrid" / "dev_labels.csv"
PRODUCT = ROOT / "backend" / "src" / "groundwork"
BASELINE = HERE / "BASELINE.md"
sys.path.insert(0, str(HERE))

import dev_metrics as metrics  # noqa: E402

PRIMARY = ("construction", "panel_unanimous")
STABILITY_SIZE = 40
STABILITY_REPEATS = 3
STABILITY_SALT = "groundwork-dev-stability-v1"
OBJECTIVE = "Development evaluation: check one saved sentence."
SEVERITY = ["contradicted", "conflicting", "unsupported", "needs_confirmation", "supported"]
CONFIGURATIONS = {
    "off": {},
    "A": {"headers": True},
    "A+C": {"headers": True, "neighbour_windows": True},
    "A+B+C": {"headers": True, "section_notes": True, "neighbour_windows": True},
    "A-pdf": {"headers": True, "headers_pdf_only": True},  # Step 16: headers on PDF sources only
}
STEP6 = WORK / "step6"
VERIFIER_MODES = ("qwen", "verifier_only", "either_flags", "verifier_clears")
STEP7 = WORK / "step7"
STEP8 = WORK / "step8"
STEP6_FOLDERS = {"Baseline (pre-change control)": "control", "A": "A", "A+C": "A+C",
                 "A+B+C": "A+B+C"}  # fmt: skip


class LockedPathError(Exception):
    """A path inside the locked benchmark. The development runner never touches it."""


def guard(path: Path | str) -> Path:
    resolved = Path(path).resolve()
    locked = LOCKED.resolve()
    if resolved == locked or locked in resolved.parents:
        raise LockedPathError("The locked benchmark is not used by the development evaluation.")
    return resolved


@dataclass(frozen=True)
class Statement:
    anon_id: str
    text: str
    before: tuple[str, ...]
    packet: str
    label: str
    label_source: str
    category: str
    input_type: str


def load_statements(mapping: Path = MAPPING, labels: Path = LABELS) -> list[Statement]:
    """All statements of the sample, joined with their hybrid labels; refuses a mismatch."""
    rows = json.loads(guard(mapping).read_text("utf-8"))
    with guard(labels).open(encoding="utf-8", newline="") as f:
        found = {r["anon_id"]: r for r in csv.DictReader(f)}
    packets = rows["packets"]
    out = []
    for r in rows["statements"]:
        lab = found.pop(r["anon_id"], None)
        if lab is None:
            raise SystemExit("A statement of the sample has no row in the label file.")
        origin = packets[r["packet_id"]]["origin"]
        out.append(
            Statement(
                r["anon_id"],
                r["text"],
                tuple(r["before"]),
                origin,
                lab["label"],
                lab["label_source"],
                r["category"],
                r["input_type"],
            )
        )
    if found:
        raise SystemExit("The label file has rows for statements not in the sample.")
    return sorted(out, key=lambda s: s.anon_id)


def eligible(statements: list[Statement]) -> tuple[list[Statement], Counter, Counter]:
    """(scored, eligible counts by source, excluded counts by source). A primary label must be one
    of the four labels; anything else is excluded and counted, never scored."""
    keep = [s for s in statements if s.label_source in PRIMARY and s.label in metrics.LABELS]
    excluded = Counter(s.label_source for s in statements if s not in keep)
    return keep, Counter(s.label_source for s in keep), excluded


def stability_sample(statements: list[Statement], size: int = STABILITY_SIZE) -> list[Statement]:
    """The first `size` eligible statements in order of SHA-256(salt + anonymous ID)."""
    ranked = sorted(
        statements, key=lambda s: hashlib.sha256(f"{STABILITY_SALT}{s.anon_id}".encode()).digest()
    )
    return ranked[:size]


def composition(statements: list[Statement]) -> str:
    parts = []
    for field in ("label", "label_source", "category", "input_type"):
        counts = Counter(getattr(s, field) for s in statements)
        parts.append(f"{field}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return "; ".join(parts)


# --- packets


def _build_module():
    spec = importlib.util.spec_from_file_location("dev_human_build", EVALS / "human" / "build.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(EVALS / "human"))
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def load_packets() -> dict[str, dict]:
    """Every packet of the development pool, rebuilt from the original datasets."""
    packets, _, _ = _build_module().pool()
    return {key: {"sources": [asdict(s) for s in p.sources]} for key, p in packets.items()}


def source_file(relative: str) -> Path:
    return guard(EVALS / relative)


def packet_digest(packet: dict) -> str:
    body = []
    for s in packet["sources"]:
        entry = {k: s[k] for k in ("title", "ownership", "kind", "parts", "file")}
        if s["file"]:
            entry["file_sha256"] = hashlib.sha256(source_file(s["file"]).read_bytes()).hexdigest()
        body.append(entry)
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


# --- configuration and cache


def code_digest(folder: Path = PRODUCT) -> str:
    """SHA-256 over the product package's source files (paths and bytes), caches left out."""
    h = hashlib.sha256()
    for path in sorted(
        p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    ):
        h.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def cache_key(statement: Statement, packet: str, config: dict, mode: str, repeat: int) -> str:
    body = {
        "statement": [statement.anon_id, statement.text, list(statement.before)],
        "packet": packet,
        "code": config["code_digest"],
        "model": config["model"],
        "model_digest": config["model_digest"],
        "ollama": config["ollama_version"],
        "settings": config["settings"],
        "speech": config["speech"],
        "mode": mode,
        "repeat": repeat,
    }
    if config.get("context") is not None:  # Step 6: the contextual-chunk flags
        body["context"] = config["context"]
    if config.get("verifier") is not None:  # Step 7: the independent verifier
        body["verifier"] = config["verifier"]
    if config.get("decompose") is not None:  # Step 8: claim decomposition
        body["decompose"] = config["decompose"]
    for name in ("tape", "disabled", "injection", "spotlight", "speech_names"):  # Steps 10-16
        if config.get(name):
            body[name] = config[name]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class Checker(Protocol):
    def __call__(self, statement: Statement, packet: dict) -> dict:
        """{"status", "sentences": [...], "seconds"}; raises on failure."""
        ...


def final_status(checks: list[dict]) -> str:
    """The statement's status from its sentences' checks; failed if any check is unusable."""
    if not checks or any(c is None or not c.get("checked", False) for c in checks):
        return "failed"
    statuses = {c["status"] for c in checks}
    return next((s for s in SEVERITY if s in statuses), "not_checked")


def evaluate(
    statements: list[Statement],
    packets: dict[str, dict],
    checker: Checker,
    config: dict,
    work: Path,
    mode: str,
    repeats: int,
) -> tuple[list[dict], Counter]:
    """One record per statement and repeat. Returns the records and counts (fresh, replayed,
    failed). A cached success is replayed and marked so; a cached failure is tried again."""
    folder = guard(work) / "results"
    folder.mkdir(parents=True, exist_ok=True)
    digests = {key: packet_digest(packets[key]) for key in {s.packet for s in statements}}
    records, counts = [], Counter()
    for repeat in range(repeats):
        for s in statements:
            key = cache_key(s, digests[s.packet], config, mode, repeat)
            path = folder / f"{key}.json"
            if path.exists():
                record = json.loads(path.read_text("utf-8"))
                if record["status"] != "failed":
                    counts["replayed"] += 1
                    records.append(record | {"replayed": True})
                    continue
            started = time.perf_counter()
            try:
                result = checker(s, packets[s.packet])
                record = {"status": result["status"], "sentences": result["sentences"]}
                if "clear_scores" in result:  # Step 11
                    record["clear_scores"] = result["clear_scores"]
                seconds = result["seconds"]
            except Exception as error:  # recorded, never a result
                record = {"status": "failed", "sentences": [], "error": type(error).__name__}
                seconds = time.perf_counter() - started
            record |= {
                "anon_id": s.anon_id,
                "mode": mode,
                "repeat": repeat,
                "key": key,
                "seconds": seconds,
                "at": datetime.now(UTC).isoformat(),
            }
            path.write_text(json.dumps(record), encoding="utf-8")
            counts["fresh"] += 1
            counts["failed"] += record["status"] == "failed"
            records.append(record | {"replayed": False})
    return records, counts


def rows_for(statements: list[Statement], records: list[dict]) -> list[dict]:
    by_id = {s.anon_id: s for s in statements}
    return [
        {
            "label": by_id[r["anon_id"]].label,
            "label_source": by_id[r["anon_id"]].label_source,
            "category": by_id[r["anon_id"]].category,
            "input_type": by_id[r["anon_id"]].input_type,
            "status": r["status"],
            "seconds": r["seconds"] if r["status"] != "failed" else None,
        }
        for r in records
    ]


# --- the product


class ProductChecker:
    """The product's own save-draft verification, run in this thread, one call at a time."""

    def __init__(self, folder: Path, settings, speech, context=None, transport=None, tape=None):
        from groundwork.db import Database
        from groundwork.facts import FactExtractor
        from groundwork.llm import OllamaModel
        from groundwork.media import MediaReader
        from groundwork.notes import SectionNotes, model_id
        from groundwork.service import Worker
        from groundwork.verify import ModelJudge

        model = OllamaModel(settings, transport)
        facts = FactExtractor(model, model_id(model))  # the fact graph, as the application (D-046)
        if context is None:
            self.db = Database(guard(folder), facts=facts)
        else:
            notes = SectionNotes(model, model_id(model)) if context.section_notes else None
            self.db = Database(guard(folder), context=context, notes=notes, facts=facts)
        if tape is None:
            self.media = MediaReader(model, speech)
        else:
            from replay import transcriber

            from groundwork.media import _whisper

            self.media = MediaReader(model, speech, transcriber(tape, _whisper(speech.name)))
        self.worker = Worker(self.db, model, ModelJudge(model))  # never started
        self.sources: dict[str, list[str]] = {}
        self.names_for_speech = False  # Step 16: off, as in the application (D-042)
        self.ingestion: list[dict] = []
        self.scores: list[float | None] | None = None  # None: not watching

    def watch(self, verifier) -> None:
        """Keep every support probability of the independent verifier, statement by statement.
        In verifier_clears mode without decomposition each one decides whether to clear."""
        score = verifier.score

        def scored(*args, **kwargs):
            opinion = score(*args, **kwargs)
            if self.scores is not None:
                self.scores.append(opinion.probability)
            return opinion

        verifier.score = scored
        self.scores = []

    def _names(self, packet: dict) -> list[str]:
        """Names from the packet's text, PDF and DOCX sources, for its recordings (Step 16). An
        image would need the model to read it first, so its names aren't used."""
        from groundwork.ingest import extract
        from groundwork.textcheck import name_hints

        if not self.names_for_speech:
            return []
        texts = []
        for s in packet["sources"]:
            if not s["file"]:
                texts.append("\n\n".join(s["parts"]))
            elif s["kind"] in ("pdf", "docx"):
                path = source_file(s["file"])
                texts.append(extract(path.read_bytes(), path.name).text)
        return name_hints(texts)

    def _ingest(self, key: str, packet: dict) -> list[str]:
        if key not in self.sources:
            ids = []
            names = self._names(packet)
            with self.db.ingestion():  # one batch per packet (Step 12)
                for s in packet["sources"]:
                    started = time.perf_counter()
                    known = len(self.db.sources())
                    if s["file"]:
                        path = source_file(s["file"])
                        stored = self.db.add_file(
                            path.read_bytes(),
                            path.name,
                            s["ownership"],
                            s["title"],
                            self.media,
                            names if s["kind"] == "audio" else (),
                        )
                    else:
                        stored = self.db.add_text(
                            s["title"], "\n\n".join(s["parts"]), s["ownership"]
                        )
                    ids.append(stored.id)
                    self.ingestion.append(
                        {
                            "kind": s["kind"],
                            "seconds": round(time.perf_counter() - started, 2),
                            "new": len(self.db.sources()) > known,  # False: already stored
                        }
                    )
            self.sources[key] = ids
        return self.sources[key]

    def __call__(self, statement: Statement, packet: dict) -> dict:
        from groundwork.agent.records import Sentence, SentenceCheck
        from groundwork.db import DraftEdit
        from groundwork.ingest import sentences
        from groundwork.service import create_run

        source_ids = self._ingest(statement.packet, packet)
        watching = self.scores is not None
        if watching:
            self.scores = []
        run_id = create_run(self.db, OBJECTIVE, source_ids)
        context = [Sentence(text=t, kind="fact", evidence_ids=[]) for t in statement.before]
        done = SentenceCheck(status="not_checked", reasons=["Context, not evaluated."])
        record = self.db.run(run_id).model_copy(
            update={
                "stop_reason": "completed",
                "verification": "complete",
                "draft": context,
                "checks": [done] * len(context),
            }
        )
        self.db.finish_run(run_id, record)
        kept = [DraftEdit(id=s.id, text=s.text) for s in self.db.draft(run_id)]
        self.worker.save_draft(run_id, [*kept, DraftEdit(text=statement.text)])
        job = self.worker._jobs.get_nowait()  # the product's queued check_edits job
        started = time.perf_counter()
        job()
        seconds = time.perf_counter() - started
        count = len(sentences(statement.text))
        checked = self.db.draft(run_id)[-count:]
        found = [s.check.model_dump(mode="json") if s.check else None for s in checked]
        result = {"status": final_status(found), "sentences": found, "seconds": seconds}
        if watching:
            result["clear_scores"] = list(self.scores or [])
        return result


def _get(base_url: str, path: str) -> dict:
    import httpx

    return httpx.get(f"{base_url}{path}", timeout=10, trust_env=False).raise_for_status().json()


def ollama_identity(settings) -> dict:
    tags = {m["name"]: m for m in _get(settings.base_url, "/api/tags")["models"]}
    if settings.name not in tags:
        raise SystemExit(f"The model {settings.name} is not installed; nothing is downloaded.")
    return {
        "model": settings.name,
        "model_digest": tags[settings.name]["digest"],
        "ollama_version": _get(settings.base_url, "/api/version")["version"],
    }


def configuration(
    context: str | None = None, verifier: str | None = None, ollama: dict | None = None
) -> tuple[dict, object, object]:
    """`ollama`: the recorded model identity, for a replay that doesn't ask Ollama."""
    from groundwork.config import SpeechSettings, model_settings_from_env

    settings, speech = model_settings_from_env(), SpeechSettings()
    ollama = ollama or ollama_identity(settings)
    if ollama["model"] != settings.name:
        raise SystemExit("The recording was made with another model.")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", "backend/src"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    config = {
        "code_digest": code_digest(),
        "model": settings.name,
        "model_digest": ollama["model_digest"],
        "ollama_version": ollama["ollama_version"],
        "settings": settings.model_dump(mode="json"),
        "speech": speech.model_dump(mode="json"),
        "commit": commit,
        "dirty": bool(dirty),
    }
    if context is not None:
        from groundwork.config import ContextSettings

        config["context"] = ContextSettings(**CONFIGURATIONS[context]).model_dump(mode="json")
        config["context_name"] = context
    else:  # the application's default (Step 16: headers on PDF passages)
        from groundwork.config import context_settings_from_env

        if (default := context_settings_from_env()).active:
            config["context"] = default.model_dump(mode="json")
            config["context_name"] = "default"
    # The verifier mode in effect, also when it is the default (D-036), keys every result.
    from groundwork import verifier as v
    from groundwork.config import VerifierSettings, verifier_settings_from_env

    chosen = VerifierSettings(mode=verifier) if verifier else verifier_settings_from_env()
    config["verifier"] = {
        "settings": chosen.model_dump(mode="json"),
        "model": v.MODEL_ID,
        "threshold": v.THRESHOLD,
        "clear_threshold": v.CLEAR_THRESHOLD,
        "scoring": v.SCORING,
    }
    from groundwork import decompose as dc
    from groundwork.config import decompose_from_env

    config["decompose"] = {
        "enabled": decompose_from_env(),
        "version": dc.VERSION,
        "prompt": dc.PROMPT_SHA,
    }
    return config, settings, speech


# --- command line


def meta_for(config: dict, statements: list[Statement]) -> dict:
    scored, by_source, excluded = eligible(statements)
    return {
        "date": datetime.now(UTC).date().isoformat(),
        "commit": config["commit"],
        "dirty": config["dirty"],
        "code_digest": config["code_digest"],
        "model": config["model"],
        "model_digest": config["model_digest"],
        "ollama_version": config["ollama_version"],
        "settings": {k: v for k, v in config["settings"].items() if k not in ("name", "base_url")},
        "speech": config["speech"],
        "sample": len(statements),
        "eligible": len(scored),
        "eligible_by_source": dict(sorted(by_source.items())),
        "excluded": sum(excluded.values()),
        "excluded_by_source": dict(sorted(excluded.items())),
        "context": config.get("context"),
        "verifier": config.get("verifier"),
        "decompose": config.get("decompose"),
    }


def write_report(work: Path) -> None:
    folder = guard(work)
    load = lambda name: (  # noqa: E731
        json.loads((folder / name).read_text("utf-8")) if (folder / name).exists() else None
    )
    main, stable = load("main-summary.json"), load("stability-summary.json")
    meta = (main or stable)["meta"]
    guard(BASELINE).write_text(
        metrics.report(meta, main and main["metrics"], stable), encoding="utf-8", newline="\n"
    )


def ingestion_total(entries: list[dict]) -> dict:
    """Seconds spent storing sources; sources that were already stored are counted apart."""
    new = [e for e in entries if e.get("new", True)]
    return {
        "sources": len(entries),
        "new": len(new),
        "seconds": round(sum(e["seconds"] for e in new), 1),
        "by_kind": {
            k: round(sum(e["seconds"] for e in new if e["kind"] == k), 1)
            for k in sorted({e["kind"] for e in new})
        },
    }


def _cell(m: dict) -> str:
    if m["n"] == 0:
        return "n = 0"
    return f"{m['hits']}/{m['n']} = {m['rate']:.1%} ({m['low']:.1%}–{m['high']:.1%})"


def step6_section(rows: dict[str, dict]) -> str:
    """The Step 6 ablation part of BASELINE.md, from each configuration's summary."""
    out = [
        "## Step 6: contextual chunks ablation (D-035)",
        "",
        "Same statements, labels, definitions, model and settings as Step 5; each configuration "
        "stored its sources again in its own database. Rates are hits/n with 95% Wilson "
        "intervals. Check time is the queued check job per statement (fresh runs only); "
        "ingestion time is the time spent storing the sources of every packet.",
        "",
        "| Configuration | Recall | False-flag rate | Exact (app-mapped) | Failed | Fresh / "
        "replayed |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rows.items():
        o, c = s["metrics"]["overall"], s["counts"]
        out.append(
            f"| {name} | {_cell(o['recall'])} | {_cell(o['false_flag_rate'])} | "
            f"{_cell(o['exact_app_mapped'])} | {o['failed']} of {o['statements']} | "
            f"{c.get('fresh', 0)} / {c.get('replayed', 0)} |"
        )
    groups = [
        ("Context category", "by_category", "context"),
        ("altered_fact category", "by_category", "altered_fact"),
        ("PDF sources", "by_input_type", "pdf"),
    ]
    for title, field, key in groups:
        out += ["", f"**{title}**", "", "| Configuration | Recall | False-flag rate | Exact "
                "(app-mapped) | n |", "|---|---|---|---|---|"]  # fmt: skip
        for name, s in rows.items():
            g = s["metrics"][field].get(key)
            if g is None:
                out.append(f"| {name} | n = 0 | n = 0 | n = 0 | 0 |")
                continue
            out.append(
                f"| {name} | {_cell(g['recall'])} | {_cell(g['false_flag_rate'])} | "
                f"{_cell(g['exact_app_mapped'])} | {g['statements']} |"
            )
    out += ["", "| Configuration | Ingestion (s, new sources) | Median check (s) | Max check (s) |",
            "|---|---|---|---|"]  # fmt: skip
    for name, s in rows.items():
        t, i = s["metrics"]["seconds"], s["ingestion"]
        out.append(
            f"| {name} | {i['seconds']} ({i['new']} of {i['sources']}) | {t['median']:.1f} | "
            f"{t['max']:.1f} |"
        )
    return "\n".join(out) + "\n"


def write_step6(folders: dict[str, Path] | None = None) -> None:
    """Replace the Step 6 part of BASELINE.md, keeping everything before it."""
    folders = folders or {name: STEP6 / f for name, f in STEP6_FOLDERS.items()}
    rows = {}
    for name, folder in folders.items():
        folder = guard(folder)
        summary = json.loads((folder / "main-summary.json").read_text("utf-8"))
        entries = json.loads((folder / "main-ingestion.json").read_text("utf-8"))
        rows[name] = summary | {"ingestion": ingestion_total(entries)}
    text = guard(BASELINE).read_text("utf-8")
    head = text.split("\n## Step 6", 1)[0].rstrip("\n")
    guard(BASELINE).write_text(head + "\n\n" + step6_section(rows), encoding="utf-8", newline="\n")


def resources(wall: float, cpu: float) -> dict:
    """Peak memory of this process (Windows) and its average CPU use."""
    out: dict = {"cpu_seconds": round(cpu, 1), "average_cores": round(cpu / wall, 2) if wall else 0}
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                *(
                    (n, ctypes.c_size_t)
                    for n in (
                        "PeakWorkingSetSize",
                        "WorkingSetSize",
                        "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage",
                        "PagefileUsage",
                        "PeakPagefileUsage",
                    )
                ),
            ]

        c = Counters(cb=ctypes.sizeof(Counters))
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD
        ]  # fmt: skip
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            out["peak_working_set_mb"] = round(c.PeakWorkingSetSize / 2**20)
            out["peak_private_mb"] = round(c.PeakPagefileUsage / 2**20)
    return out


def flagged_or_none(status: str) -> bool | None:
    return None if status == "failed" else metrics.flagged(status)


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value for b and c discordant pairs."""
    from math import comb

    n = b + c
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(b, c) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired(statements: list[Statement], base: list[dict], other: list[dict]) -> dict:
    """Statement by statement against the base mode: flags gained and lost, by label class."""
    label = {s.anon_id: s.label for s in statements}
    a = {r["anon_id"]: r["status"] for r in base}
    b = {r["anon_id"]: r["status"] for r in other}
    out = {"changed_status": sum(a[i] != b.get(i) for i in a)}
    for name, wanted in (("supported", {"supported"}), ("problem", metrics.PROBLEMATIC)):
        ids = [i for i in a if label[i] in wanted and "failed" not in (a[i], b.get(i, "failed"))]
        lost = sum(flagged_or_none(a[i]) and not flagged_or_none(b[i]) for i in ids)
        gained = sum(not flagged_or_none(a[i]) and flagged_or_none(b[i]) for i in ids)
        out[name] = {"n": len(ids), "flag_removed": lost, "flag_added": gained,
                     "mcnemar_p": round(mcnemar(lost, gained), 3)}  # fmt: skip
    return out


def step7_section(rows: dict[str, dict], pairs: dict[str, dict]) -> str:
    """The Step 7 comparison part of BASELINE.md."""
    out = [
        "## Step 7: independent verifier comparison (D-036)",
        "",
        "Same 164 statements, labels, definitions, model settings and source packets in every "
        "mode; Qwen3.5 4B as the checker, with MiniCheck-Flan-T5-Large (CPU, 4 threads) as the "
        "independent verifier. Rates are hits/n with 95% Wilson intervals; a failed check is "
        "counted apart, never as a result.",
        "",
        "| Mode | Recall | False-flag rate | Exact (app-mapped) | Failed "
        "| Median / max check (s) |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rows.items():
        o, t = s["metrics"]["overall"], s["metrics"]["seconds"]
        out.append(
            f"| {name} | {_cell(o['recall'])} | {_cell(o['false_flag_rate'])} | "
            f"{_cell(o['exact_app_mapped'])} | {o['failed']} of {o['statements']} | "
            f"{t['median']:.1f} / {t['max']:.1f} |"
        )
    out += ["", "**Paired with Qwen alone** (flags removed or added on the same statements; exact "
            "McNemar p, two-sided)", "", "| Mode | Status changed | Correct statements: flags "
            "removed / added (p) | Problem statements: flags removed / added (p) |",
            "|---|---|---|---|"]  # fmt: skip
    for name, p in pairs.items():
        s, q = p["supported"], p["problem"]
        out.append(
            f"| {name} | {p['changed_status']} | {s['flag_removed']} / {s['flag_added']} "
            f"(p = {s['mcnemar_p']}) of {s['n']} | {q['flag_removed']} / {q['flag_added']} "
            f"(p = {q['mcnemar_p']}) of {q['n']} |"
        )
    for title, field in (("By category", "by_category"), ("By input type", "by_input_type")):
        names = sorted({k for s in rows.values() for k in s["metrics"][field]})
        out += [
            "",
            f"**{title}** (recall; false-flag rate; exact, app-mapped)",
            "",
            "| Group | n | " + " | ".join(rows) + " |",
            "|---|---|" + "---|" * len(rows),
        ]
        for group in names:
            cells, n = [], 0
            for s in rows.values():
                g = s["metrics"][field].get(group)
                if g is None:
                    cells.append("–")
                    continue
                n = g["statements"]
                parts = [g[k] for k in ("recall", "false_flag_rate", "exact_app_mapped")]
                cells.append("; ".join(f"{m['hits']}/{m['n']}" if m["n"] else "–" for m in parts))
            out.append(f"| {group} | {n} | " + " | ".join(cells) + " |")
    out += [
        "",
        "| Mode | Verifier load (s) | Verifier calls / scored / cached | No opinion | "
        "Peak RAM of the run (MB) | Average CPU cores |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rows.items():
        st, r = s.get("verifier_stats") or {}, s.get("resources") or {}
        load = st.get("load_seconds")
        no = st.get("no_opinion") or {}
        kinds = f" ({', '.join(f'{k} {n}' for k, n in no.items())})" if no else ""
        out.append(
            f"| {name} | {'–' if load is None else f'{load:.1f}'} | "
            f"{st.get('calls', 0)} / {st.get('scored', 0)} / {st.get('cached', 0)} | "
            f"{sum(no.values())}{kinds} | "
            f"{r.get('peak_working_set_mb', '–')} | {r.get('average_cores', '–')} |"
        )
    return "\n".join(out) + "\n"


def write_step7(folders: dict[str, Path] | None = None) -> None:
    """Replace the Step 7 part of BASELINE.md, keeping everything before it."""
    folders = folders or {m: STEP7 / m for m in VERIFIER_MODES}
    statements = load_statements()
    rows, records = {}, {}
    for name, folder in folders.items():
        folder = guard(folder)
        rows[name] = json.loads((folder / "main-summary.json").read_text("utf-8"))
        records[name] = json.loads((folder / "main-records.json").read_text("utf-8"))
    base = next(iter(records))
    pairs = {n: paired(statements, records[base], r) for n, r in records.items() if n != base}
    text = guard(BASELINE).read_text("utf-8")
    head = text.split("\n## Step 7", 1)[0].rstrip("\n")
    guard(BASELINE).write_text(
        head + "\n\n" + step7_section(rows, pairs), encoding="utf-8", newline="\n"
    )


def multi_fact(text: str) -> bool:
    """True if the decomposition heuristic picks any sentence of the statement."""
    from groundwork.decompose import eligible as picked
    from groundwork.ingest import sentences

    return any(picked(t) for t in sentences(text))


def _median(values: list[float]) -> float | None:
    values = sorted(values)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def decomposition_counts(records: list[dict]) -> dict:
    """What decomposition did, from the checks' notes. Only counts and kinds, never text."""
    notes = [
        c["decomposition"]
        for r in records
        for c in r.get("sentences") or []
        if c and c.get("decomposition")
    ]
    done = [n for n in notes if n["outcome"] == "decomposed"]
    kinds = Counter(n["reason"].split(":", 1)[0] for n in notes if n["outcome"] == "fallback")
    seconds = [n["seconds"] for n in notes]
    return {
        "sentences": len(notes),
        "decomposed": len(done),
        "fallback": dict(sorted(kinds.items())),
        "claims": sum(len(n["claims"]) for n in done),
        "proposed": sum(n["proposed"] for n in notes),
        "semantic_failures": sum(n for k, n in kinds.items() if k.startswith("semantic")),
        "claim_statuses": dict(Counter(c["status"] for n in done for c in n["claims"])),
        "proposal_seconds": {"median": _median(seconds), "max": max(seconds, default=None)},
    }


def step8_section(statements: list[Statement], rows: dict[str, dict], records: dict) -> str:
    """The Step 8 comparison part of BASELINE.md: decomposition off against on."""
    multi = {s.anon_id for s in statements if multi_fact(s.text)}
    out = [
        "## Step 8: claim decomposition (D-037)",
        "",
        "Same 164 statements, labels, definitions, model settings and source packets; both runs "
        "use the `verifier_clears` default. Rates are hits/n with 95% Wilson intervals; a failed "
        "check is counted apart, never as a result.",
        "",
        "| Decomposition | Recall | False-flag rate | Exact (app-mapped) | Failed "
        "| Median / max check (s) |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rows.items():
        o, t = s["metrics"]["overall"], s["metrics"]["seconds"]
        out.append(
            f"| {name} | {_cell(o['recall'])} | {_cell(o['false_flag_rate'])} | "
            f"{_cell(o['exact_app_mapped'])} | {o['failed']} of {o['statements']} | "
            f"{t['median']:.1f} / {t['max']:.1f} |"
        )
    names = list(records)
    p = paired(statements, records[names[0]], records[names[1]])
    s, q = p["supported"], p["problem"]
    out += [
        "",
        f"**Paired, {names[1]} against {names[0]}:** statements with a changed status: "
        f"{p['changed_status']}; "
        f"correct statements {s['flag_removed']} flags removed / {s['flag_added']} added "
        f"(p = {s['mcnemar_p']}, n = {s['n']}); problem statements {q['flag_removed']} removed / "
        f"{q['flag_added']} added (p = {q['mcnemar_p']}, n = {q['n']}). Exact McNemar, two-sided.",
        "",
        f"**Multi-fact statements** (picked by the heuristic: {len(multi)} of {len(statements)}) "
        "against the others",
        "",
        "| Group | Decomposition | n | Recall | False-flag rate | Exact (app-mapped) "
        "| Median / max check (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    by_id = {r["anon_id"]: r for r in records[names[0]]}
    for group, wanted in (("Multi-fact", True), ("Other", False)):
        chosen = [x for x in statements if (x.anon_id in multi) == wanted]
        for name, found in records.items():
            mine = [r for r in found if (r["anon_id"] in multi) == wanted]
            m = metrics.summarise(rows_for(chosen, mine))
            o, t = m["overall"], m["seconds"]
            timing = "–" if t["median"] is None else f"{t['median']:.1f} / {t['max']:.1f}"
            out.append(
                f"| {group} | {name} | {o['statements']} | {_cell(o['recall'])} | "
                f"{_cell(o['false_flag_rate'])} | {_cell(o['exact_app_mapped'])} | {timing} |"
            )
    c = decomposition_counts(records[names[1]])
    extra = [
        r["seconds"] - by_id[r["anon_id"]]["seconds"]
        for r in records[names[1]]
        if r["anon_id"] in multi and "failed" not in (r["status"], by_id[r["anon_id"]]["status"])
    ]
    fallbacks = ", ".join(f"{k} {n}" for k, n in c["fallback"].items()) or "none"
    ps = c["proposal_seconds"]
    out += [
        "",
        f"**What decomposition did ({names[1]}):** {c['sentences']} sentences picked; "
        f"{c['decomposed']} decomposed into {c['claims']} claims "
        f"({c['proposed']} claims proposed in all); fallbacks to the whole sentence: {fallbacks}; "
        f"semantic validation failures: {c['semantic_failures']}. Claim statuses: "
        + (", ".join(f"{k} {n}" for k, n in sorted(c["claim_statuses"].items())) or "none")
        + ".",
        "",
        "**Extra time:** proposing and validating took a median of "
        + ("–" if ps["median"] is None else f"{ps['median']:.1f} s (max {ps['max']:.1f} s)")
        + " per picked sentence; on the multi-fact statements the whole check took "
        + (
            f"{_median(extra):+.1f} s median ({min(extra):+.1f} to {max(extra):+.1f} s) "
            f"against decomposition off, paired over {len(extra)} statements."
            if extra
            else "no paired measurement."
        ),
    ]
    return "\n".join(out) + "\n"


def write_step8(folders: dict[str, Path] | None = None) -> None:
    """Replace the Step 8 part of BASELINE.md, keeping everything before it."""
    folders = folders or {"off": STEP8 / "off", "on": STEP8 / "on"}
    statements, _, _ = eligible(load_statements())
    rows, records = {}, {}
    for name, folder in folders.items():
        folder = guard(folder)
        rows[name] = json.loads((folder / "main-summary.json").read_text("utf-8"))
        records[name] = json.loads((folder / "main-records.json").read_text("utf-8"))
    text = guard(BASELINE).read_text("utf-8")
    head = text.split("\n## Step 8", 1)[0].rstrip("\n")
    guard(BASELINE).write_text(
        head + "\n\n" + step8_section(statements, rows, records), encoding="utf-8", newline="\n"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--stability", action="store_true")
    parser.add_argument("--limit", type=int, help="only the first N eligible statements (smoke)")
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--context", choices=list(CONFIGURATIONS), help="Step 6 configuration")
    parser.add_argument("--step6-report", action="store_true", help="write the Step 6 part only")
    parser.add_argument("--verifier", choices=VERIFIER_MODES, help="Step 7 verifier mode")
    parser.add_argument("--step7-report", action="store_true", help="write the Step 7 part only")
    parser.add_argument("--decompose", action="store_true", help="Step 8: decomposition on")
    parser.add_argument("--step8-report", action="store_true", help="write the Step 8 part only")
    parser.add_argument("--record", type=Path, help="Step 10: save every model call here")
    parser.add_argument("--replay", type=Path, help="Step 10: answer model calls from here")
    parser.add_argument("--disable", default="", help="Step 10: rules to switch off in a replay")
    parser.add_argument(
        "--clear-threshold", type=float, help="Step 11: verifier_clears threshold, 0.5 to 1"
    )
    parser.add_argument("--classifier", action="store_true", help="Step 12: classifier on")
    parser.add_argument("--no-classifier", action="store_true", help="Step 12: classifier off")
    parser.add_argument("--spotlight", action="store_true", help="Step 12: spotlighting on")
    parser.add_argument(
        "--speech-names", action="store_true", help="Step 16: recordings hear the packet's names"
    )
    args = parser.parse_args(argv)
    disabled = sorted(filter(None, args.disable.split(",")))
    if args.record and args.replay:
        raise SystemExit("--record and --replay exclude each other.")
    if disabled and not args.replay:
        raise SystemExit("--disable works only in a replay.")
    if args.step8_report:
        write_step8()
        return
    if args.step6_report:
        write_step6()
        return
    if args.step7_report:
        write_step7()
        return
    if args.verifier is not None:  # read by the product's Verifier when it checks
        os.environ["GROUNDWORK_VERIFIER_MODE"] = args.verifier
    if args.decompose:  # read by the product's Verifier when it checks
        os.environ["GROUNDWORK_DECOMPOSE"] = "true"
    if args.classifier and args.no_classifier:
        raise SystemExit("--classifier and --no-classifier exclude each other.")
    if args.classifier or args.no_classifier:  # read by the product's Database
        os.environ["GROUNDWORK_INJECTION_CLASSIFIER"] = "true" if args.classifier else "false"
    if args.spotlight:  # read by every prompt
        os.environ["GROUNDWORK_SPOTLIGHT"] = "true"
    from groundwork.config import injection_settings_from_env, spotlight_from_env

    classifier, spotlit = injection_settings_from_env().classifier, spotlight_from_env()
    work = guard(args.work)
    if args.repeats < 1:
        raise SystemExit("--repeats must be at least 1.")
    if args.clear_threshold is not None:
        if not 0.5 <= args.clear_threshold <= 1.0:
            raise SystemExit("--clear-threshold must be from 0.5 to 1.")
        from groundwork import verifier as v

        v.CLEAR_THRESHOLD = args.clear_threshold  # read by Opinion.clears; keys every result
    statements = load_statements()
    scored, _, excluded = eligible(statements)
    tape_folder = args.record or args.replay
    recorded = None
    if args.replay:
        recorded = json.loads((guard(args.replay) / "tape.json").read_text("utf-8"))["ollama"]
    config, settings, speech = configuration(args.context, args.verifier, recorded)
    if classifier:  # in effect, also as the default (D-040)
        from groundwork import injection

        config["injection"] = {
            "model": f"{injection.REPO}@{injection.REVISION}",
            "threshold": injection.THRESHOLD,
        }
    if args.speech_names:  # Step 16, off by default (D-042)
        config["speech_names"] = {"max": 50, "from": "packet text, PDF and DOCX sources"}
    if spotlit:
        from groundwork import spotlight

        config["spotlight"] = {
            "open": spotlight.OPEN,
            "close": spotlight.CLOSE,
            "note": spotlight.NOTE,
        }
    tape = transport = None
    if tape_folder:
        import replay

        from groundwork import verifier as v

        identity = {
            "ollama": {k: config[k] for k in ("model", "model_digest", "ollama_version")},
            "minicheck": {"model": v.MODEL_ID, "scoring": v.SCORING},
            "speech": config["speech"],
        }
        tape = replay.Tape(guard(tape_folder), identity, replay=bool(args.replay))
        transport = replay.OllamaTape(tape, lambda: ollama_identity(settings))
        backend = v.MiniCheckBackend
        v._SHARED = v.IndependentVerifier(
            backend=lambda s: replay.MiniCheckTape(tape, lambda: backend(s))
        )
        replay.switch_off(disabled)
        config["tape"] = "replay" if args.replay else "record"
        config["disabled"] = disabled
    verifier_stats = None
    if config["verifier"]["settings"]["mode"] != "qwen" or config["decompose"]["enabled"]:
        from groundwork.verifier import shared

        loaded = shared()
        if not loaded.ensure_ready():
            raise SystemExit(f"The independent verifier is not operational: {loaded.status}")
        verifier_stats = loaded.stats
    if args.stability:
        chosen, mode, repeats = stability_sample(scored), "stability", STABILITY_REPEATS
    else:
        chosen, mode, repeats = scored, "main", args.repeats
    if args.limit:
        chosen = chosen[: args.limit]
    packets = load_packets()
    missing = {s.packet for s in chosen} - packets.keys()
    if missing:
        raise SystemExit(f"{len(missing)} packet(s) not found in the development pool.")
    db = f"db-{config['code_digest'][:12]}"
    context = None
    if args.context is not None:
        from groundwork.config import ContextSettings

        context = ContextSettings(**CONFIGURATIONS[args.context])
        db += "-" + hashlib.sha256(json.dumps(config["context"]).encode()).hexdigest()[:8]
    if classifier:  # sources stored without the classifier would keep no marks
        db += "-classifier"
    if args.speech_names:  # recordings are transcribed with the packet's names
        db += "-names"
    checker = ProductChecker(work / db, settings, speech, context, transport, tape)
    checker.names_for_speech = args.speech_names
    if (
        config["verifier"]["settings"]["mode"] == "verifier_clears"
        and not config["decompose"]["enabled"]
    ):
        from groundwork.verifier import shared

        checker.watch(shared())
    started, cpu_started = time.perf_counter(), sum(os.times()[:2])
    records, counts = evaluate(chosen, packets, checker, config, work, mode, repeats)
    wall = time.perf_counter() - started
    used = resources(wall, sum(os.times()[:2]) - cpu_started)
    meta = meta_for(config, statements)
    (work / f"{mode}-records.json").write_text(json.dumps(records), encoding="utf-8")
    (work / f"{mode}-ingestion.json").write_text(json.dumps(checker.ingestion), encoding="utf-8")
    print(json.dumps({"mode": mode, "statements": len(chosen), "repeats": repeats} | counts))
    if tape is not None:
        (work / "tape-counts.json").write_text(json.dumps(tape.summary()), encoding="utf-8")
        print(json.dumps({"model_calls": tape.summary()}))
    if args.limit:
        print("Smoke run (--limit): no summary or report written.")
        return
    if args.stability:
        runs: dict[str, list[str]] = {}
        for r in sorted(records, key=lambda r: r["repeat"]):
            runs.setdefault(r["anon_id"], []).append(r["status"])
        summary = {
            "meta": meta,
            "selection": (
                f"the first {STABILITY_SIZE} eligible statements in order of "
                f"SHA-256('{STABILITY_SALT}' + anonymous ID)"
            ),
            "composition": composition(chosen),
            "repeats": repeats,
            "result": metrics.stability(runs),
            "counts": dict(counts),
            "wall_seconds": wall,
        }
        (work / "stability-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        r = summary["result"]
        print(json.dumps({k: r[k] for k in ("statements", "changed_at_least_once", "failed_runs")}))
    else:
        per_repeat = []
        for repeat in range(repeats):
            found = [r for r in records if r["repeat"] == repeat]
            per_repeat.append(
                metrics.summarise(rows_for(chosen, found))
                | {"repeat": repeat, "repeats": repeats, "wall_seconds": wall}
            )
        summary = {
            "meta": meta,
            "metrics": per_repeat[0],
            "per_repeat": per_repeat,
            "counts": dict(counts),
            "ingestion": ingestion_total(checker.ingestion),
            "resources": used,
            "verifier_stats": asdict(verifier_stats) if verifier_stats else None,
            "tape": tape.summary() if tape is not None else None,
            "disabled": disabled,
        }
        (work / "main-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        o = per_repeat[0]["overall"]
        print(
            json.dumps(
                {
                    "failed": o["failed"],
                    "recall": [o["recall"]["hits"], o["recall"]["n"]],
                    "false_flags": [o["false_flag_rate"]["hits"], o["false_flag_rate"]["n"]],
                    "excluded": sum(excluded.values()),
                }
            )
        )
    if (
        args.context is None
        and args.verifier is None
        and not args.decompose
        and tape is None
        and args.clear_threshold is None
        and not (args.classifier or args.no_classifier or args.spotlight or args.speech_names)
    ):
        # Steps 6 to 11 keep the Step 5 report
        write_report(work)


if __name__ == "__main__":
    main()
