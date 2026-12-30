"""Finishing is a state that code controls, and a first-person run needs the author's own
sources (D-047; R4 and R6 of the v1 manual test)."""

from groundwork.agent.runner import run_agent
from groundwork.config import Limits
from groundwork.evidence import EvidenceStore
from groundwork.verify import Verifier
from test_agent import DONE, SAVE, SEARCH, TEXT, Scripted, call, sentence
from test_verify import judge

NOTHING = call("search_evidence", query="nothing at all")


def store(ownership="mine"):
    s = EvidenceStore()
    s.add_text("Notes", TEXT, ownership)
    return s


def run(s, *replies, objective="Write about the migration.", **limits):
    model = Scripted(*replies)
    verifier = Verifier(s, judge(["S1-1"]))
    record = run_agent(objective, s, model, Limits(**limits), verifier=verifier)
    return record, model


def test_a_complete_draft_ends_the_run_without_the_agents_finish():
    record, model = run(store(), SEARCH, SAVE, DONE)
    assert [s.tool for s in record.steps] == ["search_evidence", "save_draft"]
    assert record.stop_reason == "completed"
    assert record.summary.startswith("Finished by code")
    assert len(model.seen) == 2


def test_a_flag_that_can_still_be_revised_keeps_the_run_open():
    s = store()
    flagged = call("save_draft", sentences=[sentence("It took nine weeks.")])
    model = Scripted(SEARCH, flagged, DONE)
    verifier = Verifier(s, judge())  # supports nothing
    record = run_agent("Objective", s, model, Limits(), verifier=verifier)
    assert [st.tool for st in record.steps] == ["search_evidence", "save_draft", "finish"]


def test_a_limit_after_a_complete_draft_is_still_completed():
    # R4: the draft was done, then repeated impossible actions hit the limit.
    s = store()
    flagged = call("save_draft", sentences=[sentence("It took nine weeks.")])
    impossible = call("read_source", source_id="S9")
    model = Scripted(SEARCH, flagged, impossible)
    record = run_agent("Objective", s, model, Limits(), verifier=Verifier(s, judge()))
    assert record.limit_hit == "invalid_actions"
    assert record.stop_reason == "completed"  # the outcome adds "with flags" after checking
    assert "invalid actions limit" in record.summary


def test_a_limit_before_any_draft_stays_a_limit():
    record, _ = run(store(), NOTHING, NOTHING, max_steps=1)
    assert (record.stop_reason, record.limit_hit) == ("limit_reached", "steps")


def test_a_first_person_run_without_the_authors_sources_is_refused():
    # R6: only the coordinator's report, and the objective asks for "my experience".
    record, model = run(store("someone_else"), SEARCH, objective="A post about my migration.")
    assert record.stop_reason == "insufficient_evidence"
    assert "none of the selected sources is marked as yours" in record.open_issues[0]
    assert (record.steps, model.seen) == ([], [])


def test_whether_the_authors_sources_say_enough_stays_the_agents_decision():
    record, model = run(store(), SEARCH, DONE, objective="Write about my holiday in Lisbon.")
    assert record.steps and model.seen


def test_first_person_with_own_sources_and_third_person_with_others_run():
    record, _ = run(store(), SEARCH, SAVE, objective="Write about the migration I led.")
    assert record.stop_reason == "completed"
    record, _ = run(store("someone_else"), SEARCH, SAVE, objective="Write about the migration.")
    assert record.stop_reason == "completed"
