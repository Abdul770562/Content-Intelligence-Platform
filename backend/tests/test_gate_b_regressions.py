"""Regression tests built from the failures in the first Gate B run. Not an evaluation.

The model's part is scripted, so these tests only show that code no longer lets a known failure
through. They say nothing about accuracy on new statements.
"""

import json
from pathlib import Path

import pytest

from groundwork.agent.records import Sentence
from groundwork.evidence import EvidenceStore
from groundwork.verify import Finding, Judgement, Verifier, find_passages

FOLDER = Path(__file__).resolve().parents[2] / "evals"
DATA = json.loads((FOLDER / "verification/gate_b/dataset.json").read_text(encoding="utf-8"))
[REPORT] = (FOLDER / "reports").glob("gate-b-verification-20261213-154354.json")
FIRST_RUN = {r["id"]: r for r in json.loads(REPORT.read_text(encoding="utf-8"))["rows"]}
ACCEPTED = [
    i for i, r in FIRST_RUN.items() if r["expected"] != "supported" and r["got"] == "supported"
]
SUPPORTED = [i for i, r in FIRST_RUN.items() if r["expected"] == "supported"]
VERDICTS = {
    "unsupported": "goes_beyond",
    "needs_confirmation": "goes_beyond",
    "contradicted": "contradicted",
    "conflicting": "sources_disagree",
}


@pytest.fixture(scope="module")
def stores():
    result = {}
    for source_set in DATA["sets"]:
        store = result[source_set["id"]] = EvidenceStore()
        for s in source_set["sources"]:
            store.add_text(s["title"], s["text"], s["ownership"])
    return result


def check(stores, i, verdict, supports=None):
    """Repeat the quotes that the model gave in the first run, with another verdict."""
    row = FIRST_RUN[i]

    def judge(*_):
        return Judgement(
            reason="",
            claim_type=row["judge"]["claim_type"],
            contradicts=row["judge"]["contradicts"],
            supports=row["judge"]["supports"] if supports is None else supports,
            verdict=verdict,
        )

    store = stores[row["set"]]
    sentence = Sentence(text=row["text"], kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 5).status


@pytest.mark.parametrize("i", ACCEPTED)
def test_listing_a_passage_no_longer_outweighs_the_verdict(stores, i):
    expected = FIRST_RUN[i]["expected"]
    assert check(stores, i, VERDICTS[expected]) == expected


@pytest.mark.parametrize(
    "i",
    [
        "choir-03",  # two or one singers
        "cargo_bikes-04",  # five bikes or riders
        "sleep_app-07",  # 19 or 21 finishers
        "marathon-07",  # three times or twice a week
        # The rest were reported as merely unsupported.
        "picture_book-05",
        "hiring-12",
    ],
)
def test_code_sees_another_number_even_if_the_model_does_not(stores, i):
    assert check(stores, i, "fully_stated") == FIRST_RUN[i]["expected"]


@pytest.mark.parametrize("i", ["choir-15", "picture_book-09", "sleep_app-15", "marathon-09"])
def test_code_sees_lost_doubt_even_if_the_model_does_not(stores, i):
    assert check(stores, i, "fully_stated") == "unsupported"


@pytest.mark.parametrize(
    "i", ["choir-11", "choir-13", "cargo_bikes-14", "hiring-18", "sleep_app-02", "sleep_app-05"]
)
def test_evidence_beside_a_match_is_shown(stores, i):
    row = FIRST_RUN[i]
    shown = {u.id for u in find_passages(row["text"], [], stores[row["set"]])}
    assert all(shown & set(ids) for ids in row["evidence_passages"])


@pytest.mark.parametrize("i", SUPPORTED)
def test_code_does_not_flag_good_statements(stores, i):
    if i == "marathon-10":
        pytest.xfail("code can't subtract one from twelve")
    if i == "choir-18":  # "knew one of the singers personally"
        pytest.xfail("D-046: 'personally' is in no source, so alignment asks for a quick check")
    row = FIRST_RUN[i]
    quotes = [
        Finding(id=ids[0], quote=q)
        for q, ids in zip(row["evidence"], row["evidence_passages"], strict=True)
    ]
    assert check(stores, i, "fully_stated", quotes) == "supported"
