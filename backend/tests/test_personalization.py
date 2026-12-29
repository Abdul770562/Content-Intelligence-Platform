"""Step 23 (D-044): emoji control, the niche profile, tone wishes and the wall between them and
verification. Agent, writer, judge and the niche reader are scripted; no model runs.

They show what code enforces and what reaches each model. They can't show that a draft sounds
like its author.
"""

import json

import pytest

from groundwork import emoji, niche
from groundwork.agent.records import Sentence, SentenceCheck, check_length
from groundwork.agent.runner import run_agent
from groundwork.brief import Brief, for_agent, for_writer, tone_notes
from groundwork.config import Limits, Shape, WordLimits
from groundwork.db import Database
from groundwork.emoji import enforce, level
from groundwork.evidence import EvidenceStore
from groundwork.niche import NicheItem, NicheProfile, NicheReading, ReadTerm, read_profile
from groundwork.platforms import PLATFORMS, EmojiLimits
from groundwork.textcheck import NEUTRAL_EMOJIS, count_emojis, emojis, for_checking
from groundwork.verify import Verifier
from groundwork.voice import Trait, VoiceProfile, emoji_style
from groundwork.writer import Fix, Fixes, Material, Post, Writer
from test_agent import DONE, Scripted
from test_api import wait
from test_platforms import FACTS, PLAIN, WRITE, run, voice, writer_question
from test_voice import FORMAL, samples
from test_writer import DIARY, READ, Composer, judge, post, written

NO_EMOJIS = voice("Write short, plain sentences.", none=True)

# --- counting


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("No emoji here, 5 * 3 = 15, #tag, A → B, © 2026.", 0),
        ("Rain 🌧️ and sun ☀", 2),  # with and without a variation selector
        ("👩‍💻 at work", 1),  # a zero-width-joiner sequence is one emoji
        ("👨‍👩‍👧 family", 1),
        ("👍🏽 thanks", 1),  # base and skin tone
        ("🇬🇧🇮🇳 flags", 2),  # two regional indicators each
        ("🏴󠁧󠁢󠁳󠁣󠁴󠁿 Scotland", 1),  # tag sequence
        ("Step 1️⃣ then #️⃣", 2),  # keycaps
        ("➡️ next ➡ next", 2),
    ],
)
def test_emojis_are_counted_as_whole_sequences(text, count):
    assert count_emojis(text) == count == len(emojis(text))


def test_text_without_an_emoji_reaches_the_checker_unchanged():
    for text in ["We met at 9:30.", "Spaces  stay   as\nthey are.", "A → B is a rule."]:
        assert for_checking(text) is text
    assert for_checking("We shipped it 🚀 on Friday 🎉.") == "We shipped it on Friday."


# --- preference and limits


def test_the_default_preference_follows_the_measured_habit_and_else_adds_none():
    assert Brief().emoji == "match_voice" == emoji.DEFAULT
    assert Brief().emoji_level == "none"  # no voice profile: no habit to match
    assert Brief(voice=PLAIN).emoji_level == "none"  # a profile that measured nothing about it
    assert Brief(voice=voice("Short.", emojis=True)).emoji_level == "few"
    assert Brief(voice=NO_EMOJIS).emoji_level == "none"
    lively = PLAIN.model_copy(update={"emoji_style": "expressive"})
    assert Brief(voice=lively).emoji_level == "expressive"
    for chosen in ("none", "few", "expressive"):
        assert Brief(emoji=chosen, voice=lively).emoji_level == chosen


def test_the_authors_own_emoji_instruction_wins_over_the_measurement():
    mine = Trait(aspect="emojis", instruction="No emojis, please.", basis="author")
    profile = PLAIN.model_copy(update={"traits": [mine], "emoji_style": "expressive"})
    assert level("match_voice", profile.emoji_habit) == "none"


@pytest.mark.parametrize(
    ("texts", "style"),
    [
        (["Shipped it! 🚀 " + "word " * 50], None),  # one sample says nothing
        ([FORMAL[0], FORMAL[1]], "none"),
        (["A calm post 🙂 " + "word " * 60, "Another one 👉 " + "word " * 60], "few"),
        (["🎉🙂👉 " + "word " * 40, "☀🌧💡 " + "word " * 40], "expressive"),
        (["One with 🙂 " + "word " * 40, FORMAL[0], FORMAL[1]], None),  # in some, not most
    ],
)
def test_the_voice_measures_an_emoji_habit_only_from_several_samples(texts, style):
    assert emoji_style(texts) == style


@pytest.mark.parametrize(
    ("platform", "form", "expressive", "few"),
    [
        ("linkedin", "post", (3, None), (1, None)),
        ("x", "post", (2, None), (1, None)),
        ("x", "thread", (None, 2), (2, 1)),
        ("instagram", "caption", (8, None), (3, None)),
        ("instagram", "carousel", (8, 2), (3, 1)),
    ],
)
def test_each_form_has_its_limits_in_one_place(platform, form, expressive, few):
    spec = PLATFORMS[platform].format(form).emoji_limits
    assert emoji.limits("expressive", spec) == expressive
    assert emoji.limits("few", spec) == few
    assert emoji.limits("none", spec) == (0, 0)
    assert Brief(platform=platform, format=form, emoji="expressive").emoji_caps == expressive


def sentences(*texts, starts=None):
    return [
        Sentence(text=t, kind="fact", evidence_ids=[], starts_paragraph=s)
        for t, s in zip(texts, starts or [True] * len(texts), strict=True)
    ]


def enforced(draft, lvl, form, in_parts, checks=None):
    removed = enforce(draft, checks or [None] * len(draft), lambda i: "", lvl, form, in_parts)
    return [s.text for s in draft], removed


def test_linkedin_keeps_at_most_three_in_reading_order():
    form = PLATFORMS["linkedin"].format("post").emoji_limits
    texts, removed = enforced(
        sentences("Rain 🌧 again ☀.", "Sensors 💡 and 📌.", "Radio 📚."), "expressive", form, False
    )
    assert texts == ["Rain 🌧 again ☀.", "Sensors 💡 and.", "Radio."]
    assert [why for *_, why in removed] == ["over the emoji limit"] * 2


def test_x_counts_each_post_of_a_thread_and_a_single_post_as_a_whole():
    thread = PLATFORMS["x"].format("thread").emoji_limits
    texts, _ = enforced(
        sentences("One 💡 📌 🔍.", "Still one 📚.", "Two 💡 💡 💡.", starts=[True, False, True]),
        "expressive", thread, True,
    )  # fmt: skip
    assert [count_emojis(t) for t in texts] == [2, 0, 2]
    single = PLATFORMS["x"].format("post").emoji_limits
    texts, _ = enforced(sentences("One 💡 📌.", "Two 🔍."), "expressive", single, False)
    assert sum(map(count_emojis, texts)) == 2


def test_a_carousel_counts_each_slide_and_all_slides():
    carousel = PLATFORMS["instagram"].format("carousel").emoji_limits
    slides = sentences(*[f"Slide {n} 💡 📌 🔍." for n in range(1, 7)])
    texts, _ = enforced(slides, "expressive", carousel, True)
    assert [count_emojis(t) for t in texts] == [2, 2, 2, 2, 0, 0]  # 2 a slide, 8 in all
    caption = PLATFORMS["instagram"].format("caption").emoji_limits
    texts, _ = enforced(sentences(*["Line 💡 📌 🔍."] * 4), "expressive", caption, False)
    assert sum(map(count_emojis, texts)) == 8


def test_few_keeps_only_neutral_ones_and_none_keeps_none():
    form = PLATFORMS["instagram"].format("caption").emoji_limits
    texts, removed = enforced(sentences("Rain 🌧 and 👉 sensors 💡 📌."), "few", form, False)
    assert texts == ["Rain and 👉 sensors 💡 📌."]
    assert removed[0][2] == "not allowed by the emoji preference"
    texts, _ = enforced(sentences("Rain 💡 👉."), "none", form, False)
    assert texts == ["Rain."]


def test_an_emoji_that_implies_something_needs_a_passage_that_says_it():
    passages = {"S1-1": "The team celebrated the launch with the whole school."}
    supported = SentenceCheck(
        status="supported", supporting=[{"evidence_id": "S1-1", "quote": "x"}]
    )
    draft = sentences("We launched it 🎉 🚀.", "We won 🏆.", "It felt great 😊.")
    removed = enforce(
        draft, [supported, supported, None], passages.__getitem__, "expressive",
        EmojiLimits(post=10), False,
    )  # fmt: skip
    assert [s.text for s in draft] == ["We launched it 🎉 🚀.", "We won.", "It felt great."]
    assert {e: why for _, e, why in removed} == {
        "🏆": "implies an award or achievement that no supporting passage states",
        "😊": "implies a good feeling that no supporting passage states",
    }


# --- in a run: enforced in code, invisible to the checker

DECORATED = [
    ("We built the rain gauge in the school workshop. 🌧 🏆", "source", ["S1-1"]),
    ("It sends its readings over radio. 📡 💡", "source", ["S1-2"]),
    ("Two sensors failed in the first week. 😢 🔍", "source", ["S1-3"]),
    ("We replaced them with sealed ones. 🛠 🎉 ✨", "source", ["S1-4"]),
]


def same(check):
    """A check without its timing, which differs between any two runs."""
    return check.model_dump(exclude={"seconds"})


def watched():
    seen = []

    def watching(text, passages, timeout_s):
        seen.append((text, [p.id for p in passages]))
        return judge(text, passages, timeout_s)

    return seen, watching


@pytest.fixture
def store():
    s = EvidenceStore()
    s.add_text("Diary", DIARY, "mine")
    return s


def test_the_writers_emojis_go_and_code_places_neutral_ones_after_the_run(store):
    record, _ = run(store, Brief(emoji="expressive"), [post(DECORATED)], READ, WRITE, DONE)
    texts = [s.text for s in record.draft]
    placed = [e for t in texts for e in emojis(t)]
    assert 0 < len(placed) <= 3 and set(placed) <= NEUTRAL_EMOJIS  # LinkedIn, neutral only
    assert not {"🏆", "🎉", "😢", "🌧", "📡", "✨"} & set(placed)  # none of the writer's
    for text in texts:  # only before or after a sentence, never inside it
        assert for_checking(text) == text.strip("".join(NEUTRAL_EMOJIS) + " ")
    step = next(s for s in record.steps if s.tool == "write_draft")
    assert "emojis_removed" not in step.result  # the writer's emojis never reach the agent
    assert [c.status for c in record.checks] == ["supported"] * 4


PARAGRAPHS = sentences(
    "We built the rain gauge in the school workshop.", "It sends its readings over radio.",
    "Two sensors failed in the first week.", "Next we will test sealed ones.",
    starts=[True, False, True, True],
)  # fmt: skip


@pytest.mark.parametrize(
    ("lvl", "expected"),
    [
        ("none", [
            "We built the rain gauge in the school workshop.", "It sends its readings over radio.",
            "Two sensors failed in the first week.", "Next we will test sealed ones.",
        ]),
        ("few", [  # LinkedIn allows one: the end of the first paragraph
            "We built the rain gauge in the school workshop.",
            "It sends its readings over radio. 🛠",
            "Two sensors failed in the first week.", "Next we will test sealed ones.",
        ]),
        ("expressive", [  # three: the end of each paragraph, by its words
            "We built the rain gauge in the school workshop.",
            "It sends its readings over radio. 🛠",
            "Two sensors failed in the first week. 👉", "Next we will test sealed ones. 📌",
        ]),
    ],
)  # fmt: skip
def test_emojis_are_placed_by_code_at_paragraph_ends(lvl, expected):
    draft = [s.model_copy() for s in PARAGRAPHS]
    form = PLATFORMS["linkedin"].format("post")
    emoji.decorate(draft, lvl, form.emoji_limits, Shape())
    assert [s.text for s in draft] == expected
    again = [s.model_copy() for s in PARAGRAPHS]
    emoji.decorate(again, lvl, form.emoji_limits, Shape())
    assert again == draft  # the same every time


def test_few_places_two_where_the_form_allows_it_and_never_on_a_hashtag_line():
    draft = [s.model_copy() for s in PARAGRAPHS] + sentences("#RainGauge")
    caption = PLATFORMS["instagram"].format("caption").emoji_limits
    placed = emoji.decorate(draft, "few", caption, Shape())
    assert [e for _, e in placed] == ["🛠", "📌"] and draft[-1].text == "#RainGauge"


def test_a_thread_gets_at_most_its_limit_per_post_and_a_thread_mark_first():
    thread = PLATFORMS["x"].format("thread")
    draft = [s.model_copy() for s in PARAGRAPHS]
    emoji.decorate(draft, "expressive", thread.emoji_limits, Shape(max_parts=25,
                                                                   part_label="post"))  # fmt: skip
    assert draft[1].text.endswith("🧵")
    parts = [[0, 1], [2], [3]]
    assert all(sum(count_emojis(draft[i].text) for i in p) <= 2 for p in parts)


def test_an_emoji_that_would_break_a_length_limit_is_not_placed():
    draft = sentences("Exactly twenty chars")
    emoji.decorate(draft, "expressive", EmojiLimits(post=3), Shape(max_chars=21))
    assert draft[0].text == "Exactly twenty chars"


@pytest.mark.parametrize("preference", ["none", "few", "expressive", "match_voice"])
def test_the_checker_sees_the_same_text_whatever_the_emoji_preference(store, preference):
    seen, watching = watched()
    plain_seen, plain = watched()
    run(store, Brief(emoji=preference), [post(DECORATED)], READ, WRITE, DONE, judged=watching)
    run(store, Brief(emoji="none"), [post(FACTS)], READ, WRITE, DONE, judged=plain)
    assert seen == plain_seen and not any(count_emojis(text) for text, _ in seen)


def test_voice_niche_tone_and_emojis_never_reach_the_checker_or_the_agent(store):
    subject = NicheProfile(
        label=NicheItem(text="weather instruments", basis="observed", examples=["q"], samples=2),
        terms=[NicheItem(text="anemometer", basis="observed", examples=["q"], samples=2)],
    )
    profile = voice("Write like a sports commentator.")
    profile.traits[0].examples = ["What a match it was"]
    personal = Brief(voice=profile, niche=subject, tone="playful and formal", emoji="expressive")
    seen, watching = watched()
    plain_seen, plain = watched()
    record, composer = run(store, personal, [post(DECORATED)], READ, WRITE, DONE, judged=watching)
    bare, _ = run(store, Brief(), [post(FACTS)], READ, WRITE, DONE, judged=plain)
    assert seen == plain_seen  # same texts, same passages
    words = ("commentator", "What a match", "weather instruments", "anemometer", "playful", "🏆")
    assert not any(w in text for text, _ in seen for w in words)
    assert [same(c) for c in record.checks] == [same(c) for c in bare.checks]
    assert for_agent(personal) == for_agent(Brief())  # the agent can't search by them
    question = writer_question(composer)
    assert "anemometer" in question and "commentator" in question  # only the writer has them


def test_verification_results_are_the_same_with_and_without_the_voice(store):
    """The voice changes how the writer words a post, never how a sentence is judged."""
    with_voice, _ = run(store, Brief(voice=PLAIN), [post(FACTS)], READ, WRITE, DONE)
    without, _ = run(store, Brief(), [post(FACTS)], READ, WRITE, DONE)
    assert [s.text for s in with_voice.draft] == [s.text for s in without.draft]
    assert [same(c) for c in with_voice.checks] == [same(c) for c in without.checks]


def test_a_voice_or_niche_cannot_make_a_first_person_claim_pass(store):
    subject = NicheProfile(
        terms=[NicheItem(text="rain gauge", basis="observed", examples=["q"], samples=2)]
    )
    claim = [("As an expert in rain gauges I have built dozens of them.", "source", ["S1-1"])]
    for brief in (Brief(), Brief(voice=PLAIN, niche=subject)):
        record, _ = run(store, brief, [post(claim)], READ, WRITE, DONE)
        assert record.checks[0].status != "supported"


def test_an_only_emoji_sentence_is_decoration_not_a_statement(store):
    check = Verifier(store, judge).check(Sentence(text="🎉 🎉", kind="other", evidence_ids=[]),
                                         store.units, 30)  # fmt: skip
    assert check.status == "not_checked"


def test_the_writer_is_never_asked_for_emojis(store):
    for preference in ("none", "few", "expressive", "match_voice"):
        _, composer = run(store, Brief(emoji=preference), [post(FACTS)], READ, WRITE, DONE)
        question = writer_question(composer)
        assert "No emojis: code adds any after writing." in question
        assert "Last: put" not in question and "at most" not in question
    # A voice's emoji instruction isn't passed to the writer either.
    lively = voice("Short.", emojis=True)
    assert "Use an emoji now and then" not in for_writer(Brief(voice=lively))


class Watching(Scripted):
    """Scripted agent replies; keeps the tool definitions too."""

    def __init__(self, *replies):
        super().__init__(*replies)
        self.tools = []

    def chat(self, messages, tools, timeout_s):
        self.tools.append(tools)
        return super().chat(messages, tools, timeout_s)


def agent_saw(store, brief, answer):
    agent = Watching(READ, WRITE, DONE)
    verifier = Verifier(store, judge)
    record = run_agent("Tell the story", store, agent, Limits(), verifier=verifier,
                       writer=Writer(Composer(answer)), brief=brief)  # fmt: skip
    return record, agent


def test_the_agent_never_sees_voice_tone_niche_or_emoji_settings(store):
    subject = NicheProfile(
        label=NicheItem(text="weather instruments", basis="observed", examples=["q"], samples=2),
        terms=[NicheItem(text="anemometer", basis="observed", examples=["q"], samples=2)],
    )
    profile = voice("Write like a sports commentator.", emojis=True)
    profile.traits[0].examples = ["What a match it was"]
    personal = Brief(voice=profile, niche=subject, tone="playful and formal", emoji="expressive")
    mine, mine_agent = agent_saw(store, personal, post(DECORATED))
    bare, bare_agent = agent_saw(store, Brief(), post(DECORATED))
    shown = json.dumps([mine_agent.seen, mine_agent.tools], ensure_ascii=False, default=str)
    for word in ("commentator", "What a match", "weather instruments", "anemometer", "playful",
                 "expressive", "match_voice", "emoji preference", "voice", "niche"):  # fmt: skip
        assert word not in shown, word
    assert mine_agent.seen == bare_agent.seen and mine_agent.tools == bare_agent.tools
    assert [s.result for s in mine.steps] == [s.result for s in bare.steps]


# --- tone


def test_conflicting_tone_wishes_are_settled_and_shown():
    assert tone_notes("formal but casual", None)[0].startswith("The wishes 'formal' and 'casual'")
    formal = VoiceProfile(
        traits=[Trait(aspect="formality", instruction="Keep a formal, careful register.",
                      basis="observed", examples=["q"], samples=2)],
        samples=3, words=400, limited=False, sample_key="k",
    )  # fmt: skip
    notes = tone_notes("relaxed and warm", formal)
    assert notes == [
        "For this post the wish 'relaxed' replaces the voice's 'formal'; every other voice "
        "trait stays."
    ]
    text = for_writer(Brief(tone="relaxed and warm", voice=formal))
    assert "replaces the voice's 'formal'" in text
    assert "keep every other voice trait" in text and "Keep a formal, careful register." in text
    assert tone_notes("warm and plain", formal) == []


def test_tone_wishes_go_to_the_writer_only():
    brief = Brief(tone="Warm and plain")
    assert "Tone: Warm and plain" in for_writer(brief)
    assert "Warm" not in for_agent(brief)


# --- platform limits, measured in code


@pytest.mark.parametrize(
    ("platform", "form", "texts", "starts", "status"),
    [
        ("linkedin", "post", ["word " * 700], [True], "too_long"),  # 3,000 characters
        ("x", "post", ["a" * 281], [True], "too_long"),
        ("x", "post", ["a" * 280], [True], "within_limits"),
        ("x", "thread", ["a" * 271, "Two.", "Three."], [True] * 3, "wrong_parts"),  # 270 a post
        ("x", "thread", ["One.", "Two."], [True] * 2, "wrong_parts"),  # 3 to 8 posts
        ("x", "thread", [f"Post {n}." for n in range(9)], [True] * 9, "wrong_parts"),
        ("instagram", "caption", ["a" * 2_201], [True], "too_long"),
        ("instagram", "carousel", ["word " * 46, "Two.", "Three."], [True] * 3, "wrong_parts"),
        ("instagram", "carousel", [f"Slide {n}." for n in range(11)], [True] * 11, "wrong_parts"),
        ("instagram", "carousel", ["One.", "Two.", "Three."], [True] * 3, "within_limits"),
    ],
)
def test_each_forms_limits_are_measured_in_code(platform, form, texts, starts, status):
    shape = Brief(platform=platform, format=form).shape
    assert check_length(texts, WordLimits(), shape, starts).status == status


def test_platform_shapes_are_unchanged():
    assert PLATFORMS["linkedin"].format("post").shape == Shape(max_chars=3_000)
    assert PLATFORMS["x"].format("post").shape == Shape(max_chars=280)


# --- niche

SAMPLES = [
    "Our coxless four rowed the head race on Saturday. The ergometer sessions in winter paid "
    "off, and the stroke rate stayed steady at the catch. Every crew needs a calm cox and a "
    "clean boathouse routine before the head race. Nobody skipped the warm-up, and the "
    "crew went out in the dark.",
    "Sculling teaches balance before power. On the ergometer you learn the drive; on the water "
    "you learn the catch and the recovery. Our juniors sculled twice a week in the boathouse "
    "season, and the regatta season starts soon. The first outing of the year is always slow, "
    "and that is fine.",
    "A regatta is long days and short races. The cox calls the stroke rate, the crew answers at "
    "the catch, and the recovery decides the next stroke. Sculling or sweep, the boathouse is "
    "where the season is won. Between races the crew sits in the shade, eats, and talks "
    "about the next start.",
]
TERMS = ["ergometer", "catch", "stroke rate", "boathouse", "regatta", "sculling", "cox",
         "head race", "recovery", "crew"]  # fmt: skip


def reading(label="competitive rowing", label_examples=None, terms=TERMS, examples=None):
    return NicheReading(
        label=label,
        label_examples=label_examples
        if label_examples is not None
        else ["Our coxless four rowed the head race", "On the ergometer you learn the drive"],
        terms=[ReadTerm(term=t, examples=examples or []) for t in terms],
    )


def test_a_supported_niche_has_a_label_and_terms_each_with_a_quote():
    profile = read_profile(reading(), SAMPLES)
    assert profile.label.text == "competitive rowing" and profile.label.basis == "observed"
    assert 5 <= len(profile.terms) <= 10 and profile.complete
    for item in [profile.label, *profile.terms]:
        assert item.examples and all(
            any(e.lower() in " ".join(s.split()).lower() for s in SAMPLES) for e in item.examples
        )
        assert item.basis in ("observed", "tentative")
    assert {t.text for t in profile.terms} <= set(TERMS)


@pytest.mark.parametrize(
    "term",
    ["kayak", "rowing coach", "national champion", "I", "500m splits", "people", "rowing expert"],
)
def test_a_term_must_be_in_the_samples_and_about_the_subject(term):
    profile = read_profile(reading(terms=[term]), SAMPLES)
    assert profile.terms == []


def test_a_quote_that_isnt_in_the_samples_is_replaced_by_one_that_is():
    profile = read_profile(reading(terms=["ergometer"], examples=["I love my ergometer"]), SAMPLES)
    assert profile.terms[0].examples[0].startswith("The ergometer sessions in winter")


@pytest.mark.parametrize(
    ("label", "examples"),
    [
        ("elite rowing expert", None),  # about the person
        ("competitive rowing", ["We won the national title"]),  # not in the samples
        ("", None),
    ],
)
def test_no_label_without_support(label, examples):
    profile = read_profile(reading(label=label, label_examples=examples), SAMPLES)
    assert profile.label is None and not profile.complete
    assert profile.to_confirm[0].startswith("Your samples don't show one clear subject")


def test_too_little_evidence_leaves_the_profile_incomplete_and_asks():
    profile = read_profile(reading(terms=["ergometer", "regatta"]), SAMPLES)
    assert len(profile.terms) == 2 and not profile.complete
    assert any("Only 2 of the at least 5 terms" in n for n in profile.to_confirm)


def test_a_label_seen_in_one_sample_is_tentative():
    profile = read_profile(
        reading(label_examples=["Our coxless four rowed the head race"]), SAMPLES
    )
    assert profile.label.basis == "tentative" and not profile.complete


def test_the_author_edits_the_label_and_terms():
    profile = read_profile(reading(), SAMPLES)
    kept = profile.terms[0]
    mine = niche.edited(
        profile, "rowing clubs", [kept.text, "coxless four", "my own word"], SAMPLES
    )
    assert mine.label.basis == "author" and mine.label.text == "rowing clubs"
    assert mine.terms[0] == kept  # unchanged, with its quotes
    assert mine.terms[1].basis == "author" and mine.terms[1].examples  # found in a sample
    assert mine.terms[2].examples == [] and mine.terms[2].samples == 0
    with pytest.raises(ValueError, match="at most 10"):
        niche.edited(profile, None, [f"term {chr(97 + n)}" for n in range(11)], SAMPLES)
    cleared = niche.edited(profile, None, [], SAMPLES)
    assert cleared.label is None and cleared.terms == []


def test_learning_again_keeps_what_the_author_wrote():
    class Model:
        def ask_json(self, messages, schema, timeout_s, max_tokens, temperature=0):
            assert schema is NicheReading
            return reading()

    found = samples(SAMPLES)
    first = niche.learn(found, Model())
    mine = niche.edited(first, "rowing clubs", ["coxless four"], SAMPLES)
    again = niche.learn(found, Model(), earlier=mine)
    assert again.label.text == "rowing clubs" and again.terms[0].text == "coxless four"


def test_the_niche_is_kept_and_read_back():
    db = Database()
    profile = read_profile(reading(), SAMPLES)
    db.save_niche(profile)
    assert db.niche() == profile
    assert db.voice() is None  # a separate profile


def test_the_niche_is_never_evidence(store):
    """A sentence that brings in a niche term the sources don't use is dropped by code; the
    writer is told the niche is no source."""
    subject = NicheProfile(
        terms=[NicheItem(text="sealed sensors", basis="observed", examples=["q"], samples=2)]
    )
    claim = [("Sealed sensors are the industry standard.", "source", ["S1-4"]), FACTS[0]]
    record, composer = run(store, Brief(niche=subject), [post(claim)], READ, WRITE, DONE)
    assert [s.text for s in record.draft] == [FACTS[0][0]]
    assert "not a source and not evidence" in writer_question(composer)


@pytest.mark.parametrize(
    "text",
    [
        "As a meteorology student I tested the gauge.",  # a qualification
        "We used an anemometer to check it.",  # a tool
        "It was our weather instruments project.",  # a project, from the label
    ],
)
def test_a_sentence_that_adds_something_only_the_niche_has_is_rejected(store, text):
    subject = NicheProfile(
        label=NicheItem(text="weather instruments", basis="observed", examples=["q"], samples=2),
        terms=[NicheItem(text=t, basis="observed", examples=["q"], samples=2)
               for t in ("anemometer", "meteorology")],
    )  # fmt: skip
    assert niche.borrowed(text, DIARY, subject)
    record, _ = run(store, Brief(niche=subject), [post([(text, "source", ["S1-1"]), FACTS[0]])],
                    READ, WRITE, DONE)  # fmt: skip
    assert text not in [s.text for s in record.draft]


def test_a_niche_term_the_sources_use_may_word_a_sentence(store):
    subject = NicheProfile(
        terms=[NicheItem(text="rain gauge", basis="observed", examples=["q"], samples=2)]
    )
    assert not niche.borrowed(FACTS[0][0], DIARY, subject)
    record, _ = run(store, Brief(niche=subject), [post(FACTS)], READ, WRITE, DONE)
    assert record.draft[0].text == FACTS[0][0]


def test_a_repair_that_borrows_from_the_niche_keeps_the_original(store):
    subject = NicheProfile(
        terms=[NicheItem(text="anemometer", basis="observed", examples=["q"], samples=2)]
    )
    fix = Fix(number=1, problem="vague", text="We calibrated the anemometer.", kind="source",
              evidence_ids=["S1-1"])  # fmt: skip
    other = Fix(number=2, problem="vague", text="It sends readings by radio.", kind="source",
                evidence_ids=["S1-2"])  # fmt: skip
    material = Material(DIARY, [], [], frozenset({"S1-1", "S1-2"}))
    draft = dict(enumerate(sentences("We built the rain gauge.", "It uses radio."), start=1))
    fixes = Writer(Composer(Fixes(sentences=[fix, other]))).repair(
        "Go", "", draft, {1: "vague", 2: "vague"}, material, 30, Brief(niche=subject)
    )
    assert list(fixes) == [2]  # sentence 1 stays as it was


def test_a_niche_hashtag_goes_to_the_author_for_confirmation(store):
    subject = NicheProfile(
        terms=[NicheItem(text="weather station", basis="observed", examples=["q"], samples=2)]
    )
    answer = Post(paragraphs=[[written(*FACTS[0])]], hashtags=["#Workshop", "#WeatherStation"])
    record, _ = run(store, Brief(hashtags=True, niche=subject), [answer], READ, WRITE, DONE)
    assert record.draft[-1].text == "#Workshop #WeatherStation"
    assert record.checks[-1].status == "needs_confirmation"
    assert "#WeatherStation" in record.checks[-1].reasons[0]
    plain, _ = run(store, Brief(hashtags=True), [answer], READ, WRITE, DONE)
    assert plain.draft[-1].text == "#Workshop"  # without the niche, only the sources' words


class NicheModel:
    """The agent's scripted replies, and the niche reading; keeps what the reading was shown."""

    def __init__(self, *replies, answer=None):
        self.agent, self.answer, self.shown = Scripted(*replies), answer or reading(), []

    def chat(self, messages, tools, timeout_s):
        return self.agent.chat(messages, tools, timeout_s)

    def ask_json(self, messages, schema, timeout_s, max_tokens, temperature=0):
        assert schema is NicheReading
        self.shown.append(messages[1]["content"])
        return self.answer


def test_the_api_learns_edits_and_uses_the_niche_and_runs_never_change_it(start):
    answer = reading(terms=[*TERMS, "rain gauge"])  # "rain gauge" is only in a source
    model = NicheModel(READ, WRITE, DONE, answer=answer)
    composer = Composer(post(FACTS))
    client = start(model, writer=Writer(composer))
    assert client.get("/niche").json()["profile"] is None
    answered = client.post("/runs", json={"objective": "Go", "source_ids": ["S1"],
                                          "use_niche": True})  # fmt: skip
    assert answered.status_code == 409
    client.post("/sources/text", json={"title": "Diary", "text": DIARY, "ownership": "mine"})
    assert client.post("/niche/profile").status_code == 422  # no samples yet
    for text in SAMPLES:
        client.post("/voice/samples", json={"text": text})
    learnt = client.post("/niche/profile").json()
    assert "rain gauge" not in model.shown[0] and "rain gauge" not in {
        t["text"] for t in learnt["profile"]["terms"]
    }
    assert learnt["complete"] and not learnt["stale"]

    body = {"label": "rowing clubs", "terms": ["ergometer", "coxless four"]}
    edited = client.put("/niche/profile", json=body).json()
    assert edited["profile"]["label"]["basis"] == "author" and not edited["complete"]
    assert edited["to_confirm"]

    started = client.post("/runs", json={"objective": "Go", "source_ids": ["S1"],
                                         "use_niche": True, "emoji": "none"}).json()  # fmt: skip
    run_view = wait(client, started["id"])
    assert run_view["brief"]["niche"] and run_view["brief"]["emoji"] == "none"
    assert run_view["brief"]["emoji_level"] == "none"
    assert "coxless four" in writer_question(composer)
    assert client.get("/niche").json() == edited  # the run changed nothing
    platforms = client.get("/platforms").json()
    assert platforms[0]["formats"][0]["emoji_limits"]["post"] == 3


def test_old_runs_without_the_new_settings_still_read():
    old = Brief.model_validate({"platform": "x", "format": "thread", "hashtags": True})
    assert (old.emoji, old.niche, old.emoji_level) == ("match_voice", None, "none")


def test_a_label_of_five_words_with_an_acronym_is_kept():
    """Found on the owner's samples: the label check took only four words and ignored "AI"."""
    texts = [
        "Our team built a telemedicine platform powered by AI agents in one weekend.",
        "The project was an AI-powered content generator for small brands and shops.",
    ]
    found = read_profile(
        reading(
            label="AI and machine learning projects",
            label_examples=["powered by AI agents", "an AI-powered content generator"],
            terms=[],
        ),
        texts,
    )
    assert found.label.text == "AI and machine learning projects"
    assert found.label.basis == "observed"
