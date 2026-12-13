"""Numbers in context and lost doubt. The examples are unrelated to the evaluation data."""

import pytest

from groundwork.agent.records import Sentence
from groundwork.evidence import EvidenceStore
from groundwork.textcheck import amounts, lost_doubt, rounds
from groundwork.verify import Finding, Judgement, Verifier


def check(source, text):
    """The model wrongly or rightly says that the last passage fully states the sentence."""
    store = EvidenceStore()
    store.add_text("Source", source, "mine")
    last = list(store.units.values())[-1]

    def judge(*_):
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=[],
            supports=[Finding(id=last.id, quote=last.text)],
            verdict="fully_stated",
        )

    sentence = Sentence(text=text, kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 5).status


def test_what_a_number_counts():
    found = amounts("We planted five young trees and one hedge, and 40 were sold.")
    assert [(a.number, a.what, a.named) for a in found] == [
        ("5", {"young", "tr"}, True),
        ("1", {"hedg"}, True),
        ("40", {"sold"}, False),
    ]
    found = amounts("It cost £1,200 in March, or 5 per cent.")
    assert [(a.number, a.unit) for a in found] == [("1200", "£"), ("march", "month"), ("5", "%")]


@pytest.mark.parametrize(
    ("source", "text", "status"),
    [
        (
            "The garden has four ponds and nine benches.",
            "The garden has nine ponds.",
            "contradicted",
        ),
        ("The garden has four ponds and nine benches.", "The garden has 4 ponds.", "supported"),
        ("The ticket was £30.", "The ticket was £45.", "contradicted"),
        ("The ferry stopped running in April.", "The ferry stopped in August.", "contradicted"),
        ("One guide got lost.", "Three guides got lost.", "contradicted"),
        ("One guide in five got lost.", "Of the guides, 20% got lost.", "unsupported"),
        ("The trip had 52 guests.", "About 50 guests came on the trip.", "supported"),
        ("The trip had 52 guests.", "More than 50 guests came on the trip.", "supported"),
        ("The trip had 52 guests.", "More than 70 guests came on the trip.", "contradicted"),
        (
            "Nine boats set out. The other eight came back.",
            "Eight of nine boats returned.",
            "supported",
        ),
        (
            "Nine vans set out. The other eight came back.",
            "Eight of nine boats returned.",
            "unsupported",
        ),
    ],
)
def test_numbers_are_compared_in_context(source, text, status):
    assert check(source, text) == status


def test_rounding():
    assert rounds("almost 40 people", "40", "38")
    assert not rounds("almost 40 people", "40", "42")
    assert not rounds("over 40 people", "40", "38")
    assert not rounds("exactly 40 people", "40", "38")


@pytest.mark.parametrize(
    ("text", "quotes", "word"),
    [
        ("The bridge opens in June.", ["The bridge may open in June."], "may"),
        ("The bridge opens in June.", ["They hope to open the bridge in June."], "hope to"),
        ("The bridge might open in June.", ["The bridge may open in June."], None),
        ("They plan to open the bridge.", ["They hope to open the bridge in June."], None),
        ("The bridge opened.", ["The bridge may open.", "The bridge opened in June."], None),
        ("The bridge opened in May.", ["The bridge opened in May."], None),
        ("The work was slow.", ["The work was harder than expected."], None),
        ("We saw the sea from there.", ["We could see the sea from there."], None),
        ("The bridge opened.", [], None),
    ],
)
def test_lost_doubt(text, quotes, word):
    assert lost_doubt(text, quotes) == word
