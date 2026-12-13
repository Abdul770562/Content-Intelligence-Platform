"""Checks the Gate B data and its scoring without a model."""

from collections import Counter

import pytest
from run import (
    STATUSES,
    build_store,
    confirmation,
    load,
    passages_with,
    scores_for,
    share,
    summarise,
)

from groundwork.agent.records import SentenceCheck

DATA = load()


def perfect():
    rows = []
    for s in DATA["statements"]:
        ids = [["S1-1"]] if s["evidence"] else []
        quote = [{"evidence_id": "S1-1", "quote": "x"}]
        rows.append(
            s
            | {
                "got": s["expected"],
                "check": {"supporting": quote},
                "evidence_passages": ids,
                "confirmation": "refused",
            }
        )
    return rows


@pytest.mark.parametrize(("number", "total"), [("1", 114), ("2", 114), ("3", 174)])
def test_the_dataset_is_consistent(number, total):
    data = load(number)
    statements = data["statements"]
    assert len({s["text"] for s in statements}) == len(statements) == total
    assert set(Counter(s["set"] for s in statements).values()) == {total // 6}
    stores = {s["id"]: build_store(s) for s in data["sets"]}
    for s in statements:
        assert s["expected"] in STATUSES
        assert all(passages_with(stores[s["set"]], s["evidence"])), s["id"]
        if s["expected"] in ("supported", "contradicted", "conflicting"):
            assert s["evidence"], s["id"]
        if s["expected"] == "conflicting":
            assert len(s["evidence"]) == 2


def test_perfect_answers_meet_every_criterion():
    result = summarise(perfect())
    assert all(result["criteria"].values())
    assert result["wrongly_accepted"] == result["wrongly_flagged"] == []
    assert {c["f1"] for c in result["classes"].values()} == {1.0}


def test_accepting_or_flagging_everything_fails():
    for status, failed in (("supported", "1 problems"), ("unsupported", "2 supported")):
        rows = [r | {"got": status} for r in perfect()]
        criteria = summarise(rows)["criteria"]
        assert not next(v for k, v in criteria.items() if k.startswith(failed))


def test_scores():
    pairs = [("supported", "supported"), ("supported", "unsupported"), ("unsupported", "supported")]
    rows = [{"expected": e, "got": g} for e, g in pairs]
    result = scores_for(rows, {"supported"})
    assert (result["precision"], result["recall"], result["f1"]) == (0.5, 0.5, 0.5)
    assert share(26, 32)["low"] == 0.647  # agrees with the example in docs/ROADMAP.md


def test_what_a_confirmation_would_do():
    def after(text, status):
        return confirmation(text, SentenceCheck(status=status))

    assert after("I won.", "needs_confirmation") == "settled by the author"
    assert after("I won.", "contradicted") == "recorded, still unresolved"
    assert after("It won.", "unsupported") == "refused"
    assert after("I won.", "supported") == "not flagged"
