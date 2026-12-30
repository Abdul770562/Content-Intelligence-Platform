"""The author's voice as a form-only rewrite that is checked again, and a measured voice match
(D-047; R7a and R7b of the v1 manual test read almost the same)."""

from datetime import UTC, datetime

from groundwork.agent.runner import run_agent
from groundwork.agent.tools import same_form
from groundwork.brief import Brief, for_agent
from groundwork.config import Limits
from groundwork.verify import Finding, Judgement, Verifier
from groundwork.voice import Sample, examples, match
from groundwork.writer import Restyle, Writer
from test_agent import DONE, Scripted
from test_platforms import FACTS, PLAIN, READ, WRITE, store  # noqa: F401
from test_writer import Composer, post


def sample(text, i=1):
    return Sample(
        id=i, title=f"S{i}", text=text, words=len(text.split()), added_at=datetime.now(UTC)
    )


def believing(seen=None):
    """Supports any sentence without "prize" with the first passage; records what it saw."""

    def answer(text, passages, timeout_s):
        if seen is not None:
            seen.append(text + " ".join(p.text for p in passages))
        ok = "prize" not in text
        return Judgement(
            reason="", claim_type="fact", contradicts=[],
            verdict="fully_stated" if ok else "not_mentioned",
            supports=[Finding(id=p.id, quote=p.text) for p in passages[:1]] if ok else [],
        )  # fmt: skip

    return answer


EXAMPLES = ["Honestly, the best part was watching it work.", "We kept it simple and it held."]
VOICED = Brief(voice=PLAIN, voice_examples=EXAMPLES)


def rewrite(*pairs):
    return Restyle(sentences=[{"number": n, "text": t} for n, t in pairs])


def run(s, brief, answers, judged=None):
    composer = Composer(*answers)
    record = run_agent(
        "Tell the story", s, Scripted(READ, WRITE, DONE), Limits(),
        verifier=Verifier(s, judged or believing()), writer=Writer(composer), brief=brief,
    )  # fmt: skip
    return record, composer


def test_the_rewrite_is_kept_when_it_keeps_the_facts_and_passes(store):  # noqa: F811
    new = "The rain gauge? We built it in the school workshop."
    plain = "We built the rain gauge in the school workshop, and it worked."
    record, composer = run(store, VOICED, [post(FACTS[:2]), rewrite((1, plain))])
    assert record.draft[0].text == plain
    assert record.steps[-1].tool == "restyle"
    assert record.steps[-1].repairs[0].old_text == FACTS[0][0]
    assert "Honestly, the best part" in composer.asked[-1][1]["content"]
    assert not same_form(FACTS[0][0], new)  # a statement doesn't become a question


def test_a_rewrite_that_changes_a_figure_or_fails_its_check_is_dropped(store):  # noqa: F811
    changed = rewrite((1, "We built 2 rain gauges in the school workshop."), (2, "It won a prize."))
    record, _ = run(store, VOICED, [post(FACTS[:2]), changed])
    assert [s.text for s in record.draft] == [FACTS[0][0], FACTS[1][0]]
    assert all(s.tool != "restyle" for s in record.steps)


def test_no_rewrite_without_a_voice(store):  # noqa: F811
    record, composer = run(store, Brief(), [post(FACTS[:2])])
    assert composer.restyling == [] and all(s.tool != "restyle" for s in record.steps)


def test_examples_reach_neither_the_agent_nor_the_checker(store):  # noqa: F811
    seen = []
    run(store, VOICED, [post(FACTS[:2])], judged=believing(seen))
    assert seen and not any("Honestly" in s or "held" in s for s in seen)
    assert for_agent(VOICED) == for_agent(Brief())


def test_examples_are_plain_usual_sentences_from_each_sample_in_turn():
    one = sample(
        "I love quiet mornings in the lab. We had 42 people! "
        "Here's what I built:\nShort.\nThe best tools are the ones you understand fully.",
    )
    two = sample('Nobody tells you how slow good writing is at first. "Quote me," she said.', 2)
    assert examples([one, two]) == [
        "I love quiet mornings in the lab.",
        "Nobody tells you how slow good writing is at first.",
        "The best tools are the ones you understand fully.",
    ]


def test_the_voice_match_is_measured_against_the_samples():
    samples = [sample("I can't stop tinkering. It's fun, isn't it? I'd do it again!")]
    alike = match(["I can't stop building. It's fun, isn't it? I'd try again!"], samples)
    unlike = match(
        ["The quarterly maintenance schedule was reviewed by the facilities committee."], samples
    )
    assert alike and unlike and alike.score > unlike.score
    assert set(alike.parts) >= {"length", "contractions", "function_words"}
    assert match([], samples) is None and match(["Text."], []) is None
