"""The objective's length is the last word on a draft (v1, rerun of R4): "a two to three sentence
post" came back with five sentences, because finishing by code (D-047) measured only words. The
agent, the writer and the judge are scripted; no model runs."""

import pytest

from groundwork import emoji
from groundwork.agent.records import Sentence, asked_limits, check_length, outcome
from groundwork.agent.runner import _hashtags, _paragraphs, run_agent
from groundwork.agent.tools import Toolbox
from groundwork.brief import Brief
from groundwork.config import Limits, WordLimits
from groundwork.verify import Verifier, verify_run
from groundwork.writer import Restyle, Restyled, Writer
from test_agent import DONE, Scripted
from test_length_control import (
    BOTH,
    COMMUTE,
    DRAFT,
    FORM,
    LEFT,
    READ,
    SHORT,
    TWO,
    WRITE,
    asked_to_shorten,
    judge,
    notes,  # noqa: F401 (a fixture)
    post,
)
from test_voice_rewrite import VOICED
from test_writer import Composer

R4 = "Write a two to three sentence post about the workshop."


def test_the_length_check_counts_the_sentences_asked_for():
    texts = ["One.", "Two.", "Three.", "Four.", "#Tag"]
    assert check_length(texts, WordLimits(), max_sentences=3).status == "too_long"
    assert check_length(texts, WordLimits(), max_sentences=4).status == "within_limits"
    found = check_length(texts, WordLimits(max_words=400), max_sentences=3)
    assert (found.sentences, found.max_sentences) == (4, 3)  # the hashtag line isn't one


def test_the_objective_tightens_the_runs_limits():
    assert asked_limits(R4, WordLimits(max_words=400)) == (WordLimits(max_words=400), 3)
    limits, most = asked_limits("Write under 100 words.", WordLimits(max_words=400))
    assert (limits.max_words, most) == (99, None)


def test_a_draft_over_the_asked_sentences_is_never_finished(notes):  # noqa: F811
    # R4: the run was finished by code with five sentences for "two to three".
    still_long = post((LEFT, ["S1-1"]), (COMMUTE, ["S1-2"]), (FORM, ["S1-3"]))
    composer = Composer(DRAFT, still_long)
    verifier = Verifier(notes, judge)
    record = run_agent(
        TWO, notes, Scripted(READ, WRITE, DONE), Limits(), verifier=verifier,
        writer=Writer(composer),
    )  # fmt: skip
    assert not record.summary.startswith("Finished by code")
    assert len(asked_to_shorten(composer)) == 1  # tried once for this draft, not again
    assert "longer than the author asked" in record.open_issues[-1]
    verify_run(record, verifier)
    assert record.stop_reason == "incomplete"  # never "completed" with three sentences
    assert [s.text for s in record.draft] == [LEFT, COMMUTE, FORM]  # nothing cut silently


def toolbox(store, *answers, objective=TWO, voice=False):
    brief = VOICED if voice else Brief()
    tools = Toolbox(
        store, Limits(), Verifier(store, judge), writer=Writer(Composer(*answers)),
        objective=objective, brief=brief,
    )  # fmt: skip
    tools.retrieved = dict(store.units)
    tools._chosen = list(store.units)
    three = ((LEFT, "S1-1"), (COMMUTE, "S1-2"), (FORM, "S1-3"))
    tools._replace_all([[Sentence(text=t, kind="fact", evidence_ids=[i])] for t, i in three])
    return tools


def test_a_draft_left_too_long_is_shortened_as_a_whole_after_the_agent(notes):  # noqa: F811
    tools = toolbox(notes, SHORT)
    note, changes = tools.fit_asked_length()
    assert note.startswith("Shortened in one go to at most 2 sentences")
    assert [s.text for s in tools.draft] == [BOTH]
    assert changes and all(r.check for r in changes if r.new_text)  # checked again


def test_a_draft_within_the_asked_length_is_left_alone(notes):  # noqa: F811
    tools = toolbox(notes, objective="Write three sentences at most.")
    assert tools.fit_asked_length() == ("", [])


def test_the_voice_rewrite_keeps_the_sentence_count(notes):  # noqa: F811
    # A rewording that splits a sentence in two is refused, so the count can't grow.
    split = Restyled(number=1, text="Eleven colleagues left. It was between March and May.")
    tools = toolbox(notes, objective="Write three sentences at most.", voice=True)
    composer = Composer(Restyle(sentences=[split]))
    tools._writer = Writer(composer)
    assert tools.restyle() == [] and composer.asked  # asked, and the split refused
    assert len(tools.draft) == 3


@pytest.mark.parametrize("stage", ["paragraphs", "hashtags", "emoji"])
def test_the_form_stages_add_no_sentence_or_word(notes, stage):  # noqa: F811
    brief = Brief(platform="linkedin", format="post", hashtags=True, emoji="expressive")
    draft = [Sentence(text=t, kind="fact", evidence_ids=[]) for t in (LEFT, COMMUTE, FORM, BOTH)]
    before = check_length([s.text for s in draft], WordLimits(), max_sentences=4)
    if stage == "paragraphs":
        _paragraphs(draft, brief)
    elif stage == "hashtags":
        _hashtags(draft, brief, notes)
    else:
        emoji.decorate(draft, "expressive", brief.format_spec.emoji_limits, brief.shape)
    after = check_length([s.text for s in draft], WordLimits(), max_sentences=4)
    assert (after.words, after.sentences, after.status) == (before.words, before.sentences,
                                                            "within_limits")  # fmt: skip


def test_the_outcome_of_a_draft_over_the_asked_sentences_is_incomplete():
    length = check_length(["One.", "Two.", "Three."], WordLimits(), max_sentences=2)
    assert outcome([], False, "completed", length) == ("complete", "incomplete")
