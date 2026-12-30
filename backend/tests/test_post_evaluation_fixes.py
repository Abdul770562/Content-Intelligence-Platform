"""Post-evaluation fixes for v0.1 (D-043): quotes are matched without Markdown marks, the model's
raw answers are kept with the private check record, the agent can finish with flags once nothing
more can be repaired, and a draft still too short after its revisions is lengthened once. The
agent, the writer and the judge are scripted, and the model runtime is a mock; no model runs."""

import json

import httpx
import pytest

from groundwork.agent.records import Sentence, SentenceCheck
from groundwork.agent.runner import run_agent
from groundwork.config import Limits, ModelSettings, WordLimits
from groundwork.db import _check_row
from groundwork.evidence import EvidenceStore
from groundwork.llm import ModelError, OllamaModel, recording_answers
from groundwork.textcheck import comparable, normalise, without_markup
from groundwork.verify import Finding, Judgement, ModelJudge, Verifier, _real_quotes, verify_run
from groundwork.writer import Addition, Additions, Writer
from test_agent import DONE, Scripted, call
from test_length_control import COMMUTE, FORM, LEFT, READ, READ_DOOR, RECORDS, judge, post
from test_writer import Composer

# --- 1. quote matching without Markdown marks


@pytest.mark.parametrize(
    ("quote", "passage"),
    [
        ("Guides highlight the 18th-century forge", "Guides highlight the **18th-century** forge"),
        ("free value taster sessions", "free *value* taster sessions"),
        ("both kinds of emphasis here", "***both*** kinds of _emphasis here_"),
        ("call extract_minimum_wages() first", "call `extract_minimum_wages()` first"),
        ("Opening times and prices", "## Opening times and prices"),
        ("Guides highlight the **18th-century** forge", "Guides highlight the 18th-century forge"),
        ("historic quarter**—especially at dusk", "**historic quarter**—especially at dusk"),
        ("The pond is 1.8 metres deep.", "The pond is 1.8 metres deep."),
    ],
)
def test_a_quote_matches_whatever_marks_either_side_has(quote, passage):
    unit = EvidenceStore()
    unit.add_text("Notes", passage, "mine")
    [shown] = unit.units.values()
    assert _real_quotes([Finding(id=shown.id, quote=quote)], {shown.id: shown})


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("extract_minimum_wages", "extract_minimum_wages"),
        ("__init__ runs first", "__init__ runs first"),
        ("5 * 3 = 15", "5 * 3 = 15"),
        ("a footnote* below", "a footnote* below"),
        ("#hashtag and C# stay", "#hashtag and C# stay"),
        ("a*b*c", "a*b*c"),
        ("Q&A: (yes) - no; 50% [1]", "Q&A: (yes) - no; 50% [1]"),
    ],
)
def test_identifiers_and_punctuation_keep_their_characters(text, kept):
    assert without_markup(text) == kept


@pytest.mark.parametrize(
    ("quote", "passage"),
    [
        ("Guides highlight the 19th-century forge", "Guides highlight the **18th-century** forge"),
        ("extractminimumwages", "extract_minimum_wages is called"),
        ("the pond is 18 metres deep", "The pond is **1.8** metres deep."),
        ("free value taster", "free *values* taster sessions"),
    ],
)
def test_a_different_quote_is_still_rejected(quote, passage):
    unit = EvidenceStore()
    unit.add_text("Notes", passage, "mine")
    [shown] = unit.units.values()
    assert not _real_quotes([Finding(id=shown.id, quote=quote)], {shown.id: shown})


def test_plain_text_is_compared_as_before():
    for text in ("The ‘Taster’ session ran in April.", "Plain  text,\nnew line"):
        assert comparable(text) == normalise(text)


def test_stored_and_shown_text_keep_their_marks():
    store = EvidenceStore()
    store.add_text("Notes", "Guides highlight the **18th-century** forge.", "mine")
    [unit] = store.units.values()
    assert unit.text == "Guides highlight the **18th-century** forge."


# The synthetic Markdown fixture: a passage with bold, as Phase 5's generated files had, and a judge
# that quotes it without the asterisks, as Qwen often does. Not benchmark data.
FIXTURE = "The club's **'Taster Session' workshops** ran through April, drawing 120 beginners."
STATEMENT = "The club's 'Taster Session' workshops ran through April, drawing 120 beginners."


def plain_quoting_judge(text, passages, timeout_s):
    return Judgement(
        reason="The passage says this.",
        claim_type="fact",
        contradicts=[],
        supports=[Finding(id=p.id, quote=p.text.replace("**", "")) for p in passages],
        verdict="fully_stated",
    )


def test_the_markdown_fixture_is_supported():
    store = EvidenceStore()
    store.add_text("Rowing club", FIXTURE, "someone_else")
    [unit] = store.units.values()
    # The original mechanism: the quote isn't in the passage as `normalise` compared them.
    assert normalise(STATEMENT) not in normalise(unit.text)
    check = Verifier(store, plain_quoting_judge).check(
        Sentence(text=STATEMENT, kind="fact", evidence_ids=[]), store.units, 60
    )
    assert check.status == "supported" and [q.evidence_id for q in check.supporting] == [unit.id]


# --- 1b. the model's raw answers


JUDGED = {
    "reason": "The passage says the walk starts at nine.",
    "claim_type": "fact",
    "contradicts": [],
    "supports": [{"id": "S1-1", "quote": "The walk starts at nine."}],
    "verdict": "fully_stated",
}


def runtime(*contents):
    """An Ollama mock that answers each request with the next content, the last one repeated."""
    left = list(contents)

    def handler(request):
        content = left.pop(0) if len(left) > 1 else left[0]
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    return OllamaModel(ModelSettings(), transport=httpx.MockTransport(handler))


def test_raw_answers_are_recorded_as_given():
    raw = json.dumps(JUDGED, indent=2)  # spacing that parsing throws away
    model = runtime(raw)
    with recording_answers() as answers:
        parsed = model.ask_json([{"role": "user", "content": "Q"}], Judgement, 10)
    assert answers == [{"kind": "Judgement", "content": raw, "valid": True}]
    assert parsed.verdict == "fully_stated" and answers[0]["content"] != parsed.model_dump_json()


@pytest.mark.parametrize("content", ['{"verdict": "maybe"', "", "not json"])
def test_a_malformed_or_missing_answer_is_recorded_and_still_fails(content):
    model = runtime(content)
    with recording_answers() as answers, pytest.raises(ModelError):
        model.ask_json([{"role": "user", "content": "Q"}], Judgement, 10)
    assert answers == [{"kind": "Judgement", "content": content, "valid": False}]


def test_nothing_is_recorded_outside_a_check():
    model = runtime(json.dumps(JUDGED))
    model.ask_json([{"role": "user", "content": "Q"}], Judgement, 10)
    with recording_answers() as answers:
        pass
    assert answers == []


def checked_with_raw_answers():
    store = EvidenceStore()
    store.add_text("Notes", "The walk starts at nine.", "mine")
    judge = ModelJudge(runtime(json.dumps(JUDGED)))
    judge.follow_up = None  # only the judge's own answer
    sentence = Sentence(text="The walk starts at nine.", kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 60)


def test_a_check_keeps_its_raw_answers_privately():
    check = checked_with_raw_answers()
    assert check.status == "supported"
    assert [a["kind"] for a in check._answers] == ["Judgement"]
    assert json.loads(check._answers[0]["content"]) == JUDGED
    # Not in a dump of the check: not in API responses, tool results or revision records.
    dumped = check.model_dump(mode="json")
    assert "answers" not in json.dumps(dumped) and "_answers" not in dumped


def test_the_raw_answers_are_stored_with_the_check_record_only():
    check = checked_with_raw_answers()
    row = _check_row(check_text := "The walk starts at nine.", check)
    assert row.sentence_text == check_text
    assert json.loads(row.result["judge_answers"][0]["content"]) == JUDGED
    read_back = SentenceCheck(**row.result)  # how the database gives a check back
    assert read_back.status == "supported" and read_back._answers == []
    assert "judge_answers" not in read_back.model_dump(mode="json")


def test_a_check_without_model_answers_stores_none():
    row = _check_row("x", SentenceCheck(status="supported"))
    assert "judge_answers" not in row.result


# --- 2. finishing when nothing more can be repaired


INVENTED = "Eleven colleagues left between March and May for better pay elsewhere."
WRITE = call("write_draft", idea="Turnover", evidence_ids=["S1-1", "S1-2", "S1-3"], words=20)
FLAGGED = post((INVENTED, ["S1-1"]), (COMMUTE, ["S1-2"]))
FINE = post((LEFT, ["S1-1"]), (COMMUTE, ["S1-2"]))


class Offered(Scripted):
    """Scripted, keeping the tools that were offered at each step."""

    def __init__(self, *replies):
        super().__init__(*replies)
        self.offered = []

    def chat(self, messages, tools, timeout_s):
        self.offered.append({t["function"]["name"]: t["function"] for t in tools})
        return super().chat(messages, tools, timeout_s)


@pytest.fixture
def notes():
    s = EvidenceStore()
    s.add_text("Notes", " ".join([LEFT, COMMUTE, FORM, RECORDS]), "mine")
    s.add_text("Door", "Door staff counted 85 attendees at the meetup.", "mine")
    return s


def run(store, answers, *replies, limits=None, words=None, objective="Go"):
    agent, composer = Offered(*replies), Composer(*answers)
    record = run_agent(
        objective,
        store,
        agent,
        limits or Limits(),
        verifier=Verifier(store, judge),
        writer=Writer(composer),
        word_limits=words,
        finish_when_complete=False,  # these tests are about the tools
    )
    verify_run(record, Verifier(store, judge))  # the outcome, as after every run
    return record, agent, composer


def test_a_second_finish_completes_with_the_flags_kept(notes):
    record, _, _ = run(notes, [FLAGGED, post()], READ, WRITE, DONE, DONE)
    first, second = record.steps[2], record.steps[3]
    assert first.tool == "finish" and first.status == "refused"
    error = first.result["error"]
    assert "call finish again" in error and "completed with flags" in error
    assert "for the author to review" in error and "Nothing flagged counts as supported" in error
    assert second.tool == "finish" and second.status == "ok"
    assert record.stop_reason == "completed_with_flags"
    # The flag is still there, with its level, and nothing flagged became supported.
    assert record.checks[0].status == "unsupported" and record.checks[0].warning.level == "warning"
    assert record.checks[1].status == "supported"


def test_without_flags_the_first_finish_ends_the_run(notes):
    record, _, _ = run(notes, [FINE], READ, WRITE, DONE)
    assert [s.status for s in record.steps] == ["ok"] * 3
    assert record.stop_reason == "completed"


def test_after_a_refused_finish_each_draft_result_says_finishing_is_open(notes):
    still = "Eleven colleagues left for better wages elsewhere."  # still unsupported
    revise = call("revise_sentence", number=1, action="replace", text=still)
    record, _, _ = run(notes, [FLAGGED, post()], READ, WRITE, DONE, revise, DONE)
    assert "finish" not in record.steps[1].result  # before the refusal
    assert "flagged sentences go to the author" in record.steps[3].result["finish"]
    assert record.stop_reason == "completed_with_flags"


def test_with_no_repairs_left_finishing_with_flags_is_not_refused(notes):
    record, agent, _ = run(notes, [FLAGGED], READ, WRITE, DONE, limits=Limits(max_repairs=0))
    assert [s.status for s in record.steps] == ["ok"] * 3
    assert record.stop_reason == "completed_with_flags"
    assert "repair_draft" not in agent.offered[-1]


def test_a_used_up_revision_cap_leaves_only_removal(notes):
    limits = Limits(max_revisions_per_sentence=0, max_repairs=0)
    _, agent, _ = run(notes, [FLAGGED], READ, WRITE, DONE, limits=limits)
    revise = agent.offered[-1]["revise_sentence"]
    assert revise["parameters"]["properties"]["action"]["enum"] == ["remove"]
    assert "No sentence can be replaced" in revise["description"]
    assert "write_draft" in agent.offered[-1]  # other tools are unaffected


def test_a_used_up_tool_is_not_offered_again(notes):
    limits = Limits(max_draft_saves=1, max_revisions=0, max_repairs=0)
    record, agent, _ = run(notes, [FINE], READ, WRITE, DONE, limits=limits)
    after = agent.offered[-1]
    assert "write_draft" not in after and "revise_sentence" not in after
    assert "repair_draft" not in after and "finish" in after
    assert record.stop_reason == "completed"


def test_with_no_flag_and_no_replacement_revising_is_not_offered(notes):
    limits = Limits(max_revisions_per_sentence=0)
    _, agent, _ = run(notes, [FINE], READ, WRITE, DONE, limits=limits)
    assert "revise_sentence" not in agent.offered[-1]


def test_no_futile_replacement_is_offered_once_caps_are_used(notes):
    limits = Limits(max_revisions_per_sentence=1, max_repairs=0)
    still = "Eleven colleagues left for better wages elsewhere."
    again = call("revise_sentence", number=1, action="replace", text=still)
    record, agent, _ = run(
        notes, [post((INVENTED, ["S1-1"]))], READ, WRITE, again, DONE, limits=limits
    )
    assert record.steps[2].status == "ok" and record.steps[2].result["draft"][0]["status"] == (
        "unsupported"
    )

    # Before the revision a replacement was offered; after it, only removing the sentence.
    def action(step):
        return agent.offered[step]["revise_sentence"]["parameters"]["properties"]["action"]

    assert "revise_sentence" not in agent.offered[1]  # no draft yet
    assert action(2)["enum"] == ["replace", "remove"] and action(3)["enum"] == ["remove"]
    assert record.stop_reason == "completed_with_flags"


def test_the_author_can_still_edit_a_run_with_flags(start):
    from test_author import PERSONAL, READ, Review, draft_of

    review = Review(start(READ, draft_of(PERSONAL), DONE))
    assert review.run["stop_reason"] == "completed_with_flags"
    draft = review.save({"text": "A new sentence by the author."})
    assert [s["text"] for s in draft["sentences"]] == ["A new sentence by the author."]
    assert "judge_answers" not in json.dumps(draft)


# --- 3. one lengthening when the draft is too short and no revision is left


SHORT_DRAFT = post((LEFT, ["S1-1"]))  # 7 words
NO_REVISIONS = Limits(max_revisions=0)
JUST_BELOW = WordLimits(min_words=8)  # one word short


def additions(*sentences):
    return Additions(
        sentences=[
            Addition(text=t, kind="source", evidence_ids=ids, after=1) for t, ids in sentences
        ]
    )


def asked_to_extend(composer):
    return [m for m in composer.asked if "new sentences, with" in m[1]["content"]]


def test_a_draft_just_below_the_minimum_is_lengthened_once(notes):
    answers = [SHORT_DRAFT, additions((COMMUTE, ["S1-2"]))]
    record, _, composer = run(
        notes, answers, READ, WRITE, DONE, DONE, limits=NO_REVISIONS, words=JUST_BELOW
    )
    assert len(asked_to_extend(composer)) == 1
    lengthened = record.steps[2]
    assert lengthened.tool == "finish" and lengthened.status == "ok"
    assert (
        "Lengthened once from the chosen passages to the author's minimum"
        in (lengthened.result["note"])
    )
    assert [s.text for s in record.draft] == [LEFT, COMMUTE]
    # The added sentence was checked and recorded as a change.
    assert [e["status"] for e in lengthened.result["draft"]] == ["supported", "supported"]
    assert [(r.old_text, r.new_text) for r in lengthened.repairs] == [(None, COMMUTE)]
    assert record.stop_reason == "completed"


def test_a_revision_that_uses_up_the_budget_triggers_the_lengthening(notes):
    revise = call("revise_sentence", number=1, action="replace", text=LEFT.replace(".", " again."))
    answers = [SHORT_DRAFT, additions((COMMUTE, ["S1-2"]))]
    record, _, composer = run(
        notes,
        answers,
        READ,
        WRITE,
        revise,
        DONE,
        limits=Limits(max_revisions=1),
        words=WordLimits(min_words=15),
    )
    assert len(asked_to_extend(composer)) == 1
    assert "Lengthened once" in record.steps[2].result["note"]
    assert record.stop_reason == "completed"


def test_an_unsupported_addition_is_not_taken(notes):
    answers = [SHORT_DRAFT, additions(("Our CEO resigned in a rage over the parking fees.", []))]
    record, _, _ = run(
        notes, answers, READ, WRITE, DONE, DONE, limits=NO_REVISIONS, words=JUST_BELOW
    )
    assert [s.text for s in record.draft] == [LEFT]
    note = record.steps[2].result["error"]  # finishing a short draft is refused once, as before
    assert "words too short" in note
    assert record.stop_reason == "incomplete"  # never called finished


@pytest.mark.parametrize(
    "restated",
    [
        "Colleagues left between March and May.",  # the figure eleven is gone
        "Eleven colleagues left in the spring.",  # "between March and May" is gone
    ],
)
def test_an_addition_that_restates_a_sentence_without_its_details_changes_nothing(notes, restated):
    answers = [SHORT_DRAFT, additions((restated, ["S1-1"]))]
    record, _, _ = run(
        notes, answers, READ, WRITE, DONE, DONE, limits=NO_REVISIONS, words=JUST_BELOW
    )
    # The original sentence, with its figure and its limits, stays as it was, and nothing that
    # restates it without them is added.
    assert [s.text for s in record.draft] == [LEFT]
    assert "found nothing that passes the check" in record.steps[2].result["error"]
    assert record.stop_reason == "incomplete"


def test_a_lengthening_that_would_lose_a_qualifier_is_undone(notes, monkeypatch):
    """The guard shared with shortening: if the longer draft loses what a sentence limits, the
    old draft stays. Additions never edit a sentence, so the loss is forced here."""
    from groundwork.agent import tools

    def lossy(self, missing):
        self.repaired.append(tools.Revision(sentence_number=2, old_text=None, new_text=FORM))
        self._sentences = {1: Sentence(text="Colleagues left.", kind="fact", evidence_ids=[])}

    monkeypatch.setattr(tools.Toolbox, "_extend", lossy)
    draft = post((COMMUTE, ["S1-2"]))  # "most" limits the claim
    record, _, _ = run(
        notes,
        [draft],
        READ,
        WRITE,
        DONE,
        DONE,
        limits=NO_REVISIONS,
        words=WordLimits(min_words=12),
    )
    assert record.draft[0].text == COMMUTE
    assert "would have dropped the qualifying word 'most'" in record.steps[2].result["error"]


def test_a_disagreement_survives_the_lengthening(notes):
    draft = post((LEFT, ["S1-1"]), (RECORDS, ["S1-4"]))
    answers = [draft, additions((FORM, ["S1-3"]))]
    write = call("write_draft", idea="Turnover", evidence_ids=["S1-1", "S1-4", "S1-3"], words=20)
    record, _, _ = run(
        notes,
        answers,
        READ,
        READ_DOOR,
        write,
        DONE,
        DONE,
        limits=NO_REVISIONS,
        words=WordLimits(min_words=20),
    )
    assert [s.text for s in record.draft] == [LEFT, FORM, RECORDS]
    assert [c.status for c in record.checks] == ["supported", "supported", "conflicting"]


def test_a_failed_writer_call_keeps_the_draft(notes):
    answers = [SHORT_DRAFT, ModelError("down")]

    class Failing(Composer):
        def ask_json(self, messages, schema, timeout_s, max_tokens, temperature):
            if schema is Additions and "new sentences, with" in messages[1]["content"]:
                raise ModelError("down")
            return super().ask_json(messages, schema, timeout_s, max_tokens, temperature)

    composer = Failing(*answers[:1])
    record = run_agent(
        "Go",
        notes,
        Scripted(READ, WRITE, DONE, DONE),
        NO_REVISIONS,
        verifier=Verifier(notes, judge),
        writer=Writer(composer),
        word_limits=JUST_BELOW,
    )
    verify_run(record, Verifier(notes, judge))
    assert [s.text for s in record.draft] == [LEFT]
    assert record.stop_reason == "incomplete"


def test_the_lengthening_is_tried_once_per_draft(notes):
    answers = [SHORT_DRAFT, additions(("Our CEO resigned in a rage over the parking fees.", []))]
    record, _, composer = run(
        notes, answers, READ, WRITE, DONE, DONE, DONE, limits=NO_REVISIONS, words=JUST_BELOW
    )
    assert len(asked_to_extend(composer)) == 1
    assert record.stop_reason == "incomplete"


def test_a_lengthening_over_the_maximum_is_undone_and_never_shortened(notes):
    long_one = FORM  # supported, but 8 more words than the 12 allowed
    answers = [SHORT_DRAFT, additions((long_one, ["S1-3"]))]
    record, _, composer = run(
        notes,
        answers,
        READ,
        WRITE,
        DONE,
        DONE,
        limits=NO_REVISIONS,
        words=WordLimits(min_words=9, max_words=12),
    )
    assert [s.text for s in record.draft] == [LEFT]
    assert "would have still been too long" in record.steps[2].result["error"]
    assert not [m for m in composer.asked if "Length allowed:" in m[1]["content"]]


def test_with_revisions_left_there_is_no_automatic_lengthening(notes):
    answers = [SHORT_DRAFT, additions((COMMUTE, ["S1-2"]))]
    record, _, composer = run(notes, answers, READ, WRITE, DONE, DONE, words=JUST_BELOW)
    assert not asked_to_extend(composer)
    assert record.stop_reason == "incomplete"


def test_a_new_draft_may_be_lengthened_again(notes):
    again = call("write_draft", idea="Leaving", evidence_ids=["S1-1", "S1-2"], words=20)
    answers = [
        SHORT_DRAFT,
        additions(("Our CEO resigned in a rage over the parking fees.", [])),
        SHORT_DRAFT,
        additions((COMMUTE, ["S1-2"])),
    ]
    record, _, composer = run(
        notes,
        answers,
        READ,
        WRITE,
        DONE,
        again,
        DONE,
        DONE,
        limits=NO_REVISIONS,
        words=JUST_BELOW,
    )
    assert len(asked_to_extend(composer)) == 2
    assert [s.text for s in record.draft] == [LEFT, COMMUTE]
    assert record.stop_reason == "completed"
