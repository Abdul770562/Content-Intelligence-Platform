"""The agent corrects its draft: every new text is checked, and attempts are bounded."""

import json

import pytest

from groundwork.config import Limits
from groundwork.db import Database
from groundwork.llm import ModelError
from groundwork.service import run_task
from groundwork.verify import Finding, Judgement
from test_agent import DONE, Scripted, call, sentence
from test_verify import REPORT, VENUE

BOTH = "The report counted 120 attendees, but door staff counted 85."
READ = call("read_source", source_id="S1")
CLAIM = call("save_draft", sentences=[sentence("The meetup had 120 attendees.", ids=["S1-2"])])


def judge(text, passages, timeout_s):
    """Knows the two sources: 120 and 85 disagree, unless the sentence reports both."""
    by_id = {p.id: p.text for p in passages}

    def find(*ids):
        return [Finding(id=i, quote=by_id[i]) for i in ids if i in by_id]

    supports, contradicts = [], []
    if "120" in text and "85" in text:
        supports = find("S1-2", "S2-1")
    elif "120" in text:
        supports, contradicts = find("S1-2"), find("S2-1")
    elif "library" in text:
        supports = find("S1-1")
    claim_type = "opinion" if "great" in text else "fact"
    return Judgement(
        reason="",
        claim_type=claim_type,
        contradicts=contradicts,
        supports=supports,
        verdict="fully_stated" if supports and not contradicts else "goes_beyond",
    )


@pytest.fixture
def db():
    database = Database()
    database.add_text("Report", REPORT, "mine")
    database.add_text("Venue", VENUE, "someone_else")
    return database


def run(db, *replies, judge=judge, **limits):
    model = Scripted(*replies)
    run_id = run_task(db, "Objective", ["S1", "S2"], model, judge, Limits(**limits))
    return db.run(run_id), model


def revise(text=None, number=1, action="replace", **more):
    return call("revise_sentence", number=number, action=action, text=text, **more)


def test_the_agent_sees_findings_and_fixes_a_conflict(db):
    fix = revise(BOTH, evidence_ids=["S1-2", "S2-1"])
    record, model = run(db, READ, CLAIM, fix, DONE)
    finding = record.steps[1].result
    assert finding["draft"][0]["status"] == "conflicting"
    assert finding["draft"][0]["contradicted_by"] == ["S2-1"]
    assert "Door staff counted 85" in model.seen[2][-1]["content"]  # the evidence itself
    assert record.stop_reason == "completed"
    assert record.checks[0].status == "supported"
    assert record.draft[0].evidence_ids == ["S1-2", "S2-1"]


def test_each_revision_is_recorded_with_its_check(db):
    record, _ = run(db, READ, CLAIM, revise("The meetup was free."), revise(BOTH), DONE)
    revisions = db.revisions(1)
    assert [(r.old_status, r.check.status, r.applied) for r in revisions] == [
        ("conflicting", "unsupported", True),
        ("unsupported", "supported", True),
    ]
    assert (revisions[0].old_text, revisions[0].new_text) == (
        "The meetup had 120 attendees.",
        "The meetup was free.",
    )
    assert [s.revision for s in record.steps if s.revision] == revisions


def test_a_revision_that_is_still_unsupported_stays_flagged(db):
    record, _ = run(db, READ, CLAIM, revise("The meetup was free."), DONE)
    assert record.stop_reason == "completed_with_flags"
    assert record.checks[0].status == "unsupported"


def test_the_agent_may_leave_a_sentence_flagged(db):
    record, _ = run(db, READ, CLAIM, DONE)
    assert (record.stop_reason, db.revisions(1)) == ("completed_with_flags", [])


def test_a_supported_sentence_is_not_replaced_by_a_flagged_one(db):
    # The flagged second sentence keeps the draft open, so the agent can still act (D-047).
    good = sentence("It was in the library.", ids=["S1-1"])
    claim = sentence("The meetup had 120 attendees.", ids=["S1-2"])
    two = call("save_draft", sentences=[good, claim])
    record, _ = run(db, READ, two, revise("It was free."), DONE)
    assert record.draft[0].text == "It was in the library."
    assert record.stop_reason == "completed_with_flags"
    assert db.revisions(1)[0].applied is False


def test_citations_are_kept_unless_the_agent_changes_them(db):
    record, _ = run(db, READ, CLAIM, revise(BOTH), DONE)
    assert record.draft[0].evidence_ids == ["S1-2"]
    assert record.checks[0].uncited == ["S2-1"]  # support the agent didn't cite is reported


@pytest.mark.parametrize("again", ["revise_sentence", "save_draft"])
def test_relabelling_a_claim_does_not_avoid_its_check(db, again):
    claim = call("save_draft", sentences=[sentence("The food was great.", ids=["S1-2"])])
    if again == "save_draft":
        relabel = call("save_draft", sentences=[sentence("The food was great.", "opinion", [])])
    else:
        relabel = revise("The food was really great.", kind="opinion")
    record, _ = run(db, READ, claim, relabel, DONE)
    assert record.stop_reason == "completed_with_flags"
    assert record.checks[0].status == "unsupported"


def test_removing_a_sentence_keeps_the_other_numbers(db):
    texts = [sentence("The meetup had 120 attendees.", ids=["S1-2"])]
    texts.append(sentence("It was in the library.", ids=["S1-1"]))
    two = call("save_draft", sentences=texts)
    record, _ = run(db, READ, two, revise(action="remove"), revise("X.", number=1), DONE)
    assert record.steps[2].result["draft"][0]["number"] == 2
    assert len(record.steps) == 3  # what is left is complete: code ends the run (D-047)
    assert [s.text for s in record.draft] == ["It was in the library."]
    assert record.stop_reason == "completed"


@pytest.mark.parametrize(
    ("bad", "problem"),
    [
        (revise("The report (S1) says 120."), "internal ID"),
        (revise("It was free.", evidence_ids=["S2-2"]), "Not retrieved"),
        (revise("It was free.", evidence_ids=[]), "no evidence"),
        (revise("The meetup had 120 attendees."), "unchanged"),
        (revise(), "new text"),
        (revise("X.", number=7), "no sentence 7"),
    ],
)
def test_refused_revisions_change_nothing(db, bad, problem):
    record, _ = run(db, READ, CLAIM, bad, DONE)
    assert record.steps[2].status == "refused"
    assert problem in record.steps[2].result["error"]
    assert record.draft[0].text == "The meetup had 120 attendees."
    assert db.revisions(1) == []


def test_revision_limits(db):
    tries = [revise(f"Idea number {n}.") for n in ("two", "three", "four")]
    record, _ = run(db, READ, CLAIM, *tries, DONE, max_revisions_per_sentence=2)
    # Once no revision can change the flagged sentence, code ends the run (D-047): the agent
    # never gets to try a third.
    assert [s.status for s in record.steps] == ["ok", "ok", "ok", "ok"]
    assert len(db.revisions(1)) == 2
    assert record.stop_reason == "completed_with_flags"

    record, _ = run(db, READ, CLAIM, *tries, DONE, max_revisions=1)
    assert [s.status for s in record.steps] == ["ok", "ok", "ok"]
    assert len(db.revisions(2)) == 1


def test_asking_again_cannot_change_an_answer(db):
    asked = []

    def counting(text, *rest):
        asked.append(text)
        return judge(text, *rest)

    run(db, READ, CLAIM, revise("Idea."), CLAIM, revise(BOTH), DONE, judge=counting)
    assert len(asked) == len(set(asked)) == 3  # also nothing is judged twice at the end


def test_a_judge_that_fails_during_the_run_is_asked_again_at_the_end(db):
    answers = iter([ModelError("down"), ModelError("down")])

    def flaky(*args):
        if error := next(answers, None):
            raise error
        return judge(*args)

    record, _ = run(db, READ, CLAIM, DONE, judge=flaky)
    assert record.steps[1].result["draft"][0]["status"] == "not checked yet"
    assert (record.verification, record.checks[0].status) == ("complete", "conflicting")


def test_two_sentences_never_share_one_check(db):
    both = sentence("It was in the library. The food was free.", ids=["S1-1"])
    record, _ = run(db, READ, call("save_draft", sentences=[both]), DONE)
    assert [c.status for c in record.checks] == ["supported", "unsupported"]
    record, _ = run(db, READ, CLAIM, revise("It was in the library. It was free."), DONE)
    assert "one sentence" in record.steps[2].result["error"]


def test_a_list_sent_as_text_is_decoded_and_still_checked(db):
    def as_text(ids, extra="}"):
        return call("save_draft", sentences=json.dumps([sentence(BOTH, ids=ids)]) + extra)

    record, _ = run(db, READ, as_text(["S1-2"]), DONE)
    assert record.draft[0].text == BOTH
    record, _ = run(db, READ, as_text(["S2-2"]), as_text(["S1-2"], "; more"), CLAIM, DONE)
    assert [s.status for s in record.steps] == ["ok", "refused", "invalid", "ok", "ok"]


@pytest.mark.parametrize("again", ["revise_sentence", "save_draft"])
def test_citing_other_passages_does_not_clear_a_conflict(db, again):
    """Seen in a live run: the second time, the model didn't mention the contradiction."""
    calls = []

    def forgetful(text, *rest):
        calls.append(text)
        answer = judge(text, *rest)
        return (
            answer
            if len(calls) == 1
            else answer.model_copy(update={"contradicts": [], "verdict": "fully_stated"})
        )

    same = "The meetup had 120 attendees."
    if again == "save_draft":
        recite = call("save_draft", sentences=[sentence(same, ids=["S1-1", "S1-2"])])
    else:
        recite = revise(same, evidence_ids=["S1-1", "S1-2"])
    record, _ = run(db, READ, CLAIM, recite, DONE, judge=forgetful)
    assert len(calls) == 2
    assert record.checks[0].status == "conflicting"
    assert record.stop_reason == "completed_with_flags"


def test_a_passage_that_did_not_support_a_text_cannot_start_to(db):
    calls = []

    def changing(text, passages, timeout_s):
        calls.append(text)
        found = [Finding(id=p.id, quote=p.text) for p in passages] if len(calls) > 1 else []
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=[],
            supports=found,
            verdict="fully_stated",
        )

    claim = call("save_draft", sentences=[sentence("The meetup was free.", ids=["S1-2"])])
    recite = revise("The meetup was free.", evidence_ids=["S1-1", "S1-2"])
    record, _ = run(db, READ, claim, recite, DONE, judge=changing)
    assert len(calls) == 2
    assert record.checks[0].status == "unsupported"


def test_a_new_wording_is_compared_with_what_contradicted_the_old_one(db):
    shown = []

    def watching(text, passages, timeout_s):
        shown.append({p.id for p in passages})
        return judge(text, passages, timeout_s)

    run(db, READ, CLAIM, revise("Zebra."), DONE, judge=watching)
    assert "S2-1" in shown[1]
