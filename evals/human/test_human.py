"""Tests of the human labelling tools: statistics, workbooks, privacy and the build/score cycle.

Offline. The build writes into a temporary folder, never into `work/`.
"""

import csv
import hashlib
import importlib.util
import json
import math
import random
import shutil
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import labelling as lab  # noqa: E402


def _load(name: str, file: str):
    """evals/mvp has a build.py too: load these under their own names."""
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("human_build", "build.py")
score = _load("human_score", "score.py")


# --- statistics against worked examples


def test_cohen_kappa_worked_example():
    # Wikipedia, "Cohen's kappa": 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no -> 0.4.
    a = ["yes"] * 25 + ["no"] * 25
    b = ["yes"] * 20 + ["no"] * 5 + ["yes"] * 10 + ["no"] * 15
    assert lab.cohen_kappa(a, b) == pytest.approx(0.4)


def test_cohen_kappa_edges():
    assert lab.cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == pytest.approx(1.0)
    assert math.isnan(lab.cohen_kappa(["a", "a"], ["a", "a"]))
    with pytest.raises(ValueError):
        lab.cohen_kappa(["a"], ["a", "b"])
    with pytest.raises(ValueError):
        lab.cohen_kappa([], [])


def test_fleiss_kappa_worked_example():
    # Wikipedia, "Fleiss' kappa": 10 items, 14 raters, 5 categories -> 0.210.
    table = [
        [0, 0, 0, 0, 14],
        [0, 2, 6, 4, 2],
        [0, 0, 3, 5, 6],
        [0, 3, 9, 2, 0],
        [2, 2, 8, 1, 1],
        [7, 7, 0, 0, 0],
        [3, 2, 6, 3, 0],
        [2, 5, 3, 2, 2],
        [6, 5, 2, 1, 0],
        [0, 2, 2, 3, 7],
    ]
    assert lab.fleiss_kappa(table) == pytest.approx(0.20993, abs=1e-4)


def test_fleiss_kappa_edges():
    assert lab.fleiss_kappa([[3, 0], [0, 3]]) == pytest.approx(1.0)
    assert math.isnan(lab.fleiss_kappa([[3, 0], [3, 0]]))
    with pytest.raises(ValueError):
        lab.fleiss_kappa([[3, 0], [2, 0]])  # unequal number of ratings
    with pytest.raises(ValueError):
        lab.fleiss_kappa([[1, 0]])  # one rater
    with pytest.raises(ValueError):
        lab.fleiss_kappa([])


def test_counts_and_confusion():
    ratings = [["supported", "supported", "unsupported"], ["contradicted"] * 3]
    assert lab.category_counts(ratings) == [[2, 0, 1, 0], [0, 3, 0, 0]]
    matrix = lab.confusion(["supported", "unsupported"], ["supported", "contradicted"])
    assert matrix[0][0] == 1 and matrix[2][1] == 1 and sum(map(sum, matrix)) == 2


def test_labels_match_app_statuses():
    statuses = (HERE.parents[1] / "backend/src/groundwork/agent/records.py").read_text()
    for code in [*lab.CODES, "conflicting"]:
        assert f'"{code}"' in statuses
    assert lab.FROM_APP["conflicting"] == "contradicted"
    assert lab.parse_label("  needs AUTHOR   confirmation ") == "needs_confirmation"
    assert lab.parse_label("yes") is None


# --- build


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("human")
    return out, build.build(out)


def _cells(path: Path) -> list[str]:
    wb = load_workbook(path)
    found = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    found.append(str(cell.value))
                if cell.hyperlink:
                    found.append(str(cell.hyperlink.target))
    return found


def test_sample_is_stratified_and_traceable(built):
    _, mapping = built
    rows = mapping["statements"]
    assert len(rows) == build.SAMPLE_SIZE
    assert [r["anon_id"] for r in rows] == [f"H{n:03d}" for n in range(1, 201)]
    assert len({(r["dataset"], r["original_id"]) for r in rows}) == len(rows)
    counts = {r["category"] for r in rows}
    assert len(counts) == 10
    assert {r["input_type"] for r in rows} == {"text", "pdf", "audio", "image"}
    assert mapping["seeds"] == {
        "sample": build.SAMPLE_SEED,
        "packets": build.PACKET_SEED,
        "workbook_order": build.ORDER_SEEDS,
    }
    # The private mapping keeps the original AI-side labels, untouched.
    gate_b = json.loads((HERE.parent / "verification/gate_b/dataset.json").read_text("utf-8"))
    original = {s["id"]: s for s in gate_b["statements"]}
    for r in rows:
        if r["dataset"] == "gate_b_1":
            assert r["raw_ai"]["expected"] == original[r["original_id"]]["expected"]
            assert r["text"] == original[r["original_id"]]["text"]


def test_nothing_private_in_the_pool():
    packets, items, _ = build.pool()
    files = [s.file for p in packets.values() for s in p.sources if s.file]
    assert files and not any("private" in f for f in files)
    assert {i.dataset for i in items} == {
        "gate_b_1",
        "gate_b_2",
        "gate_b_3",
        "mvp_dev",
        "mvp_final",
        "mvp_remediation",
    }


def test_workbooks_hide_ai_labels_and_origin(built):
    out, mapping = built
    hidden = {r["original_id"] for r in mapping["statements"]}
    hidden |= {r["dataset"] for r in mapping["statements"]}
    hidden |= {p["origin"] for p in mapping["packets"].values()}
    for person in lab.WORKBOOKS:
        cells = _cells(out / "blank" / f"{person}.xlsx")
        assert not hidden & set(cells)
        text = "\n".join(cells)
        for word in (
            "gate_b",
            "mvp_",
            "first_person_",
            "altered_f",
            "invented_fact",
            "ai_label",
            "needs_confirmation",
            "misleading_paraphrase",
            "sources_disagree",
        ):
            assert word not in text
        assert ":\\" not in text and "/Users/" not in text and "evals/" not in text
    with (out / "send" / "owner.zip").open("rb") as f:
        names = __import__("zipfile").ZipFile(f).namelist()
    assert "groundwork-labelling-owner/LABELLING_GUIDE.md" in names
    assert not any("mapping" in n or "private" in n for n in names)
    assert any(n.endswith(".m4a") for n in names) and any(n.endswith(".png") for n in names)


def test_workbooks_have_dropdown_and_media_links(built):
    out, mapping = built
    wb = load_workbook(out / "blank" / "owner.xlsx")
    sheet = wb[lab.STATEMENTS]
    assert [c.value for c in sheet[1]] == lab.HEADERS
    rules = sheet.data_validations.dataValidation
    assert len(rules) == 1 and rules[0].type == "list"
    assert all(name in rules[0].formula1 for name in lab.LABELS)
    assert str(rules[0].sqref) == f"E2:E{len(mapping['statements']) + 1}"
    links = [c.hyperlink.target for c in wb[lab.SOURCES]["H"] if c.hyperlink]
    assert links and all(link.startswith("media/") for link in links)
    for link in links:
        assert (out / "blank" / link).is_file()


def test_independent_reproducible_orders(built, tmp_path):
    out, mapping = built
    orders = {}
    for person in lab.WORKBOOKS:
        sheet = load_workbook(out / "blank" / f"{person}.xlsx")[lab.STATEMENTS]
        orders[person] = [row[0] for row in sheet.iter_rows(min_row=2, values_only=True)]
        expected = sorted(r["anon_id"] for r in mapping["statements"])
        random.Random(build.ORDER_SEEDS[person]).shuffle(expected)
        assert orders[person] == expected == mapping["workbook_order"][person]
    assert len({tuple(o) for o in orders.values()}) == 3
    assert all(sorted(o) == sorted(orders["owner"]) for o in orders.values())
    # The same statement keeps the same ID and text in every workbook.
    texts = {}
    for person in lab.WORKBOOKS:
        sheet = load_workbook(out / "blank" / f"{person}.xlsx")[lab.STATEMENTS]
        for row in sheet.iter_rows(min_row=2, values_only=True):
            assert texts.setdefault(row[0], row[1]) == row[1]


def test_build_is_byte_identical_and_spares_returned_files(built, tmp_path):
    out, _ = built
    shutil.copytree(out, tmp_path / "again")
    returned = tmp_path / "again" / "returned" / "owner.xlsx"
    returned.write_bytes(b"filled")
    build.build(tmp_path / "again")
    assert returned.read_bytes() == b"filled"
    for path in sorted(out.rglob("*")):
        if path.is_file():
            again = tmp_path / "again" / path.relative_to(out)
            assert (
                hashlib.sha256(path.read_bytes()).digest()
                == hashlib.sha256(again.read_bytes()).digest()
            )


# --- reading filled workbooks


def _fill(
    out: Path, person: str, labels: dict[str, object], notes: dict[str, str] | None = None
) -> Path:
    wb = load_workbook(out / "blank" / f"{person}.xlsx")
    sheet = wb[lab.STATEMENTS]
    for row in sheet.iter_rows(min_row=2):
        sid = row[0].value
        row[4].value = labels.get(sid)
        row[5].value = (notes or {}).get(sid)
    target = out / "returned" / f"{person}.xlsx"
    wb.save(target)
    return target


def test_missing_invalid_and_changed_ids(built, tmp_path):
    out, mapping = built
    work = tmp_path / "w"
    shutil.copytree(out, work)
    ids = sorted(r["anon_id"] for r in mapping["statements"])
    labels = dict.fromkeys(ids, "Supported") | {
        "H001": None,
        "H002": "Maybe",
        "H003": " supported ",
    }
    path = _fill(work, "owner", labels, {"H004": "R5: two versions"})
    got = lab.read_labels(path, ids)
    assert got.missing == ["H001"] and got.invalid == {"H002": "Maybe"}
    assert got.labels["H003"] == "supported" and got.notes["H004"] == "R5: two versions"
    with pytest.raises(ValueError, match="IDs changed"):
        lab.read_labels(path, [*ids, "H999"])
    wb = load_workbook(path)
    wb[lab.STATEMENTS]["A2"] = "X1"
    wb.save(path)
    with pytest.raises(ValueError, match="IDs changed"):
        lab.read_labels(path, ids)


# --- round trip


def test_build_score_round_trip(built, tmp_path):
    out, mapping = built
    work = tmp_path / "w"
    shutil.copytree(out, work)
    rows = {r["anon_id"]: r for r in mapping["statements"]}
    truth = {
        i: lab.NAMES[r["ai_label"] or ("contradicted" if r["ai_flagged"] else "supported")]
        for i, r in rows.items()
    }
    ids = sorted(rows)
    _fill(work, "owner", truth, {ids[0]: "R4: no own note"})
    _fill(work, "labeller-1", truth | {ids[1]: "Unsupported"})
    _fill(
        work,
        "labeller-2",
        truth | {ids[1]: "Unsupported", ids[2]: "Contradicted", ids[3]: None, ids[4]: "no idea"},
    )

    with pytest.raises(SystemExit):
        score.main(["--work", str(tmp_path / "nothing")])
    score.main(["--work", str(work)])
    report = (work / "scores" / "AGREEMENT.md").read_text("utf-8")
    assert "Fleiss' kappa, three labellers" in report
    assert "1 missing" in report and "1 invalid" in report
    assert "Statements: 200. With three valid labels: 198." in report

    sheet_path = work / "scores" / "disagreements.xlsx"
    sheet = load_workbook(sheet_path)["Disagreements"]
    disputed = [row[0] for row in sheet.iter_rows(min_row=2, values_only=True)]
    expected_disputed = [ids[1], ids[3], ids[4]]
    if truth[ids[2]] != "Contradicted":
        expected_disputed.append(ids[2])
    assert disputed == sorted(expected_disputed)
    shown = "\n".join(_cells(sheet_path))
    assert "gate_b" not in shown and "mvp_" not in shown

    with pytest.raises(ValueError, match="isn't finished"):
        score.main(["--work", str(work), "--final"])
    wb = load_workbook(sheet_path)
    for row in wb["Disagreements"].iter_rows(min_row=2):
        row[10].value, row[11].value, row[12].value = "Unsupported", "R8", "nothing says so"
    wb.save(sheet_path)
    filled = sheet_path.read_bytes()
    score.main(["--work", str(work)])  # a second scoring run must not replace the adjudication
    assert sheet_path.read_bytes() == filled
    score.main(["--work", str(work), "--final"])

    with (work / "scores" / "dev_labels.csv").open(encoding="utf-8") as f:
        final = {row["anon_id"]: row for row in csv.DictReader(f)}
    assert len(final) == 200
    for i, row in final.items():
        assert row["original_id"] == rows[i]["original_id"] and row["dataset"] == rows[i]["dataset"]
    assert final[ids[0]]["decided_by"] == "unanimous"
    assert final[ids[0]]["owner_notes"] == "R4: no own note"
    assert final[ids[1]]["label"] == "unsupported" and final[ids[1]]["decided_by"] == "adjudicated"
    assert final[ids[1]]["owner_label"] == lab.LABELS[truth[ids[1]]]
    assert final[ids[4]]["labeller-2_label"] == "invalid:no idea"
    assert final[ids[3]]["labeller-2_label"] == ""
    assert "| R8 |" in (work / "scores" / "ADJUDICATION.md").read_text("utf-8")
    ai = (work / "scores" / "AI_VS_HUMAN.md").read_text("utf-8")
    assert "not** evidence" in ai and "## Per category" in ai
    # The returned workbooks are left as they were.
    assert lab.read_labels(work / "returned" / "owner.xlsx", ids).notes[ids[0]] == "R4: no own note"


def test_low_agreement_is_flagged(built, tmp_path):
    out, mapping = built
    work = tmp_path / "w"
    shutil.copytree(out, work)
    ids = sorted(r["anon_id"] for r in mapping["statements"])
    rng = random.Random(7)
    for person in lab.WORKBOOKS:
        _fill(work, person, {i: rng.choice(list(lab.LABELS)) for i in ids})
    score.main(["--work", str(work)])
    assert "WARNING: Fleiss' kappa" in (work / "scores" / "AGREEMENT.md").read_text("utf-8")
