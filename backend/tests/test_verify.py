"""Verification rules, and runs that are verified and stored. The judge is scripted."""

import json

import httpx
import pytest

from groundwork.agent.records import RunRecord, Sentence
from groundwork.config import Limits, ModelSettings
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.llm import ModelError, OllamaModel
from groundwork.service import run_task
from groundwork.textcheck import is_first_person, numbers, quotations
from groundwork.verify import Finding, Judgement, ModelJudge, Verifier, find_passages
from test_agent import DONE, SAVE, SEARCH, Scripted, call, sentence

REPORT = "The meetup took place in the library. The meetup had 120 attendees. I loved the talks."
VENUE = "Door staff counted 85 attendees at the meetup. We cleaned the hall for 3 hours."


@pytest.fixture
def store():
    s = EvidenceStore()
    s.add_text("Report", REPORT, "mine")  # S1
    s.add_text("Venue", VENUE, "someone_else")  # S2
    return s


def judge(supports=(), contradicts=(), claim_type="fact", verdict="fully_stated"):
    """A judge that quotes whole passages unless given (id, quote) pairs."""

    def answer(text, passages, timeout_s):
        by_id = {p.id: p.text for p in passages}

        def findings(items):
            pairs = [i if isinstance(i, tuple) else (i, by_id.get(i, "")) for i in items]
            return [Finding(id=i, quote=q) for i, q in pairs]

        return Judgement(
            claim_type=claim_type,
            supports=findings(supports),
            contradicts=findings(contradicts),
            verdict=verdict,
            reason="",
        )

    return answer


def check(store, text, answer, kind="fact", cites=("S1-2",), retrieved=None):
    retrieved = store.units if retrieved is None else retrieved
    draft = Sentence(text=text, kind=kind, evidence_ids=list(cites))
    return Verifier(store, answer).check(draft, retrieved, 10)


# --- retrieval is independent of the agent


def test_every_source_is_searched_whatever_the_agent_cited(store):
    ids = [p.id for p in find_passages("The meetup had 120 attendees.", ["S1-2"], store)]
    assert ids[0] == "S1-2"
    assert "S2-1" in ids


def test_a_long_source_cannot_hide_a_short_one():
    s = EvidenceStore()
    s.add_text("Long", " ".join(f"The meetup had {n} attendees." for n in range(200, 260)), "mine")
    s.add_text("Short", "Door staff counted 85 attendees at the busy autumn meetup.", "mine")
    assert "S2-1" in [p.id for p in find_passages("The meetup had 200 attendees.", ["S1-1"], s)]


# --- conflicting evidence


def test_conflicting_sources_are_surfaced(store):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"], ["S2-1"]))
    assert result.status == "conflicting"
    assert result.flagged
    assert [q.evidence_id for q in result.conflicting] == ["S2-1"]


def test_contradicted(store):
    result = check(store, "The meetup had 99 attendees.", judge([], ["S1-2", "S2-1"]))
    assert result.status == "contradicted"


def test_a_passage_on_both_sides_counts_against(store):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"], ["S1-2"]))
    assert result.status == "contradicted"


# --- missing and invalid citations


def test_supported_with_exact_evidence(store):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"]))
    assert (result.status, result.uncited) == ("supported", [])
    assert result.supporting[0].quote == "The meetup had 120 attendees."


def test_a_missing_citation_is_replaced_by_evidence_found_again(store):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"]), cites=())
    assert (result.status, result.uncited) == ("supported", ["S1-2"])


def test_a_factual_sentence_without_evidence_is_flagged(store):
    assert check(store, "The food was free.", judge(), cites=()).status == "unsupported"


@pytest.mark.parametrize("bad", ["S1-99", "S7-1", "nonsense"])
def test_a_reference_to_a_missing_passage_is_flagged(store, bad):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"]), cites=("S1-2", bad))
    assert result.status == "unsupported"
    assert bad in result.reasons[0]


def test_a_reference_the_agent_never_retrieved_is_flagged(store):
    result = check(store, "The meetup had 120 attendees.", judge(["S1-2"]), retrieved={"S1-1"})
    assert result.status == "unsupported"


# --- the model's answer is checked in code


@pytest.mark.parametrize(
    "finding",
    [
        ("S1-2", "The meetup had 121 attendees"),  # changed words
        ("S1-2", "Door staff counted 85 attendees"),  # from another passage
        ("S5-1", "The meetup had 120 attendees"),  # no such passage
        ("S1-2", "120"),  # proves nothing
        ("S1-2", ""),
    ],
)
def test_invented_quotes_do_not_count(store, finding):
    result = check(store, "The meetup had 120 attendees.", judge([finding]))
    assert (result.status, result.supporting) == ("unsupported", [])


def test_numbers_must_be_in_the_evidence(store):
    result = check(store, "The meetup had 125 attendees.", judge(["S1-2"]))
    assert result.status == "contradicted"  # the passage counts the same thing differently
    result = check(store, "The meetup had 120 attendees and 9 talks.", judge(["S1-2"]))
    assert result.status == "unsupported"
    assert "9" in result.reasons[0]


def test_direct_quotes_must_be_in_the_evidence(store):
    said = 'The report says "the meetup had 120 attendees".'
    assert check(store, said, judge(["S1-2"])).status == "supported"
    changed = 'The report says "the best meetup so far".'
    assert check(store, changed, judge(["S1-2"])).status == "unsupported"


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ({"verdict": "goes_beyond"}, "unsupported"),
        ({"verdict": "not_mentioned"}, "unsupported"),
        ({"verdict": "contradicted"}, "contradicted"),
        ({"verdict": "sources_disagree"}, "conflicting"),
        ({}, "supported"),
    ],
)
def test_support_needs_an_answer_without_reservations(store, answer, status):
    """The passage is listed as support every time. Only the rest of the answer differs."""
    text = "The meetup had 120 attendees."
    assert check(store, text, judge(["S1-2"], **answer)).status == status


def test_a_reservation_about_a_personal_claim_needs_the_author(store):
    result = check(store, "I loved every talk.", judge(["S1-3"], verdict="goes_beyond"))
    assert result.status == "needs_confirmation"


# --- first-person claims


@pytest.mark.parametrize("kind", ["fact", "opinion", "other", "experience"])
def test_the_agents_label_never_exempts_a_first_person_claim(store, kind):
    for claim_type in ("fact", "opinion", "other"):
        result = check(
            store, "I spoke at the meetup.", judge(claim_type=claim_type), kind=kind, cites=()
        )
        assert result.status == "needs_confirmation"


def test_first_person_claims_need_the_authors_own_source(store):
    ours = "We cleaned the hall for 3 hours."
    assert check(store, ours, judge(["S2-2"]), cites=("S2-2",)).status == "needs_confirmation"
    own = "I loved the talks."
    assert check(store, own, judge(["S1-3"]), cites=("S1-3",)).status == "supported"


def test_a_personal_claim_without_the_word_i_is_caught(store):
    hidden = "Spent 3 hours cleaning the hall."
    result = check(store, hidden, judge(["S2-2"], claim_type="experience"), cites=("S2-2",))
    assert result.status == "needs_confirmation"


def test_the_judges_label_alone_does_not_make_a_claim_personal(store):
    plain = "The hall was cleaned for 3 hours."
    result = check(store, plain, judge(["S2-2"], claim_type="experience"), cites=("S2-2",))
    assert result.status == "supported"


def test_an_ai_image_description_is_not_enough(store):
    store.units["S1-1"].kind = "ai_description"
    result = check(store, "The meetup was in the library.", judge(["S1-1"]), cites=("S1-1",))
    assert result.status == "needs_confirmation"


# --- what isn't checked


def test_opinions_are_skipped_only_when_everyone_agrees(store):
    opinion = judge(claim_type="opinion")
    assert check(store, "Meetups are worth it.", opinion, "opinion", ()).status == "not_checked"
    assert check(store, "Meetups are worth it.", opinion, "fact", ()).status == "unsupported"
    assert check(store, "Meetups are worth it.", judge(), "opinion", ()).status == "unsupported"
    assert check(store, "Meetups doubled 4 times.", opinion, "opinion", ()).flagged


# --- text checks


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("1,200 people", {"1200"}),
        ("1.2k or 3 million", {"1200", "3000000"}),
        ("two hundred and fifty", {"250"}),
        ("twenty-one, then thirty four", {"21", "34"}),
        ("three thousand two hundred", {"3200"}),
        ("four five", {"4", "5"}),
        ("one of them", set()),
        ("41% by 2024.", {"41", "2024"}),
        ("often, someone, tension", set()),
        ("It broke twice.", {"2"}),
    ],
)
def test_numbers(content, expected):
    assert numbers(content) == expected


def test_first_person_and_quotations():
    assert all(map(is_first_person, ["I'm in", "My client", "It helped us.", "We’re done"]))
    assert not any(map(is_first_person, ["The US market", "It is in", "Someone won"]))
    assert quotations("He said “this is it” and 'no'.") == ["this is it"]


# --- whole runs


def test_a_verified_run_is_stored_and_survives_a_restart(tmp_path):
    db = Database(tmp_path)
    db.add_text("Report", REPORT, "mine")
    db.add_text("Venue", VENUE, "someone_else")
    text = "The meetup had 120 attendees."
    save = call("save_draft", sentences=[sentence(text, ids=["S1-2"])])
    look = call("search_evidence", query="meetup attendees", source_id="S1")
    run_id = run_task(
        db, "Objective", ["S1", "S2"], Scripted(look, save, DONE), judge(["S1-2"], ["S2-1"])
    )
    db.close()
    db = Database(tmp_path)
    run = db.run(run_id)
    db.close()
    assert run.stop_reason == "completed_with_flags"
    assert run.verification == "complete"
    assert [s.tool for s in run.steps] == ["search_evidence", "save_draft", "finish"]
    assert run.steps[0].arguments == {"query": "meetup attendees", "source_id": "S1"}
    assert (run.draft[0].text, run.draft[0].evidence_ids) == (text, ["S1-2"])
    assert run.checks[0].status == "conflicting"
    assert run.checks[0].conflicting[0].evidence_id == "S2-1"
    assert "S2-1" in run.steps[1].evidence_ids  # found by verification and shown to the agent


@pytest.fixture
def notes():
    db = Database()
    db.add_text("Notes", "The migration took fourteen weeks.", "mine")
    return db


def test_final_verification_is_never_skipped(notes):
    finished = run_task(notes, "O", ["S1"], Scripted(SEARCH, SAVE, DONE), judge(["S1-1"]))
    assert (notes.run(finished).stop_reason, len(notes.run(finished).checks)) == ("completed", 1)
    cut_off = run_task(
        notes, "O", ["S1"], Scripted(SEARCH, SAVE), judge(), limits=Limits(max_steps=2)
    )
    assert notes.run(cut_off).stop_reason == "limit_reached"
    assert notes.run(cut_off).checks[0].status == "unsupported"


def test_a_failing_judge_never_means_supported(notes):
    def broken(*_):
        raise ModelError("down")

    run = notes.run(run_task(notes, "O", ["S1"], Scripted(SEARCH, SAVE, DONE), broken))
    assert (run.stop_reason, run.verification) == ("completed_with_flags", "incomplete")
    assert run.checks[0].status == "unsupported"


def test_steps_are_stored_while_running_and_a_crash_is_visible(notes):
    class Crash(Scripted):
        def chat(self, *args):
            if len(self.seen) == 1:
                raise RuntimeError("bug")
            return super().chat(*args)

    with pytest.raises(RuntimeError):
        run_task(notes, "O", ["S1"], Crash(SEARCH), judge())
    run = notes.run(1)
    assert (run.stop_reason, run.error, len(run.steps)) == ("failed", "RuntimeError: bug", 1)


def test_unfinished_runs_are_marked_failed_at_start_up(notes):
    run_id = notes.start_run(RunRecord(objective="O", source_ids=["S1"], limits=Limits()))
    assert notes.fail_unfinished_runs() == 1
    assert notes.run(run_id).stop_reason == "failed"
    assert notes.fail_unfinished_runs() == 0


def test_the_model_judge_asks_for_the_required_format(store):
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        answer = {"reason": "None", "claim_type": "fact", "contradicts": [], "supports": []}
        answer["verdict"] = "not_mentioned"
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    ask = ModelJudge(OllamaModel(ModelSettings(), transport=httpx.MockTransport(handler)))
    assert ask("A claim.", list(store.units.values()), 5).claim_type == "fact"
    assert sent["format"]["required"] == [
        "reason",  # first, so that the verdict follows from it
        "claim_type",
        "contradicts",
        "supports",
        "verdict",
    ]
    assert "$ref" not in json.dumps(sent["format"])
    assert "tools" not in sent
    assert "ownership" not in sent["messages"][1]["content"]


def test_an_answer_in_the_wrong_format_is_an_error():
    reply = httpx.Response(200, json={"message": {"content": "{}"}})
    model = OllamaModel(ModelSettings(), transport=httpx.MockTransport(lambda r: reply))
    with pytest.raises(ModelError):
        model.ask_json([], Judgement, 5)
