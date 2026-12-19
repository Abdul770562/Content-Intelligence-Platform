"""The author's voice: learnt from samples, kept, edited and learnt again. The model is scripted."""

import pytest

from groundwork.db import Conflict, Database
from groundwork.voice import (
    NotEnough,
    ReadTrait,
    Sample,
    Trait,
    VoiceReading,
    check_sample,
    edited,
    learn,
    measure,
    read_traits,
)

CASUAL = [
    "Shipped it! 🚀 Took me three weekends. I broke the build twice. Worth it? Totally. "
    "I'd do it again tomorrow. Here's what I learnt. Small steps win. Don't wait for perfect. "
    "Ask for help early. Test on a real phone. Then ship again next week. "
    "Fix one thing a day. Then rest.\n\n"
    "#buildinpublic #python",
    "I tried the new editor today. It's fast. Really fast! 😄 I didn't expect that. "
    "What do you use? I'm still testing it. More soon. Keep it simple, that's my rule. "
    "The search is great. The themes are fine. I miss one shortcut, though. "
    "Still worth a try, honestly.\n\n"
    "#tools #coding",
    "Coffee, laptop, a quiet morning. That's when I write best. Ever noticed that? "
    "I can't focus at night. It's just how I'm wired! ☕ Short bursts work. Then a break. "
    "Twenty minutes on, five off. I've done it for a year now. It still works. "
    "Try it once, see.\n\n"
    "#writing #focus",
]
FORMAL = [
    "Our department has completed the migration of the archive to the new storage platform, "
    "which required a careful reconciliation of metadata across three legacy systems. "
    "We documented each discrepancy and resolved it in consultation with the record owners, "
    "and we consider the resulting catalogue considerably more reliable than its predecessor. "
    "The remaining work concerns the photographs, whose descriptions were recorded inconsistently "
    "by successive volunteers and will therefore be reviewed individually, one by one, "
    "over the coming year.",
    "In the second quarter we evaluated four approaches to the scheduling problem that had "
    "constrained our laboratory for several years. We selected the approach that offered the "
    "best balance between predictability and flexibility, although it required more initial "
    "configuration than the alternatives. Its benefits became evident within a few weeks. "
    "The staff who maintain the instruments have since reported fewer conflicts, and the "
    "remaining difficulties concern weekend access rather than the allocation of equipment.",
    "We are pleased to report that the annual review of our procedures has concluded. The "
    "review identified several areas in which documentation was incomplete, and we have since "
    "addressed each of them in a systematic manner. Further refinements will follow in the "
    "coming months, in accordance with the recommendations of the external panel. We are "
    "grateful to the colleagues who contributed their time to this exercise and to the panel "
    "members, whose careful reading improved the final report in several important respects.",
]


def samples(texts):
    return [
        Sample(
            id=n, title=f"Sample {n}", text=t, words=len(t.split()), added_at="2026-12-19T00:00Z"
        )
        for n, t in enumerate(texts, start=1)
    ]


class Reader:
    """Answers the request for a voice reading and keeps what it was shown."""

    def __init__(self, *traits):
        self.traits, self.shown = list(traits), []

    def chat(self, messages, tools, timeout_s):  # no runs here
        raise AssertionError("not an agent")

    def ask_json(self, messages, schema, timeout_s, max_tokens, temperature=0):
        assert schema is VoiceReading
        self.shown.append(messages)
        return VoiceReading(traits=self.traits)


def trait(aspect, instruction, *examples):
    return ReadTrait(aspect=aspect, instruction=instruction, examples=list(examples))


def by_aspect(traits):
    return {t.aspect: t for t in traits}


# --- measured by code


def test_two_different_voices_are_measured_differently():
    casual, formal = by_aspect(measure(CASUAL)), by_aspect(measure(FORMAL))
    assert casual["sentences"].instruction.startswith("Write short sentences")
    assert formal["sentences"].instruction.startswith("Write long sentences")
    assert casual["emojis"].instruction.startswith("Use an emoji")
    assert formal["emojis"].instruction == "No emojis."
    assert casual["questions"].instruction.startswith("Ask the reader")
    assert formal["questions"].instruction.startswith("Make statements")
    assert casual["contractions"].instruction.startswith("Use contractions")
    assert formal["contractions"].instruction.startswith("Write out")
    assert casual["hashtags"].instruction == "End with a few hashtags."
    assert formal["hashtags"].instruction == "No hashtags."
    assert '"I"' in casual["person"].instruction and '"we"' in formal["person"].instruction
    assert all(t.basis == "measured" for t in [*casual.values(), *formal.values()])


def test_the_same_samples_give_the_same_measurements():
    assert measure(CASUAL) == measure(list(CASUAL))


def test_a_habit_of_one_sample_is_not_the_voice():
    texts = [CASUAL[0], FORMAL[0], FORMAL[1]]
    emojis = by_aspect(measure(texts))["emojis"]
    assert emojis.instruction.startswith("Only rarely") and emojis.basis == "tentative"


def test_samples_pasted_as_one_block_say_nothing_about_paragraphs():
    blocks = [t.replace("\n\n", " ") for t in FORMAL]
    assert "paragraphs" not in by_aspect(measure(blocks))
    split = [t.replace(". ", ".\n\n") for t in FORMAL]
    assert by_aspect(measure(split))["paragraphs"].instruction.startswith("Give almost every")


def test_one_sample_gives_only_tentative_traits():
    assert {t.basis for t in measure([FORMAL[0]])} == {"tentative"}


# --- read by the model, checked by code


def test_a_trait_needs_real_quotes_and_several_samples_to_be_observed():
    reading = VoiceReading(
        traits=[
            trait("openings", "Open with what was done, in one plain sentence.",
                  "Shipped it!", "I tried the new editor today."),  # two samples
            trait("closings", "End on a short rule of thumb that sums the post up.",
                  "Keep it simple, that's my rule."),  # one sample
            trait("tone", "Sound triumphant and describe your big award in detail.",
                  "We won the national prize."),  # not in any sample
        ]
    )  # fmt: skip
    found = by_aspect(read_traits(reading, CASUAL))
    assert (found["openings"].basis, found["openings"].samples) == ("observed", 2)
    assert (found["closings"].basis, found["closings"].samples) == ("tentative", 1)
    assert "tone" not in found


def test_the_samples_words_are_taken_out_of_instructions():
    """In a live run, "phrases like 'I'm a little embarrassed'" reached a draft as a feeling."""
    reading = VoiceReading(
        traits=[
            trait("tone", "Keep a light and friendly tone, using phrases like "
                  "'Worth it? Totally.' or "
                  "'Small steps win'.", "Small steps win.", "I tried the new editor today."),
            trait("openings", "Open with 'Shipped it!' every time.", "Shipped it!"),
        ]
    )  # fmt: skip
    found = by_aspect(read_traits(reading, CASUAL))
    assert found["tone"].instruction == "Keep a light and friendly tone."
    assert found["tone"].examples  # the quotes stay as examples, for the author
    assert "openings" not in found  # nothing is left but the quote


@pytest.mark.parametrize(
    "instruction",
    [
        "The author is an outgoing person who loves technology.",
        "Reflects a confident personality and a high intelligence.",
        "Professional and engaging.",
        "Be casual.",
    ],
)
def test_the_person_and_empty_labels_are_never_traits(instruction):
    reading = VoiceReading(traits=[trait("tone", instruction, "Shipped it!")])
    assert read_traits(reading, CASUAL) == []


def test_a_profile_says_when_it_rests_on_too_few_samples():
    reader = Reader(trait("openings", "Open with what was done, in one plain sentence.",
                          "Our department has completed the migration"))  # fmt: skip
    profile = learn(samples(FORMAL[:2]), reader)
    assert profile.limited and profile.samples == 2
    assert not learn(samples(FORMAL), reader).limited
    assert "Sample 1:" in reader.shown[0][1]["content"]


def test_too_little_writing_is_refused_with_a_reason():
    with pytest.raises(NotEnough, match="at least 150 words"):
        learn(samples(["Short. " * 30]), Reader())
    with pytest.raises(NotEnough, match="at least 40 words"):
        check_sample("Too short to say anything about a voice.")
    with pytest.raises(NotEnough, match="list or code"):
        check_sample("\n".join(f"- item number {n} with words" for n in range(20)))
    assert check_sample(f"  {FORMAL[0]}  ") == FORMAL[0]


# --- kept, edited and learnt again


def test_samples_and_the_profile_are_kept():
    db = Database()
    first = db.add_sample("Archive", FORMAL[0])
    db.add_sample("Lab", FORMAL[1])
    with pytest.raises(Conflict):
        db.add_sample("Again", FORMAL[0])
    with pytest.raises(NotEnough):
        db.add_sample("Short", "Too short.")
    db.remove_sample(first.id)
    assert [s.title for s in db.samples()] == ["Lab"]

    profile = learn(samples(FORMAL), Reader())
    db.save_voice(profile)
    assert db.voice() == profile


def test_an_edited_trait_becomes_the_authors_and_survives_learning_again():
    reader = Reader(trait("openings", "Open with the result in a single plain sentence.",
                          "Shipped it!", "I tried the new editor today."))  # fmt: skip
    profile = learn(samples(CASUAL), reader)
    traits = [t.model_copy() for t in profile.traits]
    openings = next(t for t in traits if t.aspect == "openings")
    openings.instruction = "Open with a question to the reader."
    traits.append(
        Trait(aspect="other", instruction="Never use the word synergy.", basis="observed")
    )
    mine = edited(profile, traits)
    assert [t.basis for t in mine.traits if t.aspect in ("openings", "other")] == ["author"] * 2
    assert next(t for t in mine.traits if t.aspect == "sentences").basis == "measured"

    again = learn(samples(CASUAL), reader, earlier=mine)
    openings = [t for t in again.traits if t.aspect == "openings"]
    assert [t.instruction for t in openings] == ["Open with a question to the reader."]
    assert any(t.instruction == "Never use the word synergy." for t in again.traits)


def test_a_new_sample_makes_the_profile_out_of_date(start):
    client = start(Reader(trait("openings", "Open with what was done, in one plain sentence.",
                                "Shipped it!", "I tried the new editor today.")))  # fmt: skip
    assert client.get("/voice").json() == {"samples": [], "profile": None, "stale": False}
    short = client.post("/voice/samples", json={"text": "Not enough words."})
    assert short.status_code == 422 and "40 words" in short.json()["detail"]
    for text in CASUAL[:2]:
        assert client.post("/voice/samples", json={"text": text}).status_code == 201
    assert client.post("/voice/profile").status_code == 422  # fewer than 150 words
    client.post("/voice/samples", json={"title": "Morning", "text": CASUAL[2]})
    voice = client.post("/voice/profile").json()
    assert voice["profile"]["samples"] == 3 and not voice["stale"]
    assert [s["title"] for s in voice["samples"]] == ["Sample 1", "Sample 2", "Morning"]

    traits = voice["profile"]["traits"]
    traits[0]["instruction"] = "Write very short sentences."
    voice = client.put("/voice/profile", json={"traits": traits}).json()
    assert voice["profile"]["traits"][0]["basis"] == "author"

    voice = client.post("/voice/samples", json={"text": FORMAL[0]}).json()
    assert voice["stale"]
    voice = client.delete(f"/voice/samples/{voice['samples'][-1]['id']}").json()
    assert not voice["stale"]


def test_a_model_that_fails_gives_no_profile(start):
    class Broken(Reader):
        def ask_json(self, *args, **kwargs):
            from groundwork.llm import ModelError

            raise ModelError("no answer")

    client = start(Broken())
    for text in CASUAL:
        client.post("/voice/samples", json={"text": text})
    answer = client.post("/voice/profile")
    assert answer.status_code == 503 and "couldn't read" in answer.json()["detail"]
    assert client.get("/voice").json()["profile"] is None
