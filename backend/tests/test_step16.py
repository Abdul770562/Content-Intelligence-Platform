"""Step 16: the length an objective asks for, times of day in a shortened draft, names in
recordings, checks of the sentences after an author's edit, and the model setup. No model runs."""

import hashlib
from pathlib import Path

import pytest

from groundwork import service
from groundwork.agent.records import Sentence, SentenceCheck
from groundwork.config import SETUP_HINT, InjectionSettings, Limits, WordLimits
from groundwork.db import Database, DraftEdit
from groundwork.injection import Batch, InjectionError
from groundwork.llm import ModelTimeout
from groundwork.service import check_edits, create_run
from groundwork.setup_models import Pinned, SetupError, ensure
from groundwork.textcheck import (
    Length,
    about_another,
    has_name,
    name_hints,
    requested_length,
    same_name,
    same_time,
    times_of_day,
    without_times,
    wrong_speaker,
)
from groundwork.verify import Finding, Judgement
from groundwork.writer import describe_length
from test_agent import DONE, call
from test_length_control import (
    BOTH,
    COMMUTE,
    DRAFT,
    FORM,
    LEFT,
    NOTES,
    READ,
    WRITE,
    asked_to_shorten,
    post,
    run,
)
from test_media import reader, speaks, wav

# --- 1. the length an objective asks for


@pytest.fixture
def notes():
    from groundwork.evidence import EvidenceStore

    s = EvidenceStore()
    s.add_text("Notes", NOTES, "mine")
    return s


@pytest.mark.parametrize(
    ("objective", "expected"),
    [
        # Number words, and what Step 15b already read
        ("Write two sentences about the fair.", Length(2, 2)),
        ("Two sentences about the fair.", Length(2, 2)),
        ("Summarise it in four paragraphs.", Length(min_paragraphs=4, max_paragraphs=4)),
        ("Write one or two sentences about our staff turnover.", Length(None, 2)),
        ("Write two or three sentences about our autumn meetup.", Length(None, 3)),
        ("In a sentence or two, say why.", Length(None, 2)),
        ("A two-sentence post about the fair.", Length(2, 2)),
        ("Keep it to 3 sentences.", Length(None, 3)),
        # Ranges, with digits, dashes and words
        ("Use 3–5 sentences.", Length(3, 5)),
        ("Use 3-5 sentences.", Length(3, 5)),
        ("A post of 3 to 5 sentences.", Length(3, 5)),
        ("Write a short post of two to four sentences.", Length(2, 4)),
        ("Between 100 and 150 words.", Length(min_words=100, max_words=150)),
        ("A 2-3 paragraph summary.", Length(min_paragraphs=2, max_paragraphs=3)),
        # Upper limits, with "under" strict
        ("Keep it under 100 words.", Length(max_words=99)),
        ("Fewer than 50 words.", Length(max_words=49)),
        ("At most 100 words, please.", Length(max_words=100)),
        ("No more than 100 words.", Length(max_words=100)),
        ("300 words or fewer.", Length(max_words=300)),
        # Lower limits
        ("Write at least 300 words.", Length(min_words=300)),
        ("Write more than 2 sentences.", Length(min_sentences=3)),
        ("400 words or more.", Length(min_words=400)),
        # Both kinds in one objective
        ("Two to four sentences, under 80 words.", Length(2, 4, None, 79)),
    ],
)
def test_lengths_are_read(objective, expected):
    assert requested_length(objective) == expected


@pytest.mark.parametrize(
    "objective",
    [
        "Write a short post about the fair.",
        "End with one sentence that asks readers to join.",  # one part, not the length
        "The first two sentences should be short.",
        "Write it in about 100 words.",  # approximate
        "A 150-word post about the fair.",  # a target, not a limit
        "Write 200 words about the fair.",
        "Under 100 words but at least 120 words.",  # contradicts itself
        "Write 50 sentences.",  # beyond what a post has
        "We sold 300 words of copy and four paragraphs of ads last year.",
    ],
)
def test_no_limit_is_invented(objective):
    assert requested_length(objective) == Length()


def test_limits_are_described_to_the_writer():
    assert describe_length(Length(None, 2)) == "at most 2 sentences"
    assert describe_length(Length(2, 2)) == "at most 2 sentences"  # as Step 15b validated
    assert describe_length(Length(2, 4, None, 79)) == "2 to 4 sentences and at most 79 words"
    assert describe_length(Length(min_words=300)) == "at least 300 words"
    assert describe_length(Length(min_paragraphs=4, max_paragraphs=4)) == "at most 4 paragraphs"
    assert describe_length(Length()) == describe_length(None) == ""


def test_a_range_reaches_the_writer(notes):
    objective = "Write a short post of two to four sentences."
    _, composer = run(notes, [post((LEFT, ["S1-1"]))], READ, WRITE, DONE, objective=objective)
    assert "Length: 2 to 4 sentences, as the author asked." in composer.asked[0][1]["content"]


def test_a_word_limit_from_the_objective_reaches_planning_and_writing(notes):
    objective = "Keep it under 100 words."
    _, composer = run(notes, [post((LEFT, ["S1-1"]))], READ, WRITE, DONE, objective=objective)
    # The agent planned 90 words; 0.9 of the 99 allowed is 89, and the stretch for a longer
    # post stops at the maximum.
    assert (
        "Length: at most 99 words, as the author asked. Plan about 99 words."
        in (composer.asked[0][1]["content"])
    )


def test_the_run_limit_and_the_objective_limit_both_apply(notes):
    _, composer = run(
        notes,
        [post((LEFT, ["S1-1"]))],
        READ,
        WRITE,
        DONE,
        objective="Keep it under 100 words.",
        words=WordLimits(max_words=60),
    )
    assert "at most 60 words" in composer.asked[0][1]["content"]


def test_an_objective_word_limit_triggers_one_shortening(notes):
    objective = "Keep it under 20 words."
    record, composer = run(notes, [DRAFT, post((BOTH, ["S1-1", "S1-2"]))], READ, WRITE, DONE)
    assert len(asked_to_shorten(composer)) == 1  # the default objective: two sentences
    record, composer = run(
        notes, [DRAFT, post((LEFT, ["S1-1"]))], READ, WRITE, DONE, DONE, objective=objective
    )
    [question] = asked_to_shorten(composer)
    assert "Length allowed: at most 19 words." in question[1]["content"]
    # Shortening to LEFT alone drops "most" and the commute: refused, the draft stays.
    assert "dropped" in record.steps[1].result["note"]
    assert [s.text for s in record.draft] == [LEFT, COMMUTE, FORM]


# --- 2. times of day in a shortened draft


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("It started at nine on Saturday.", "It started at 9:00 on Saturday.", True),
        ("It began at nine in the morning.", "It began at 9 am.", True),
        ("Doors opened at 9 AM.", "Doors opened at 9:00 am.", True),
        ("We met at nine o'clock.", "We met at 9:00.", True),
        ("It ended by 21:30.", "It ended by 9:30 pm.", True),
        ("We ate at noon.", "We ate at 12 pm.", True),
        ("It started at nine on Saturday.", "It started at ten on Saturday.", False),
        ("It started at nine on Saturday.", "It started at 9 pm on Saturday.", False),  # says more
        ("Doors opened at 9 AM.", "Doors opened at 9 PM.", False),
        ("Doors opened at 9:00.", "Doors opened at 9:30.", False),
    ],
)
def test_times_of_day_written_another_way(one, other, same):
    [a], [b] = times_of_day(one), times_of_day(other)
    assert same_time(a, b) is same


@pytest.mark.parametrize(
    "text",
    [
        "We collected 260 kilograms at 9 sites.",
        "Nine volunteers came.",
        "The ratio was 3 to 1.",
        "It cost 9.50 pounds.",
        "On 9 March we met.",
    ],
)
def test_other_numbers_are_no_times(text):
    assert times_of_day(text) == []
    assert without_times(text) == text


NINE = "The river clean-up started at nine in the morning on a cold Saturday."
VOLUNTEERS = "Thirty-four volunteers joined the effort."
WASTE = "Together, they gathered 260 kilograms of waste."
GNOME = "The strangest find was a garden gnome."
RIVER = f"{NINE} {VOLUNTEERS} {WASTE} {GNOME}"
CLEANUP = "Write one or two sentences about the river clean-up."
WRITE_ALL = call("write_draft", idea="Clean-up", evidence_ids=["S1-1", "S1-2", "S1-3"], words=50)


@pytest.fixture
def river():
    from groundwork.evidence import EvidenceStore

    s = EvidenceStore()
    s.add_text("Clean-up", RIVER, "mine")
    return s


def anything(text, passages, timeout_s):
    """Supports every sentence: these tests are about the shortening check alone."""
    found = [Finding(id=p.id, quote=p.text) for p in passages]
    return Judgement(
        reason="", claim_type="fact", contradicts=[], supports=found, verdict="fully_stated"
    )


def shorten_river(store, shorter):
    draft = post((NINE, ["S1-1"]), (VOLUNTEERS, ["S1-2"]), (WASTE, ["S1-3"]))
    replies = (READ, WRITE_ALL, DONE, DONE)
    record, _ = run(store, [draft, post(*[(t, ["S1-1", "S1-2", "S1-3"]) for t in shorter])],
                    *replies, objective=CLEANUP, judged=anything)  # fmt: skip
    return record


def test_a_time_written_another_way_is_kept(river):
    shorter = [
        "The river clean-up started at 9 am on a cold Saturday, and thirty-four volunteers "
        "joined the effort.",
        WASTE,
    ]
    record = shorten_river(river, shorter)
    assert record.steps[1].result["note"].startswith("Shortened in one go")
    assert [s.text for s in record.draft] == shorter


@pytest.mark.parametrize(
    ("shorter", "why"),
    [
        (  # another time
            [
                "The river clean-up started at ten on a cold Saturday, with thirty-four "
                "volunteers.",
                WASTE,
            ],
            "changed or dropped the time 'nine in the morning'",
        ),
        (  # the time left out
            ["Thirty-four volunteers joined the river clean-up on a cold Saturday.", WASTE],
            "changed or dropped the time 'nine in the morning'",
        ),
        (  # the time kept, a figure lost
            ["The river clean-up started at 9 am on a cold Saturday with thirty-four volunteers."],
            "dropped the figure 260",
        ),
    ],
)
def test_a_changed_or_dropped_time_or_figure_is_refused(river, shorter, why):
    record = shorten_river(river, shorter)
    assert why in record.steps[1].result["note"]
    assert [s.text for s in record.draft] == [NINE, VOLUNTEERS, WASTE]


# --- 3. names in recordings


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("Callum", "Calum", True),
        ("Siobhan", "Siobhán", True),
        ("Priya", "Priya", True),
        ("Calum", "Kalum", False),  # another first letter
        ("Maria", "Mario", False),  # ratio 0.8
        ("Jon", "Jan", False),
        ("the", "The", False),  # ordinary words aren't names
        ("March", "Marcy", False),  # months and small words aren't either
        ("120", "12O", False),
    ],
)
def test_same_name(one, other, same):
    assert same_name(one, other) is same


def test_names_are_found_with_close_spellings_only():
    assert has_name("Callum Reid", "Calum Reid opened the day.")
    assert not has_name("Callum Reid", "Calum Read opened the day.")
    assert not has_name("Callum", "the column was full")


def test_a_misspelt_name_in_a_transcript_counts_for_the_name_checks():
    heard = ["I opened the hall with Calum this morning."]
    assert wrong_speaker("Callum Reid opened the hall.", heard, "") == "Callum Reid"
    assert wrong_speaker("Callum opened the hall.", ["I opened it. Calum came later."], "") is None
    assert not about_another("the walk that Callum led", "I went on the walk Calum led.")
    assert about_another("the walk that Fiona led", "I went on the walk Calum led.")


def test_name_hints():
    text = "We met Callum and Priya at the Riverside Hall in March. The end. On Monday Callum left."
    assert name_hints([text]) == ["Callum", "Priya", "Riverside", "Hall"]
    assert (
        len(
            name_hints([" ".join(f"x Zed{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(80))])
        )
        == 50
    )


def test_a_recording_hears_the_names_it_is_given(tmp_path):
    heard = []

    def transcribe(sound, prompt=""):
        heard.append(prompt)
        return speaks("I met Calum at the hall.")(sound)

    db = Database(tmp_path)
    media = reader(transcribe=transcribe)
    source = db.add_file(wav(), "note.wav", "mine", media=media, names=["Callum", "Priya"])
    assert heard == ["Names: Callum, Priya."]
    assert source.details["name_hints"] == ["Callum", "Priya"]
    # The transcript is stored as heard, with its times; nothing is replaced.
    [unit] = db.evidence([source.id])
    assert (unit.text, unit.start_seconds) == ("I met Calum at the hall.", 0)
    db.close()


def test_without_names_the_speech_model_is_called_as_before(tmp_path):
    db = Database(tmp_path)
    media = reader(transcribe=speaks())  # takes the sound only
    assert db.add_file(wav(), "note.wav", "mine", media=media).details.get("name_hints") is None
    db.close()


def test_the_api_takes_names_only_from_the_sources_named(start):
    heard = []

    def transcribe(sound, prompt=""):
        heard.append(prompt)
        return speaks("I met Calum.")(sound)

    client = start(media=reader(transcribe=transcribe))
    client.post(
        "/sources/text", json={"title": "A", "text": "I met Callum there.", "ownership": "mine"}
    )
    client.post(
        "/sources/text", json={"title": "B", "text": "We saw Fiona too.", "ownership": "mine"}
    )
    answer = client.post("/sources/file?name=a.wav&ownership=mine&name_sources=S1", content=wav())
    assert answer.status_code == 201
    assert heard == ["Names: Callum."]  # not Fiona, from a source not chosen
    unknown = client.post("/sources/file?name=b.wav&ownership=mine&name_sources=S9", content=wav())
    assert unknown.status_code == 404
    client.post("/sources/file?name=c.wav&ownership=mine", content=wav(2.0))
    assert heard[-1] == ""


# --- 4. checks of the sentences after an author's edit

PASSAGES = [
    "The gauge was built in May.",
    "It sends readings by radio.",
    "Two sensors failed.",
    "They were replaced.",
    "The school paid for it.",
]


def judge(text, passages, timeout_s):
    found = [Finding(id=p.id, quote=p.text) for p in passages if p.text == text]
    return Judgement(
        reason="",
        claim_type="fact",
        contradicts=[],
        supports=found,
        verdict="fully_stated" if found else "not_mentioned",
    )


@pytest.fixture
def stored(tmp_path, monkeypatch):
    db = Database(tmp_path, injection=InjectionSettings(classifier=False))
    db.add_text("Diary", " ".join(PASSAGES), "mine")
    run_id = create_run(db, "Go", ["S1"])
    draft = [
        Sentence(text=t, kind="fact", evidence_ids=[f"S1-{i}"]) for i, t in enumerate(PASSAGES, 1)
    ]
    supported = SentenceCheck(status="supported", reasons=[])
    record = db.run(run_id).model_copy(
        update={
            "stop_reason": "completed",
            "verification": "complete",
            "draft": draft,
            "checks": [supported] * len(draft),
        }
    )
    db.finish_run(run_id, record)
    checked = []
    real = service.Verifier

    class Watched(real):
        def check(self, sentence, units, max_seconds, before=()):
            checked.append((sentence.text, list(before), list(sentence.evidence_ids)))
            return super().check(sentence, units, max_seconds, before=before)

    monkeypatch.setattr(service, "Verifier", Watched)
    yield db, run_id, checked
    db.close()


def edit(db, run_id, index, text):
    draft = db.draft(run_id)
    edits = [DraftEdit(id=s.id, text=text if i == index else s.text) for i, s in enumerate(draft)]
    db.replace_draft(run_id, edits)
    check_edits(db, run_id, judge)
    return db.draft(run_id)


def test_the_three_sentences_after_an_edit_are_checked_again(stored):
    db, run_id, checked = stored
    draft = edit(db, run_id, 0, "The gauge was built in June.")
    assert [c[0] for c in checked] == ["The gauge was built in June.", *PASSAGES[1:4]]
    # Each in its new context, with its own cited evidence; the edited one without the old one.
    assert checked[1][1] == ["The gauge was built in June."]
    assert checked[3][1] == ["The gauge was built in June.", PASSAGES[1], PASSAGES[2]]
    assert [c[2] for c in checked] == [[], ["S1-2"], ["S1-3"], ["S1-4"]]
    # Each gets its own result: the edit is flagged, the others pass on their own evidence.
    assert [s.check.status for s in draft] == ["unsupported", *["supported"] * 4]
    assert [s.evidence_ids for s in draft[1:]] == [["S1-2"], ["S1-3"], ["S1-4"], ["S1-5"]]
    assert [s.text for s in draft] == ["The gauge was built in June.", *PASSAGES[1:]]
    assert db.run(run_id).verification == "complete"


def test_near_the_end_only_the_sentences_that_exist_are_checked(stored):
    db, run_id, checked = stored
    edit(db, run_id, 3, "They were replaced at once.")
    assert [c[0] for c in checked] == ["They were replaced at once.", PASSAGES[4]]


def test_editing_the_last_sentence_checks_only_it(stored):
    db, run_id, checked = stored
    edit(db, run_id, 4, "The school paid for all of it.")
    assert [c[0] for c in checked] == ["The school paid for all of it."]


def test_a_following_sentence_is_not_passed_without_a_check(stored, monkeypatch):
    db, run_id, _ = stored

    def silent(text, passages, timeout_s):
        if text == PASSAGES[1]:
            raise ModelTimeout("slow")
        return judge(text, passages, timeout_s)

    draft = db.draft(run_id)
    db.replace_draft(
        run_id,
        [
            DraftEdit(id=s.id, text="Built in May." if i == 0 else s.text)
            for i, s in enumerate(draft)
        ],
    )
    check_edits(db, run_id, silent)
    after = db.draft(run_id)[1]
    assert after.check.status != "supported"  # it couldn't be checked again: no old pass
    assert after.evidence_ids == ["S1-2"]


def test_a_decision_by_the_author_is_kept(stored):
    db, run_id, checked = stored
    edit(db, run_id, 1, "It sends readings by phone.")  # now unsupported
    flagged = db.draft(run_id)[1]
    db.decide(flagged.id, "rejected", flagged.text)
    checked.clear()
    draft = edit(db, run_id, 0, "The gauge was built in June.")
    assert PASSAGES[0] not in [c[0] for c in checked]
    assert "It sends readings by phone." not in [c[0] for c in checked]  # decided: not checked
    assert draft[1].decision is not None and draft[1].decision.decision == "rejected"
    assert [c[0] for c in checked] == ["The gauge was built in June.", *PASSAGES[2:4]]


def test_limits_are_unchanged():
    assert Limits().max_steps == 20 and Limits().max_invalid_in_a_row == 3
    assert service.NEIGHBOURS == 3


# --- 5. the model setup


def pinned(tmp_path, content=b"weights"):
    return Pinned(
        "Test model",
        "org/model",
        "abc123",
        ("config.json", "weights.bin"),
        "weights.bin",
        hashlib.sha256(content).hexdigest(),
    )


class Hub:
    """Stands in for hf_hub_download: a cache folder and what the network would give."""

    def __init__(self, folder: Path, served: bytes | None = b"weights", fail_at: str = ""):
        self.folder, self.served, self.fail_at = folder, served, fail_at
        self.downloads: list[tuple[str, bool]] = []

    def __call__(self, repo, name, revision, local_files_only=False, force_download=False):
        path = self.folder / revision / name
        if local_files_only:
            if not path.exists():
                raise FileNotFoundError(name)
            return str(path)
        self.downloads.append((name, force_download))
        if name == self.fail_at or self.served is None:
            raise OSError("connection reset")
        if path.exists() and not force_download:
            return str(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.served if name == "weights.bin" else b"{}")
        return str(path)


def test_a_fresh_cache_is_downloaded_and_verified(tmp_path):
    hub = Hub(tmp_path)
    assert ensure(pinned(tmp_path), hub, say=lambda _: None) == "downloaded"
    assert hub.downloads == [("config.json", False), ("weights.bin", False)]


def test_a_verified_cache_is_left_alone(tmp_path):
    hub = Hub(tmp_path)
    ensure(pinned(tmp_path), hub, say=lambda _: None)
    hub.downloads.clear()
    assert ensure(pinned(tmp_path), hub, say=lambda _: None) == "cached"
    assert hub.downloads == []


def test_a_failed_download_is_reported(tmp_path):
    with pytest.raises(SetupError, match="download failed"):
        ensure(pinned(tmp_path), Hub(tmp_path, fail_at="weights.bin"), say=lambda _: None)


def test_an_incomplete_cache_is_completed(tmp_path):
    hub = Hub(tmp_path)
    (tmp_path / "abc123").mkdir()
    (tmp_path / "abc123" / "config.json").write_bytes(b"{}")  # the weights are missing
    assert ensure(pinned(tmp_path), hub, say=lambda _: None) == "downloaded"


def test_a_checksum_mismatch_fails_and_is_never_ready(tmp_path):
    with pytest.raises(SetupError, match="SHA-256 mismatch"):
        ensure(pinned(tmp_path), Hub(tmp_path, served=b"tampered"), say=lambda _: None)


def test_damaged_cached_weights_are_downloaded_again(tmp_path):
    hub = Hub(tmp_path)
    (tmp_path / "abc123").mkdir()
    (tmp_path / "abc123" / "config.json").write_bytes(b"{}")
    (tmp_path / "abc123" / "weights.bin").write_bytes(b"broken")
    assert ensure(pinned(tmp_path), hub, say=lambda _: None) == "downloaded"
    assert ("weights.bin", True) in hub.downloads
    assert (tmp_path / "abc123" / "weights.bin").read_bytes() == b"weights"


def test_the_pins_are_the_ones_the_application_loads():
    from groundwork import embed, injection, verifier
    from groundwork.setup_models import MODELS

    assert [(m.repo, m.revision, m.sha256) for m in MODELS] == [
        (verifier.REPO, verifier.REVISION, verifier.WEIGHTS_SHA256),
        (injection.REPO, injection.REVISION, injection.WEIGHTS_SHA256),
        (embed.REPO, embed.REVISION, embed.WEIGHTS_SHA256),
    ]
    assert embed.REVISION == "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
    assert verifier.REVISION == "96eafd01cee2d16cf81aaa2fb226b14f422a37b3"
    assert injection.REVISION == "89b085cd330414d3e7d9dd787870f315957e1e9f"


def test_a_missing_classifier_names_the_setup_script():
    def missing(settings):
        raise FileNotFoundError("model.safetensors")

    batch = Batch(InjectionSettings(classifier=True), make=missing)
    with pytest.raises(InjectionError) as error:
        batch.marked(["A sentence."])
    assert "scripts/setup-models.ps1" in str(error.value) and SETUP_HINT in str(error.value)


def test_a_missing_verifier_names_the_setup_script():
    from huggingface_hub.errors import LocalEntryNotFoundError

    from groundwork.config import VerifierSettings
    from groundwork.verifier import IndependentVerifier

    def missing(settings):
        raise LocalEntryNotFoundError("not in the cache")

    loaded = IndependentVerifier(VerifierSettings(), backend=missing)
    assert not loaded.ensure_ready()
    assert "scripts/setup-models.ps1" in loaded.status


# --- 7. location headers on PDF passages only, the default after Step 16


def test_headers_on_pdf_passages_are_the_default(monkeypatch):
    from groundwork.config import ContextSettings, context_settings_from_env

    for key in ("GROUNDWORK_CONTEXT_HEADERS", "GROUNDWORK_CONTEXT_HEADERS_PDF_ONLY"):
        monkeypatch.delenv(key, raising=False)
    assert context_settings_from_env() == ContextSettings(headers=True, headers_pdf_only=True)
    assert not ContextSettings().active  # the evaluations' baseline keeps every flag off
    monkeypatch.setenv("GROUNDWORK_CONTEXT_HEADERS", "false")
    assert not context_settings_from_env().headers


def test_only_pdf_passages_get_a_header(tmp_path):
    from files import pdf
    from groundwork.config import ContextSettings

    context = ContextSettings(headers=True, headers_pdf_only=True)
    db = Database(tmp_path, context=context, injection=InjectionSettings(classifier=False))
    note = db.add_text("Notes", "The gauge was built in May.", "mine")
    report = db.add_file(pdf(["The gauge sends readings by radio."]), "report.pdf", "mine")
    [text_unit] = db.evidence([note.id])
    [pdf_unit] = db.evidence([report.id])
    assert text_unit.header is None
    assert pdf_unit.header == '"report" · page 1'
    db.close()


def test_words_that_only_start_a_sentence_are_no_name_hints():
    heard = "Nine of them were late. Most came when Marta was learning. Fuel is next. I met Jonas."
    assert name_hints([heard]) == ["Marta", "Jonas"]
