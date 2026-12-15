"""Images and recordings: reading, kinds of evidence, locations, and what they can support.

The models are scripted. How well the real ones read is measured on real files, not here.
"""

import io
import math
import struct
import wave
from fractions import Fraction

import av
import numpy as np
import pytest

from groundwork.agent.records import Sentence
from groundwork.agent.tools import Toolbox
from groundwork.config import Limits, SpeechSettings
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.ingest import IngestError
from groundwork.llm import ModelError, ModelTimeout
from groundwork.media import (
    IMAGE_READING,
    MAX_SIDE,
    ImageReading,
    MediaReader,
    Word,
    prepare_image,
)
from groundwork.verify import Finding, Judgement, Look, ModelJudge, Verifier


def png(width=40, height=20):
    frame = av.VideoFrame.from_ndarray(np.zeros((height, width, 3), np.uint8), format="rgb24")
    encoder = av.CodecContext.create("png", "w")
    encoder.width, encoder.height, encoder.pix_fmt = width, height, "rgb24"
    encoder.time_base = Fraction(1, 1)
    return b"".join(map(bytes, [*encoder.encode(frame), *encoder.encode(None)]))


def wav(seconds=1.0, rate=8_000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        tone = (int(9_000 * math.sin(n / 5)) for n in range(int(seconds * rate)))
        file.writeframes(b"".join(struct.pack("<h", n) for n in tone))
    return buffer.getvalue()


REPORT = {
    "visible_text": [
        "Key Findings",
        "60",
        "50",
        "The gain is not established for all roles,",
        "and no overall percentage was calculated.",
        "Before AI",
        "80m",
    ],
    "labelled_values": [
        {"label": "Before AI", "value": "80m"},
        {"label": "Before AI", "value": "47h"},
    ],
    "description": ["A printed page.", "It says that 60 people took part."],
}
SPEECH = " I ran a trial. One report gave 50 minutes. A later report mentioned 60 minutes."


class ImageModel:
    def __init__(self, answer=REPORT):
        self.answer = answer
        self.asked = []

    def ask_json(self, messages, schema, timeout_s, max_tokens=1_024):
        self.asked.append(messages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return schema.model_validate({"kind": "other"} | self.answer)


def speaks(text=SPEECH, language="en"):
    words = text.split()
    return lambda sound: (language, [Word(f" {w}", n, n + 0.5) for n, w in enumerate(words)])


def reader(answer=REPORT, transcribe=None, **speech):
    return MediaReader(ImageModel(answer), SpeechSettings(**speech), transcribe or speaks())


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path)
    yield database
    database.close()


# --- images


def test_written_text_and_description_are_kept_apart(db):
    source = db.add_file(png(), "page.png", "someone_else", media=reader())
    assert (source.kind, source.details) == (
        "image",
        {"width": 40, "height": 20, "reading": IMAGE_READING, "image_kind": "other"},
    )
    assert [(u.kind, u.text) for u in db.evidence([source.id])] == [
        ("visible_text", "Key Findings"),
        ("visible_text", "60 50"),  # an axis, not a claim
        (
            "visible_text",
            "The gain is not established for all roles, and no overall percentage was calculated.",
        ),
        ("visible_text", "Before AI"),
        ("visible_text", "80m"),
        # The value 47h isn't written in the image, and a description may not state figures.
        ("ai_description", 'The image shows the value "80m" for "Before AI".'),
        ("ai_description", "A printed page."),
    ]


def test_a_large_image_is_scaled_down():
    data, size = prepare_image(png(4_000, 1_000), "png_pipe")
    assert size == (4_000, 1_000)
    with av.open(io.BytesIO(data), format="png_pipe") as image:
        assert image.streams.video[0].codec_context.width == MAX_SIDE


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (ModelTimeout("slow"), "too long"),
        (ModelError("not running"), "not running"),
        ({"visible_text": [], "labelled_values": [], "description": []}, "nothing to describe"),
    ],
)
def test_a_failed_reading_stores_nothing(db, answer, message):
    with pytest.raises(IngestError, match=message):
        db.add_file(png(), "page.png", "mine", media=reader(answer))
    assert db.sources() == []


# --- recordings


def test_speech_keeps_its_time(db):
    source = db.add_file(wav(), "note.wav", "mine", media=reader())
    assert (source.kind, source.details["seconds"]) == ("audio", 1.0)
    assert [(u.kind, u.text, u.start_seconds, u.end_seconds) for u in db.evidence(["S1"])] == [
        ("speech", "I ran a trial.", 0, 3.5),
        ("speech", "One report gave 50 minutes.", 4, 8.5),
        ("speech", "A later report mentioned 60 minutes.", 9, 14.5),
    ]


@pytest.mark.parametrize(
    ("transcribe", "options", "message"),
    [
        (speaks(""), {}, "No speech"),
        (speaks(language="fr"), {}, "another language"),
        (speaks(), {"max_seconds": 0.5}, "longer than"),
    ],
)
def test_recordings_that_cannot_be_used(transcribe, options, message):
    settings = SpeechSettings.model_construct(**{"name": "base", "max_seconds": 900, **options})
    media = MediaReader(ImageModel(), settings, transcribe)
    with pytest.raises(IngestError, match=message):
        media.read(wav(), "note.wav")


def test_a_missing_speech_model_is_reported_and_not_downloaded():
    media = MediaReader(ImageModel(), SpeechSettings(name="no-such-model"))
    with pytest.raises(IngestError, match="isn't on this computer"):
        media.read(wav(), "note.wav")


# --- files


PLAYLIST = b"#EXTM3U\n#EXTINF:1,\nfile:///c:/secret.wav\n"


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (b"", "a.png"),
        (b"text", "a.png"),
        (PLAYLIST, "a.png"),
        (wav(), "a.jpg"),
        (PLAYLIST, "a.mp4"),
        (PLAYLIST, "a.mp3"),
        (png(), "a.wav"),
    ],
)
def test_the_content_must_match_the_extension(data, name):
    with pytest.raises(IngestError):
        reader().read(data, name)


def test_the_same_file_is_read_once(db):
    media = reader()
    first = db.add_file(png(), "page.png", "mine", media=media)
    assert db.add_file(png(), "copy.png", "mine", media=media) == first
    assert len(media._model.asked) == 1
    with pytest.raises(IngestError, match="other ownership"):
        db.add_file(png(), "page.png", "someone_else", media=media)


def test_the_original_can_be_shown_and_played(start):
    client = start(media=reader())
    for name, data, kind in (
        ("page.png", png(), "image/png"),
        ("note.wav", wav(), "audio/wav"),
    ):
        source = client.post(f"/sources/file?name={name}&ownership=mine", content=data).json()
        answer = client.get(f"/sources/{source['id']}/file")
        assert (answer.content, answer.headers["content-type"]) == (data, kind)
        assert answer.headers["x-content-type-options"] == "nosniff"
    part = client.get("/sources/S2/file", headers={"Range": "bytes=0-3"})
    assert (part.status_code, part.content) == (206, b"RIFF")


def test_only_images_and_recordings_are_served(start):
    client = start(media=reader())
    client.post("/sources/file?name=a.txt&ownership=mine", content=b"Some text.")
    assert client.get("/sources/S1/file").status_code == 404
    assert client.get("/sources/S9/file").status_code == 404


def test_without_a_reader_the_file_is_refused(start):
    answer = start().post("/sources/file?name=page.png&ownership=mine", content=png())
    assert answer.status_code == 422


# --- use as evidence


def store_with(db, *sources):
    media = reader()
    for data, name, ownership in sources:
        db.add_file(data, name, ownership, media=media)
    return EvidenceStore(db, [s.id for s in db.sources()])


def check(store, text, quote, verdict="fully_stated"):
    def judge(*_):
        found = [Finding(id=u.id, quote=u.text) for u in store.units.values() if quote in u.text]
        return Judgement(
            reason="", claim_type="fact", contradicts=[], supports=found, verdict=verdict
        )

    sentence = Sentence(text=text, kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 5).status


def test_the_agent_is_told_what_a_passage_is(db):
    store = store_with(db, (png(), "page.png", "mine"), (wav(), "note.wav", "mine"))
    toolbox = Toolbox(store, Limits())
    call = lambda name, **args: toolbox.run(name, toolbox.parse(name, args))  # noqa: E731
    assert [s["kind"] for s in call("list_sources")["sources"]] == ["image", "audio"]
    [spoken] = call("search_evidence", query="trial")["passages"]
    assert "recording" in spoken["note"]
    [described] = call("search_evidence", query="printed page")["passages"]
    assert "Never add who people are" in described["note"]


def test_text_in_an_image_can_support_a_fact_but_a_description_cannot(db):
    store = store_with(db, (png(), "page.png", "someone_else"))
    assert check(store, "No overall percentage was calculated.", "no overall") == "supported"
    assert check(store, "The page was printed.", "A printed page") == "needs_confirmation"
    assert check(store, "Before AI it took 80m.", "shows the value") == "needs_confirmation"


@pytest.mark.parametrize(
    ("ownership", "status"), [("mine", "supported"), ("someone_else", "needs_confirmation")]
)
def test_speech_backs_i_only_if_the_recording_is_the_authors(db, ownership, status):
    store = store_with(db, (wav(), "note.wav", ownership))
    assert check(store, "I ran a trial.", "I ran a trial") == status


def test_a_figure_that_a_later_report_disputes(db):
    store = store_with(db, (wav(), "note.wav", "mine"))
    assert check(store, "The time fell to 50 minutes.", "One report") == "conflicting"
    both = "One report gave 50 minutes and a later one 60 minutes."
    assert check(store, both, "report") == "supported"


# --- wording that the real recording and images brought up


@pytest.mark.parametrize(
    ("source", "text", "status"),
    [
        ("It fell to 50–60 minutes.", "It fell to 50 minutes.", "unsupported"),
        ("It fell to 50-60h.", "It fell to 60h.", "unsupported"),
        ("It fell to 50–60 minutes.", "It fell to 50-60 minutes.", "supported"),
        ("It fell to 50–60 minutes.", "It fell to at most 60 minutes.", "supported"),
        (
            "It fell to 50–60 minutes, and once to 50 minutes.",
            "It once fell to 50 minutes.",
            "supported",
        ),
        (
            "It fell from 80 minutes to 50 minutes. A later note suggests 60 minutes.",
            "It took 80 minutes at first.",
            "supported",
        ),
        (
            "It fell from 80 minutes to 50 minutes. A later note suggests 60 minutes.",
            "It fell from 80 to 50 minutes.",
            "conflicting",
        ),
        ("It took 50 minutes. The way back took 60.", "It took 50 minutes.", "supported"),
        ("It took 50 minutes. Another report covers 2 towns.", "It took 50 minutes.", "supported"),
        (
            "Saying so would be wrong if the trial had 8 pupils.",
            "The trial had 8 pupils.",
            "unsupported",
        ),
        ("If it rained, we would close at 6.", "We close at 6.", "unsupported"),
        ("I believe that tools help.", "Mara Field believes that tools help.", "unsupported"),
        ("I believe that tools help.", "Mara believes that tools help.", "unsupported"),
        ("I believe that tools help.", "I believe that tools help.", "supported"),
        ("I believe that tools help.", "The author believes that tools help.", "supported"),
        ("I, Mara Field, say tools help.", "Mara Field says that tools help.", "supported"),
        ("Mara Field ran the trial.", "Mara Field ran the trial.", "supported"),
    ],
)
def test_wording(source, text, status):
    store = EvidenceStore()
    store.add_text("Source", source, "mine")
    assert check(store, text, next(iter(store.units.values())).text) == status


@pytest.mark.parametrize(
    "text", ["The trial had only 8 pupils.", "The trial had only 8 pupils, not 90 pupils."]
)
def test_another_quote_does_not_settle_what_was_only_supposed(text):
    store = EvidenceStore()
    supposed = "Saying 90 pupils would be wrong if the trial had only 8 pupils."
    store.add_text("Source", f"{supposed} The time fell by 18 minutes.", "mine")
    assert check(store, text, "") == "unsupported"
    store.add_text("List", "The trial had only 8 pupils, and never 90 pupils.", "mine")
    assert check(store, text, "") == "supported"


# --- five wrong results from the first drafts about the real files

SPOKEN = (
    "One log gives 50 minutes for the crossing. A later report has 60 minutes, and the two "
    "disagree, so we shouldn't assume that the crossing was exactly 50 minutes. "
    "There was no second boat to prove that the new engine alone caused the change."
)
PRINTED = (
    "Boat B took 60 minutes. The average crossing time fell from 80 minutes to 50 minutes. "
    "A later note, though, gives 60 minutes on some days."
)


@pytest.mark.parametrize(
    ("source", "text", "status"),
    [
        # 1. An added rate
        (SPOKEN, "One report gave 50 minutes per week and a later one 60 minutes.", "unsupported"),
        (SPOKEN, "One report gave 50 minutes weekly, and a later one 60 minutes.", "unsupported"),
        (SPOKEN, "One report gave 50 minutes and a later one 60 minutes.", "supported"),
        ("The weekly report took 50 minutes.", "The report took 50 minutes a week.", "unsupported"),
        ("I work 50 minutes a week.", "I work 50 minutes per week.", "supported"),
        ("I work 50 minutes weekly.", "I work 50 minutes each week.", "supported"),
        ("We had weekly sales of 50 pots.", "We sold 50 pots a week.", "supported"),
        ("We built 2 walls in seven days.", "We built 2 walls in a week.", "supported"),
        # 2. "Shouldn't assume" turned into a denial
        (SPOKEN, "With 50 and 60 minutes, the crossing wasn't exactly 50 minutes.", "unsupported"),
        (SPOKEN, "With 60 minutes too, the crossing was not 50 minutes.", "unsupported"),
        (
            SPOKEN,
            "With 50 and 60 minutes, we shouldn't assume the crossing was exactly 50 minutes.",
            "supported",
        ),
        ("It isn't clear whether the roof leaks.", "The roof doesn't leak.", "unsupported"),
        ("I can't say if it is new. It isn't new.", "It is not new.", "supported"),
        # 3. Something else named as the only cause
        (
            SPOKEN,
            "There was no second boat to prove that the sail alone caused the change.",
            "unsupported",
        ),
        (
            SPOKEN,
            "No second boat could establish that the steering system alone caused the change.",
            "unsupported",
        ),
        (
            SPOKEN,
            "There was no second boat to show that the new engine alone caused it.",
            "supported",
        ),
        (SPOKEN, "No second boat showed that the engine alone caused it.", "supported"),
        ("I went alone to Rome.", "I travelled alone to Rome.", "supported"),
        # 4 and 5. Two figures that the sources report, wrongly called a conflict
        (
            PRINTED,
            "Boat A shows 50 minutes while other sources suggest 60 minutes on some days.",
            "supported",
        ),
        (
            PRINTED,
            "Boat B shows 60 minutes, while the average crossing time fell to 50 minutes in "
            "other cases.",
            "supported",
        ),
        (PRINTED, "The average time fell from 80 to 50 minutes.", "conflicting"),
        (
            "The average crossing time fell from 80 to 50 minutes. It rained. Boat B took 60 "
            "minutes.",
            "The average crossing time fell from 60 to 50 minutes.",
            "conflicting",
        ),
        (PRINTED, "The average crossing time fell to 25 minutes.", "contradicted"),
        (
            "Average crossing time fell from 80 minutes to 50 minutes.",
            "The average crossing time fell from 80 minutes to 60 minutes.",
            "contradicted",
        ),
        (
            "Average crossing time fell from 80 minutes to 50 minutes.",
            "The average crossing time fell from 40 minutes to 50 minutes.",
            "contradicted",
        ),
    ],
)
def test_the_five_wrong_results(source, text, status):
    store = EvidenceStore()
    store.add_text("Source", source, "mine")
    assert check(store, text, "") == status


def test_the_schema_puts_text_before_the_description():
    assert list(ImageReading.model_fields) == [
        "kind",
        "visible_text",
        "labelled_values",
        "description",
        "guesses",
    ]


# --- sentences about what an image shows are compared with the image itself

PHOTO = {
    "visible_text": [],
    "labelled_values": [],
    "description": ["Three people stand around a bicycle.", "A person in a blue coat kneels."],
    "guesses": ["They may be repairing it."],
}


class Eyes:
    """A judge that finds support in the notes with `quote`, and looks with a fixed answer."""

    def __init__(self, store, quote, verdict="visible", seen="Three people.", against=False):
        self.store, self.quote, self.against = store, quote, against
        self.answer = Look(seen=seen, beyond="A part isn't visible.", verdict=verdict)
        self.pictures = []

    def __call__(self, *_):
        found = [
            Finding(id=u.id, quote=u.text)
            for u in self.store.units.values()
            if self.quote and self.quote in u.text
        ]
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=found if self.against else [],
            supports=[] if self.against else found,
            verdict="contradicted" if self.against else "fully_stated",
        )

    def look(self, sentence, picture, timeout_s):
        self.pictures.append(picture)
        return self.answer


@pytest.fixture
def photo(db):
    db.add_file(png(), "photo.png", "someone_else", media=reader(PHOTO))
    return EvidenceStore(db, ["S1"])


def see(store, text, quote="people", cites=("S1-1",), **look):
    eyes = Eyes(store, quote, **look)
    sentence = Sentence(text=text, kind="fact", evidence_ids=list(cites))
    return Verifier(store, eyes).check(sentence, store.units, 5), eyes


def test_guesses_are_never_stored(photo):
    assert [u.text for u in photo.units.values()] == PHOTO["description"]


def test_what_the_image_shows_is_supported_by_the_image(photo):
    result, eyes = see(photo, "The photo shows three people around a bicycle.")
    assert (result.status, result.reasons) == ("supported", [])
    assert [q.evidence_id for q in result.supporting] == ["S1-1"]  # leads to the image
    assert eyes.pictures == [png()]  # the original, not the notes


def test_a_visible_detail_that_the_notes_leave_out_is_supported(photo):
    result, _ = see(photo, "One person in the photo holds a pump.", quote="")
    assert result.status == "supported"
    assert result.supporting[0].evidence_id == "S1-1"


def test_the_image_decides_when_a_note_is_wrong(photo):
    result, _ = see(photo, "The photo shows three people.", against=True)
    assert result.status == "supported"


@pytest.mark.parametrize(
    ("verdict", "status"), [("wrong", "contradicted"), ("beyond", "unsupported")]
)
def test_the_notes_cannot_outvote_the_image(photo, verdict, status):
    result, _ = see(photo, "Three people stand around a bicycle.", verdict=verdict)
    assert result.status == status


def test_a_number_that_nobody_counted_is_not_supported(photo):
    result, _ = see(photo, "The photo shows 50 people.")
    assert (result.status, result.reasons) == ("unsupported", ["Not seen in the image: 50."])


def test_a_count_is_left_to_the_look_at_the_image(photo):
    assert see(photo, "One person kneels while two stand.")[0].status == "supported"


@pytest.mark.parametrize(
    "text",
    [
        "Three engineers stand around a bicycle.",
        "The photo shows a team around a bicycle.",
        "The manager in the photo kneels.",
        "Three friends stand around a bicycle.",
        "The photo shows an experienced person with a bicycle.",
        "The photo shows three proud people.",
        "The people in the photo discuss a repair.",
        "The photo shows three European people.",
        "This is a stock photo of three people.",
    ],
)
def test_who_people_are_is_never_supported_by_how_they_look(photo, text):
    result, _ = see(photo, text)  # although the model says that all of it is visible
    assert result.status == "unsupported"
    assert "can't show" in result.reasons[0]


@pytest.mark.parametrize("text", ["I stand around a bicycle.", "The photo shows our bicycle."])
def test_an_image_does_not_back_i_or_we(photo, text):
    result, eyes = see(photo, text)
    assert result.status == "needs_confirmation"
    assert not eyes.pictures


def test_saying_what_the_image_does_not_show_is_fine(photo):
    text = "The photo doesn't show whether they are colleagues or friends."
    assert see(photo, text, quote="")[0].status == "supported"


def test_a_job_that_is_written_in_the_image_can_be_named(db):
    db.add_file(
        png(),
        "badge.png",
        "someone_else",
        media=reader(PHOTO | {"visible_text": ["CREW: MANAGER"]}),
    )
    store = EvidenceStore(db, ["S1"])
    assert see(store, "The photo shows a manager.", cites=("S1-2",))[0].status == "supported"


def test_claims_beyond_the_image_do_not_reach_it(db):
    db.add_file(png(), "page.png", "someone_else", media=reader())
    store = EvidenceStore(db, ["S1"])
    result, eyes = see(store, "Everyone gained from this.", quote="", cites=("S1-3",))
    assert (result.status, eyes.pictures) == ("unsupported", [])
    result, eyes = see(store, "The gain is established.", quote="The gain", verdict="visible")
    assert not eyes.pictures  # text in an image is judged as text


def test_without_the_file_the_author_is_asked(db, photo):
    db.file_path(photo.sources["S1"]).unlink()
    result, _ = see(photo, "The photo shows three people.")
    assert result.status == "needs_confirmation"


def test_the_first_look_stands(photo):
    eyes = Eyes(photo, "people", verdict="wrong")
    verifier = Verifier(photo, eyes)
    for cites in (["S1-1"], ["S1-2"]):
        sentence = Sentence(text="The photo shows three people.", kind="fact", evidence_ids=cites)
        assert verifier.check(sentence, photo.units, 5).status == "contradicted"
        eyes.answer = Look(seen="", beyond="", verdict="visible")
    assert len(eyes.pictures) == 1


def test_the_real_judge_sends_only_the_image_and_the_sentence():
    model = ImageModel({"seen": "A cat.", "beyond": "Nothing.", "verdict": "visible"})
    assert ModelJudge(model).look("A cat sits.", b"picture", 5).verdict == "visible"
    [[_, question]] = model.asked
    assert (question["content"], question["images"]) == (
        'Sentence:\n"A cat sits."',
        ["cGljdHVyZQ=="],
    )


def test_adding_an_image_again_updates_old_notes_and_keeps_ids(db, monkeypatch):
    monkeypatch.setattr("groundwork.media.IMAGE_READING", 1)
    db.add_file(png(), "photo.png", "mine", media=reader(PHOTO))
    monkeypatch.undo()
    better = PHOTO | {"description": [PHOTO["description"][0], "A dog sits on the left."]}
    media = reader(better)
    for _ in range(2):
        assert db.add_file(png(), "photo.png", "mine", media=media).id == "S1"
    assert len(media._model.asked) == 1  # up to date after the first time
    units = db.evidence(["S1"])
    assert [(u.id, u.text) for u in units] == [
        ("S1-1", PHOTO["description"][0]),
        ("S1-2", PHOTO["description"][1]),
        ("S1-3", "A dog sits on the left."),
    ]
    assert db.source_text("S1")[units[2].char_start : units[2].char_end] == units[2].text
    assert db.search("dog", ["S1"], 5) == ["S1-3"]
