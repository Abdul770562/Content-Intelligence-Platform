"""Platforms, the author's voice and their wishes in one run. Agent, writer and judge are scripted.

These tests show what each brief gives the writer and what code enforces. They can't show that a
post reads well.
"""

import pytest

from groundwork.agent.records import Sentence, check_length
from groundwork.agent.runner import run_agent
from groundwork.agent.tools import Toolbox
from groundwork.brief import Brief, for_writer, voice_text
from groundwork.config import Limits, Shape, WordLimits
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.service import run_task
from groundwork.textcheck import other_figure
from groundwork.verify import Finding, Judgement, Verifier, verify_run
from groundwork.voice import Trait, VoiceProfile
from groundwork.writer import Fixes, Post, Writer
from test_agent import DONE, Scripted, call
from test_api import wait
from test_writer import DIARY, READ, Composer, judge, post, written

WRITE = call("write_draft", idea="Water finds every gap", evidence_ids=["S1-1", "S1-3"], words=90)
FACTS = [
    ("We built the rain gauge in the school workshop.", "source", ["S1-1"]),
    ("It sends its readings over radio.", "source", ["S1-2"]),
    ("Two sensors failed in the first week.", "source", ["S1-3"]),
    ("We replaced them with sealed ones.", "source", ["S1-4"]),
]


def voice(*instructions, emojis=False, none=False):
    traits = [Trait(aspect="other", instruction=i, basis="observed") for i in instructions]
    if emojis:
        traits.append(Trait(aspect="emojis", instruction="Use an emoji now and then.",
                            basis="measured"))  # fmt: skip
    if none:
        traits.append(Trait(aspect="emojis", instruction="No emojis.", basis="measured"))
    return VoiceProfile(traits=traits, samples=3, words=400, limited=False, sample_key="k")


PLAIN = voice("Write short, plain sentences.", "Open with the result.")
STORY = voice("Tell it as a story in the order it happened.", "End with a question.")


@pytest.fixture
def store():
    s = EvidenceStore()
    s.add_text("Diary", DIARY, "mine")
    return s


def run(store, brief, answers, *replies, words=None, judged=judge):
    composer = Composer(*answers)
    verifier = Verifier(store, judged)
    record = run_agent(
        "Tell the story",
        store,
        Scripted(*replies),
        Limits(),
        verifier=verifier,
        writer=Writer(composer),
        word_limits=words,
        brief=brief,
    )
    verify_run(record, verifier)
    return record, composer


def lenient(text, passages, timeout_s):
    """Takes the first passage as support for anything, as a careless judge would."""
    return Judgement(
        reason="", claim_type="fact", contradicts=[], verdict="fully_stated",
        supports=[Finding(id=p.id, quote=p.text) for p in passages[:1]],
    )  # fmt: skip


def writer_question(composer):
    return composer.asked[0][1]["content"]


def restyle_question(composer):
    """The voice rewrite after the run (D-047), or "" if there was none."""
    return composer.restyling[0][1]["content"] if composer.restyling else ""


# --- one strategy per platform


@pytest.mark.parametrize(
    ("brief", "expected"),
    [
        (Brief(), ["Platform: LinkedIn post.", "colleagues", "two to five short paragraphs"]),
        (Brief(platform="x", format="thread"), ["Platform: X thread.", "270 characters",
                                                "One idea per post"]),
        (Brief(platform="instagram", format="carousel"), ["Platform: Instagram carousel text.",
                                                          "45 words", "first line hooks"]),
    ],
)  # fmt: skip
def test_each_platform_gives_the_writer_its_own_strategy_and_the_same_facts(store, brief, expected):
    record, composer = run(store, brief, [post(FACTS)], READ, WRITE, DONE)
    question = writer_question(composer)
    assert all(text in question for text in expected)
    material = question[question.index("Passages:") :]
    assert all(f"[S1-{n}]" in material for n in range(1, 5))  # nothing is cut for a platform
    assert record.brief == brief


def test_the_agent_is_told_which_chosen_figures_a_short_form_lost(store):
    """In a live run, an X thread left out the main result. The agent is told; it decides."""
    short = [FACTS[0], FACTS[1]]  # "Two sensors failed" from S1-3 is gone
    record, _ = run(store, Brief(platform="x", format="thread"), [post(short)], READ, WRITE, DONE)
    written_step = next(s for s in record.steps if s.tool == "write_draft")
    assert "2" in written_step.result["left_out"]
    record, _ = run(store, Brief(), [post(FACTS)], READ, WRITE, DONE)
    assert "left_out" not in next(s for s in record.steps if s.tool == "write_draft").result


def test_the_agent_plans_for_the_platform(store):
    agent = Scripted(READ, WRITE, DONE)
    brief = Brief(platform="x", format="thread", goal="explain", audience="Teachers")
    run_agent("Tell it", store, agent, verifier=Verifier(store, judge),
              writer=Writer(Composer(post(FACTS))), brief=brief)  # fmt: skip
    task = agent.seen[0][1]["content"]
    assert "Platform: X thread. A thread of 3 to 8 posts" in task
    assert "Goal of the post: explain or teach something." in task and "Readers: Teachers" in task


def test_a_thread_is_split_into_posts_between_whole_sentences(store):
    tail = (
        ", which is the part of the story that the rest of this thread keeps coming back to, "
        "over and over, until the end."  # no adverb that the sources lack (D-046)
    )
    long = [(text[:-1] + tail, kind, ids) for text, kind, ids in FACTS]
    brief = Brief(platform="x", format="thread")
    record, _ = run(store, brief, [post(long)], READ, WRITE, DONE, judged=lenient)
    assert [s.text for s in record.draft] == [t for t, _, _ in long]  # the words stay
    assert [s.starts_paragraph for s in record.draft] == [True] * 4  # two don't fit in one post
    assert record.stop_reason == "completed"


SHORT = [
    "The gauge sat on the roof.", "Rain fell in the night.", "The radio sent a reading.",
    "A sensor went quiet.", "We opened the case.", "Water had got inside.", "We dried the board.",
    "The seals were too thin.", "New seals came by post.", "We fitted them on a dry day.",
    "The readings came back.", "The gauge has kept working.",
]  # fmt: skip


def test_a_thread_of_one_sentence_posts_is_put_together_to_fit(store):
    """In a live run the writer gave 13 posts for at most 8, and the run ran out of steps."""
    answer = post(*[[(text, "source", ["S1-1"])] for text in SHORT])
    brief = Brief(platform="x", format="thread", hashtags=True)
    record, _ = run(store, brief, [answer], READ, WRITE, DONE, judged=lenient)
    assert [s.text for s in record.draft if not s.text.startswith("#")] == SHORT  # words stay
    parts = check_length([s.text for s in record.draft], brief.words, brief.shape,
                         [s.starts_paragraph for s in record.draft])  # fmt: skip
    assert parts.parts == 8 and parts.status != "wrong_parts"  # 58 words: too short, as it is


def test_hashtags_stay_at_the_end_after_a_repair(store):
    toolbox = Toolbox(store, Limits(), brief=Brief(hashtags=True))
    tags = Sentence(text="#RainGauge", kind="other", evidence_ids=[])
    first = Sentence(text=FACTS[0][0], kind="fact", evidence_ids=["S1-1"])
    added = Sentence(text=FACTS[1][0], kind="fact", evidence_ids=["S1-2"])
    toolbox._replace_all([[first], [tags], [added]])
    assert [s.text for s in toolbox.draft] == [FACTS[0][0], FACTS[1][0], "#RainGauge"]


def test_the_agent_is_told_when_two_sentences_make_the_same_point(store):
    twice = [*FACTS, ("The rain gauge took shape over many evenings in a workshop.",
                      "source", ["S1-1"])]  # fmt: skip
    record, _ = run(store, Brief(), [post(twice)], READ, WRITE, DONE, judged=lenient)
    result = next(s for s in record.steps if s.tool == "write_draft").result
    assert result["repeats"].startswith("Sentences 1 and 5 may make the same point")
    record, _ = run(store, Brief(), [post(FACTS)], READ, WRITE, DONE, judged=lenient)
    assert "repeats" not in next(s for s in record.steps if s.tool == "write_draft").result


def test_a_post_that_is_too_long_even_alone_keeps_the_thread_from_being_finished(store):
    endless = (FACTS[0][0][:-1] + ", " + "and then some more words about it" * 8 + ".",
               "source", ["S1-1"])  # fmt: skip
    brief = Brief(platform="x", format="thread")
    record, _ = run(store, brief, [post([endless, *FACTS[1:]])], READ, WRITE, DONE,
                    judged=lenient)  # fmt: skip
    note = next(s for s in record.steps if s.tool == "write_draft").result["length"]["note"]
    assert note.startswith("Post 1 is too long even alone")
    assert record.stop_reason == "incomplete"


@pytest.mark.parametrize(
    ("texts", "starts", "shape", "status"),
    [
        (["a " * 150], [True], Shape(max_chars=280), "too_long"),
        (["One.", "Two.", "Three."], [True] * 3, Shape(min_parts=3, max_parts=8), "within_limits"),
        (["One.", "Two."], [True, True], Shape(min_parts=3, max_parts=8), "wrong_parts"),
        (["word " * 50, "Two.", "Three."], [True] * 3,
         Shape(min_parts=3, part_max_words=45, max_parts=10), "wrong_parts"),
        (["One.", "Two.", "Three.", "#AI #RAG"], [True] * 4,
         Shape(min_parts=3, max_parts=3), "within_limits"),  # hashtags join the last post
    ],
)  # fmt: skip
def test_platform_limits_are_measured_in_code(texts, starts, shape, status):
    assert check_length(texts, WordLimits(), shape, starts).status == status


def test_hashtags_are_not_words_of_the_post():
    length = check_length(["It rained.", "#Weather #Rain"], WordLimits(max_words=2))
    assert (length.words, length.status) == (2, "within_limits")


# --- hashtags and emojis


def test_hashtags_only_when_asked_and_only_from_the_sources(store):
    # Code makes them from the sources' key phrases; the writer's own tags are ignored (D-047).
    log = EvidenceStore()
    text = "The rain gauge was built with Python. The rain gauge works with Python 3."
    log.add_text("Log", text, "mine")
    tags = ["#Award", "#Winners"]
    built = ("The rain gauge was built with Python.", "source", ["S1-1"])
    answer = Post(paragraphs=[[written(*built)]], hashtags=tags)
    write = call("write_draft", idea="The gauge", evidence_ids=["S1-1"], words=40)
    asked, composer = run(log, Brief(hashtags=True), [answer], READ, write, DONE)
    assert asked.draft[-1].text == "#RainGauge #Python"
    assert asked.checks[-1].status == "not_checked"
    assert "No hashtags: leave `hashtags` empty" in writer_question(composer)

    inline = post([("We built the #RainGauge in the workshop.", "source", ["S1-1"])])
    inline.hashtags = ["#Radio"]
    plain, composer = run(store, Brief(), [inline], READ, WRITE, DONE)
    assert [s.text for s in plain.draft] == ["We built the RainGauge in the workshop."]
    assert "No hashtags" in writer_question(composer)


def test_a_hashtag_that_no_source_backs_needs_the_author():
    store = EvidenceStore()
    store.add_text("Diary", DIARY, "mine")
    verifier = Verifier(store, judge)
    tags = Sentence(text="#RainGauge #Winners", kind="other", evidence_ids=[])
    check = verifier.check(tags, store.units, 30)
    assert check.status == "needs_confirmation" and "#Winners" in check.reasons[0]


@pytest.mark.parametrize(
    ("brief", "kept"),
    [
        (Brief(emoji="none"), "We built it in the workshop."),
        # D-044: the writer's emojis always go; code places neutral ones after the run.
        (Brief(), "We built it in the workshop."),  # match_voice, nothing measured: none
        (Brief(platform="instagram", format="caption"), "We built it in the workshop."),
        (Brief(platform="instagram", format="caption", voice=voice("Short.", emojis=False,
                                                                     none=True)),
         "We built it in the workshop."),  # the voice measured no emojis
        # D-047: a factual sentence is marked at its start, never at its end.
        (Brief(voice=voice("Short.", emojis=True)), "🛠 We built it in the workshop."),
        (Brief(emoji="few"), "🛠 We built it in the workshop."),
        (Brief(emoji="expressive"), "🛠 We built it in the workshop."),
    ],
)  # fmt: skip
def test_only_emojis_that_say_nothing_and_only_where_they_belong(store, brief, kept):
    answer = post([("We built it in the workshop 🏆. 👇", "source", ["S1-1"])])
    record, _ = run(store, brief, [answer], READ, WRITE, DONE)
    assert record.draft[0].text == kept


# --- the author's voice


def test_different_voices_give_the_writer_different_instructions(store):
    _, plain = run(store, Brief(voice=PLAIN), [post(FACTS)], READ, WRITE, DONE)
    _, story = run(store, Brief(voice=STORY), [post(FACTS)], READ, WRITE, DONE)
    _, none = run(store, Brief(), [post(FACTS)], READ, WRITE, DONE)
    # The first draft says what the passages say; the voice comes in the rewrite (D-047).
    assert "The author's voice" not in writer_question(plain)
    assert "Open with the result." in restyle_question(plain)
    assert "End with a question." in restyle_question(story)
    assert "Open with the result." not in restyle_question(story)
    assert restyle_question(none) == ""
    assert "never what happened" in restyle_question(plain)


def test_the_authors_wishes_come_before_the_voice(store):
    brief = Brief(voice=STORY, tone="No questions, please.", audience="Parents")
    assert "They come before the voice and the platform" in for_writer(brief)
    _, composer = run(store, brief, [post(FACTS)], READ, WRITE, DONE)
    assert "No questions, please., which" not in restyle_question(composer)
    assert "wish for this post, which comes before the voice: No questions, please." in (
        restyle_question(composer)
    )


def test_a_tentative_trait_is_marked_as_such():
    profile = voice("Use dashes.")
    profile.traits[0].basis = "tentative"
    assert "Use dashes. (seen once; use lightly)" in voice_text(profile)


def test_the_voice_never_reaches_the_checker(store):
    seen = []

    def watching(text, passages, timeout_s):
        seen.append(text + " ".join(p.text for p in passages))
        return judge(text, passages, timeout_s)

    profile = voice("Write like a sports commentator.")
    profile.traits[0].examples = ["What a match it was"]
    run(store, Brief(voice=profile), [post(FACTS)], READ, WRITE, DONE, judged=watching)
    assert seen and not any("commentator" in s or "What a match" in s for s in seen)


def test_the_writer_gets_the_voice_without_its_quotes():
    """Quoted samples lent the writer their situations in live runs; only instructions go."""
    profile = voice("Open with a question to the reader.")
    profile.traits[0].examples = ["Ever had a week where nothing works"]
    text = voice_text(profile)
    assert "Open with a question to the reader." in text
    assert "Ever had a week" not in text
    assert "use only one the passages tell" in text


@pytest.mark.parametrize(
    ("text", "claim"),
    [
        ("That outcome felt like a setback.", True),  # seen in a live run, unflagged before
        ("The team was so proud of the result.", True),
        ("It was a bittersweet day.", True),
        ("They loved the challenge of sorting without screens.", True),  # live run, unchecked
        ("Many students enjoyed the paper puzzles most.", True),
        ("Did you ever feel that the process mattered more?", False),  # a question to readers
        ("Feel free to share your own story.", False),
        ("Learning comes from the process itself.", False),
    ],
)
def test_a_stated_feeling_is_a_claim_even_without_i_or_we(store, text, claim):
    record, _ = run(store, Brief(voice=STORY), [post([FACTS[0], (text, "thought", [])])],
                    READ, WRITE, DONE)  # fmt: skip
    assert (record.draft[1].kind == "fact") is claim
    if claim:  # needs the author's own source; the judge here finds none
        assert record.checks[1].flagged


def test_a_voice_that_reflects_cannot_add_an_experience(store):
    """A writer that follows a reflective voice too far invents a feeling. It stays flagged."""
    invented = ("I was thrilled and proud of the whole team.", "thought", [])
    record, _ = run(store, Brief(voice=STORY), [post([FACTS[0], invented])], READ, WRITE, DONE)
    assert record.draft[1].kind == "experience"
    assert record.checks[1].flagged
    assert record.stop_reason == "completed_with_flags"


# --- quality checks in code


def test_stock_phrases_are_reworded_only_if_the_new_text_passes(store):
    stock = ("Building it was a game-changer for the school workshop.", "source", ["S1-1"])
    plain = ("The school workshop is where the rain gauge took shape.", "source", ["S1-1"])
    reworded = Fixes(sentences=[{"number": 1, "problem": "", **written(*plain)}])
    composer = Composer(post([stock, FACTS[2]]), reworded, rewords=True)
    toolbox = Toolbox(store, Limits(), Verifier(store, lenient), writer=Writer(composer))
    toolbox.retrieved = dict(store.units)
    toolbox.run("write_draft", toolbox.parse("write_draft", WRITE.tool_calls[0].arguments))
    assert [s.text for s in toolbox.draft] == [plain[0], FACTS[2][0]]
    assert 'stock phrase "game-changer"' in composer.asked[1][1]["content"]


# --- stored and shown


def test_a_run_keeps_its_brief_and_voice():
    db = Database()
    db.add_text("Diary", DIARY, "mine")
    brief = Brief(platform="instagram", format="carousel", hashtags=True, voice=PLAIN,
                  audience="Parents", goal="story")  # fmt: skip
    composer = Composer(post(*[[f] for f in FACTS]))
    run_id = run_task(db, "Go", ["S1"], Scripted(READ, WRITE, DONE), judge,
                      writer=Writer(composer), brief=brief)  # fmt: skip
    record = db.run(run_id)
    assert record.brief == brief
    assert [s.starts_paragraph for s in db.draft(run_id)] == [True] * 4


def test_the_api_takes_a_brief_and_still_takes_old_requests(start):
    composer = Composer(*[post(FACTS)] * 3)
    client = start(READ, WRITE, DONE, writer=Writer(composer))
    client.post("/sources/text", json={"title": "Diary", "text": DIARY, "ownership": "mine"})
    platforms = client.get("/platforms").json()
    assert [p["key"] for p in platforms] == ["linkedin", "x", "instagram"]
    assert [f["key"] for f in platforms[1]["formats"]] == ["post", "thread"]

    old = client.post("/runs", json={"objective": "Go", "source_ids": ["S1"]}).json()
    body = {"objective": "Go", "source_ids": ["S1"], "platform": "x", "format": "thread",
            "audience": "Teachers", "hashtags": True}  # fmt: skip
    new = client.post("/runs", json=body).json()

    first, second = wait(client, old["id"]), wait(client, new["id"])
    assert first["brief"]["label"] == "LinkedIn post" and not first["brief"]["voice"]
    assert (second["brief"]["label"], second["brief"]["audience"]) == ("X thread", "Teachers")
    draft = client.get(f"/runs/{new['id']}/draft").json()
    assert draft["length"]["shape"]["part_label"] == "post"
    assert (draft["length"]["min_words"], draft["length"]["max_words"]) == (90, 350)

    for bad in ({"platform": "myspace"}, {"platform": "x", "format": "reel"}):
        answer = client.post("/runs", json={"objective": "Go", "source_ids": ["S1"]} | bad)
        assert answer.status_code == 422
    answer = client.post("/runs", json={"objective": "Go", "source_ids": ["S1"], "use_voice": True})
    assert answer.status_code == 409


def test_the_author_can_start_a_new_post_of_a_thread(start):
    client = start(READ, WRITE, DONE, writer=Writer(Composer(post(FACTS))))
    client.post("/sources/text", json={"title": "Diary", "text": DIARY, "ownership": "mine"})
    body = {"objective": "Go", "source_ids": ["S1"], "platform": "x", "format": "thread"}
    run_id = client.post("/runs", json=body).json()["id"]

    wait(client, run_id)
    sentences = client.get(f"/runs/{run_id}/draft").json()["sentences"]
    edits = [{"id": s["id"], "text": s["text"]} for s in sentences]
    edits.append({"text": "The new seals held all winter.", "starts_paragraph": True})
    draft = client.put(f"/runs/{run_id}/draft", json={"sentences": edits}).json()
    assert draft["sentences"][-1]["starts_paragraph"] is True


# --- found in the owner's test set of 2026-12-19


@pytest.mark.parametrize(
    ("source", "text", "status"),
    [
        # Seen in four of seven live drafts, always accepted by the checker.
        ("Several children said that this was their favourite session.",
         "Many children called it their favourite session.", "unsupported"),
        ("Some volunteers stayed late.", "All the volunteers stayed late.", "unsupported"),
        ("Most children shared a laptop in pairs.", "Most children shared a laptop.", "supported"),
        ("Several children said that this was their favourite session.",
         "Several children said it was their favourite.", "supported"),
    ],
)  # fmt: skip
def test_a_sentence_cannot_say_more_people_than_the_source(source, text, status):
    store = EvidenceStore()
    store.add_text("Notes", source, "mine")
    check = Verifier(store, lenient).check(
        Sentence(text=text, kind="fact", evidence_ids=["S1-1"]), ["S1-1"], 30
    )
    assert check.status == status


@pytest.mark.parametrize(
    ("source", "text", "status"),
    [
        # Seen in a live run: the fact is right, the feeling came from a voice sample.
        ("The Wi-Fi failed in week three.", "I am embarrassed the Wi-Fi failed in week three.",
         "needs_confirmation"),
        ("The Wi-Fi failed in week three.", "The children were thrilled the Wi-Fi failed.",
         "unsupported"),
        ("I was embarrassed when the Wi-Fi failed.", "I was embarrassed that the Wi-Fi failed.",
         "supported"),
        ("The Wi-Fi failed in week three.", "The Wi-Fi failed in week three.", "supported"),
    ],
)  # fmt: skip
def test_a_feeling_needs_a_source_that_has_it(source, text, status):
    store = EvidenceStore()
    store.add_text("Notes", source, "mine")
    check = Verifier(store, lenient).check(
        Sentence(text=text, kind="experience", evidence_ids=["S1-1"]), ["S1-1"], 30
    )
    assert check.status == status


@pytest.mark.parametrize(
    ("text", "status"),
    [
        # Part of the group, which the newsletter doesn't mention: not a disagreement.
        ("By the end, 11 children had finished a small game in Scratch.", "supported"),
        # The same count with another number still disagrees.
        ("By the end, 22 children had finished a small game in Scratch.", "conflicting"),
    ],
)
def test_a_count_of_part_of_a_group_is_not_another_figure_for_it(text, status):
    """Both code paths: figures the judge quotes, and figures a follow-up answer names."""
    notes = "By the end, 11 children had finished a small game in Scratch."
    if status == "supported":
        assert not other_figure(text, "The club was attended by 22 children.")
    else:
        assert other_figure(text, notes)
    store = EvidenceStore()
    store.add_text("Notes", "By the end, 11 children had finished a small game in Scratch.", "mine")
    store.add_text("Newsletter", "The club was attended by 22 children.", "someone_else")

    def both(sentence, passages, timeout_s):
        return Judgement(
            reason="", claim_type="fact", contradicts=[], verdict="fully_stated",
            supports=[Finding(id=p.id, quote=p.text) for p in passages],
        )  # fmt: skip

    check = Verifier(store, both).check(
        Sentence(text=text, kind="fact", evidence_ids=["S1-1"]), ["S1-1", "S2-1"], 30
    )
    assert check.status == status
