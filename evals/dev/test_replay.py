"""Tests of the Step 10 record and replay harness and the ablation rule; no model is called."""

import importlib.util
import json
import sys
from pathlib import Path

import httpx
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import replay  # noqa: E402

_spec = importlib.util.spec_from_file_location("dev_ablate", HERE / "ablate.py")
ablate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ablate)  # type: ignore[union-attr]

IDENTITY = {
    "ollama": {"model": "qwen3.5:4b", "model_digest": "d" * 64, "ollama_version": "0.40.22"},
    "minicheck": {"model": "m", "scoring": "s"},
    "speech": {"name": "base"},
}


class Ollama(httpx.BaseTransport):
    """Answers each chat with a numbered reply and counts the calls."""

    def __init__(self):
        self.calls = 0

    def handle_request(self, request):
        self.calls += 1
        reply = {"message": {"content": f"reply {self.calls}"}}
        return httpx.Response(200, json=reply)


def tape_pair(tmp_path, **body):
    recording = replay.Tape(tmp_path, IDENTITY, replay=False)
    live = Ollama()
    transport = replay.OllamaTape(recording, lambda: IDENTITY["ollama"])
    transport._live = live
    client = httpx.Client(base_url="http://127.0.0.1:11434", transport=transport)
    return recording, live, client


def ask(client, **body):
    return client.post("/api/chat", json={"model": "qwen3.5:4b", **body}).json()


def replaying(tmp_path):
    tape = replay.Tape(tmp_path, IDENTITY, replay=True)
    live = Ollama()
    transport = replay.OllamaTape(tape, lambda: IDENTITY["ollama"])
    transport._live = live
    return tape, live, httpx.Client(base_url="http://127.0.0.1:11434", transport=transport)


def test_a_replay_gives_the_recorded_reply_without_the_model(tmp_path):
    _, live, client = tape_pair(tmp_path)
    first = ask(client, messages=[{"role": "user", "content": "a"}])
    assert live.calls == 1
    tape, live, client = replaying(tmp_path)
    assert ask(client, messages=[{"role": "user", "content": "a"}]) == first
    assert live.calls == 0
    assert tape.summary() == {"ollama replayed": 1}


def test_another_request_is_made_live_recorded_and_counted(tmp_path):
    _, _, client = tape_pair(tmp_path)
    ask(client, messages=[{"role": "user", "content": "a"}])
    tape, live, client = replaying(tmp_path)
    ask(client, messages=[{"role": "user", "content": "b"}])
    ask(client, messages=[{"role": "user", "content": "a"}], options={"seed": 1})
    assert live.calls == 2  # another message, other settings: never the recorded reply
    assert tape.summary() == {"ollama live": 2}
    assert len((tmp_path / "live.jsonl").read_text("utf-8").splitlines()) == 2
    tape, live, client = replaying(tmp_path)
    ask(client, messages=[{"role": "user", "content": "b"}])
    assert live.calls == 0  # the live call is kept for the next replay


def test_the_same_request_gets_its_answers_in_order_then_the_last_again(tmp_path):
    _, live, client = tape_pair(tmp_path)
    question = {"messages": [{"role": "user", "content": "a"}]}
    answers = [ask(client, **question) for _ in range(2)]
    assert live.calls == 2  # recording never answers from the recording
    tape, live, client = replaying(tmp_path)
    assert [ask(client, **question) for _ in range(3)] == [*answers, answers[1]]
    assert live.calls == 0
    assert tape.summary() == {"ollama replayed": 2, "ollama reused": 1}


def test_a_recording_of_another_model_is_refused(tmp_path):
    replay.Tape(tmp_path, IDENTITY, replay=False)
    other = IDENTITY | {"ollama": IDENTITY["ollama"] | {"model_digest": "e" * 64}}
    with pytest.raises(SystemExit):
        replay.Tape(tmp_path, other, replay=True)


def test_a_recording_is_never_overwritten(tmp_path):
    _, _, client = tape_pair(tmp_path)
    ask(client, messages=[])
    with pytest.raises(SystemExit):
        replay.Tape(tmp_path, IDENTITY, replay=False)


def test_a_live_call_needs_the_recorded_model(tmp_path):
    replay.Tape(tmp_path, IDENTITY, replay=False)
    tape = replay.Tape(tmp_path, IDENTITY, replay=True)
    other = IDENTITY["ollama"] | {"model_digest": "e" * 64}
    client = httpx.Client(
        base_url="http://127.0.0.1:11434", transport=replay.OllamaTape(tape, lambda: other)
    )
    with pytest.raises(SystemExit):
        ask(client, messages=[])


def test_a_recorded_timeout_times_out_again(tmp_path):
    recording = replay.Tape(tmp_path, IDENTITY, replay=False)
    recording.add("ollama", {"model": "qwen3.5:4b"}, {"error": "timeout", "message": "slow"})
    _, live, client = replaying(tmp_path)
    with pytest.raises(httpx.ReadTimeout):
        ask(client)
    assert live.calls == 0


class Backend:
    def __init__(self):
        self.calls = 0

    def tokens(self, document, claim):
        self.calls += 1
        return len(document.split()) + len(claim.split())

    def support(self, document, claim):
        self.calls += 1
        return 0.25 if "no" in claim else 0.875


def test_minicheck_loads_only_for_a_call_that_is_not_recorded(tmp_path):
    recording = replay.Tape(tmp_path, IDENTITY, replay=False)
    model = Backend()
    backend = replay.MiniCheckTape(recording, lambda: model)
    assert backend.support("doc", "yes") == 0.875
    assert backend.tokens("doc", "yes") == 2
    tape = replay.Tape(tmp_path, IDENTITY, replay=True)
    loaded = []
    backend = replay.MiniCheckTape(tape, lambda: loaded.append(1) or Backend())
    assert (backend.support("doc", "yes"), backend.tokens("doc", "yes")) == (0.875, 2)
    assert not loaded
    assert backend.support("doc", "no") == 0.25
    assert loaded == [1]
    assert tape.summary()["minicheck.support live"] == 1


def test_a_recorded_verifier_error_is_raised_again(tmp_path):
    from groundwork.verifier import VerifierError

    recording = replay.Tape(tmp_path, IDENTITY, replay=False)
    recording.add("minicheck.support", {"document": "d", "claim": "c"}, {"error": "too long"})
    backend = replay.MiniCheckTape(replay.Tape(tmp_path, IDENTITY, replay=True), Backend)
    with pytest.raises(VerifierError, match="too long"):
        backend.support("d", "c")


def test_speech_is_replayed_by_the_audio(tmp_path):
    from groundwork.media import Word

    heard = []

    def whisper(sound):
        heard.append(1)
        return "en", [Word(" hello", 0.0, 0.5)]

    sound = np.zeros(16, dtype=np.float32)
    assert replay.transcriber(replay.Tape(tmp_path, IDENTITY, replay=False), whisper)(sound)[0]
    again = replay.transcriber(replay.Tape(tmp_path, IDENTITY, replay=True), whisper)
    assert again(sound) == ("en", [Word(" hello", 0.0, 0.5)])
    assert len(heard) == 1
    again(np.ones(16, dtype=np.float32))
    assert len(heard) == 2


def test_every_rule_names_something_in_verify(monkeypatch):
    from groundwork import verify

    for name, replacements in replay.RULES.items():
        for attribute in replacements:
            assert hasattr(verify, attribute), (name, attribute)
    monkeypatch.setattr(verify, "shares_topic", verify.shares_topic)
    replay.switch_off(["shares_topic"])
    assert verify.shares_topic("The sale drew forty.", "the first sale", "Forty came.") is False


def test_no_safeguard_can_be_switched_off():
    protected = {"numbers", "quotations", "is_first_person", "_ownership", "is_instruction",
                 "without_instructions", "wrong_speaker", "_other_amount", "is_taken_back",
                 "one_end", "reports_other_figure", "_real_quotes"}  # fmt: skip
    switched = {a for replacements in replay.RULES.values() for a in replacements}
    assert not protected & switched


def statement(anon_id, label):
    return ablate.run.Statement(anon_id, "", (), "p", label, "construction", "c", "text")


STATEMENTS = [statement("p1", "unsupported"), statement("p2", "contradicted"),
              statement("s1", "supported"), statement("s2", "supported")]  # fmt: skip
BASE = [
    {"anon_id": "p1", "status": "unsupported"},
    {"anon_id": "p2", "status": "supported"},
    {"anon_id": "s1", "status": "supported"},
    {"anon_id": "s2", "status": "unsupported"},
]


def with_status(**changed):
    return [r | {"status": changed.get(r["anon_id"], r["status"])} for r in BASE]


def test_the_base_against_itself_is_accepted():
    comparison = ablate.compare(STATEMENTS, BASE, BASE)
    assert comparison["base"] == comparison["result"]
    assert comparison["changes"] == []
    assert ablate.accepted(comparison)


def test_removing_a_false_flag_is_accepted():
    comparison = ablate.compare(STATEMENTS, BASE, with_status(s2="supported"))
    assert comparison["result"]["false_flags"] == 0
    assert comparison["result"]["exact"] == comparison["base"]["exact"] + 1
    assert ablate.accepted(comparison)


@pytest.mark.parametrize(
    "changed",
    [
        {"p1": "supported"},  # a caught problem is lost
        {"p1": "supported", "p2": "unsupported"},  # same recall, but a catch is lost
        {"s1": "unsupported"},  # a new false flag
        {"p1": "contradicted"},  # still flagged, but no longer exact
        {"s1": "failed"},  # a failed check
    ],
)
def test_any_loss_keeps_the_rule(changed):
    assert not ablate.accepted(ablate.compare(STATEMENTS, BASE, with_status(**changed)))


def test_the_comparison_keeps_statement_changes():
    comparison = ablate.compare(STATEMENTS, BASE, with_status(p1="supported"))
    assert comparison["changes"] == [
        {"anon_id": "p1", "label": "unsupported", "from": "unsupported", "to": "supported"}
    ]
    assert comparison["lost_catches"] == ["p1"]
    assert "supported" in json.dumps(comparison)
