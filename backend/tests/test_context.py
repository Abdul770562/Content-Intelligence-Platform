"""Contextual chunks (D-035): location headers, section notes and neighbour windows.

No real model: notes come from a scripted model and the judge is scripted.
"""

import io
import json
import sqlite3

import docx
import pytest

from files import pdf
from groundwork.agent.records import Sentence
from groundwork.agent.tools import Toolbox
from groundwork.config import ContextSettings, Limits
from groundwork.context import attach, fit, location_header, neighbours
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.ingest import Extracted, Passage, extract, extract_text
from groundwork.notes import Note, SectionNotes, details, problems
from groundwork.sources import Window
from groundwork.verify import Finding, Judgement, ModelJudge, Verifier

OFF = ContextSettings()
A = ContextSettings(headers=True)
AC = ContextSettings(headers=True, neighbour_windows=True)
ABC = ContextSettings(headers=True, section_notes=True, neighbour_windows=True)

DIARY = (
    "Opening hours\n"
    "We open at 9 on weekdays. We close at 5 in the evening. The shop shuts on Mondays.\n"
    "\n"
    "Prices\n"
    "A loaf costs 3 pounds. Rye bread costs more. Cakes are sold on Saturdays."
)


class NoteModel:
    """Answers every note request with the same note, and counts the requests."""

    def __init__(self, note="This section is about the shop and its customers."):
        self.note, self.calls = note, 0

    def ask_json(self, messages, schema, timeout_s, max_tokens=1_024, temperature=0.0):
        self.calls += 1
        return Note(note=self.note)


def store_with(settings, *texts, notes=None):
    db = Database(context=settings, notes=notes)
    store = EvidenceStore(db)
    for title, text, owner in texts:
        store.add_text(title, text, owner)
    return store


def recording_judge(seen, supports=(), verdict="fully_stated"):
    def answer(text, passages, timeout_s):
        seen.append(passages)
        by_id = {p.id: p.text for p in passages}
        return Judgement(
            claim_type="fact",
            supports=[Finding(id=i, quote=q or by_id.get(i, "")) for i, q in supports],
            contradicts=[],
            verdict=verdict,
            reason="",
        )

    return answer


# --- A: headers and sections


def test_text_headings_start_sections():
    passages = extract_text(DIARY).passages
    assert [(p.section, p.heading) for p in passages] == [
        (1, "Opening hours"),
        (1, "Opening hours"),
        (1, "Opening hours"),
        (2, "Prices"),
        (2, "Prices"),
        (2, "Prices"),
    ]
    assert passages[0].text == "Opening hours We open at 9 on weekdays."  # unchanged


@pytest.mark.parametrize(
    "text",
    [
        "We open at 9. We close at 5.",  # no heading at all
        "We open at 9.\nAnd we close at 5.",  # a sentence ending with a full stop
        "We open at 9 on weekdays.\nClosed on Mondays",  # last line: no body follows
        "The shop sells bread\nand cakes, mostly on Saturdays.",  # a wrapped sentence
        "12 May 2024\nWe open at 9.",  # only a date
    ],
)
def test_missing_or_ambiguous_headings_are_left_out(text):
    assert {p.heading for p in extract_text(text).passages} == {None}


def test_docx_headings_come_from_styles():
    document = docx.Document()
    document.add_heading("Opening hours", level=1)
    document.add_paragraph("We open at 9 on weekdays.")
    document.add_paragraph("Short line without a style")
    document.add_heading("Prices", level=2)
    document.add_paragraph("A loaf costs 3 pounds.")
    buffer = io.BytesIO()
    document.save(buffer)
    passages = extract(buffer.getvalue(), "notes.docx").passages
    assert [(p.paragraph, p.section, p.heading) for p in passages] == [
        (1, 1, "Opening hours"),
        (2, 1, "Opening hours"),
        (3, 1, "Opening hours"),  # a short plain paragraph isn't taken for a heading
        (4, 2, "Prices"),
        (5, 2, "Prices"),
    ]


def test_pdf_headings_use_a_conservative_rule():
    data = pdf(
        ["Opening hours", "We open at 9 on weekdays.", "We close at 5."],
        ["The shop shuts on Mondays.", "Prices", "A loaf costs 3 pounds."],
    )
    passages = extract(data, "shop.pdf").passages
    assert {(p.page, p.heading) for p in passages} == {
        (1, "Opening hours"),
        (2, "Opening hours"),  # a section continues on the next page
        (2, "Prices"),
    }


def test_headers_say_only_what_is_known():
    assert location_header("Diary", "text", heading="Prices") == '"Diary" · section "Prices"'
    assert location_header("Diary", "text") == '"Diary"'
    assert location_header("Report", "pdf", page=2) == '"Report" · page 2'
    assert location_header("Note", "docx", paragraph=4, heading="Plan") == (
        '"Note" · paragraph 4 · section "Plan"'
    )
    assert location_header("Talk", "audio", start_seconds=65.2, end_seconds=71.9) == (
        '"Talk" · 1:05–1:11'
    )
    assert location_header("Poster", "image", evidence_kind="visible_text") == (
        '"Poster" · image, text in the image'
    )


class Media:
    """Reads recordings and images without a model."""

    def reads(self, name):
        return name.endswith((".m4a", ".png"))

    def read(self, data, name):
        if name.endswith(".m4a"):
            passages = [
                Passage(
                    "We met at the hall.", 0, 19, kind="speech", start_seconds=0.0, end_seconds=4.5
                ),
                Passage(
                    "Nine people came.", 20, 37, kind="speech", start_seconds=4.5, end_seconds=7.0
                ),
            ]
            return Extracted("audio", "We met at the hall. Nine people came.", passages)
        passages = [
            Passage("Summer fair 5 May", 0, 17, kind="visible_text"),
            Passage("A poster with balloons.", 18, 41, kind="ai_description"),
        ]
        return Extracted("image", "Summer fair 5 May\n\nA poster with balloons.", passages)


def test_recordings_and_images_get_headers():
    db = Database(context=A)
    talk = db.add_file(b"sound", "talk.m4a", "mine", "Talk", Media())
    poster = db.add_file(b"\x89PNG", "poster.png", "someone_else", "Poster", Media())
    units = db.evidence([talk.id, poster.id])
    assert [u.header for u in units] == [
        '"Talk" · 0:00–0:04',
        '"Talk" · 0:04–0:07',
        '"Poster" · image, text in the image',
        '"Poster" · image, AI description',
    ]
    assert {u.section for u in units} == {1}


def test_headers_are_stored_only_with_their_flag():
    off = store_with(OFF, ("Diary", DIARY, "mine"))
    on = store_with(A, ("Diary", DIARY, "mine"))
    assert {u.header for u in off.units.values()} == {None}
    assert on.units["S1-4"].header == '"Diary" · section "Prices"'
    # IDs, positions and text are the same either way; sections are stored with a flag on.
    strip = {"header", "section", "heading", "window"}
    assert [u.model_dump(exclude=strip) for u in off.units.values()] == [
        u.model_dump(exclude=strip) for u in on.units.values()
    ]


# --- B: section notes


def test_one_note_per_section_cached_by_content_model_and_prompt():
    model = NoteModel()
    writer = SectionNotes(model, "qwen@abc")
    store = store_with(ContextSettings(section_notes=True), ("Diary", DIARY, "mine"), notes=writer)
    assert model.calls == 2  # two sections
    assert set(store.notes) == {("S1", 1), ("S1", 2)}
    store.add_text("Copy", DIARY + "\n", "mine")  # other source, same sections
    assert model.calls == 2
    assert set(store.notes) >= {("S2", 1), ("S2", 2)}
    other = SectionNotes(model, "qwen@def")  # another model digest: asked again
    db = store._db
    db.notes = other
    db.add_text("Third", DIARY + "\n\n", "mine")
    assert model.calls == 4


def test_notes_are_stored_as_context_notes_apart_from_evidence():
    store = store_with(
        ContextSettings(section_notes=True),
        ("Diary", DIARY, "mine"),
        notes=SectionNotes(NoteModel(), "m"),
    )
    with store._db.engine.connect() as connection:
        kinds = {row[0] for row in connection.exec_driver_sql("SELECT kind FROM context_note")}
    assert kinds == {"context_note"}
    assert all(u.kind != "context_note" for u in store.units.values())
    assert store.search("customers") == []  # a word only the note has


@pytest.mark.parametrize(
    "note",
    [
        "The section covers 4 shops.",
        "The section covers four shops.",
        "It is about the second shop.",
        "It is about a fair in June.",
        "It is about a Tuesday market.",
        "We describe our shop.",  # first person
        "",
    ],
)
def test_notes_with_unsupported_details_are_rejected(note):
    assert problems(note, "The shop opens at 9. It sells bread.")


def test_notes_may_repeat_details_the_section_has():
    section = "Three helpers came on 5 May. The fair was on a Saturday."
    assert not problems("A fair in May with three helpers on a Saturday.", section)
    assert details("three 3 third") == {"3"}


def test_a_failed_or_rejected_note_does_not_stop_ingestion():
    class Broken:
        def ask_json(self, *args, **kwargs):
            raise TimeoutError

    for model in (Broken(), NoteModel("The shop has 12 staff.")):
        store = store_with(
            ContextSettings(section_notes=True),
            ("Diary", DIARY, "mine"),
            notes=SectionNotes(model, "m"),
        )
        assert len(store.units) == 6 and store.notes == {}
        assert store.sources["S1"].details["section_notes"]["notes"] == 0


def test_a_note_can_never_support_a_claim():
    writer = SectionNotes(NoteModel("This section is about bread prices at the shop."), "m")
    store = store_with(ABC, ("Diary", DIARY, "someone_else"), notes=writer)
    seen = []
    # The judge quotes the note's words for the passage it names.
    judge = recording_judge(seen, supports=[("S1-4", "bread prices at the shop")])
    result = Verifier(store, judge).check(
        Sentence(text="The shop has bread prices.", kind="fact", evidence_ids=[]), store.units, 10
    )
    assert result.status != "supported"
    assert not any(q.evidence_id == "S1-4" for q in result.supporting)


# --- C: neighbour windows


def test_windows_stay_in_one_section_and_one_source():
    store = store_with(AC, ("Diary", DIARY, "mine"), ("Other", "Bread is cheap here.", "mine"))
    before, after = neighbours(store.units["S1-3"], store.units, 2)
    assert [u.id for u in before] == ["S1-1", "S1-2"] and after == []  # S1-4 is another section
    before, after = neighbours(store.units["S1-4"], store.units, 2)
    assert before == [] and [u.id for u in after] == ["S1-5", "S1-6"]
    assert neighbours(store.units["S2-1"], store.units, 2) == ([], [])


def test_windows_skip_other_kinds_instructions_and_unknown_sections():
    store = store_with(AC, ("Diary", DIARY, "mine"))
    unit = store.units["S1-2"]
    assert neighbours(unit.model_copy(update={"section": None}), store.units, 2) == ([], [])
    other = dict(store.units)
    other["S1-3"] = other["S1-3"].model_copy(update={"kind": "ai_description"})
    assert [u.id for u in neighbours(unit, other, 2)[1]] == []


def test_the_judge_sees_neighbours_with_their_own_ids():
    store = store_with(AC, ("Diary", DIARY, "mine"))
    seen = []
    Verifier(store, recording_judge(seen, supports=[("S1-2", "")])).check(
        Sentence(text="We close at 5 in the evening.", kind="fact", evidence_ids=["S1-2"]),
        store.units,
        10,
    )
    windows = {p.id: p.window for p in seen[0]}
    assert all(w is not None for w in windows.values())
    shown = {p.id for p in seen[0]}
    for w in windows.values():
        assert not ({i for i, _ in w.before + w.after} & shown)  # passages aren't repeated
        assert all(store.units[i].text == t for i, t in w.before + w.after)  # their own text


def test_a_quote_from_a_neighbour_is_not_credited_to_the_passage():
    store = store_with(AC, ("Diary", DIARY, "mine"))
    seen = []
    neighbour_words = "The shop shuts on Mondays"  # the text of S1-3
    judge = recording_judge(seen, supports=[("S1-1", neighbour_words)])
    result = Verifier(store, judge).check(
        Sentence(text="The shop shuts on Mondays.", kind="fact", evidence_ids=["S1-1"]),
        {"S1-1": store.units["S1-1"]},
        10,
    )
    assert all(q.evidence_id != "S1-1" for q in result.supporting)


def test_model_judge_marks_the_passage_and_its_context():
    class Model:
        def ask_json(self, messages, schema, timeout_s, max_tokens=1_024, temperature=0.0):
            self.shown = messages[1]["content"]
            return Judgement(claim_type="fact", supports=[], contradicts=[],
                             verdict="not_mentioned", reason="")  # fmt: skip

    store = store_with(AC, ("Diary", DIARY, "mine"))
    model = Model()
    [unit] = attach([store.units["S1-2"]], store)
    ModelJudge(model)("We close at 5.", [unit], 5)
    passages = json.loads(model.shown.split("Passages:\n", 1)[1].split("\n\nSentence:")[0])
    entry = passages[0]["passages"][0]
    assert entry["id"] == "S1-2" and entry["text"] == store.units["S1-2"].text
    assert entry["location"] == '"Diary" · section "Opening hours"'
    assert [c["id"] for c in entry["context_before"]] == ["S1-1"]
    assert [c["id"] for c in entry["context_after"]] == ["S1-3"]
    assert "Context is never evidence" in model.shown


def test_without_flags_the_judge_question_is_unchanged():
    class Model:
        def ask_json(self, messages, schema, timeout_s, max_tokens=1_024, temperature=0.0):
            self.shown = messages[1]["content"]
            return Judgement(claim_type="fact", supports=[], contradicts=[],
                             verdict="not_mentioned", reason="")  # fmt: skip

    old, new = Model(), Model()
    plain = store_with(OFF, ("Diary", DIARY, "mine"))
    ModelJudge(old)("We close at 5.", list(plain.units.values()), 5)
    ModelJudge(new)("We close at 5.", attach(list(plain.units.values()), plain), 5)
    assert old.shown == new.shown
    assert "context" not in old.shown.lower()


@pytest.mark.parametrize(
    ("settings", "location", "note", "neighbours_shown"),
    [
        (OFF, False, False, False),
        (A, True, False, False),
        (AC, True, False, True),
        (ABC, True, True, True),
    ],
    ids=["baseline", "A", "A+C", "A+B+C"],
)
def test_the_four_ablation_configurations(settings, location, note, neighbours_shown):
    writer = SectionNotes(NoteModel(), "m")
    store = store_with(settings, ("Diary", DIARY, "mine"), notes=writer)
    seen = []
    Verifier(store, recording_judge(seen)).check(
        Sentence(text="A loaf costs 3 pounds.", kind="fact", evidence_ids=[]), store.units, 10
    )
    windows = [p.window for p in seen[0]]
    if not settings.active:
        assert windows == [None] * len(windows)
        return
    assert any(w.location for w in windows) == location
    assert any(w.note for w in windows) == note
    assert any(w.before or w.after for w in windows) == neighbours_shown


def test_flags_are_independent():
    fields = {"headers", "section_notes", "neighbour_windows"}
    assert {f for f in fields if getattr(ContextSettings(), f)} == set()
    for field in fields:
        one = ContextSettings(**{field: True})
        assert one.active and {f for f in fields if getattr(one, f)} == {field}


# --- budgets


def test_context_is_trimmed_farthest_neighbours_first_then_notes_then_headers():
    windows = [
        Window(location="L" * 10, note="N" * 10, before=[("a", "x" * 50), ("b", "y" * 50)]),
        Window(location="M" * 10, after=[("c", "z" * 50)]),
    ]
    assert fit(windows, 150)
    assert [i for i, _ in windows[0].before] == ["b"] and windows[1].after == [("c", "z" * 50)]
    assert all(w.trimmed for w in windows)
    fit(windows, 25)
    assert not windows[0].before and not windows[1].after and windows[0].note is None
    fit(windows, 0)
    assert windows[0].location is None and windows[1].location is None


LONG = "Visit report\n" + " ".join(
    f"On day {n} the volunteers walked the long route past the old mill and the river bank, "
    "counting birds, writing notes and taking photographs."
    for n in range(1, 7)
)


def test_a_tool_result_trims_context_before_dropping_passages():
    store = store_with(AC, ("Visits", LONG, "mine"))
    small = Toolbox(store, Limits(max_result_chars=500))
    shown, _ = small._show([store.units["S1-2"], store.units["S1-5"]])
    assert [e["id"] for e in shown] == ["S1-2", "S1-5"]  # both passages kept
    assert all(e["text"] == store.units[e["id"]].text for e in shown)
    assert all(e["context_trimmed"] for e in shown)
    roomy = Toolbox(store, Limits(max_result_chars=6_000))
    shown, _ = roomy._show([store.units["S1-2"]])
    assert [c["id"] for c in shown[0]["context_before"]] == ["S1-1"]
    assert [c["id"] for c in shown[0]["context_after"]] == ["S1-3", "S1-4"]
    assert {"S1-1", "S1-2", "S1-3", "S1-4"} <= roomy.retrieved.keys()  # neighbours can be cited
    assert "S1-5" not in roomy.retrieved


def test_passages_that_fill_the_result_leave_no_room_for_context():
    store = store_with(AC, ("Visits", LONG, "mine"))
    plain = Toolbox(store_with(OFF, ("Visits", LONG, "mine")), Limits(max_result_chars=500))
    tiny = Toolbox(store, Limits(max_result_chars=500))
    units = [store.units[f"S1-{n}"] for n in (2, 3, 4)]
    shown, count = tiny._show(units)
    expected, _ = plain._show(units)
    assert count == len(expected) and [e["id"] for e in shown] == [e["id"] for e in expected]
    assert all("context_before" not in e and "context_after" not in e for e in shown)
    assert all(e["context_trimmed"] is True for e in shown)


# --- the database


def test_an_old_database_opens_and_gets_headers_only_by_reingestion(tmp_path):
    old = Database(tmp_path)
    old.add_text("Diary", DIARY, "mine")
    old.close()
    with sqlite3.connect(tmp_path / "groundwork.db") as connection:  # as before D-035
        for column in ("section", "heading", "header"):
            connection.execute(f"ALTER TABLE evidence DROP COLUMN {column}")
        connection.execute("DROP TABLE context_note")
    reopened = Database(tmp_path, context=A)
    units = reopened.evidence(["S1"])
    assert {(u.header, u.section) for u in units} == {(None, None)}  # nothing invented
    again = reopened.add_text("Diary", DIARY, "mine")  # the normal way to add it
    assert again.id == "S1" and len(reopened.sources()) == 1
    refreshed = reopened.evidence(["S1"])
    assert [u.id for u in refreshed] == [u.id for u in units]
    assert [u.text for u in refreshed] == [u.text for u in units]
    assert refreshed[3].header == '"Diary" · section "Prices"'
    reopened.close()


def test_reingestion_with_flags_off_changes_nothing(tmp_path):
    db = Database(tmp_path)
    db.add_text("Diary", DIARY, "mine")
    before = db.evidence(["S1"])
    db.add_text("Diary", DIARY, "mine")
    assert db.evidence(["S1"]) == before


# --- rules that must not change


@pytest.mark.parametrize("settings", [OFF, A, AC, ABC], ids=["off", "A", "A+C", "A+B+C"])
def test_ownership_rules_are_unchanged(settings):
    store = store_with(
        settings,
        ("Diary", DIARY, "mine"),
        ("Visitor", "We waited at the door for 3 hours.", "someone_else"),
        notes=SectionNotes(NoteModel(), "m"),
    )
    seen = []
    theirs = Verifier(store, recording_judge(seen, supports=[("S2-1", "")])).check(
        Sentence(text="We waited at the door for 3 hours.", kind="fact", evidence_ids=["S2-1"]),
        store.units,
        10,
    )
    assert theirs.status == "needs_confirmation"
    own = Verifier(store, recording_judge(seen, supports=[("S1-3", "")])).check(
        Sentence(text="The shop shuts on Mondays.", kind="fact", evidence_ids=["S1-3"]),
        store.units,
        10,
    )
    assert own.status == "supported"
