"""What the author decides about flagged sentences, and how long the draft may be."""

import sqlite3

import pytest
from pydantic import ValidationError

from groundwork.agent.records import check_length
from groundwork.config import WordLimits
from groundwork.db import Database
from groundwork.llm import ModelError
from groundwork.textcheck import count_words
from test_agent import DONE, Scripted, call, sentence
from test_api import add_sources, wait
from test_revision import BOTH, READ, revise

LIBRARY = "It was in the library."
PERSONAL = "I gave the opening talk."
DISPUTED = "We had 120 attendees."
FACT = "The food was free."
NO_LIMITS = {}


def draft_of(*texts):
    return call("save_draft", sentences=[sentence(t, ids=["S1-1"]) for t in texts])


class Review:
    """A finished run, as the author sees it."""

    def __init__(self, client, word_limits=NO_LIMITS, sources=True):
        if sources:
            add_sources(client)
        body = {"objective": "Go", "source_ids": ["S1", "S2"]}
        if word_limits is not None:
            body["word_limits"] = word_limits
        self.client = client
        self.id = client.post("/runs", json=body).json()["id"]
        wait(client, self.id)

    @property
    def run(self):
        return self.client.get(f"/runs/{self.id}").json()

    @property
    def draft(self):
        return self.client.get(f"/runs/{self.id}/draft").json()

    @property
    def decisions(self):
        return self.client.get(f"/runs/{self.id}/decisions").json()

    def decide(self, decision, index=0, text=None):
        s = self.draft["sentences"][index]
        body = {"decision": decision, "text": text or s["text"]}
        return self.client.post(f"/sentences/{s['id']}/decision", json=body)

    def save(self, *sentences):
        answer = self.client.put(f"/runs/{self.id}/draft", json={"sentences": list(sentences)})
        assert answer.status_code == 200
        wait(self.client, self.id)
        return self.draft


# --- decisions


def test_confirming_a_personal_claim(start):
    review = Review(start(READ, draft_of(LIBRARY, PERSONAL), DONE))
    assert (review.run["stop_reason"], review.draft["ready"]) == ("completed_with_flags", False)
    assert review.draft["problems"] == ["unresolved_sentences"]

    answer = review.decide("confirmed", 1).json()
    assert answer["unresolved"] is False
    assert answer["decision"]["sentence_text"] == PERSONAL
    assert answer["decision"]["decided_at"]
    assert answer == review.draft["sentences"][1]
    run = review.run
    assert (run["stop_reason"], run["flagged_sentences"], run["confirmed_by_author"]) == (
        "completed",
        0,
        1,
    )
    assert run["ready"] is review.draft["ready"] is True


def test_a_confirmation_is_not_source_support(start):
    review = Review(start(READ, draft_of(LIBRARY, PERSONAL), DONE))
    before = review.draft["sentences"][1]["check"]
    assert [s["confirmable"] for s in review.draft["sentences"]] == [False, True]
    review.decide("confirmed", 1)
    supported, confirmed = review.draft["sentences"]
    assert confirmed["check"] == before
    assert (before["status"], before["supporting"]) == ("needs_confirmation", [])
    assert (supported["check"]["status"], supported["decision"]) == ("supported", None)

    shown = review.client.get(f"/sentences/{confirmed['id']}/evidence").json()
    assert shown["sentence"]["decision"]["decision"] == "confirmed"
    assert "supports" not in [e["role"] for e in shown["evidence"]]


def test_a_confirmation_does_not_override_a_contradicting_source(start):
    review = Review(start(READ, draft_of(DISPUTED), DONE))
    answer = review.decide("confirmed").json()
    assert answer["decision"]["decision"] == "confirmed"
    assert (answer["check"]["status"], answer["unresolved"]) == ("conflicting", True)
    run = review.run
    assert (run["stop_reason"], run["flagged_sentences"]) == ("completed_with_flags", 1)
    assert (run["confirmed_by_author"], run["ready"]) == (0, False)
    shown = review.client.get(f"/sentences/{answer['id']}/evidence").json()["evidence"]
    assert "contradicts" in [e["role"] for e in shown]


def test_rejecting_keeps_the_sentence_open_until_it_is_removed(start):
    review = Review(start(READ, draft_of(LIBRARY, PERSONAL), DONE))
    answer = review.decide("rejected", 1).json()
    assert (answer["decision"]["decision"], answer["unresolved"]) == ("rejected", True)
    assert review.run["stop_reason"] == "completed_with_flags"

    first = review.draft["sentences"][0]
    assert review.save({"id": first["id"], "text": LIBRARY})["ready"] is True
    [kept] = review.decisions
    assert (kept["decision"], kept["sentence_text"], kept["applies"]) == (
        "rejected",
        PERSONAL,
        False,
    )


def test_the_author_can_change_their_mind(start):
    review = Review(start(READ, draft_of(PERSONAL), DONE))
    for decision in ("confirmed", "confirmed", "rejected"):  # repeating one adds nothing
        assert review.decide(decision).status_code == 200
    assert [(d["decision"], d["applies"]) for d in review.decisions] == [
        ("confirmed", False),
        ("rejected", True),
    ]
    assert review.draft["ready"] is False


def test_what_cannot_be_decided(start):
    review = Review(start(READ, draft_of(LIBRARY, FACT, PERSONAL), DONE))
    assert review.decide("confirmed", 0).status_code == 409  # not flagged
    assert review.decide("rejected", 0).status_code == 409
    refused = review.decide("confirmed", 1)  # a fact about the world
    assert refused.status_code == 409
    assert "Only a personal claim" in refused.json()["detail"]
    assert review.decide("confirmed", 2, text="I gave a talk.").status_code == 409  # not this text
    assert review.decide("maybe", 2).status_code == 422
    assert review.client.post("/sentences/99/decision", json={}).status_code == 422
    body = {"decision": "confirmed", "text": "X"}
    assert review.client.post("/sentences/99/decision", json=body).status_code == 404
    assert review.decisions == []
    assert review.decide("rejected", 1).status_code == 200


def test_an_unchecked_claim_cannot_be_confirmed(start):
    def down(*args):
        raise ModelError("down")

    review = Review(start(READ, draft_of(PERSONAL), DONE, judge=down))
    assert review.draft["problems"] == ["checks_incomplete", "unresolved_sentences"]
    assert review.decide("confirmed").status_code == 409


def test_a_changed_sentence_loses_its_confirmation_for_good(start):
    review = Review(start(READ, draft_of(PERSONAL), DONE))
    review.decide("confirmed")
    number = review.draft["sentences"][0]["id"]
    for text in ("I gave the closing talk.", PERSONAL):  # changing it back doesn't restore it
        [s] = review.save({"id": number, "text": text})["sentences"]
        assert (s["id"], s["decision"], s["unresolved"]) == (number, None, True)
        assert s["check"]["status"] == "needs_confirmation"
    assert review.run["stop_reason"] == "completed_with_flags"
    assert [d["applies"] for d in review.decisions] == [False]


def test_editing_another_sentence_keeps_a_confirmation(start):
    review = Review(start(READ, draft_of(LIBRARY, PERSONAL), DONE))
    review.decide("confirmed", 1)
    one, two = review.draft["sentences"]
    edited = review.save({"id": two["id"], "text": PERSONAL}, {"id": one["id"], "text": BOTH})
    assert edited["sentences"][0] == two
    assert edited["ready"] is True


def test_decisions_survive_a_restart(start):
    client = start(READ, draft_of(PERSONAL, DISPUTED), DONE)
    review = Review(client, {"min_words": 5, "max_words": 50})
    review.decide("confirmed", 0)
    review.decide("rejected", 1)
    before = (review.run, review.draft, review.decisions)
    client.__exit__(None, None, None)
    review.client = start()
    assert (review.run, review.draft, review.decisions) == before


# --- length


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("", 0),
        ("It took 14 weeks.", 4),
        ("A well-known, state-of-the-art tool", 4),
        ("It was late — very late – but done & dusted!", 8),
        ("Late—very late", 3),
        ("Don't\n\nworry  #happy", 3),
    ],
)
def test_counting_words(text, words):
    assert count_words(text) == words


@pytest.mark.parametrize(
    ("words", "low", "high", "status"),
    [
        (4, 5, 10, "too_short"),
        (5, 5, 10, "within_limits"),
        (10, 5, 10, "within_limits"),
        (11, 5, 10, "too_long"),
        (5, 5, 5, "within_limits"),
        (1, None, 10, "within_limits"),
        (99, 5, None, "within_limits"),
        (0, None, None, "within_limits"),
    ],
)
def test_length_boundaries(words, low, high, status):
    limits = WordLimits(min_words=low, max_words=high)
    result = check_length(["word"] * words, limits)
    assert (result.words, result.status) == (words, status)


@pytest.mark.parametrize(
    "bad",
    [
        {"min_words": 10, "max_words": 9},
        {"min_words": 0},
        {"max_words": -1},
        {"min_words": "many"},
        {"minimum": 5},
    ],
)
def test_invalid_limits_are_refused(start, bad):
    with pytest.raises(ValidationError):
        WordLimits(**bad)
    client = start()
    add_sources(client)
    body = {"objective": "Go", "source_ids": ["S1"], "word_limits": bad}
    assert client.post("/runs", json=body).status_code == 422
    assert client.get("/runs/1").status_code == 404


@pytest.mark.parametrize(
    ("limits", "status"),
    [
        ({"min_words": 6}, "too_short"),
        ({"min_words": 5, "max_words": 5}, "within_limits"),
        ({"max_words": 4}, "too_long"),
    ],
)
def test_a_generated_draft_is_measured_and_never_changed(start, limits, status):
    review = Review(start(READ, draft_of(LIBRARY), DONE), limits)
    draft = review.draft
    wanted = {"min_words": None, "max_words": None} | limits | {"words": 5, "status": status}
    assert {k: draft["length"][k] for k in wanted} == wanted
    assert draft["length"]["chars"] == len(LIBRARY) and draft["length"]["parts"] == 1
    fits = status == "within_limits"
    assert draft["ready"] is review.run["ready"] is fits
    assert draft["problems"] == ([] if fits else ["length"])
    assert [s["text"] for s in draft["sentences"]] == [LIBRARY]


def test_an_edited_draft_is_measured_again(start):
    review = Review(start(READ, draft_of(LIBRARY), DONE), {"min_words": 6, "max_words": 15})
    assert review.draft["length"]["status"] == "too_short"
    [s] = review.draft["sentences"]
    edited = review.save({"id": s["id"], "text": LIBRARY}, {"text": BOTH})
    assert (edited["length"]["words"], edited["ready"]) == (15, True)
    ids = [{"id": s["id"], "text": s["text"]} for s in edited["sentences"]]
    longer = review.save(*ids, {"text": LIBRARY})
    assert (longer["length"]["status"], longer["ready"]) == ("too_long", False)


def test_the_default_limits_and_an_empty_draft(start):
    review = Review(start(READ, draft_of(LIBRARY), DONE), word_limits=None)
    length = review.draft["length"]
    # The platform's default, LinkedIn's if none is named.
    assert (length["min_words"], length["max_words"]) == (80, 400)
    assert length["shape"]["max_chars"] == 3_000
    assert review.save()["problems"] == ["no_draft"]


def test_the_agent_is_told_the_length_only_if_there_is_one(start):
    fix = revise("It was in the old library.")
    model = Scripted(READ, draft_of(LIBRARY), fix, DONE)
    Review(start(model), {"min_words": 6})
    assert "at least 6 words" in model.seen[0][1]["content"]
    assert '"status": "too_short"' in model.seen[2][-1]["content"]
    assert len(model.seen) == 3  # long enough and checked: code ends the run (D-047)

    # A flagged sentence keeps the run open, so the draft's result reaches the agent (D-047).
    model = Scripted(READ, draft_of(LIBRARY, "It was free."), DONE)
    Review(start(model), NO_LIMITS, sources=False)
    assert model.seen[0][1]["content"].startswith("Objective from the author:\nGo\n\nPlatform:")
    assert '"length"' not in model.seen[2][-1]["content"]


# --- older databases


def test_a_version_1_database_is_upgraded(tmp_path, start):
    review = Review(start(READ, draft_of(PERSONAL), DONE))
    review.client.__exit__(None, None, None)
    with sqlite3.connect(tmp_path / "groundwork.db") as old:
        old.execute("DROP TABLE author_decision")
        old.execute("ALTER TABLE run DROP COLUMN word_limits")
        old.execute("PRAGMA user_version = 1")
    old.close()
    Database(tmp_path).close()
    review.client = start()
    assert review.draft["length"]["min_words"] is None
    assert review.decide("confirmed").status_code == 200
