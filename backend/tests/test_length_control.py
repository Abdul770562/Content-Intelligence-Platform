"""Step 15b (D-041): the author's length reaches the writer, and a draft that is still too long is
shortened once, as a whole, with its figures, qualifying words and disagreements kept. The agent,
the writer and the judge are scripted; no model runs."""

import re

import pytest

from groundwork.agent.runner import run_agent
from groundwork.agent.tools import MAX_FAILED_REPAIRS, Toolbox
from groundwork.config import Limits, WordLimits
from groundwork.evidence import EvidenceStore
from groundwork.llm import ModelError
from groundwork.textcheck import qualifiers, requested_sentences
from groundwork.verify import Finding, Judgement, Verifier
from groundwork.writer import Post, Writer
from test_agent import DONE, Scripted, call
from test_writer import Composer, written

NOTES = (
    "Eleven colleagues left between March and May. Most of them mentioned the long commute "
    "after the office move. The booking form won praise in a customer survey. "
    "Our records show 120 attendees at the meetup."
)
LEFT = "Eleven colleagues left between March and May."
COMMUTE = "Most of them mentioned the long commute after the office move."
FORM = "The booking form won praise in a customer survey."
RECORDS = "Our records show 120 attendees at the meetup."
BOTH = "Eleven colleagues left between March and May, and most of them mentioned the long commute."
TWO = "Write one or two sentences about our staff turnover this spring."

READ = call("read_source", source_id="S1")
READ_DOOR = call("read_source", source_id="S2")
WRITE = call("write_draft", idea="Turnover", evidence_ids=["S1-1", "S1-2", "S1-3"], words=90)


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3}


def judge(text, passages, timeout_s):
    """Supports a sentence whose words all come from the passages; 120 and 85 disagree."""
    found = [Finding(id=p.id, quote=p.text) for p in passages if words(p.text) & words(text)]
    known = set().union(*(words(p.text) for p in passages))
    full = bool(found) and words(text) <= known
    against = []
    if "120" in text and "85" not in text:
        against = [Finding(id=p.id, quote=p.text) for p in passages if "85" in p.text]
    return Judgement(
        reason="",
        claim_type="fact",
        contradicts=against,
        supports=found if full else [],
        verdict="fully_stated" if full else "not_mentioned",
    )


class Judged:
    """The judge, keeping what it was asked about."""

    def __init__(self):
        self.texts = []

    def __call__(self, text, passages, timeout_s):
        self.texts.append(text)
        return judge(text, passages, timeout_s)


@pytest.fixture
def notes():
    s = EvidenceStore()
    s.add_text("Notes", NOTES, "mine")
    s.add_text("Door", "Door staff counted 85 attendees at the meetup.", "mine")
    return s


def post(*sentences):
    return Post(paragraphs=[[written(t, "source", ids) for t, ids in sentences]])


def run(store, answers, *replies, objective=TWO, words=None, judged=None):
    composer = Composer(*answers)
    record = run_agent(
        objective,
        store,
        Scripted(*replies),
        Limits(),
        verifier=Verifier(store, judged or judge),
        writer=Writer(composer),
        word_limits=words,
        finish_when_complete=False,  # these tests are about shortening
    )
    return record, composer


def asked_to_shorten(composer):
    return [m for m in composer.asked if "Length allowed:" in m[1]["content"]]


DRAFT = post((LEFT, ["S1-1"]), (COMMUTE, ["S1-2"]), (FORM, ["S1-3"]))
SHORT = post((BOTH, ["S1-1", "S1-2"]))


# --- what the writer is told


@pytest.mark.parametrize(
    ("objective", "limit"),
    [
        (TWO, 2),
        ("In a sentence or two, say why the gauge failed.", 2),
        ("Write 2 to 4 sentences on the trip.", 4),
        ("A two-sentence post about the fair.", 2),
        ("Write a short post about the fair.", None),
        ("End with one sentence that asks readers to join.", None),
        ("Write at least two sentences.", None),
    ],
)
def test_the_sentence_limit_is_read_from_the_objective(objective, limit):
    assert requested_sentences(objective) == limit


def test_the_writer_gets_the_sentence_limit_before_writing(notes):
    record, composer = run(notes, [post((LEFT, ["S1-1"]))], READ, WRITE, DONE)
    question = composer.asked[0][1]["content"]
    # The agent planned 90 words; two sentences allow 50.
    assert "Length: at most 2 sentences, as the author asked. Plan about 50 words." in question
    assert record.stop_reason == "completed"


def test_the_writer_gets_the_word_limit(notes):
    words = WordLimits(max_words=30)
    _, composer = run(
        notes, [post((LEFT, ["S1-1"]))], READ, WRITE, DONE, objective="Go", words=words
    )
    assert "Length: at most 30 words, as the author asked." in composer.asked[0][1]["content"]


def test_without_a_limit_the_writer_is_told_what_it_was_before(notes):
    _, composer = run(notes, [post((LEFT, ["S1-1"]))], READ, WRITE, DONE, objective="Go")
    # Longer posts get 15% more, as before.
    assert "Length: 103 words, in about 6 sentences." in composer.asked[0][1]["content"]
    assert not asked_to_shorten(composer)


# --- one consolidated shortening


def test_a_draft_over_the_limit_is_shortened_once_as_a_whole(notes):
    judged = Judged()
    record, composer = run(notes, [DRAFT, SHORT], READ, WRITE, DONE, judged=judged)
    [question] = asked_to_shorten(composer)
    content = question[1]["content"]
    assert f"1. {LEFT}\n2. {COMMUTE}\n3. {FORM}" in content  # the whole draft, in one call
    assert "Length allowed: at most 2 sentences." in content
    assert [s.text for s in record.draft] == [BOTH]
    # No sentence was removed one at a time, and the run needed no extra step.
    assert [s.tool for s in record.steps] == ["read_source", "write_draft", "finish"]
    assert record.steps[1].result["note"].startswith("Shortened in one go to at most 2 sentences")
    # The new sentence went through the checker like any other.
    assert BOTH in judged.texts
    assert record.steps[1].result["draft"][0]["status"] == "supported"
    assert record.stop_reason == "completed"
    changes = [(r.old_text, r.new_text) for r in record.steps[1].repairs]
    assert (FORM, None) in changes and (None, BOTH) in changes


def test_shortening_is_not_repeated_when_it_fails(notes):
    still_long = post((LEFT, ["S1-1"]), (COMMUTE, ["S1-2"]), (FORM, ["S1-3"]))
    record, composer = run(notes, [DRAFT, still_long], READ, WRITE, DONE, DONE)
    assert len(asked_to_shorten(composer)) == 1
    assert "would have still been too long" in record.steps[1].result["note"]
    assert [s.text for s in record.draft] == [LEFT, COMMUTE, FORM]


def test_each_new_draft_is_shortened_at_most_once(notes):
    again = call("write_draft", idea="Leaving", evidence_ids=["S1-1", "S1-2", "S1-3"], words=60)
    answers = [DRAFT, SHORT, DRAFT, SHORT]
    record, composer = run(notes, answers, READ, WRITE, again, DONE)
    assert len(asked_to_shorten(composer)) == 2
    assert [s.text for s in record.draft] == [BOTH]


def test_a_draft_within_the_limit_is_not_shortened(notes):
    answers = [post((LEFT, ["S1-1"]), (COMMUTE, ["S1-2"]))]
    record, composer = run(notes, answers, READ, WRITE, DONE)
    assert not asked_to_shorten(composer)
    assert "note" not in record.steps[1].result


def test_a_failed_writer_call_keeps_the_draft(notes):
    record, _ = run(notes, [DRAFT, ModelError("down")], READ, WRITE, DONE, DONE)
    assert [s.text for s in record.draft] == [LEFT, COMMUTE, FORM]
    assert "the writer gave no text" in record.steps[1].result["note"]


# --- what shortening must keep


@pytest.mark.parametrize(
    ("shorter", "why"),
    [
        (
            "Colleagues left between March and May, most citing the long commute.",
            "dropped the figure 11",
        ),
        (
            "Eleven colleagues left between March and May, citing the long commute.",
            "dropped the qualifying word 'most'",
        ),
        (
            "Eleven colleagues left between March and May; most of them were furious managers.",
            "added a claim that the sources don't support",
        ),
    ],
)
def test_a_shorter_draft_that_loses_or_adds_something_is_not_taken(notes, shorter, why):
    record, _ = run(notes, [DRAFT, post((shorter, ["S1-1", "S1-2"]))], READ, WRITE, DONE, DONE)
    note = record.steps[1].result["note"]
    assert why in note and "its flags stay for the author" in note
    # The old draft is kept as it was, with its checks.
    assert [s.text for s in record.draft] == [LEFT, COMMUTE, FORM]
    assert [e["status"] for e in record.steps[1].result["draft"]] == ["supported"] * 3
    assert record.steps[1].repairs == []


def test_a_disagreement_between_sources_is_kept(notes):
    draft = post((LEFT, ["S1-1"]), (RECORDS, ["S1-4"]), (FORM, ["S1-3"]))
    hidden = post((LEFT, ["S1-1"]), (FORM, ["S1-3"]))
    record, _ = run(notes, [draft, hidden], READ, READ_DOOR, WRITE, DONE, DONE)
    assert record.steps[2].result["draft"][1]["status"] == "conflicting"
    assert "dropped the figure 120" in record.steps[2].result["note"]
    assert RECORDS in [s.text for s in record.draft]


def test_a_shorter_draft_must_still_show_the_disagreement(notes):
    draft = post((LEFT, ["S1-1"]), (RECORDS, ["S1-4"]), (FORM, ["S1-3"]))
    settled = post((LEFT, ["S1-1"]), ("Our records show 120 attendees, and 85 came.", ["S1-4"]))
    record, _ = run(notes, [draft, settled], READ, READ_DOOR, WRITE, DONE, DONE)
    assert "hidden that the sources disagree" in record.steps[2].result["note"]


def test_a_shortened_draft_can_keep_a_conflict_flagged_for_the_author(notes):
    draft = post((LEFT, ["S1-1"]), (RECORDS, ["S1-4"]), (FORM, ["S1-3"]))
    kept = post((LEFT, ["S1-1"]), (RECORDS, ["S1-4"]))
    record, _ = run(notes, [draft, kept], READ, READ_DOOR, WRITE, DONE, DONE)
    assert [s.text for s in record.draft] == [LEFT, RECORDS]
    assert [e["status"] for e in record.steps[2].result["draft"]] == ["supported", "conflicting"]
    assert record.stop_reason == "completed"  # the conflict stays flagged, for the author


def test_an_unsupported_sentence_already_in_the_draft_may_stay_flagged(notes):
    invented = "Eleven colleagues left between March and May for better pay elsewhere."
    draft = post((invented, ["S1-1"]), (COMMUTE, ["S1-2"]), (FORM, ["S1-3"]))
    shorter = post((invented, ["S1-1"]), (COMMUTE, ["S1-2"]))
    record, _ = run(notes, [draft, shorter], READ, WRITE, DONE, DONE)
    assert [s.text for s in record.draft] == [invented, COMMUTE]
    assert record.steps[1].result["draft"][0]["status"] == "unsupported"  # still flagged


def test_qualifying_words_are_found():
    # From a live T3 run: "about" here is no limit on a figure.
    assert qualifiers("Support questions about bookings dropped noticeably.") == set()
    assert qualifiers("About 40 people came, and over twenty stayed.") == {"about", "over"}
    assert qualifiers("Most of about 85 people didn't stay; some may return.") == {
        "most",
        "about",
        "not",
        "some",
        "may",
    }


# --- nothing else changes


def test_limits_tools_and_the_repair_cap_are_unchanged(notes):
    assert Limits() == Limits(
        max_steps=20,
        max_searches=8,
        max_draft_saves=4,
        max_repairs=3,
        max_revisions=6,
        max_revisions_per_sentence=2,
        max_invalid_in_a_row=3,
        max_run_seconds=600,
        max_result_chars=6000,
    )
    assert MAX_FAILED_REPAIRS == 2
    names = Toolbox(notes, Limits(), writer=Writer(Composer())).names
    assert names == [
        "list_sources",
        "search_evidence",
        "read_source",
        "write_draft",
        "repair_draft",
        "revise_sentence",
        "finish",
    ]
