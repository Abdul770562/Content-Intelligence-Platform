"""The HTTP API with a real database and worker. Only the model is scripted."""

import threading
import time

import pytest

from files import pdf, word
from groundwork import api
from groundwork.agent.records import RunRecord
from groundwork.config import Limits
from groundwork.db import Database
from groundwork.llm import ModelError, ModelTimeout
from test_agent import DONE, Scripted, call, sentence
from test_revision import BOTH, CLAIM, READ, judge, revise
from test_verify import REPORT, VENUE

GAP = call("finish", outcome="insufficient_evidence", summary="No", open_issues=["No cost data"])


def wait(client, run_id, done=lambda run: run["status"] == "finished"):
    for _ in range(500):
        run = client.get(f"/runs/{run_id}").json()
        if done(run) and run["verification"] != "pending":
            return run
        time.sleep(0.01)
    raise AssertionError(f"still waiting: {run}")


def add_sources(client):
    for title, text, owner in (("Report", REPORT, "mine"), ("Venue", VENUE, "someone_else")):
        body = {"title": title, "text": text, "ownership": owner}
        assert client.post("/sources/text", json=body).status_code == 201


def new_run(client, sources=("S1", "S2")):
    body = {"objective": "Go", "source_ids": list(sources), "word_limits": {}}
    response = client.post("/runs", json=body)
    assert response.status_code == 202
    return response.json()["id"]


def finished_run(client):
    add_sources(client)
    run_id = new_run(client)
    return run_id, wait(client, run_id)


# --- sources


def test_upload_list_and_read_sources(start):
    client = start()
    data = pdf(["The migration took fourteen weeks."], ["It was late."])
    url = "/sources/file?name=report.pdf&ownership=mine&title=Our%20report"
    added = client.post(url, content=data)
    assert added.status_code == 201
    assert (added.json()["id"], added.json()["title"]) == ("S1", "Our report")
    memo = client.post(
        "/sources/file?name=memo.docx&ownership=someone_else", content=word("A memo.")
    )
    assert memo.json()["kind"] == "docx"
    add_sources(client)
    assert [s["kind"] for s in client.get("/sources").json()] == ["pdf", "docx", "text", "text"]
    evidence = client.get("/sources/S1").json()["evidence"]
    assert [(e["id"], e["page"]) for e in evidence] == [("S1-1", 1), ("S1-2", 2)]


@pytest.mark.parametrize(
    ("query", "data", "status"),
    [
        ("name=a.exe&ownership=mine", b"MZ", 422),
        ("name=a.pdf&ownership=mine", b"not a pdf", 422),
        ("name=a.docx&ownership=mine", b"not a zip", 422),
        ("name=a.txt&ownership=mine", b"", 422),
        ("name=a.txt&ownership=nobody", b"Text.", 422),
        ("name=a.txt", b"Text.", 422),
        ("ownership=mine", b"Text.", 422),
        ("name=a.txt&ownership=mine", b"x" * 1_001, 413),
    ],
)
def test_invalid_uploads(start, monkeypatch, query, data, status):
    monkeypatch.setattr(api, "MAX_FILE_BYTES", 1_000)
    client = start()
    response = client.post(f"/sources/file?{query}", content=data)
    assert response.status_code == status
    assert response.json()["detail"]
    assert client.get("/sources").json() == []


def test_an_uploaded_name_cannot_reach_other_folders(start, tmp_path):
    client = start()
    for name in ("../../evil.txt", r"C:\Windows\evil.txt", "/etc/evil.txt"):
        url = "/sources/file"
        params = {"name": name, "ownership": "mine"}
        response = client.post(url, params=params, content=f"Text {name}".encode())
        assert response.json()["file_name"] == "evil.txt"
    stored = [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.txt")]
    assert len(stored) == 3
    assert all(p.startswith("files/") and "evil" not in p for p in stored)
    assert not list(tmp_path.parent.glob("evil*"))


@pytest.mark.parametrize("bad", ["S9", "nonsense", "..%2f..%2fgroundwork.db", "S1%20OR%201=1"])
def test_unknown_sources(start, bad):
    assert start().get(f"/sources/{bad}").status_code == 404


# --- runs


def test_a_run_from_sources_to_evidence(start):
    client = start(READ, CLAIM, revise(BOTH, evidence_ids=["S1-2", "S2-1"]), DONE)
    run_id, run = finished_run(client)
    assert (run["stop_reason"], run["verification"], run["flagged_sentences"]) == (
        "completed",
        "complete",
        0,
    )
    steps = client.get(f"/runs/{run_id}/steps").json()
    # The revised draft is complete, so code ends the run (D-047); the agent's finish isn't needed.
    assert [s["tool"] for s in steps] == ["read_source", "save_draft", "revise_sentence"]
    assert len(client.get(f"/runs/{run_id}/steps?after=2").json()) == 1
    revision = client.get(f"/runs/{run_id}/revisions").json()[0]
    assert (revision["check"]["status"], revision["check"]["warning"]) == ("supported", None)
    [drafted] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    assert (drafted["text"], drafted["check"]["status"]) == (BOTH, "supported")
    assert drafted["check"]["warning"] is None  # D-039: no flag, no warning
    evidence = client.get(f"/sentences/{drafted['id']}/evidence").json()["evidence"]
    assert [(e["role"], e["passage"]["id"], e["source"]["title"]) for e in evidence] == [
        ("supports", "S1-2", "Report"),
        ("supports", "S2-1", "Venue"),
    ]


def test_conflicting_sources_are_shown_with_both_sides(start):
    client = start(READ, CLAIM, DONE)
    run_id, run = finished_run(client)
    assert (run["stop_reason"], run["flagged_sentences"]) == ("completed_with_flags", 1)
    [drafted] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    # D-039: the level and the words come from the API, not from the interface.
    warning = drafted["check"]["warning"]
    assert (drafted["check"]["cause"], warning["level"], warning["label"], warning["rank"]) == (
        "sources_disagree",
        "critical",
        "A source says otherwise",
        0,
    )
    assert warning["meaning"].startswith("One passage backs this up")
    evidence = client.get(f"/sentences/{drafted['id']}/evidence").json()["evidence"]
    assert [(e["role"], e["passage"]["id"]) for e in evidence] == [
        ("supports", "S1-2"),
        ("contradicts", "S2-1"),
    ]
    assert evidence[1]["quote"] == "Door staff counted 85 attendees at the meetup."


def test_an_unsupported_revision_stays_flagged(start):
    client = start(READ, CLAIM, revise("The meetup was free."), DONE)
    run_id, run = finished_run(client)
    assert run["stop_reason"] == "completed_with_flags"
    [drafted] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    assert drafted["check"]["status"] == "unsupported"
    assert (drafted["check"]["warning"]["level"], drafted["check"]["warning"]["label"]) == (
        "warning",
        "No support found",
    )
    found = client.get(f"/sentences/{drafted['id']}/evidence").json()
    assert found["sentence"]["check"]["warning"] == drafted["check"]["warning"]
    evidence = found["evidence"]
    assert [(e["role"], e["quote"]) for e in evidence] == [("cited", None)]


def test_missing_evidence_gives_no_draft(start):
    client = start(READ, GAP)
    run_id, run = finished_run(client)
    assert (run["stop_reason"], run["agent_open_issues"]) == (
        "insufficient_evidence",
        ["No cost data"],
    )
    assert client.get(f"/runs/{run_id}/draft").json()["sentences"] == []


@pytest.mark.parametrize(
    ("failure", "reason", "limit"),
    [
        (ModelError("The local model isn't running."), "failed", None),
        (ModelTimeout("slow"), "limit_reached", "model_call_time"),
    ],
)
def test_model_problems_end_the_run_clearly_and_the_next_one_works(start, failure, reason, limit):
    client = start(READ, failure, GAP)
    _, run = finished_run(client)
    assert (run["stop_reason"], run["limit_hit"]) == (reason, limit)
    assert run["error"] == str(failure)
    assert wait(client, new_run(client))["stop_reason"] == "insufficient_evidence"


def test_a_bug_in_a_run_does_not_stop_the_worker(start):
    class Broken(Scripted):
        def chat(self, *args):
            if not self.seen:
                self.seen.append(None)
                raise RuntimeError("bug")
            return super().chat(*args)

    client = start(Broken(GAP))
    _, run = finished_run(client)
    assert (run["stop_reason"], run["error"]) == ("failed", "RuntimeError: bug")
    assert wait(client, new_run(client))["stop_reason"] == "insufficient_evidence"


def test_invalid_run_requests(start):
    client = start()
    add_sources(client)
    for body, status in (
        ({"objective": "Go", "source_ids": ["S9"]}, 404),
        ({"objective": "Go", "source_ids": ["../x"]}, 404),
        ({"objective": "Go", "source_ids": []}, 422),
        ({"objective": "  ", "source_ids": ["S1"]}, 422),
        ({"source_ids": ["S1"]}, 422),
    ):
        assert client.post("/runs", json=body).status_code == status
    for path in (
        "/runs/9",
        "/runs/9/steps",
        "/runs/9/draft",
        "/runs/9/revisions",
        "/runs/9/decisions",
    ):
        assert client.get(path).status_code == 404
    assert client.get("/sentences/9/evidence").status_code == 404
    assert client.post("/runs/9/cancel").status_code == 404
    assert client.put("/runs/9/draft", json={"sentences": []}).status_code == 404


class Paused(Scripted):
    """Waits inside the first model call until the test lets it go on."""

    def __init__(self, *replies):
        super().__init__(*replies)
        self.entered, self.go_on = threading.Event(), threading.Event()

    def chat(self, *args):
        self.entered.set()
        self.go_on.wait(5)
        return super().chat(*args)


def test_progress_and_cancelling(start):
    model = Paused(READ, CLAIM, DONE)
    client = start(model)
    add_sources(client)
    first, second = new_run(client), new_run(client)
    assert model.entered.wait(5)
    assert client.get(f"/runs/{first}").json()["status"] == "running"
    assert client.get(f"/runs/{second}").json()["status"] == "queued"
    assert client.put(f"/runs/{first}/draft", json={"sentences": []}).status_code == 409
    for run_id in (first, second):
        assert client.post(f"/runs/{run_id}/cancel").status_code == 202
    model.go_on.set()
    assert wait(client, first)["stop_reason"] == "cancelled"
    assert wait(client, second)["steps"] == 0
    assert client.post(f"/runs/{first}/cancel").status_code == 409


# --- editing


def test_an_edited_sentence_is_checked_again(start):
    client = start(READ, CLAIM, DONE)
    run_id, _ = finished_run(client)
    [old] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    edits = [{"id": old["id"], "text": BOTH}, {"text": "The food was free."}]
    saved = client.put(f"/runs/{run_id}/draft", json={"sentences": edits}).json()
    assert [s["text"] for s in saved["sentences"]] == [BOTH, "The food was free."]

    run = wait(client, run_id)
    assert (run["stop_reason"], run["flagged_sentences"]) == ("completed_with_flags", 1)
    first, second = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    assert (first["check"]["status"], first["evidence_ids"]) == ("supported", ["S1-2", "S2-1"])
    assert (second["check"]["status"], second["evidence_ids"]) == ("unsupported", [])
    made = client.get(f"/runs/{run_id}/revisions").json()
    assert [(r["editor"], r["old_text"], r["check"]["status"]) for r in made] == [
        ("author", old["text"], "supported"),
        ("author", None, "unsupported"),
    ]

    # Removing the flagged sentence settles the run without another check.
    keep = {"sentences": [{"id": first["id"], "text": BOTH}]}
    client.put(f"/runs/{run_id}/draft", json=keep)
    assert client.get(f"/runs/{run_id}").json()["stop_reason"] == "completed"


def test_an_edit_with_two_sentences_gets_two_checks(start):
    client = start(READ, CLAIM, DONE)
    run_id, _ = finished_run(client)
    [old] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    edit = {"id": old["id"], "text": "It was in the library. The food was free."}
    client.put(f"/runs/{run_id}/draft", json={"sentences": [edit]})
    wait(client, run_id)
    after = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    assert [s["check"]["status"] for s in after] == ["supported", "unsupported"]
    assert after[0]["id"] == old["id"]


def test_reordering_keeps_the_checks(start):
    two = [sentence("It was in the library.", ids=["S1-1"]), sentence(BOTH, ids=["S1-2"])]
    client = start(READ, call("save_draft", sentences=two), DONE)
    run_id, _ = finished_run(client)
    before = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    swapped = [{"id": s["id"], "text": s["text"]} for s in reversed(before)]
    after = client.put(f"/runs/{run_id}/draft", json={"sentences": swapped}).json()
    assert after["sentences"] == before[::-1]
    assert after["verification"] == "complete"
    assert client.get(f"/runs/{run_id}/revisions").json() == []


def test_invalid_edits_change_nothing(start):
    client = start(READ, CLAIM, DONE)
    run_id, _ = finished_run(client)
    before = client.get(f"/runs/{run_id}/draft").json()
    number = before["sentences"][0]["id"]
    for sentences, status in (
        ([{"id": 99, "text": "Other run."}], 409),
        ([{"id": number, "text": "A."}, {"id": number, "text": "B."}], 409),
        ([{"id": number, "text": ""}], 422),
    ):
        response = client.put(f"/runs/{run_id}/draft", json={"sentences": sentences})
        assert response.status_code == status
    assert client.get(f"/runs/{run_id}/draft").json() == before


def test_saving_again_retries_a_check_that_failed(start):
    working = threading.Event()

    def sometimes(*args):
        if not working.is_set():
            raise ModelError("down")
        return judge(*args)

    client = start(READ, CLAIM, DONE, judge=sometimes)
    run_id, run = finished_run(client)
    assert (run["verification"], run["flagged_sentences"]) == ("incomplete", 1)
    [s] = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    working.set()
    same = {"sentences": [{"id": s["id"], "text": s["text"]}]}
    client.put(f"/runs/{run_id}/draft", json=same)
    assert wait(client, run_id)["verification"] == "complete"


# --- restarts


def test_everything_survives_a_restart(start):
    client = start(READ, CLAIM, revise("The meetup was free."), DONE)
    run_id, _ = finished_run(client)
    paths = ["/sources", "/sources/S1"]
    paths += [f"/runs/{run_id}{p}" for p in ("", "/steps", "/draft", "/revisions")]
    before = [client.get(p).json() for p in paths]
    client.__exit__(None, None, None)
    again = start()
    assert [again.get(p).json() for p in paths] == before


def test_interrupted_work_is_settled_at_start_up(start, tmp_path):
    client = start(READ, CLAIM, DONE)
    finished, _ = finished_run(client)
    client.__exit__(None, None, None)
    # As if the application had stopped during a run, and just after an edit.
    db = Database(tmp_path)
    cut_off = db.start_run(RunRecord(objective="O", source_ids=["S1"], limits=Limits()))
    db.replace_draft(finished, [api.DraftEdit(id=db.draft(finished)[0].id, text=BOTH)])
    db.close()

    again = start()
    run = again.get(f"/runs/{cut_off}").json()
    assert (run["status"], run["stop_reason"]) == ("finished", "failed")
    assert "stopped during the run" in run["error"]
    assert wait(again, finished)["stop_reason"] == "completed"


# --- access


def test_only_local_pages_may_use_the_api(start):
    client = start()
    assert client.get("/sources", headers={"host": "evil.example"}).status_code == 400
    for origin in ("https://evil.example", "null", "http://127.0.0.1.evil.example"):
        assert client.get("/sources", headers={"origin": origin}).status_code == 403
    assert client.get("/sources", headers={"origin": "http://localhost:5173"}).is_success


def test_health(start):
    assert start().get("/health").json() == {"ok": True, "model": "ready"}
    broken = start(model_problem=lambda: "The local model isn't running.")
    assert broken.get("/health").json()["ok"] is False
