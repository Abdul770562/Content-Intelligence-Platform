"""Warning levels (D-039). The examples are unrelated to the evaluation data."""

import pytest

from groundwork.agent.records import Quote, Sentence, SentenceCheck
from groundwork.evidence import EvidenceStore
from groundwork.severity import CAUSES, LABELS, ORDER, WORDING, flag_for
from groundwork.verify import NOT_CHECKED, Finding, Judgement, Verifier

STATUSES = ["supported", "not_checked", "contradicted", "conflicting", "unsupported",
            "needs_confirmation"]  # fmt: skip
QUOTE = Quote(evidence_id="S1-1", quote="Several neighbours came.")


def level(status, cause="", checked=True, supported=True, contradicted=False):
    found = flag_for(status, cause, checked, supported, contradicted)
    return found and found.level


@pytest.mark.parametrize("cause", ["", *CAUSES])
@pytest.mark.parametrize("status", STATUSES)
def test_every_status_and_cause_has_one_level(status, cause):
    expected = {
        "supported": None,
        "not_checked": None,
        "contradicted": "critical",
        "conflicting": "critical",
        "needs_confirmation": "confirm",
        "unsupported": "review" if cause in WORDING | {"added_words"} else "warning",
    }[status]
    assert level(status, cause) == expected


@pytest.mark.parametrize("cause", sorted(WORDING))
def test_review_needs_support_and_nothing_against_it(cause):
    assert level("unsupported", cause) == "review"
    assert level("unsupported", cause, supported=False) == "warning"
    assert level("unsupported", cause, contradicted=True) == "warning"
    assert level("unsupported", cause, checked=False) == "warning"
    # Never for a contradiction or a confirmation, whatever the rule.
    assert level("contradicted", cause, contradicted=True) == "critical"
    assert level("needs_confirmation", cause) == "confirm"


def test_only_the_four_wording_rules_can_be_reviewed():
    assert {"added_link", "added_rate", "more_than_said", "other_thing_alone"} == WORDING
    assert CAUSES.keys() >= WORDING
    never = "partial doubt number quotation range no_support other_people wrong_speaker"
    never += " denies_unknown feeling context citation unchecked looks image not_backed"
    for cause in never.split():
        assert cause in CAUSES
        assert level("unsupported", cause) == "warning", cause


def test_labels_and_order():
    assert ORDER == ("critical", "warning", "review", "confirm")
    assert LABELS == {
        "critical": "A source says otherwise",
        "warning": "No support found",
        "review": "Worded differently — quick check",
        "confirm": "Needs your confirmation",
    }
    found = flag_for("conflicting", "sources_disagree", True, True, True)
    assert found is not None and (found.rank, found.label) == (0, "A source says otherwise")
    assert "pick one, or mention both" in found.meaning


def test_a_check_carries_its_warning():
    check = SentenceCheck(status="unsupported", cause="added_link", supporting=[QUOTE])
    assert check.warning is not None and check.warning.level == "review"
    assert check.model_dump()["warning"]["label"] == "Worded differently — quick check"
    assert SentenceCheck(status="supported", supporting=[QUOTE]).warning is None
    # A check stored before Step 11 has no cause, so it is never shown as review.
    old = SentenceCheck.model_validate({"status": "unsupported", "supporting": [QUOTE]})
    assert old.warning is not None and old.warning.level == "warning"
    # The stored dump reads back; the warning is computed again, not taken from the dump.
    assert SentenceCheck(**check.model_dump()).warning == check.warning
    assert NOT_CHECKED.warning is not None and NOT_CHECKED.warning.level == "warning"
    assert NOT_CHECKED.warning.label == "Couldn't be checked"
    assert "no usable answer" in NOT_CHECKED.warning.meaning


def checked(source, text, evidence_ids=()):
    """The model says that every passage of the source fully states the sentence."""
    store = EvidenceStore()
    store.add_text("Notes", source, "mine")
    units = list(store.units.values())

    def judge(*_):
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=[],
            supports=[Finding(id=u.id, quote=u.text) for u in units],
            verdict="fully_stated",
        )

    sentence = Sentence(text=text, kind="fact", evidence_ids=list(evidence_ids))
    return Verifier(store, judge, second=None).check(sentence, store.units, 5)


@pytest.mark.parametrize(
    ("source", "text", "cause"),
    [
        (
            "Twelve pupils finished the course. Three went on to study maths.",
            "Twelve pupils finished the course, and three of them went on to study maths.",
            "added_link",
        ),
        (
            "Several neighbours joined the clean-up.",
            "Many neighbours joined the clean-up.",
            "more_than_said",
        ),
        (
            "The volunteers worked 30 hours on the garden.",
            "The volunteers worked 30 hours per week on the garden.",
            "added_rate",
        ),
    ],
)
def test_a_wording_rule_after_full_support_is_a_review(source, text, cause):
    check = checked(source, text)
    assert (check.status, check.cause) == ("unsupported", cause)
    assert check.warning is not None and check.warning.level == "review"


@pytest.mark.parametrize(
    ("source", "text", "cause"),
    [
        ("The repair may have saved 200 euros.", "The repair saved 200 euros.", "doubt"),
        ("The repair saved money.", "The repair saved 200 euros.", "number"),
    ],
)
def test_other_code_rules_stay_warnings(source, text, cause):
    check = checked(source, text)
    assert (check.status, check.cause) == ("unsupported", cause)
    assert check.warning is not None and check.warning.level == "warning"


def test_another_figure_is_critical_although_the_model_accepted_it():
    check = checked("The repair saved 200 euros.", "The repair saved 300 euros.")
    assert (check.status, check.cause) == ("contradicted", "contradiction")
    assert check.warning is not None and check.warning.level == "critical"


def test_a_wording_rule_with_a_bad_citation_is_not_wording_alone():
    check = checked(
        "Several neighbours joined the clean-up.", "Many neighbours joined the clean-up.", ["S9-9"]
    )
    assert (check.status, check.cause) == ("unsupported", "citation")
    assert check.warning is not None and check.warning.level == "warning"


def test_supported_sentences_have_no_cause_and_no_warning():
    check = checked("Several neighbours joined the clean-up.", "Several neighbours came to help.")
    assert (check.status, check.cause, check.warning) == ("supported", "", None)
