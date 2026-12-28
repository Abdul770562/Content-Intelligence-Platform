"""Tests of the development evaluation runner, with a fake checker: no model is called."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dev_metrics as metrics  # noqa: E402

# A unique module name: other evaluation folders have their own run.py.
_spec = importlib.util.spec_from_file_location("dev_run", HERE / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)  # type: ignore[union-attr]

CONFIG = {
    "code_digest": "c" * 64,
    "model": "qwen3.5:4b",
    "model_digest": "d" * 64,
    "ollama_version": "0.40.22",
    "settings": {"temperature": 0.6, "seed": 0},
    "speech": {"name": "base"},
}
PACKETS = {"set:a": {"sources": [{"title": "T", "ownership": "mine", "kind": "text",
                                  "parts": ["We met at 9."], "file": None}]}}  # fmt: skip


def st(n: int, label: str = "supported", source: str = "construction", **kw) -> run.Statement:
    return run.Statement(
        kw.get("anon_id", f"S{n:03d}"),
        kw.get("text", f"Statement {n}."),
        (),
        "set:a",
        label,
        source,
        kw.get("category", "ordinary_true"),
        kw.get("input_type", "text"),
    )


class Fake:
    def __init__(self, statuses: dict[str, str] | None = None, fail: set[str] | None = None):
        self.calls: list[str] = []
        self.statuses, self.fail = statuses or {}, fail or set()

    def __call__(self, statement, packet):
        self.calls.append(statement.anon_id)
        if statement.anon_id in self.fail:
            raise TimeoutError("model timed out")
        status = self.statuses.get(statement.anon_id, "supported")
        return {
            "status": status,
            "sentences": [{"status": status, "checked": True}],
            "seconds": 1.5,
        }


# --- metrics


def test_wilson_interval_matches_known_values():
    m = metrics.wilson(5, 10)
    assert m["rate"] == 0.5 and m["low"] == pytest.approx(0.2366, abs=1e-4)
    assert m["high"] == pytest.approx(0.7634, abs=1e-4)
    assert metrics.wilson(0, 20)["low"] == 0 and metrics.wilson(0, 20)["high"] == pytest.approx(
        0.1611, abs=1e-4
    )
    assert metrics.wilson(0, 0)["rate"] is None


def test_core_metrics_and_failures_kept_apart():
    rows = [
        {"label": "contradicted", "status": "contradicted"},
        {"label": "unsupported", "status": "supported"},  # missed
        {"label": "needs_confirmation", "status": "not_checked"},  # missed: not flagged
        {"label": "unsupported", "status": "failed"},  # neither
        {"label": "supported", "status": "unsupported"},  # false flag
        {"label": "supported", "status": "supported"},
        {"label": "supported", "status": "failed"},
    ]
    m = metrics.core(rows)
    assert m["statements"] == 7 and m["failed"] == 2
    assert (m["recall"]["hits"], m["recall"]["n"]) == (1, 3)
    assert (m["false_flag_rate"]["hits"], m["false_flag_rate"]["n"]) == (1, 2)
    assert (m["exact_strict"]["hits"], m["exact_strict"]["n"]) == (2, 5)
    with pytest.raises(ValueError):
        metrics.flagged("failed")


def test_label_to_status_mapping_is_explicit():
    assert {"contradicted", "conflicting", "unsupported", "needs_confirmation"} == metrics.FLAGGED
    assert {"supported", "not_checked"} == metrics.NOT_FLAGGED
    assert metrics.FLAGGED.isdisjoint(metrics.NOT_FLAGGED)
    assert set(metrics.STATUSES) == metrics.FLAGGED | metrics.NOT_FLAGGED | {"failed"}
    assert metrics.exact("contradicted", "conflicting", mapped=True)
    assert not metrics.exact("contradicted", "conflicting", mapped=False)
    assert not metrics.exact("unsupported", "conflicting", mapped=True)


def test_contradicted_versus_unsupported_confusion():
    rows = [
        {"label": "contradicted", "status": "contradicted"},
        {"label": "contradicted", "status": "conflicting"},
        {"label": "contradicted", "status": "unsupported"},
        {"label": "unsupported", "status": "contradicted"},
        {"label": "unsupported", "status": "unsupported"},
        {"label": "supported", "status": "unsupported"},  # not in this table
        {"label": "unsupported", "status": "failed"},
    ]
    table = metrics.confusion(rows, ["contradicted", "unsupported"])
    assert set(table) == {"contradicted", "unsupported"}
    assert table["contradicted"]["contradicted"] == table["contradicted"]["conflicting"] == 1
    assert table["contradicted"]["unsupported"] == 1
    assert table["unsupported"] == dict.fromkeys(metrics.STATUSES, 0) | {
        "contradicted": 1,
        "unsupported": 1,
        "failed": 1,
    }


def test_small_groups_show_counts_not_rates():
    assert "no rate given" in metrics.rate(metrics.wilson(3, 4))
    assert "%" not in metrics.rate(metrics.wilson(3, 4))
    assert "95% CI" in metrics.rate(metrics.wilson(30, 40))


def test_stability_counts_changes_against_the_first_repeat():
    result = metrics.stability(
        {
            "a": ["supported", "supported", "supported"],
            "b": ["supported", "unsupported", "supported"],
            "c": ["contradicted", "conflicting", "failed"],
        }
    )
    assert result["changed_at_least_once"] == 2
    assert (result["verdict_changes"]["hits"], result["verdict_changes"]["n"]) == (3, 6)
    assert result["flag_changes"]["hits"] == 2  # b once, c's failure once
    assert result["failed_runs"] == 1


# --- statements


def _sample(tmp_path: Path, labels: list[tuple[str, str]]) -> tuple[Path, Path]:
    mapping = {
        "packets": {"P01": {"origin": "set:a"}},
        "statements": [
            {
                "anon_id": f"S{n:03d}",
                "text": f"Text {n}.",
                "before": [],
                "packet_id": "P01",
                "category": "ordinary_true",
                "input_type": "text",
            }
            for n in range(len(labels))
        ],
    }
    (tmp_path / "mapping.json").write_text(json.dumps(mapping), "utf-8")
    lines = ["anon_id,label,label_source"] + [
        f"S{n:03d},{label},{source}" for n, (label, source) in enumerate(labels)
    ]
    (tmp_path / "labels.csv").write_text("\n".join(lines) + "\n", "utf-8")
    return tmp_path / "mapping.json", tmp_path / "labels.csv"


def test_uncertain_statements_are_excluded_and_counted(tmp_path):
    mapping, labels = _sample(
        tmp_path,
        [
            ("supported", "construction"),
            ("contradicted", "panel_unanimous"),
            ("", "uncertain"),
            ("", "uncertain"),
            ("odd", "construction"),  # not one of the four labels: excluded, not scored
        ],
    )
    statements = run.load_statements(mapping, labels)
    scored, by_source, excluded = run.eligible(statements)
    assert [s.anon_id for s in scored] == ["S000", "S001"]
    assert by_source == {"construction": 1, "panel_unanimous": 1}
    assert excluded == {"uncertain": 2, "construction": 1}
    assert len(scored) + sum(excluded.values()) == len(statements)


def test_a_statement_without_a_label_row_is_refused(tmp_path):
    mapping, labels = _sample(tmp_path, [("supported", "construction")])
    labels.write_text("anon_id,label,label_source\n", "utf-8")
    with pytest.raises(SystemExit, match="no row"):
        run.load_statements(mapping, labels)


def test_stability_sample_is_deterministic():
    statements = [st(n) for n in range(100)]
    one, two = run.stability_sample(statements), run.stability_sample(list(reversed(statements)))
    assert len(one) == 40 and one == two
    assert "label: supported 40" in run.composition(one)


# --- cache, resume, repeats, failures


def test_results_resume_from_the_cache(tmp_path):
    statements = [st(1), st(2, "contradicted")]
    fake = Fake({"S002": "contradicted"})
    records, counts = run.evaluate(statements, PACKETS, fake, CONFIG, tmp_path, "main", 1)
    assert counts == {"fresh": 2, "failed": 0} and len(fake.calls) == 2
    again = Fake()
    replayed, counts = run.evaluate(statements, PACKETS, again, CONFIG, tmp_path, "main", 1)
    assert not again.calls and counts == {"replayed": 2}
    assert [r["status"] for r in replayed] == ["supported", "contradicted"]
    assert all(r["replayed"] for r in replayed) and not any(r["replayed"] for r in records)


def test_cache_key_separates_every_relevant_setting():
    s, packet = st(1), "p" * 64
    base = run.cache_key(s, packet, CONFIG, "main", 0)
    variants = [
        run.cache_key(s, packet, CONFIG, "main", 1),
        run.cache_key(s, packet, CONFIG, "stability", 0),
        run.cache_key(s, "q" * 64, CONFIG, "main", 0),
        run.cache_key(st(1, text="Changed."), packet, CONFIG, "main", 0),
    ] + [
        run.cache_key(s, packet, CONFIG | {field: value}, "main", 0)
        for field, value in [
            ("code_digest", "e" * 64),
            ("model", "other:1b"),
            ("model_digest", "f" * 64),
            ("ollama_version", "0.41.0"),
            ("settings", {"temperature": 0.0, "seed": 0}),
            ("speech", {"name": "small"}),
        ]
    ]
    assert len({base, *variants}) == len(variants) + 1


def test_every_step6_configuration_has_its_own_cache_key():
    s, packet = st(1), "p" * 64
    from groundwork.config import ContextSettings

    keys = {
        run.cache_key(
            s, packet, CONFIG | {"context": ContextSettings(**flags).model_dump()}, "main", 0
        )
        for flags in run.CONFIGURATIONS.values()
    }
    assert len(keys) == len(run.CONFIGURATIONS) == 5  # Step 16 added "A-pdf"
    assert run.cache_key(s, packet, CONFIG, "main", 0) not in keys
    assert run.CONFIGURATIONS["off"] == {}  # the baseline: every flag off
    assert set(run.CONFIGURATIONS) == {"off", "A", "A+C", "A+B+C", "A-pdf"}


def test_step6_report_keeps_the_step5_report_and_shows_no_statements(tmp_path, monkeypatch):
    statements = [st(n, text=f"SECRET sentence {n}.") for n in range(12)]
    records, counts = run.evaluate(statements, PACKETS, Fake(), CONFIG, tmp_path, "main", 1)
    summary = {"metrics": metrics.summarise(run.rows_for(statements, records)),
               "counts": dict(counts)}  # fmt: skip
    folders = {}
    for name in ("Baseline (pre-change control)", "A"):
        folder = tmp_path / name.split()[0]
        folder.mkdir()
        (folder / "main-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        ingestion = [{"kind": "text", "seconds": 1.5, "new": True},
                     {"kind": "pdf", "seconds": 9.0, "new": False}]  # fmt: skip
        (folder / "main-ingestion.json").write_text(json.dumps(ingestion), encoding="utf-8")
        folders[name] = folder
    baseline = tmp_path / "BASELINE.md"
    baseline.write_text("# Step 5\n\nkept\n\n## Step 6: old\n\nreplaced\n", encoding="utf-8")
    monkeypatch.setattr(run, "BASELINE", baseline)
    run.write_step6(folders)
    text = baseline.read_text("utf-8")
    assert text.startswith("# Step 5\n\nkept\n\n## Step 6: contextual chunks")
    assert "replaced" not in text and text.count("## Step 6") == 1
    assert "SECRET" not in text and "S001" not in text
    assert "| A | " in text and "1.5 (1 of 2)" in text  # a source stored before isn't timed


def test_every_verifier_mode_has_its_own_cache_key():
    s, packet = st(1), "p" * 64
    keys = {
        run.cache_key(s, packet, CONFIG | {"verifier": {"settings": {"mode": m}}}, "main", 0)
        for m in run.VERIFIER_MODES
    }
    assert len(keys) == 4 and run.cache_key(s, packet, CONFIG, "main", 0) not in keys
    other = {"settings": {"mode": "either_flags"}, "clear_threshold": 0.8}
    assert run.cache_key(s, packet, CONFIG | {"verifier": other}, "main", 0) not in keys


def test_paired_comparison_counts_flags_removed_and_added():
    statements = [st(1), st(2), st(3, label="unsupported"), st(4, label="contradicted")]
    base = [
        {"anon_id": s.anon_id, "status": x}
        for s, x in zip(
            statements, ["unsupported", "supported", "unsupported", "contradicted"], strict=True
        )
    ]
    other = [{"anon_id": s.anon_id, "status": x} for s, x in zip(
        statements, ["supported", "supported", "supported", "failed"], strict=True)]  # fmt: skip
    result = run.paired(statements, base, other)
    assert result["changed_status"] == 3
    assert result["supported"] == {"n": 2, "flag_removed": 1, "flag_added": 0, "mcnemar_p": 1.0}
    assert result["problem"]["n"] == 1 and result["problem"]["flag_removed"] == 1  # failed left out
    assert run.mcnemar(0, 0) == 1.0 and run.mcnemar(0, 6) == pytest.approx(0.03125)


def test_step7_report_keeps_earlier_parts_and_shows_no_statements(tmp_path, monkeypatch):
    statements = [st(n, text=f"SECRET sentence {n}.") for n in range(6)]
    records, counts = run.evaluate(statements, PACKETS, Fake(), CONFIG, tmp_path, "main", 1)
    folders = {}
    for mode in run.VERIFIER_MODES:
        folder = tmp_path / mode
        folder.mkdir()
        summary = {"metrics": metrics.summarise(run.rows_for(statements, records)),
                   "counts": dict(counts), "resources": {"peak_working_set_mb": 4000},
                   "verifier_stats": {"load_seconds": 20.0, "calls": 3, "scored": 2,
                                      "cached": 1, "no_opinion": {"timeout": 1}}}  # fmt: skip
        (folder / "main-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        (folder / "main-records.json").write_text(json.dumps(records), encoding="utf-8")
        folders[mode] = folder
    baseline = tmp_path / "BASELINE.md"
    baseline.write_text("# Step 5\n\n## Step 6: kept\n\n## Step 7: old\n", encoding="utf-8")
    monkeypatch.setattr(run, "BASELINE", baseline)
    monkeypatch.setattr(run, "load_statements", lambda: statements)
    run.write_step7(folders)
    text = baseline.read_text("utf-8")
    assert "## Step 6: kept" in text and text.count("## Step 7") == 1 and "old" not in text
    assert "SECRET" not in text and "S001" not in text
    assert "1 (timeout 1)" in text and "| 20.0 |" in text


def test_stability_repeats_are_separate_checker_calls(tmp_path):
    statements = [st(1), st(2)]
    run.evaluate(statements, PACKETS, Fake(), CONFIG, tmp_path, "main", 1)
    fake = Fake()
    records, counts = run.evaluate(statements, PACKETS, fake, CONFIG, tmp_path, "stability", 3)
    assert len(fake.calls) == 6 and counts["fresh"] == 6  # nothing replayed from the main run
    assert sorted((r["anon_id"], r["repeat"]) for r in records) == [
        (a, r) for a in ("S001", "S002") for r in range(3)
    ]
    assert len({r["key"] for r in records}) == 6


def test_failures_are_recorded_and_tried_again(tmp_path):
    statements = [st(1), st(2)]
    records, counts = run.evaluate(
        statements, PACKETS, Fake(fail={"S002"}), CONFIG, tmp_path, "main", 1
    )
    failed = [r for r in records if r["status"] == "failed"]
    assert counts["failed"] == 1 and failed[0]["error"] == "TimeoutError"
    rows = run.rows_for(statements, records)
    assert metrics.core(rows)["failed"] == 1 and metrics.core(rows)["statements"] == 2
    fake = Fake()
    _, counts = run.evaluate(statements, PACKETS, fake, CONFIG, tmp_path, "main", 1)
    assert fake.calls == ["S002"] and counts == {"replayed": 1, "fresh": 1, "failed": 0}


def test_unusable_checks_are_failures():
    assert run.final_status([]) == "failed"
    assert run.final_status([None]) == "failed"
    # The product's NOT_CHECKED: status unsupported, checked False.
    assert run.final_status([{"status": "unsupported", "checked": False}]) == "failed"
    two = [{"status": "supported", "checked": True}, {"status": "conflicting", "checked": True}]
    assert run.final_status(two) == "conflicting"
    assert run.final_status([{"status": "not_checked", "checked": True}]) == "not_checked"


# --- the locked benchmark


@pytest.mark.parametrize(
    "path", [run.LOCKED, run.LOCKED / "data" / "items.json", run.LOCKED / "inbox" / ".." / "x"]
)
def test_locked_paths_are_refused(path):
    with pytest.raises(run.LockedPathError):
        run.guard(path)


def test_runner_refuses_locked_inputs_and_outputs(tmp_path):
    with pytest.raises(run.LockedPathError):
        run.main(["--work", str(run.LOCKED / "dev")])
    with pytest.raises(run.LockedPathError):
        run.load_statements(run.LOCKED / "mapping.json", tmp_path / "labels.csv")
    with pytest.raises(run.LockedPathError):
        run.source_file("locked/data/synthetic/files/b01-1.txt")
    with pytest.raises(run.LockedPathError):
        run.evaluate([], PACKETS, Fake(), CONFIG, run.LOCKED / "work", "main", 1)
    assert run.guard(tmp_path) == tmp_path.resolve()


def test_runner_never_names_the_benchmark_code():
    code = (HERE / "run.py").read_text("utf-8") + (HERE / "dev_metrics.py").read_text("utf-8")
    for forbidden in ('"benchmark"', "benchmark/", "import lock", "lock.py", "import spec"):
        assert forbidden not in code


def test_report_has_metrics_but_no_statements(tmp_path):
    statements = [st(n, text=f"SECRET sentence {n}.") for n in range(12)]
    records, _ = run.evaluate(statements, PACKETS, Fake(), CONFIG, tmp_path, "main", 1)
    summary = metrics.summarise(run.rows_for(statements, records))
    meta = {
        "date": "2026-12-21",
        "commit": "abc",
        "code_digest": "c" * 64,
        "model": "qwen3.5:4b",
        "model_digest": "d" * 64,
        "ollama_version": "0.40.22",
        "settings": {"seed": 0},
        "speech": {"name": "base"},
        "sample": 14,
        "eligible": 12,
        "eligible_by_source": {"construction": 12},
        "excluded": 2,
        "excluded_by_source": {"uncertain": 2},
    }
    text = metrics.report(meta, summary | {"repeat": 0, "repeats": 1, "wall_seconds": 60}, None)
    assert "SECRET" not in text and "S001" not in text and "set:a" not in text
    assert "not human-verified ground truth" in text and "Excluded: 2" in text


def test_decomposition_on_and_off_have_their_own_cache_keys():
    s, packet = st(1), "p" * 64
    off = CONFIG | {"decompose": {"enabled": False, "version": "v1", "prompt": "a"}}
    on = CONFIG | {"decompose": {"enabled": True, "version": "v1", "prompt": "a"}}
    other_prompt = CONFIG | {"decompose": {"enabled": True, "version": "v1", "prompt": "b"}}
    keys = {run.cache_key(s, packet, c, "main", 0) for c in (off, on, other_prompt)}
    assert len(keys) == 3


def test_the_classifier_and_spotlighting_have_their_own_cache_keys():
    s, packet = st(1), "p" * 64
    classifier = {"injection": {"model": "m@r", "threshold": 0.92}}
    spot = {"spotlight": {"open": "<", "close": ">", "note": "n"}}
    configs = (CONFIG, CONFIG | classifier, CONFIG | spot, CONFIG | classifier | spot)
    assert len({run.cache_key(s, packet, c, "main", 0) for c in configs}) == 4
    assert run.cache_key(s, packet, CONFIG, "main", 0) == run.cache_key(
        s, packet, CONFIG | {"injection": None, "spotlight": None}, "main", 0
    )  # off: the keys of earlier runs


def test_step8_report_counts_decompositions_and_shows_no_statements(tmp_path, monkeypatch):
    two_facts = "SECRET opened in May and has 40 raised beds."
    statements = [st(1, text=two_facts), st(2, text=two_facts), st(3, text="SECRET one fact.")]
    note = {"outcome": "decomposed", "reason": "", "proposed": 2, "seconds": 2.0, "claims": [
        {"text": "SECRET claim one.", "status": "supported"},
        {"text": "SECRET claim two.", "status": "unsupported"}]}  # fmt: skip
    fallback = {"outcome": "fallback", "reason": 'grounding: "SECRET claim" adds "x"',
                "proposed": 2, "seconds": 4.0, "claims": []}  # fmt: skip
    folders = {}
    for name, notes in (("off", [None, None, None]), ("on", [note, fallback, None])):
        records = [
            {"anon_id": s.anon_id, "status": "supported", "seconds": 3.0 + 2 * (name == "on"),
             "sentences": [{"status": "supported", "checked": True, "decomposition": n}]}
            for s, n in zip(statements, notes, strict=True)
        ]  # fmt: skip
        folder = tmp_path / name
        folder.mkdir()
        summary = {"metrics": metrics.summarise(run.rows_for(statements, records))}
        (folder / "main-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        (folder / "main-records.json").write_text(json.dumps(records), encoding="utf-8")
        folders[name] = folder
    baseline = tmp_path / "BASELINE.md"
    baseline.write_text("# Step 5\n\n## Step 7: kept\n\n## Step 8: old\n", encoding="utf-8")
    monkeypatch.setattr(run, "BASELINE", baseline)
    monkeypatch.setattr(run, "load_statements", lambda: statements)
    run.write_step8(folders)
    text = baseline.read_text("utf-8")
    assert "## Step 7: kept" in text and text.count("## Step 8") == 1 and "old" not in text
    assert "SECRET" not in text and "S001" not in text
    assert "heuristic: 2 of 3" in text
    assert "2 sentences picked; 1 decomposed into 2 claims (4 claims proposed in all)" in text
    assert "grounding 1" in text and "supported 1, unsupported 1" in text
    assert "median of 3.0 s (max 4.0 s)" in text and "+2.0 s median" in text
