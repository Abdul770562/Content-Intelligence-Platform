"""Tests of the Step 11 threshold calibration (D-039). No model is called; numbers are made up."""

import importlib.util
import math
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from groundwork.severity import CAUSES, flag_for

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dev_metrics as metrics  # noqa: E402

_spec = importlib.util.spec_from_file_location("dev_calibrate", HERE / "calibrate.py")
cal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cal)  # type: ignore[union-attr]


def statement(anon_id, packet, label="unsupported"):
    return cal.run.Statement(anon_id, "x", (), packet, label, "construction", "c", "text")


def record(anon_id, status, scores=(), level=None):
    warning = {"level": level, "rank": cal.LEVELS.index(level)} if level else None
    return {
        "anon_id": anon_id,
        "status": status,
        "clear_scores": list(scores),
        "sentences": [{"status": status, "warning": warning}],
    }


# --- the finite-sample quantile


def test_a_known_quantile():
    # n = 39, alpha = 5%: k = ceil(40 * 0.95) = 38, so q is the second highest score.
    scores = [i / 40 for i in range(1, 40)]
    found = cal.conformal_threshold(scores)
    assert (found["n"], found["k"], found["quantile"]) == (39, 38, 0.95)
    assert found["threshold"] == math.nextafter(0.95, math.inf) and not found["floored"]
    # One score of 39 is at least the threshold: (1 + 1) / 40 = 5%. At 0.95 itself, 3 / 40 > 5%,
    # so this is the lowest threshold that meets the bound.
    assert found["bound"] == 0.05
    assert (sum(s >= 0.95 for s in scores) + 1) / 40 > 0.05


def test_with_19_scores_the_quantile_is_the_highest():
    found = cal.conformal_threshold([(50 + i) / 100 for i in range(19)])
    assert (found["k"], found["quantile"]) == (19, 0.68)
    assert found["threshold"] > 0.68


def test_ties_are_never_cleared():
    found = cal.conformal_threshold([0.3] * 5 + [0.95] * 15)
    assert (found["k"], found["quantile"]) == (20, 0.95)
    assert found["threshold"] > 0.95  # clearing means p > q: no tied score clears


@pytest.mark.parametrize("n", [0, 1, 18])
def test_too_few_scores_leave_the_quantile_undefined(n):
    found = cal.conformal_threshold([0.2] * n)
    assert found["threshold"] is None and found["quantile"] is None
    assert "undefined" in found["note"]


def test_a_quantile_of_one_leaves_no_threshold():
    found = cal.conformal_threshold([0.4] * 10 + [1.0] * 10)
    assert (found["quantile"], found["threshold"]) == (1.0, None)


def test_k_is_computed_exactly():
    # (n + 1)(1 - alpha) = 19 exactly for n = 18 + 1; floating point mustn't make it 20.
    assert cal.conformal_threshold([0.6] * 19, Fraction(1, 20))["k"] == 19
    assert cal.conformal_threshold([0.6] * 19, "0.05")["k"] == 19


def test_the_floor_of_one_half():
    found = cal.conformal_threshold([0.1] * 25)
    assert (found["threshold"], found["floored"]) == (0.5, True)


# --- folds


PACKETS = [f"p{i:02}" for i in range(30)]


def test_folds_are_whole_packets_and_reproducible():
    first, second = cal.split_packets(PACKETS * 3)
    assert (len(first), len(second)) == (15, 15)
    assert not set(first) & set(second) and set(first) | set(second) == set(PACKETS)
    assert cal.split_packets(list(reversed(PACKETS))) == (first, second)
    assert cal.split_packets(PACKETS, seed=1) != (first, second)
    assert cal.SEED == 20261228


def test_no_packet_is_in_both_folds():
    statements = [statement(f"H{i:03}", PACKETS[i % 30]) for i in range(100)]
    fold = cal.folds_of(statements)
    by_packet: dict[str, set[int]] = {}
    for s in statements:
        by_packet.setdefault(s.packet, set()).add(fold[s.anon_id])
    assert all(len(f) == 1 for f in by_packet.values())
    assert set(fold.values()) == {0, 1}


# --- choosing and accepting


def test_the_more_conservative_threshold_is_chosen():
    assert cal.final_threshold([0.7, 0.95]) == 0.95
    assert cal.final_threshold([0.95, 0.7]) == 0.95
    assert cal.final_threshold([0.2, 0.3]) == 0.5
    assert cal.final_threshold([None, 0.95]) is None
    assert cal.final_threshold([]) is None


def test_0_9_stays_unless_a_threshold_is_accepted():
    assert cal.decision(None, True) == 0.9
    assert cal.decision(0.95, False) == 0.9
    assert cal.decision(0.95, True) == 0.95


def summary(recall, problem, flags, correct, failed=0):
    return {
        "recall": metrics.wilson(recall, problem),
        "false_flag_rate": metrics.wilson(flags, correct),
        "failed": failed,
    }


def test_acceptance():
    base = summary(88, 89, 11, 75)
    fold = {"base": summary(40, 41, 5, 30), "result": summary(40, 41, 5, 30)}
    assert cal.accepted(base, summary(88, 89, 11, 75), [fold, fold]) == (True, [])
    ok, why = cal.accepted(base, summary(88, 89, 12, 75), [fold, fold])
    assert not ok and why == ["more false flags than at 0.9"]
    ok, why = cal.accepted(base, summary(84, 89, 9, 75), [fold, fold])
    assert not ok and why == ["recall below 95%"]
    worse = {"base": summary(40, 41, 5, 30), "result": summary(40, 41, 6, 30)}
    ok, why = cal.accepted(base, summary(88, 89, 11, 75), [fold, worse])
    assert not ok and why == ["held-out false flags above 0.9's (calibrated on B)"]
    ok, why = cal.accepted(base, summary(88, 89, 11, 75), [None, fold])
    assert not ok and "no held-out evaluation" in why[0]
    ok, why = cal.accepted(base, summary(88, 88, 11, 75, failed=1), [fold, fold])
    assert not ok and why == ["1 failed check(s)"]


# --- scores, clearing and lost catches


def test_scores_and_clearing():
    assert cal.score_of({"clear_scores": [0.2, None, 0.7]}) == 0.7
    assert cal.score_of({"clear_scores": [None]}) is None
    assert cal.score_of({}) is None
    assert cal.score_of({"clear_scores": [0.0]}) == 0.0
    statements = [statement("H1", "p"), statement("H2", "p"), statement("H3", "p"),
                  statement("H4", "p", "supported")]  # fmt: skip
    records = [
        record("H1", "supported", [0.95]),
        record("H2", "unsupported", [0.0]),
        record("H3", "unsupported"),
        record("H4", "supported", [0.99]),
    ]
    found = cal.cleared(statements, records, {"H1", "H2", "H3", "H4"}, 0.9)
    assert (found["eligible"], found["cleared"]["hits"], found["cleared_and_unflagged"]) == (
        2,
        1,
        1,
    )


def test_lost_catches_are_listed():
    statements = [statement("H1", "p"), statement("H2", "p"), statement("H3", "p", "supported")]
    base = [record("H1", "unsupported"), record("H2", "contradicted"), record("H3", "supported")]
    other = [record("H1", "supported"), record("H2", "failed"), record("H3", "unsupported")]
    assert cal.lost_catches(statements, base, other) == ["H1", "H2"]


# --- warning levels and the false-flag metric


@pytest.mark.parametrize("cause", ["", *CAUSES])
@pytest.mark.parametrize("status", [s for s in metrics.STATUSES if s != "failed"])
def test_every_visible_level_counts_as_a_flag(status, cause):
    for supported in (True, False):
        shown = flag_for(status, cause, True, supported, False)
        assert metrics.flagged(status) == (shown is not None)


def test_levels_by_label():
    statements = [statement("H1", "p", "supported"), statement("H2", "p"), statement("H3", "p")]
    records = [
        record("H1", "unsupported", level="review"),
        record("H2", "contradicted", level="critical"),
        record("H3", "supported"),
    ]
    found = cal.levels(statements, records)
    assert found["supported"] == {"review": 1}
    assert found["problematic"] == {"critical": 1, "none": 1}


# --- recording the scores in run.py


class Verifier:
    def __init__(self, probabilities):
        self.probabilities = list(probabilities)

    def score(self, sentence, passages, timeout_s=None):
        return type("Opinion", (), {"probability": self.probabilities.pop(0)})()


def test_every_score_of_a_statement_is_kept():
    checker = type("Checker", (), {"scores": None})()
    verifier = Verifier([0.4, None, 0.93])
    cal.run.ProductChecker.watch(checker, verifier)
    assert checker.scores == []
    for _ in range(3):
        verifier.score("s", [])
    assert checker.scores == [0.4, None, 0.93]


def test_the_scores_are_part_of_the_record(tmp_path):
    packets = {"p": {"sources": []}}
    config = {"code_digest": "c", "model": "m", "model_digest": "d", "ollama_version": "v",
              "settings": {}, "speech": {}}  # fmt: skip

    def check(statement, packet):
        return {"status": "unsupported", "sentences": [], "seconds": 1.0, "clear_scores": [0.2]}

    records, _ = cal.run.evaluate([statement("H1", "p")], packets, check, config, tmp_path, "m", 1)
    assert records[0]["clear_scores"] == [0.2]
    again, counts = cal.run.evaluate(
        [statement("H1", "p")], packets, None, config, tmp_path, "m", 1
    )
    assert counts == {"replayed": 1} and again[0]["clear_scores"] == [0.2]
