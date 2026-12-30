"""D-041: one corrective retry after an invalid reply, and at most two failed automatic repairs
of a sentence. The agent, the writer and the judge are scripted; no model runs."""

import json

import httpx
import pytest

from groundwork.agent.runner import run_agent
from groundwork.agent.tools import MAX_FAILED_REPAIRS, Toolbox
from groundwork.config import Limits, ModelSettings
from groundwork.db import Database, DraftEdit
from groundwork.evidence import EvidenceStore
from groundwork.llm import ModelReply, OllamaModel, UnreadableReply
from groundwork.service import check_edits, run_task
from groundwork.verify import Verifier
from groundwork.writer import Fixes, Writer
from test_agent import DONE, SAVE, SEARCH, TEXT, Scripted, call
from test_writer import (
    BUILT,
    DIARY,
    FAILED,
    INVENTED,
    READ,
    REPAIR,
    WRITE,
    Composer,
    fix,
    judge,
    post,
)

NOTHING = ModelReply(content="I should read the notes first.")
UNKNOWN = call("delete_source", source_id="S1")
BAD_ARGS = call("search_evidence", query="x", path="/etc")


class Choosing(Scripted):
    """Also answers the corrective retry, from its own script."""

    def __init__(self, *replies, choices=()):
        super().__init__(*replies)
        self.choices = list(choices)
        self.chosen = 0

    def choose(self, messages, tools, timeout_s):
        self.chosen += 1
        self.seen.append(messages)
        reply = self.choices.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def notes():
    s = EvidenceStore()
    s.add_text("Notes", TEXT, "mine")
    return s


def agent(store, model, **limits):
    return run_agent("Objective", store, model, Limits(**limits))


# --- the corrective retry


def test_a_reply_without_a_tool_call_gets_exactly_one_corrective_retry(notes):
    model = Choosing(NOTHING, SAVE, DONE, choices=[SEARCH])
    record = agent(notes, model)
    assert record.stop_reason == "completed"
    assert model.chosen == 1
    assert [s.status for s in record.steps] == ["invalid", "ok", "ok", "ok"]
    assert record.steps[0].result["error"] == (
        "Your reply had no tool call. Choose one available tool and provide valid arguments."
    )
    assert record.steps[1].result["corrective_retry"] is True
    assert "corrective_retry" not in record.steps[2].result
    # The retry sees the instruction as the last turn.
    assert "Choose one available tool" in model.seen[1][-1]["content"]


def test_the_retry_counts_towards_the_invalid_limit_and_is_not_repeated(notes):
    model = Choosing(NOTHING, choices=[NOTHING])
    record = agent(notes, model)
    assert (record.limit_hit, len(record.steps)) == ("invalid_actions", 3)
    assert [s.status for s in record.steps] == ["invalid"] * 3
    assert model.chosen == 1  # step 1 invalid, step 2 the retry, step 3 an ordinary call
    assert [bool(s.result.get("corrective_retry")) for s in record.steps] == [False, True, False]


def test_different_invalid_replies_do_not_reset_the_count(notes):
    model = Choosing(UNKNOWN, BAD_ARGS, choices=[NOTHING])
    record = agent(notes, model)
    assert (record.limit_hit, len(record.steps)) == ("invalid_actions", 3)
    assert [s.tool for s in record.steps] == ["delete_source", None, "search_evidence"]


def test_each_run_of_invalid_replies_gets_its_own_retry(notes):
    model = Choosing(NOTHING, NOTHING, DONE, choices=[SEARCH, SAVE])
    record = agent(notes, model)
    assert record.stop_reason == "completed"
    assert model.chosen == 2
    assert [s.status for s in record.steps] == ["invalid", "ok", "invalid", "ok", "ok"]


def test_a_refused_call_is_a_valid_call_and_gets_no_retry(notes):
    model = Choosing(DONE, SAVE, DONE, choices=[])
    record = agent(notes, model)
    assert record.steps[0].status == "refused" and model.chosen == 0


def test_unknown_tools_and_bad_arguments_from_the_retry_are_rejected(notes):
    model = Choosing(NOTHING, NOTHING, choices=[UNKNOWN, BAD_ARGS])
    record = agent(notes, model)
    assert [s.status for s in record.steps] == ["invalid"] * 3
    assert "Unknown tool 'delete_source'" in record.steps[1].result["error"]
    assert record.steps[1].result["error"].endswith("provide valid arguments.")


def test_an_unreadable_tool_call_says_so(notes):
    model = Choosing(UnreadableReply("HTTP 500: XML syntax error"), SAVE, DONE, choices=[SEARCH])
    record = agent(notes, model)
    assert record.stop_reason == "completed"
    assert record.steps[0].result["error"].startswith("Your tool call couldn't be read.")


def test_a_model_without_constrained_choice_retries_with_chat(notes):
    record = agent(notes, Scripted(NOTHING, SEARCH, SAVE, DONE))
    assert record.stop_reason == "completed"
    assert record.steps[1].result["corrective_retry"] is True


def test_limits_and_tools_are_unchanged():
    assert Limits().model_dump() == {
        "max_steps": 20,
        "max_searches": 8,
        "max_draft_saves": 4,
        "max_repairs": 3,
        "max_revisions": 6,
        "max_revisions_per_sentence": 2,
        "max_invalid_in_a_row": 3,
        "max_run_seconds": 600,
        "max_result_chars": 6000,
    }
    assert MAX_FAILED_REPAIRS == 2


# --- the constrained call to Ollama


def ollama(content):
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        message = {"role": "assistant", "content": content}
        return httpx.Response(200, json={"message": message, "done_reason": "stop"})

    return OllamaModel(ModelSettings(), transport=httpx.MockTransport(handler)), sent


def test_the_retry_is_constrained_to_the_offered_tools(notes):
    model, sent = ollama('{"tool": "read_source", "arguments": {"source_id": "S1"}}')
    tools = Toolbox(notes, Limits()).definitions()
    reply = model.choose([{"role": "user", "content": "x"}], tools, 5)
    assert (reply.tool_calls[0].name, reply.tool_calls[0].arguments) == (
        "read_source",
        {"source_id": "S1"},
    )
    assert sent["think"] is False and sent["tools"] == tools
    options = sent["format"]["anyOf"]
    assert [o["properties"]["tool"]["const"] for o in options] == [
        t["function"]["name"] for t in tools
    ]
    assert options[0]["properties"]["arguments"] == tools[0]["function"]["parameters"]


@pytest.mark.parametrize(
    "content",
    ["{not json", "", '{"arguments": {}}', '{"tool": 3, "arguments": {}}', '["finish"]'],
)
def test_a_malformed_choice_is_no_tool_call(content):
    model, _ = ollama(content)
    reply = model.choose([], [], 5)
    assert (reply.tool_calls, reply.problem) == ([], "malformed")


def test_a_malformed_choice_is_an_invalid_step(notes):
    model, _ = ollama("{not json")

    class Live(Scripted):
        def choose(self, messages, tools, timeout_s):
            return model.choose(messages, tools, timeout_s)

    record = agent(notes, Live(NOTHING, SEARCH, SAVE, DONE))
    assert record.steps[1].status == "invalid"
    assert record.steps[1].result["error"].startswith("Your reply wasn't a valid tool call.")
    assert record.stop_reason == "completed"


# --- at most two failed automatic repairs of a sentence


@pytest.fixture
def diary():
    s = EvidenceStore()
    s.add_text("Diary", DIARY, "mine")
    return s


def writing(store, answers, *replies, **limits):
    composer = Composer(*answers)
    record = run_agent(
        "Tell the story",
        store,
        Scripted(*replies),
        Limits(**limits),
        verifier=Verifier(store, judge),
        writer=Writer(composer),
        finish_when_complete=False,  # these tests are about the caps
    )
    return record, composer


ANGRY = Fixes(sentences=[fix(2, "The head teacher was angry.", ids=["S1-3"])])
CROSS = Fixes(sentences=[fix(2, "The head teacher was cross.", ids=["S1-3"])])


def test_a_third_automatic_repair_of_a_sentence_is_blocked(diary):
    answers = [post([BUILT, INVENTED]), ANGRY, CROSS]
    record, composer = writing(diary, answers, READ, WRITE, REPAIR, REPAIR, REPAIR, DONE)
    assert [s.status for s in record.steps] == ["ok", "ok", "ok", "ok", "limit", "ok"]
    assert len(composer.asked) == 3  # the draft and two repairs: the third never asked
    assert "failed 2 repairs" in record.steps[4].result["error"]
    # It stays flagged, and the author is told. Finishing isn't questioned for it.
    last = record.steps[3].result
    assert last["draft"][1]["status"] == "unsupported"
    assert "Sentence 2 failed 2 repairs" in last["left_for_author"]
    assert record.stop_reason == "completed"
    assert texts(record) == [BUILT[0], "The head teacher was cross."]


def test_a_capped_sentence_cannot_be_revised_or_offered_for_repair(diary):
    revise = call("revise_sentence", number=2, action="replace", text="He was upset.")
    answers = [post([BUILT, INVENTED]), ANGRY, CROSS]
    record, _ = writing(diary, answers, READ, WRITE, REPAIR, REPAIR, revise, DONE)
    assert record.steps[4].status == "limit"
    assert "stays flagged for the author" in record.steps[4].result["error"]
    toolbox = Toolbox(diary, Limits(), Verifier(diary, judge), writer=Writer(Composer(*answers)))
    toolbox.retrieved = dict(diary.units)
    for reply in (WRITE, REPAIR, REPAIR):
        c = reply.tool_calls[0]
        toolbox.run(c.name, toolbox.parse(c.name, c.arguments))
    offered = [d["function"]["name"] for d in toolbox.definitions()]
    assert "repair_draft" not in offered and "revise_sentence" in offered


def test_a_revision_that_fails_counts_as_a_failed_repair(diary):
    revise = call("revise_sentence", number=2, action="replace", text="He was upset.")
    answers = [post([BUILT, INVENTED]), ANGRY]
    record, composer = writing(diary, answers, READ, WRITE, REPAIR, revise, REPAIR, DONE)
    assert [s.status for s in record.steps] == ["ok", "ok", "ok", "ok", "limit", "ok"]
    assert len(composer.asked) == 2


def test_other_sentences_can_still_be_repaired(diary):
    prize = ("It won a prize.", "source", ["S1-2"])
    sealed = "We replaced them with sealed ones."
    first = Fixes(
        sentences=[fix(2, "The head teacher was angry.", ids=["S1-3"]), fix(3, "A cup came.")]
    )
    # Sentence 2 fails again, this time by a revision; sentence 3 has failed once.
    revise = call("revise_sentence", number=2, action="replace", text="He was upset.")
    third = Fixes(sentences=[fix(3, sealed, ids=["S1-4"])])
    answers = [post([BUILT, INVENTED, prize]), first, third]
    record, composer = writing(diary, answers, READ, WRITE, REPAIR, revise, REPAIR, DONE)
    assert [s.status for s in record.steps] == ["ok"] * 6
    assert "Flagged sentences and their problems:\n3: " in composer.asked[2][1]["content"]
    assert "\n2: " not in composer.asked[2][1]["content"]
    assert texts(record) == [BUILT[0], "He was upset.", sealed]
    assert [r.sentence_number for r in record.steps[4].repairs] == [3]


def test_a_repair_that_succeeds_clears_the_count(diary):
    good = Fixes(sentences=[fix(2, FAILED[0], ids=["S1-3"])])
    answers = [post([BUILT, INVENTED]), ANGRY, good]
    record, _ = writing(diary, answers, READ, WRITE, REPAIR, REPAIR, DONE)
    assert texts(record) == [BUILT[0], FAILED[0]]
    assert record.steps[3].result["flagged"].startswith("None")
    assert "left_for_author" not in record.steps[3].result


def test_the_count_does_not_carry_over_to_a_new_draft(diary):
    again = call("write_draft", idea="Sealed parts", evidence_ids=["S1-1", "S1-3"], words=90)
    answers = [post([BUILT, INVENTED]), ANGRY, CROSS, post([BUILT, INVENTED]), ANGRY]
    replies = (READ, WRITE, REPAIR, REPAIR, REPAIR, again, REPAIR, DONE, DONE)
    record, composer = writing(diary, answers, *replies, max_repairs=6)
    # On the new draft the sentence can be repaired again, so finishing is questioned once.
    assert [s.status for s in record.steps] == [
        *["ok"] * 4,
        *["limit", "ok", "ok", "refused", "ok"],
    ]
    assert len(composer.asked) == 5


def test_the_count_does_not_carry_over_to_another_run(diary):
    for _ in range(2):
        answers = [post([BUILT, INVENTED]), ANGRY, CROSS]
        record, composer = writing(diary, answers, READ, WRITE, REPAIR, REPAIR, DONE)
        assert [s.status for s in record.steps] == ["ok"] * 5
        assert len(composer.asked) == 3


def test_the_author_can_still_edit_and_recheck_a_capped_sentence():
    db = Database()
    db.add_text("Diary", DIARY, "mine")
    answers = [post([BUILT, INVENTED]), ANGRY, CROSS]
    agent = Scripted(READ, WRITE, REPAIR, REPAIR, REPAIR, DONE)
    run_id = run_task(db, "Go", ["S1"], agent, judge, writer=Writer(Composer(*answers)))
    draft = db.draft(run_id)
    assert draft[1].check.status == "unsupported"
    edits = [DraftEdit(id=s.id, text=t) for s, t in zip(draft, [BUILT[0], FAILED[0]], strict=True)]
    assert db.replace_draft(run_id, edits)
    check_edits(db, run_id, judge)
    assert db.draft(run_id)[1].check.status == "supported"


def texts(record):
    return [s.text for s in record.draft]
