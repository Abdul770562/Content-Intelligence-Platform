"""Reading files and storing them: text, locations, stable IDs, provenance and bad files."""

import io
import zipfile

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from files import pdf, word
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.ingest import MAX_PASSAGE_CHARS, IngestError, extract, split_passages

REPORT = pdf(
    ["The migration took fourteen weeks. We had", "planned seven weeks."],
    ["Old records caused the delay."],
)
MEMO = word(
    "Our pilot ran in March.",
    "",
    "Eighteen people took part. Most came back.",
    table=[["Month", "Visitors"], ["March", "1,200"]],
    title="Pilot memo",
)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    yield database
    database.close()


# --- reading


def test_pdf_text_and_pages():
    result = extract(REPORT, "report.pdf")
    assert [(p.text, p.page) for p in result.passages] == [
        ("The migration took fourteen weeks.", 1),
        ("We had planned seven weeks.", 1),  # joined across the line break
        ("Old records caused the delay.", 2),
    ]
    assert result.details["pages"] == 2


def test_docx_paragraphs_tables_and_metadata():
    result = extract(MEMO, "memo.docx")
    assert [(p.text, p.paragraph) for p in result.passages] == [
        ("Our pilot ran in March.", 1),
        ("Eighteen people took part.", 2),
        ("Most came back.", 2),
        ("Month | Visitors", 3),
        ("March | 1,200", 4),
    ]
    assert result.details["metadata"]["title"] == "Pilot memo"


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (REPORT, "report.pdf"),
        (MEMO, "memo.docx"),
        ("\ufeffFirst  line\r\ncontinues. Next.\r\n\r\nLast".encode(), "notes.md"),
    ],
)
def test_locations_point_to_the_exact_text(data, name):
    result = extract(data, name)
    for p in result.passages:
        assert " ".join(result.text[p.start : p.end].split()) == p.text


def test_sentence_splitting():
    def split(content):
        return [p.text for p in split_passages(content)]

    assert split("Dr. Lee came. We met e.g. Anna at 3.5 km.") == [
        "Dr. Lee came.",
        "We met e.g. Anna at 3.5 km.",
    ]
    assert split("1. Add sources. 2. Review.") == ["1. Add sources.", "2. Review."]
    long = split("word " * 400)
    assert max(map(len, long)) <= MAX_PASSAGE_CHARS
    assert " ".join(long).split() == ["word"] * 400


def test_text_encodings():
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        assert extract("Café costs £5.".encode(encoding), "a.txt").text == "Café costs £5."


# --- files that can't be used


def zipped(name: str, content: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, content)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("data", "name", "message"),
    [
        (b"", "a.pdf", "empty"),
        (b"", "a.docx", "empty"),
        (b"  \n\n ", "a.txt", "no text"),
        (b"%PDF-1.7 garbage", "a.pdf", "damaged"),
        (REPORT[: len(REPORT) // 3], "a.pdf", "damaged"),
        (b"not a pdf", "a.pdf", "damaged"),
        (pdf([]), "scan.pdf", "no selectable text"),
        (pdf(*[["Text."]] * 21), "long.pdf", "21 pages"),
        (b"not a zip", "a.docx", "damaged"),
        (MEMO[: len(MEMO) // 2], "a.docx", "damaged"),
        (zipped("other.xml", b"<a/>"), "a.docx", "damaged"),
        (word(""), "a.docx", "no text"),
        (b"\x00\x01\x02\x00", "a.txt", "isn't a text file"),
        (b"MZ", "a.exe", "can't be read"),
        (b"old format", "a.doc", "can't be read"),
        (b"x", "noextension", "can't be read"),
        (b"word " * 30_000, "a.txt", "characters"),
    ],
)
def test_unusable_files_are_refused_and_nothing_is_stored(db, tmp_path, data, name, message):
    with pytest.raises(IngestError, match=message):
        db.add_file(data, name, "mine")
    assert db.sources() == []
    assert list((tmp_path / "data" / "files").iterdir()) == []


def test_a_page_without_text_is_reported():
    result = extract(pdf(["Some text."], []), "mixed.pdf")
    assert result.details["pages_without_text"] == [2]


# --- storage, provenance and stable IDs


def test_sources_survive_a_restart(db, tmp_path):
    added = db.add_file(REPORT, "report.pdf", "someone_else")
    units = db.evidence([added.id])
    db.close()
    reopened = Database(tmp_path / "data")
    assert reopened.sources() == [added]
    assert reopened.evidence([added.id]) == units
    assert reopened.search("migration", [added.id], 5) == ["S1-1"]
    reopened.close()


def test_every_passage_leads_back_to_its_document(db):
    db.add_text("Notes", "Something else.", "mine")
    source = db.add_file(REPORT, r"C:\private\report.pdf", "someone_else")
    assert (source.file_name, source.kind, source.ownership) == (
        "report.pdf",
        "pdf",
        "someone_else",
    )
    assert db.file_path(source).read_bytes() == REPORT
    full_text = db.source_text(source.id)
    for unit in db.evidence([source.id]):
        assert unit.source_id == source.id
        assert " ".join(full_text[unit.char_start : unit.char_end].split()) == unit.text
    assert db.evidence([source.id])[2].page == 2


def test_evidence_ids_are_stable(db, tmp_path):
    first = db.add_file(REPORT, "report.pdf", "mine")
    again = db.add_file(REPORT, "renamed.pdf", "mine")  # the same content
    assert again == first
    db.add_file(MEMO, "memo.docx", "mine")
    assert [u.id for u in db.evidence(["S1"])] == ["S1-1", "S1-2", "S1-3"]

    other = Database(tmp_path / "other")  # the same file gives the same passages elsewhere
    other.add_file(REPORT, "report.pdf", "mine")
    assert other.evidence(["S1"]) == db.evidence(["S1"])
    other.close()


def test_ownership_cannot_change_by_adding_a_file_again(db):
    db.add_file(REPORT, "report.pdf", "someone_else")
    with pytest.raises(IngestError, match="other ownership"):
        db.add_file(REPORT, "report.pdf", "mine")
    assert db.sources()[0].ownership == "someone_else"


def test_the_database_rejects_unknown_ownership_and_sources(db):
    with pytest.raises(IntegrityError):
        db.add_text("Notes", "Text.", "nobody")
    with pytest.raises(IntegrityError), db.engine.begin() as connection:
        connection.execute(text("INSERT INTO run_source VALUES (9, 9)"))


def test_a_run_sees_only_its_own_sources(db):
    db.add_text("A", "The meetup was busy.", "mine")
    db.add_text("B", "The meetup was quiet.", "mine")
    store = EvidenceStore(db, ["S2"])
    assert [u.id for u in store.search("meetup")] == ["S2-1"]
    assert store.search("meetup", "S1") == []
    with pytest.raises(ValueError, match="S9"):
        EvidenceStore(db, ["S9"])


def test_a_database_from_another_version_is_refused(db, tmp_path):
    with db.engine.begin() as connection:
        connection.execute(text("PRAGMA user_version = 99"))
    with pytest.raises(RuntimeError, match="version 99"):
        Database(tmp_path / "data")
