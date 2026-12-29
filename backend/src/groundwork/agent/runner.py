"""The agent loop. The model chooses every action; this code only checks, runs and records it."""

import json
import time
from collections.abc import Callable
from importlib.resources import files
from typing import Any

from pydantic import BaseModel, ValidationError

from groundwork import emoji
from groundwork.agent.records import RunRecord, Step, StepStatus
from groundwork.agent.tools import LimitUsedUp, Refused, Toolbox
from groundwork.brief import Brief, for_agent
from groundwork.config import Limits, WordLimits
from groundwork.evidence import EvidenceStore
from groundwork.llm import ChatModel, ModelError, ModelReply, ModelTimeout, UnreadableReply
from groundwork.verify import Verifier
from groundwork.writer import Writer

SYSTEM_PROMPT = files("groundwork").joinpath("prompts/agent.md").read_text(encoding="utf-8")


def run_agent(
    objective: str,
    store: EvidenceStore,
    model: ChatModel,
    limits: Limits | None = None,
    *,
    verifier: Verifier | None = None,
    writer: Writer | None = None,
    word_limits: WordLimits | None = None,
    brief: Brief | None = None,
    history_chars: int = 30_000,
    on_step: Callable[[Step], None] | None = None,
    cancelled: Callable[[], bool] = lambda: False,
    clock: Callable[[], float] = time.monotonic,
) -> RunRecord:
    """Run until the model finishes, a limit is reached, the run is cancelled or the model fails.

    `history_chars` keeps the conversation inside the model's context; see `_messages`.
    """
    limits = limits or Limits()
    record = RunRecord(
        objective=objective,
        source_ids=list(store.sources),
        limits=limits,
        word_limits=word_limits or WordLimits(),
        brief=brief or Brief(),
    )
    if settings := getattr(model, "settings", None):
        record.model = settings.model_dump()
    started = clock()
    toolbox = Toolbox(
        store,
        limits,
        verifier,
        lambda: limits.max_run_seconds - (clock() - started),
        record.word_limits,
        writer,
        objective,
        record.brief,
    )
    succeeded: dict[str, int] = {}  # call -> step number
    invalid_in_a_row = 0
    # After a reply without a valid tool call, the next call is one corrective retry, constrained
    # to the tools' schema (D-041). It counts like any other step: one more invalid one adds to
    # invalid_in_a_row, and the call after it is an ordinary one again.
    corrective = False

    while record.stop_reason is None:
        time_left = limits.max_run_seconds - (clock() - started)
        if cancelled():
            record.stop_reason = "cancelled"
        elif len(record.steps) >= limits.max_steps:
            record.stop_reason, record.limit_hit = "limit_reached", "steps"
        elif time_left <= 0:
            record.stop_reason, record.limit_hit = "limit_reached", "run_time"
        elif invalid_in_a_row >= limits.max_invalid_in_a_row:
            record.stop_reason, record.limit_hit = "limit_reached", "invalid_actions"
        if record.stop_reason:
            break

        messages, shortened = _messages(record, history_chars)
        call_started = clock()
        try:
            choose = getattr(model, "choose", None) if corrective else None
            reply = (choose or model.chat)(messages, toolbox.definitions(), time_left)
        except ModelTimeout as error:
            record.stop_reason, record.error = "limit_reached", str(error)
            record.limit_hit = "model_call_time"
            break
        except UnreadableReply:
            # The runtime couldn't read the tool call the model wrote: an invalid step.
            reply = ModelReply(problem="unreadable")
        except ModelError as error:
            record.stop_reason, record.error = "failed", str(error)
            break
        tool_started = clock()

        name, arguments, status, result = _act(
            reply, toolbox, {k for k, n in succeeded.items() if n not in shortened}
        )
        if corrective:
            result["corrective_retry"] = True
        result["steps_left"] = limits.max_steps - len(record.steps) - 1
        result["searches_left"] = limits.max_searches - toolbox.searches
        shown = [p["id"] for p in result.get("passages", [])]
        step = Step(
            number=len(record.steps) + 1,
            tool=name,
            arguments=arguments,
            status=status,
            result=result,
            evidence_ids=shown,
            stated_reason=(reply.content or reply.thinking).strip(),
            ignored_calls=max(0, len(reply.tool_calls) - 1),
            prompt_tokens=reply.prompt_tokens,
            output_tokens=reply.output_tokens,
            model_seconds=round(tool_started - call_started, 3),
            tool_seconds=round(clock() - tool_started, 3),
            revision=toolbox.revision if status == "ok" else None,
            repairs=toolbox.repaired if status == "ok" else [],
        )
        record.steps.append(step)
        if status == "ok" and name in _WHOLE_DRAFT:
            # The sentences have new numbers, so the same revision is another one now.
            succeeded = {k: n for k, n in succeeded.items() if not k.startswith("revise_sentence:")}
        # A second repair works on what is left; a finish that didn't end the run (the draft was
        # lengthened, D-043) may be called again as it was.
        if status == "ok" and name not in ("repair_draft", "finish"):
            succeeded[_key(name, toolbox.parse(name, arguments))] = step.number
        if on_step:
            on_step(step)
        invalid_in_a_row = invalid_in_a_row + 1 if status in ("invalid", "refused") else 0
        corrective = status == "invalid" and not corrective
        if toolbox.finished:
            record.stop_reason = toolbox.finished.outcome
            record.summary = toolbox.finished.summary
            record.open_issues = toolbox.finished.open_issues

    record.draft = toolbox.draft
    # Emojis are placed by code once the agent is done, so it never sees them (D-044).
    brief = record.brief
    emoji.decorate(record.draft, brief.emoji_level, brief.format_spec.emoji_limits, brief.shape)
    record.seconds = round(clock() - started, 3)
    return record


_WHOLE_DRAFT = ("save_draft", "write_draft", "repair_draft")
_CORRECT = "Choose one available tool and provide valid arguments."


def _act(
    reply: ModelReply, toolbox: Toolbox, visible_calls: set[str]
) -> tuple[str | None, Any, StepStatus, dict[str, Any]]:
    """Check and run the model's first tool call. Every problem becomes a result it can read."""
    if not reply.tool_calls:
        why = {
            "unreadable": "Your tool call couldn't be read.",
            "malformed": "Your reply wasn't a valid tool call.",
        }.get(reply.problem) or (
            "Your reply was cut off." if reply.truncated else "Your reply had no tool call."
        )
        return None, None, "invalid", {"error": f"{why} {_CORRECT}"}
    call = reply.tool_calls[0]
    try:
        args = toolbox.parse(call.name, call.arguments)
    except KeyError:
        error = f"Unknown tool {call.name!r}. Available: {', '.join(toolbox.names)}. {_CORRECT}"
        return call.name, call.arguments, "invalid", {"error": error}
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()
        ]
        error = f"{'; '.join(problems[:5])}. {_CORRECT}"
        return call.name, call.arguments, "invalid", {"error": error}

    if _key(call.name, args) in visible_calls:
        error = (
            "You already made this exact call. Use its earlier result or do something else. "
            + toolbox.left_to_do()
        )
        return call.name, call.arguments, "duplicate", {"error": error}
    try:
        result = toolbox.run(call.name, args)
    except Refused as error:
        return call.name, call.arguments, "refused", {"error": str(error)}
    except LimitUsedUp as error:
        return call.name, call.arguments, "limit", {"error": str(error)}
    except Exception as error:
        return call.name, call.arguments, "error", {"error": f"The tool failed: {error}"}
    return call.name, call.arguments, "ok", result


def _key(name: str, args: BaseModel) -> str:
    return f"{name}:{args.model_dump_json()}"


def _task(record: RunRecord) -> str:
    task = f"Objective from the author:\n{record.objective}\n\n{for_agent(record.brief)}"
    low, high = record.word_limits.min_words, record.word_limits.max_words
    bounds = [f"at least {low}" if low else "", f"at most {high}" if high else ""]
    if wanted := " and ".join(b for b in bounds if b):
        task += (
            f"\n\nLength of the whole draft: {wanted} words. Reach it with more of what the "
            "sources say and with explanation, never with invented details."
        )
    return task


def _messages(record: RunRecord, history_chars: int) -> tuple[list[dict[str, Any]], set[int]]:
    """Rebuild the conversation from the record.

    Newest results and the current draft are kept in full. When the rest no longer fits, older
    results shrink to their evidence IDs, so the context never overflows and the runtime never
    drops the instructions. Also returns the numbers of the steps that were shortened.
    """
    edits = (*_WHOLE_DRAFT, "revise_sentence")  # their results contain the whole draft
    saves = [s.number for s in record.steps if s.tool in edits and s.status == "ok"]
    current_draft = saves[-1] if saves else None
    turns: list[tuple[int, list[dict[str, Any]]]] = []
    shortened: set[int] = set()
    room = history_chars
    for step in sorted(record.steps, key=lambda s: (s.number == current_draft, s.number))[::-1]:
        result = json.dumps(step.result, ensure_ascii=False)
        arguments = step.arguments if isinstance(step.arguments, dict) else {}
        size = len(result) + len(json.dumps(arguments, ensure_ascii=False))
        newest = step is record.steps[-1]
        if size > room and not newest and step.number != current_draft:
            shortened.add(step.number)
            note = "Old result removed to save space. Repeat the call if you need it."
            result = json.dumps({"note": note, "evidence_ids": step.evidence_ids})
            arguments = arguments if step.tool != "save_draft" else {}
            room = 0
        else:
            room -= size
        if step.tool is None:
            turn = [{"role": "user", "content": result}]
        else:
            call = {"function": {"name": step.tool, "arguments": arguments}}
            turn = [
                {"role": "assistant", "content": "", "tool_calls": [call]},
                {"role": "tool", "tool_name": step.tool, "content": result},
            ]
        turns.append((step.number, turn))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _task(record)},
        *(m for _, turn in sorted(turns, key=lambda t: t[0]) for m in turn),
    ]
    return messages, shortened
