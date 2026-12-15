"""Offline tests: a scripted model stands in for the real one."""

import json

import httpx
import pytest
from pydantic import ValidationError

from groundwork.agent.runner import run_agent
from groundwork.agent.tools import Toolbox
from groundwork.config import Limits, ModelSettings
from groundwork.evidence import EvidenceStore
from groundwork.ingest import split_passages
from groundwork.llm import (
    ModelError,
    ModelReply,
    ModelTimeout,
    OllamaModel,
    ToolCall,
    UnreadableReply,
)

TEXT = "The migration took fourteen weeks. We had planned seven.\n\nThe team was tired."


class Scripted:
    """Replays tool calls and keeps the messages it was shown."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, tools, timeout_s):
        self.seen.append(messages)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def call(name, **arguments):
    return ModelReply(tool_calls=[ToolCall(name=name, arguments=arguments)])


def sentence(text="It took fourteen weeks.", kind="fact", ids=("S1-1",)):
    return {"text": text, "kind": kind, "evidence_ids": list(ids)}


SEARCH = call("search_evidence", query="migration")
SAVE = call("save_draft", sentences=[sentence()])
DONE = call("finish", outcome="completed", summary="Done", open_issues=[])


@pytest.fixture
def store():
    s = EvidenceStore()
    s.add_text("Notes", TEXT, "mine")
    return s


def run(store, *replies, **options):
    limits = Limits(**options.pop("limits", {}))
    model = Scripted(*replies)
    return run_agent("Objective", store, model, limits, **options), model


# --- normal behaviour


def test_completed_run_is_recorded(store):
    record, model = run(store, SEARCH, SAVE, DONE)
    assert record.stop_reason == "completed"
    assert [s.tool for s in record.steps] == ["search_evidence", "save_draft", "finish"]
    assert record.draft[0].evidence_ids == ["S1-1"]
    assert record.retrieved_evidence_ids == ["S1-1"]
    assert record.verification == "not_run"
    # The model sees each result before its next choice.
    assert "fourteen weeks" in model.seen[1][-1]["content"]


def test_insufficient_evidence_needs_no_draft_but_needs_a_gap(store):
    vague = call("finish", outcome="insufficient_evidence", summary="No", open_issues=[])
    clear = call("finish", outcome="insufficient_evidence", summary="No", open_issues=["Cost"])
    record, _ = run(store, vague, clear)
    assert [s.status for s in record.steps] == ["refused", "ok"]
    assert record.stop_reason == "insufficient_evidence"
    assert record.open_issues == ["Cost"]


# --- limits


def test_step_limit(store):
    replies = [call("search_evidence", query=f"word{i}") for i in range(9)]
    record, _ = run(store, *replies, limits={"max_steps": 3})
    assert (record.stop_reason, record.limit_hit, len(record.steps)) == (
        "limit_reached",
        "steps",
        3,
    )


def test_limit_keeps_the_saved_draft(store):
    record, _ = run(store, SEARCH, SAVE, limits={"max_steps": 2})
    assert record.stop_reason == "limit_reached"
    assert len(record.draft) == 1


def test_search_limit(store):
    replies = [call("search_evidence", query=f"word{i}") for i in range(3)]
    record, _ = run(store, *replies, limits={"max_searches": 2, "max_steps": 3})
    assert [s.status for s in record.steps] == ["ok", "ok", "limit"]


def test_draft_save_limit(store):
    other = call("save_draft", sentences=[sentence("Fourteen weeks.")])
    record, _ = run(store, SEARCH, SAVE, other, limits={"max_draft_saves": 1, "max_steps": 3})
    assert record.steps[-1].status == "limit"
    assert record.draft[0].text == "It took fourteen weeks."


def test_invalid_actions_in_a_row_stop_the_run(store):
    record, _ = run(store, ModelReply(content="I think..."))
    assert (record.limit_hit, len(record.steps)) == ("invalid_actions", 3)


def test_a_valid_action_resets_the_invalid_count(store):
    bad = call("nope")
    record, _ = run(store, bad, bad, SEARCH, bad, bad, SAVE, DONE)
    assert record.stop_reason == "completed"


def test_run_time_limit(store):
    ticks = iter(range(0, 10_000, 100))
    record, _ = run(
        store,
        *[call("search_evidence", query=f"w{i}") for i in range(20)],
        clock=lambda: next(ticks),
    )
    assert (record.stop_reason, record.limit_hit) == ("limit_reached", "run_time")


def test_model_timeout_and_failure(store):
    timed_out, _ = run(store, SEARCH, ModelTimeout("slow"))
    assert (timed_out.stop_reason, timed_out.limit_hit) == ("limit_reached", "model_call_time")
    failed, _ = run(store, ModelError("down"))
    assert (failed.stop_reason, failed.error, failed.draft) == ("failed", "down", [])


def test_an_unreadable_tool_call_does_not_end_the_run(store):
    broken = UnreadableReply("HTTP 500: XML syntax error")
    record, _ = run(store, broken, SEARCH, SAVE, DONE)
    assert record.stop_reason == "completed"
    assert record.steps[0].status == "invalid"
    stuck, _ = run(store, broken, broken, broken)
    assert (stuck.stop_reason, stuck.limit_hit) == ("limit_reached", "invalid_actions")


def test_cancel(store):
    record, _ = run(store, SEARCH, cancelled=lambda: True)
    assert (record.stop_reason, record.steps) == ("cancelled", [])


# --- permissions


def test_unknown_tool_and_bad_arguments(store):
    record, _ = run(
        store,
        call("delete_source", source_id="S1"),
        call("search_evidence", query="x", path="/etc"),
        call("read_source"),
    )
    assert [s.status for s in record.steps] == ["invalid"] * 3
    assert "Unknown tool" in record.steps[0].result["error"]


def test_only_these_tools_exist(store):
    names = [d["function"]["name"] for d in Toolbox(store, Limits()).definitions()]
    assert names == [
        "list_sources",
        "search_evidence",
        "read_source",
        "save_draft",
        "revise_sentence",
        "finish",
    ]


def test_quotation_marks_escaped_twice_are_repaired(store):
    record, _ = run(store, SEARCH, call("save_draft", sentences=[sentence('A \\"B\\" C.')]), DONE)
    assert record.draft[0].text == 'A "B" C.'


def test_unretrieved_evidence_is_refused(store):
    record, _ = run(store, SAVE, SEARCH, SAVE, DONE)
    assert [s.status for s in record.steps] == ["refused", "ok", "ok", "ok"]


def test_existing_but_unseen_evidence_is_refused(store):
    unseen = call("save_draft", sentences=[sentence(ids=["S1-3"])])
    record, _ = run(store, SEARCH, unseen, limits={"max_steps": 2})
    assert record.steps[-1].status == "refused"
    assert record.draft == []


@pytest.mark.parametrize("text", ["S1 says fourteen weeks.", "It took long (S1-1)."])
def test_internal_ids_are_kept_out_of_the_text(store, text):
    leak = call("save_draft", sentences=[sentence(text)])
    record, _ = run(store, SEARCH, leak, SAVE, DONE)
    assert [s.status for s in record.steps] == ["ok", "refused", "ok", "ok"]


def test_ordinary_text_that_looks_like_an_id_is_allowed(store):
    phone = call("save_draft", sentences=[sentence("The S24 launch took fourteen weeks.")])
    record, _ = run(store, SEARCH, phone, DONE)
    assert record.stop_reason == "completed"


@pytest.mark.parametrize("kind", ["fact", "experience"])
def test_factual_sentences_need_evidence(store, kind):
    bare = call("save_draft", sentences=[sentence(kind=kind, ids=[])])
    record, _ = run(store, bare, limits={"max_steps": 1})
    assert record.steps[0].status == "refused"


def test_opinions_need_no_evidence(store):
    opinion = call("save_draft", sentences=[sentence("What do you think?", "other", [])])
    record, _ = run(store, opinion, DONE)
    assert record.stop_reason == "completed"


def test_cannot_complete_without_a_draft(store):
    record, _ = run(store, DONE, limits={"max_steps": 1})
    assert record.steps[0].status == "refused"
    assert record.stop_reason == "limit_reached"


# --- results, errors and context


def test_duplicate_call_returns_a_notice_and_costs_a_step(store):
    record, _ = run(store, SEARCH, SEARCH, limits={"max_steps": 2})
    assert [s.status for s in record.steps] == ["ok", "duplicate"]


def test_only_the_first_of_several_calls_runs(store):
    both = ModelReply(tool_calls=SEARCH.tool_calls + SAVE.tool_calls)
    record, _ = run(store, both, limits={"max_steps": 1})
    assert (record.steps[0].tool, record.steps[0].ignored_calls) == ("search_evidence", 1)


def test_failed_tool_can_be_called_again(store):
    search, failures = store.search, iter([OSError("busy")])

    def flaky(*args):
        if error := next(failures, None):
            raise error
        return search(*args)

    store.search = flaky
    record, _ = run(store, SEARCH, SEARCH, SAVE, DONE)
    assert [s.status for s in record.steps] == ["error", "ok", "ok", "ok"]


def test_old_results_shrink_but_can_be_read_again():
    big = EvidenceStore()
    for n in range(4):
        big.add_text(
            f"Long {n}", "\n\n".join(f"Passage {n} {i} " + "x" * 200 for i in range(20)), "mine"
        )
    reads = [call("read_source", source_id=f"S{i}") for i in (1, 2, 3, 4, 1)]
    save = call("save_draft", sentences=[sentence(ids=["S1-1"])])
    record, model = run(big, reads[0], save, *reads[1:], DONE, history_chars=9_000)
    assert record.stop_reason == "completed"
    assert all(s.status == "ok" for s in record.steps)  # the repeated read isn't a duplicate
    last = model.seen[-1]
    assert sum(len(json.dumps(m)) for m in last) < 16_000
    assert "removed to save space" in last[3]["content"]
    assert "It took fourteen weeks." in json.dumps(last)  # the current draft is always visible


def test_results_are_capped_and_hidden_passages_are_not_retrieved():
    big = EvidenceStore()
    big.add_text("Long", "\n\n".join(f"Passage {i} " + "x" * 300 for i in range(20)), "mine")
    record, _ = run(
        big, call("read_source", source_id="S1"), limits={"max_steps": 1, "max_result_chars": 1000}
    )
    result = record.steps[0].result
    assert len(result["passages"]) == len(record.retrieved_evidence_ids) < 20
    assert f"start={len(result['passages']) + 1}" in result["note"]


# --- evidence search


def test_split_passages():
    assert [p.text for p in split_passages(TEXT)] == [
        "The migration took fourteen weeks.",
        "We had planned seven.",
        "The team was tired.",
    ]


def test_search(store):
    assert [u.id for u in store.search("migrations")] == ["S1-1"]  # stemming
    assert store.search("the and of") == []
    assert store.search('" OR text:*') == []  # operators are plain words
    assert store.search("migration", "S9") == []


# --- model module


def ollama(handler, **settings):
    return OllamaModel(ModelSettings(**settings), transport=httpx.MockTransport(handler))


def test_ollama_request_and_reply():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        function = {"name": "finish", "arguments": {"outcome": "completed"}}
        message = {"role": "assistant", "thinking": "hm", "tool_calls": [{"function": function}]}
        return httpx.Response(200, json={"message": message, "done_reason": "length"})

    reply = ollama(handler, num_ctx=8192).chat([], [], 5)
    assert sent["options"]["num_ctx"] == 8192
    assert sent["stream"] is False
    assert (reply.tool_calls[0].name, reply.thinking, reply.truncated) == ("finish", "hm", True)


def test_ollama_errors():
    def slow(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(ModelTimeout):
        ollama(slow).chat([], [], 5)
    with pytest.raises(ModelError, match="HTTP 404"):
        ollama(lambda r: httpx.Response(404, text="no model")).chat([], [], 5)
    with pytest.raises(ModelError):
        ollama(lambda r: httpx.Response(200, text="not json")).chat([], [], 5)
    broken = '{"error":"XML syntax error on line 6: unexpected EOF"}'
    with pytest.raises(UnreadableReply):
        ollama(lambda r: httpx.Response(500, text=broken)).chat([], [], 5)
    with pytest.raises(ModelError) as other:
        ollama(lambda r: httpx.Response(500, text="out of memory")).chat([], [], 5)
    assert not isinstance(other.value, UnreadableReply)


def test_only_a_local_model_runtime_is_allowed():
    with pytest.raises(ValidationError):
        ModelSettings(base_url="https://ollama.com")
