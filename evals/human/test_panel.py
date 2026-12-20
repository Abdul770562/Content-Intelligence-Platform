"""Tests of the hybrid labels: construction rules, the panel with mocked model answers, reports.

Offline: no model is called. The build writes into a temporary folder.
"""

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import construction as con  # noqa: E402
import hybrid  # noqa: E402
import labelling as lab  # noqa: E402
import panel  # noqa: E402

spec = importlib.util.spec_from_file_location("human_build_panel", HERE / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

MINE = con.Source("1", True, "Text", "My notes", [("Paragraph 1", "I ran 12 km on Monday.")])
OTHER = con.Source(
    "2", False, "Text", "Club news", [("Paragraph 1", "The club met 40 times. Volunteers baked.")]
)
SOURCES = [MINE, OTHER]


def v(text, evidence=(), dataset="gate_b_1", **construction):
    return con.View(dataset, construction, text, list(evidence))


# --- construction rules


@pytest.mark.parametrize(
    ("view", "label", "rule"),
    [
        (
            v("The club met 40 times.", ["The club met 40 times."], category="supported"),
            "supported",
            "C1",
        ),
        (
            v("I ran 12 km on Monday.", ["I ran 12 km on Monday."], "mvp_dev", kind="own"),
            "supported",
            "C1",
        ),
        (
            v("The club met 45 times.", ["The club met 40 times."], category="contradictory"),
            "contradicted",
            "C2",
        ),
        (
            v("I ran 15 km.", ["I ran 12 km"], "mvp_dev", kind="altered", change="number"),
            "contradicted",
            "C2",
        ),
        (v("The club has a new hall.", [], category="unsupported"), "unsupported", "C3"),
        (
            v("I baked for the club.", [], category="first_person_fabrication"),
            "needs_confirmation",
            "C4",
        ),
        (
            v(
                "I baked for the club.",
                ["Volunteers baked."],
                "mvp_dev",
                kind="invented",
                change="someone else's",
            ),
            "needs_confirmation",
            "C4",
        ),
    ],
)
def test_rules_label_what_construction_settles(view, label, rule):
    d = con.derive(view, SOURCES)
    assert (d.label, d.rule) == (label, rule)


@pytest.mark.parametrize(
    ("view", "why"),
    [
        (
            v("The club met 40 times.", ["The club met forty times weekly."], category="supported"),
            "word for word",
        ),
        (
            v("The club met 40 times in 2020.", ["The club met 40 times."], category="supported"),
            "numbers not in the evidence",
        ),
        (v("We met 40 times.", ["The club met 40 times."], category="supported"), "first person"),
        (
            v("The club met often.", ["The club met 40 times."], category="contradictory"),
            "figure swap",
        ),
        (
            v(
                "I ran 12 km on Sunday.",
                ["I ran 12 km on Monday."],
                "mvp_dev",
                kind="altered",
                change="name",
            ),
            "altered name",
        ),
        (v("I have a new hall.", [], category="unsupported"), "first person"),
        (
            v(
                "I ran 20 km.",
                ["I ran 12 km"],
                "mvp_dev",
                kind="invented",
                change="against my source",
            ),
            "against",
        ),
        (
            v("I ran on Monday.", ["I ran 12 km on Monday."], category="author_confirmable"),
            "author's own",
        ),
        (
            v("The club met.", ["The club met 40 times."], category="sources_disagree"),
            "sources_disagree",
        ),
        (
            v("The club met.", ["met"], "mvp_remediation", category="context", fine=True),
            "judgement",
        ),
        (v("The club met 40 times.", [], category="supported"), "no evidence"),
    ],
)
def test_missing_or_ambiguous_evidence_goes_to_panel(view, why):
    d = con.derive(view, SOURCES)
    assert d.label is None and d.rule == "panel" and why in d.detail


def test_rules_never_see_stored_labels():
    row = {
        "dataset": "gate_b_1",
        "text": "The club met 45 times.",
        "evidence": ["The club met 40 times."],
        "raw_ai": {"category": "contradictory", "expected": "supported", "note": "x"},
        "ai_label": "supported",
        "ai_flagged": False,
        "ai_basis": "expected",
        "extra": {"ai_review_label": "supported"},
    }
    seen = con.view(row)
    assert seen.construction == {"category": "contradictory"}
    assert "supported" not in json.dumps(seen)
    assert con.derive(seen, SOURCES).label == "contradicted"  # not the stored "supported"


# --- on the real sample


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    out = tmp_path_factory.mktemp("panel")
    build.build(out)
    return out


def test_derivation_is_mechanical_and_ignores_stored_labels(work):
    mapping, packets, derived = panel.load(work)
    flipped = json.loads(json.dumps(mapping))
    for r in flipped["statements"]:
        r["ai_label"], r["ai_flagged"], r["extra"] = "unsupported", True, {}
        r["raw_ai"].pop("expected", None)
    again = {
        r["anon_id"]: con.derive(con.view(r), packets[r["packet_id"]])
        for r in flipped["statements"]
    }
    assert again == derived
    assert {d.rule for d in derived.values()} <= {"C1", "C2", "C3", "C4", "panel"}
    # Judgement categories always go to the panel.
    rows = {r["anon_id"]: r for r in mapping["statements"]}
    for i, d in derived.items():
        if rows[i]["category"] in ("context", "conflict", "reworded", "instruction"):
            assert d.label is None


def test_prompt_has_whole_packet_and_nothing_hidden(work):
    mapping, packets, _ = panel.load(work)
    row = next(r for r in mapping["statements"] if r["before"])
    msgs = panel.messages(
        row["text"], " ".join(row["before"]), row["packet_id"], packets[row["packet_id"]]
    )
    user = msgs[1]["content"]
    for source in packets[row["packet_id"]]:
        assert source.title in user
        for _, text in source.parts:
            assert text in user  # every part, whole: nothing cut
    assert " ".join(row["before"]) in user and row["text"] in user
    assert "R7" in msgs[0]["content"] and "Needs author confirmation" in msgs[0]["content"]
    everything = json.dumps(msgs)
    internal = {r["category"] for r in mapping["statements"] if "_" in r["category"]}
    for hidden in (
        row["original_id"],
        row["dataset"],
        "ai_label",
        "expected",
        "panel_unanimous",
        "construction",
        "gate_b",
        "mvp_",
        *internal,
    ):
        assert hidden not in everything


# --- one model call, mocked


class Fake:
    """An Ollama stand-in: counts tokens as characters / 4, answers from a list."""

    def __init__(self, answers, tokens=None):
        self.answers, self.tokens, self.calls = list(answers), tokens, []

    def __call__(self, request):
        self.calls.append(request)
        count = self.tokens or len(json.dumps(request["messages"])) // 4
        if request["options"]["num_predict"] == 1:
            return {"prompt_eval_count": count}
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, dict):
            return answer | {"prompt_eval_count": count}
        return {"message": {"content": answer}, "prompt_eval_count": count, "eval_count": 9}


MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
GOOD = '{"label": "Supported", "reason": "Source 1 says so."}'


def test_valid_answer_at_temperature_zero():
    ask = Fake([GOOD])
    got = panel.label_one(ask, "m", MSGS, None)
    assert (got["status"], got["label"], got["reason"]) == (
        "valid",
        "supported",
        "Source 1 says so.",
    )
    labelling = ask.calls[1]
    assert labelling["options"]["temperature"] == 0 and labelling["options"]["num_ctx"] == 8192
    assert labelling["format"]["properties"]["label"]["enum"] == list(lab.LABELS)


def test_retries_then_invalid_with_raw_answers_kept():
    ask = Fake(["not json", '{"label": "Maybe", "reason": "x"}', '{"label": "Supported"}'])
    got = panel.label_one(ask, "m", MSGS, None)
    assert got["status"] == "invalid" and "label" not in got
    assert [a["raw"] for a in got["attempts"]] == [
        "not json",
        '{"label": "Maybe", "reason": "x"}',
        '{"label": "Supported"}',
    ]
    assert len(ask.calls) == 1 + 1 + panel.RETRIES
    assert panel.label_one(Fake(["bad", GOOD]), "m", MSGS, None)["status"] == "valid"
    assert panel.label_one(Fake([{"error": "timeout"}]), "m", MSGS, None)["status"] == "invalid"


def test_context_overflow_is_never_asked():
    ask = Fake([GOOD], tokens=panel.NUM_CTX - panel.NUM_PREDICT + 1)
    got = panel.label_one(ask, "m", MSGS, None)
    assert got["status"] == "context_overflow" and "label" not in got and not got["attempts"]
    assert len(ask.calls) == 1  # only the count


def test_changed_token_count_is_not_trusted():
    class Shrinking(Fake):
        def __call__(self, request):
            answer = super().__call__(request)
            if request["options"]["num_predict"] != 1:
                answer["prompt_eval_count"] -= 100  # as if part of the prompt had been dropped
            return answer

    got = panel.label_one(Shrinking([GOOD], tokens=1000), "m", MSGS, None)
    assert got["status"] == "invalid" and "prompt tokens changed" in got["problem"]


# --- aggregation


def answer(label=None, status="valid"):
    return {"status": status, "label": label} if label else {"status": status}


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        (
            {"g": answer("supported"), "m": answer("supported")},
            ("supported", "panel_unanimous", ""),
        ),
        ({"g": answer("supported"), "m": answer("unsupported")}, ("", "uncertain", "disagreement")),
        ({"g": answer("supported"), "m": answer(status="invalid")}, ("", "uncertain", "invalid")),
        (
            {"g": answer("supported"), "m": answer(status="context_overflow")},
            ("", "uncertain", "context_overflow"),
        ),
    ],
)
def test_aggregation(answers, expected):
    assert hybrid.aggregate(con.Derived(None, "panel", ""), answers) == expected


def test_construction_label_stands_and_one_model_is_not_a_panel():
    d = con.Derived("contradicted", "C2", "")
    assert hybrid.aggregate(d, {"g": answer("supported")}) == ("contradicted", "construction", "")
    with pytest.raises(ValueError):
        hybrid.aggregate(con.Derived(None, "panel", ""), {"g": answer("supported")})


# --- whole runs, mocked


MODELS = {"granite": {"tag": "g:1", "digest": "d1"}, "ministral": {"tag": "m:1", "digest": "d2"}}


def by_statement(request):
    """Granite says Supported; Ministral agrees only when the statement has an even length."""
    if request["options"]["num_predict"] == 1:
        return {"prompt_eval_count": 2000}
    statement = request["messages"][1]["content"].rsplit("STATEMENT TO LABEL: ", 1)[1]
    label = "Supported" if request["model"] == "g:1" or len(statement) % 2 else "Unsupported"
    return {
        "message": {"content": json.dumps({"label": label, "reason": "r"})},
        "prompt_eval_count": 2000,
    }


def test_run_resumes_and_keeps_records(work, tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "unload", lambda tag: None)
    import shutil

    w = tmp_path / "w"
    shutil.copytree(work, w)
    calls = []

    def ask(request):
        calls.append(request)
        return by_statement(request)

    _, _, derived = panel.load(w)
    needed = panel.panel_ids(derived)
    assert set(panel.sanity_ids(derived)) <= set(needed) and len(panel.sanity_ids(derived)) == 20
    assert panel.run(w, ask, MODELS) == {"granite": len(needed), "ministral": len(needed)}
    first = len(calls)
    # Interrupted run: two records lost. Only they are asked again.
    lost = [panel.record_path(w, "granite", i) for i in needed[:2]]
    kept = panel.record_path(w, "ministral", needed[0]).read_text("utf-8")
    for p in lost:
        p.unlink()
    assert panel.run(w, ask, MODELS) == {"granite": 2, "ministral": 0}
    assert len(calls) == first + 4
    assert panel.record_path(w, "ministral", needed[0]).read_text("utf-8") == kept
    record = json.loads(kept)
    assert record["attempts"][0]["raw"] and record["digest"] == "d2" and record["messages"]
    # A different model version must not silently mix with old records.
    with pytest.raises(SystemExit, match="different prompt or model version"):
        panel.run(w, ask, MODELS | {"granite": {"tag": "g:1", "digest": "other"}})

    counts = hybrid.write(w)
    with (w / "hybrid" / "dev_labels.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 200
    assert {r["label_source"] for r in rows} == {"construction", "panel_unanimous", "uncertain"}
    assert sum(counts.values()) == 200
    for r in rows:
        if r["label_source"] == "uncertain":
            assert r["label"] == "" and r["uncertain_reason"] == "disagreement"
        else:
            assert r["label"] in lab.CODES
        if r["label_source"] == "construction":
            assert r["label"] == r["construction_label"]
    usable, left_out = lab.eligible(rows)
    assert len(usable) == counts["construction"] + counts["panel_unanimous"]
    assert left_out == {"disagreement": counts["uncertain"]}
    assert all(r["label_source"] != "uncertain" for r in rows if r["anon_id"] in usable)
    text = (w / "hybrid" / "AI_VS_PANEL.md").read_text("utf-8")
    for must in (
        "No person has checked",
        "development set",
        "not accuracy",
        "does not show that a label is correct",
        "Cohen's kappa",
    ):
        assert must in text


def test_run_stops_without_a_record_when_ollama_fails(work, tmp_path, monkeypatch):
    import shutil

    monkeypatch.setattr(panel, "unload", lambda tag: None)
    w = tmp_path / "w"
    shutil.copytree(work, w)
    with pytest.raises(SystemExit, match="token count failed"):
        panel.run(w, lambda request: {"error": "URLError: refused"}, MODELS)
    assert not (w / "panel").exists() or not list((w / "panel").rglob("H*.json"))


def test_reports_need_every_panel_record(work, tmp_path):
    import shutil

    w = tmp_path / "w"
    shutil.copytree(work, w)
    with pytest.raises(SystemExit, match="Panel records missing"):
        hybrid.write(w)


def test_eligible_leaves_out_every_kind_of_uncertain():
    rows = [
        {
            "anon_id": "H1",
            "label": "supported",
            "label_source": "construction",
            "uncertain_reason": "",
        },
        {
            "anon_id": "H2",
            "label": "unsupported",
            "label_source": "panel_unanimous",
            "uncertain_reason": "",
        },
        {"anon_id": "H3", "label": "", "label_source": "uncertain", "uncertain_reason": "invalid"},
        {
            "anon_id": "H4",
            "label": "",
            "label_source": "uncertain",
            "uncertain_reason": "context_overflow",
        },
        {
            "anon_id": "H5",
            "label": "",
            "label_source": "uncertain",
            "uncertain_reason": "disagreement",
        },
    ]
    usable, left_out = lab.eligible(rows)
    assert usable == {"H1": "supported", "H2": "unsupported"}
    assert left_out == {"invalid": 1, "context_overflow": 1, "disagreement": 1}
