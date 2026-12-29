"""The two read-only endpoints for the interface's overview and settings pages (D-045). They only
repeat what other endpoints and the configuration already say, and change nothing."""

from test_api import CLAIM, DONE, READ, finished_run, new_run, wait


def test_recent_runs_are_listed_newest_first_with_their_state(start):
    client = start(READ, CLAIM, DONE)
    assert client.get("/runs").json() == []
    first, run = finished_run(client)
    second = new_run(client)
    wait(client, second)
    listed = client.get("/runs").json()
    assert [r["id"] for r in listed] == [second, first]
    one = listed[1]
    assert {k: one[k] for k in ("objective", "status", "stop_reason", "verification")} == {
        k: run[k] for k in ("objective", "status", "stop_reason", "verification")
    }
    assert (one["flagged_sentences"], one["ready"], one["label"]) == (
        run["flagged_sentences"],
        run["ready"],
        run["brief"]["label"],
    )
    assert one["started_at"].startswith("20")
    assert [r["id"] for r in client.get("/runs?limit=1").json()] == [second]
    assert client.get("/runs?limit=0").status_code == 422


def test_setup_reports_the_configuration_and_readiness(start):
    ready = start(READ, DONE).get("/setup").json()
    assert ready["ready"] and ready["problem"] is None and ready["model"]
    assert ready["verifier_mode"] == "qwen"  # set by the test fixture
    assert ready["verifier_model"].startswith("lytang/MiniCheck-Flan-T5-Large @ ")
    assert ready["limits"]["max_steps"] == 20 and ready["injection_classifier"] is False
    down = start(READ, DONE, model_problem=lambda: "The local model isn't running.")
    assert down.get("/setup").json()["problem"] == "The local model isn't running."


def test_the_read_only_endpoints_refuse_writes(start):
    client = start(READ, DONE)
    assert client.post("/setup").status_code == 405
    assert client.put("/runs", json={}).status_code == 405
