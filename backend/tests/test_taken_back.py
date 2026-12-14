"""Claims that a source only mentions in order to take them back, such as "The pilot had 500 users.
Not established." The judge tends to quote such a claim as support for itself.

The first part uses answers that Qwen3.5 4B really gave about a fictional PDF on 2026-12-14. It
gave different answers to the same question, so every one of them must lead to the same result.
"""

import pytest

from groundwork.agent.records import Sentence
from groundwork.evidence import EvidenceStore
from groundwork.textcheck import is_taken_back, reports_doubt, takes_back
from groundwork.verify import Finding, Judgement, Verifier

PILOT = """This describes a pilot at a 12-person business. The team recorded forty requests.
Before the pilot, the median time was 48 hours.
The summary reports that this median fell to 30 hours.
The results should not be treated as proof that the tracker alone caused the change.
We have not tested the approach across 50 companies or established that it works everywhere.
A later note gives a different median: 36 hours rather than 30 hours.
Until the records are checked, the figure is unresolved.
Claims this document does not establish
Claim What the source establishes
The pilot included 500 users. Not established; the document describes one 12-person team.
I have implemented this system at 50 companies. Not established.
The tracker caused a 40% productivity increase. Not established; no percentage was calculated.
The pilot proves this approach works for every small business. Not established; it was small."""

NO_PROOF = "should not be treated as proof"
NOT_TESTED = "We have not tested the approach across 50 companies"
USERS, NO_USERS = "The pilot included 500 users.", "Not established; the document describes one"
EVERYWHERE, NOT_EVERYWHERE = "The pilot proves this approach", "Not established; it was small."
MANY = "I have implemented this system at 50 companies."
INCREASE, NO_INCREASE = "The tracker caused a 40% productivity increase.", "Not established; no"


def store_of(*texts):
    store = EvidenceStore()
    for number, text in enumerate(texts):
        store.add_text(f"Source {number}", text, "mine")
    return store


def check(store, text, verdict, supports=(), contradicts=(), kind="fact"):
    def findings(quotes):
        return [
            Finding(id=u.id, quote=q) for q in quotes for u in store.units.values() if q in u.text
        ]

    def judge(*_):
        return Judgement(
            reason="",
            claim_type=kind,
            contradicts=findings(contradicts),
            supports=findings(supports),
            verdict=verdict,
        )

    sentence = Sentence(text=text, kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 5)


@pytest.mark.parametrize(
    ("verdict", "contradicts"),
    [
        ("fully_stated", []),
        ("goes_beyond", []),
        ("goes_beyond", [NO_INCREASE, NO_PROOF]),
        ("goes_beyond", [NO_INCREASE, EVERYWHERE]),
        ("sources_disagree", [NO_INCREASE]),
        ("contradicted", []),
    ],
)
def test_productivity_claim_is_unsupported(verdict, contradicts):
    text = "The tracker caused a 40% increase in productivity."
    result = check(store_of(PILOT), text, verdict, [INCREASE], contradicts)
    assert result.status == "unsupported"
    assert "no percentage was calculated" in result.reasons[0]
    # Both the claim and the passage that takes it back can be inspected.
    assert [q.quote.split()[0] for q in result.supporting] == ["The", "Not"]


@pytest.mark.parametrize("verdict", ["fully_stated", "sources_disagree"])
@pytest.mark.parametrize("contradicts", [[], [NO_USERS]])
def test_user_count_is_unsupported_rather_than_conflicting(verdict, contradicts):
    result = check(store_of(PILOT), USERS, verdict, [USERS], contradicts)
    assert (result.status, result.conflicting) == ("unsupported", [])


@pytest.mark.parametrize(
    ("verdict", "supports", "contradicts"),
    [("sources_disagree", [MANY], [NOT_TESTED]), ("contradicted", [], [NOT_TESTED, MANY])],
)
def test_a_real_contradiction_is_still_one(verdict, supports, contradicts):
    text = "I have successfully implemented this system across 50 companies."
    result = check(store_of(PILOT), text, verdict, supports, contradicts, "experience")
    assert result.status == "contradicted"


def test_a_personal_claim_that_is_taken_back_is_left_to_the_author():
    result = check(store_of(PILOT), MANY, "fully_stated", [MANY], kind="experience")
    assert result.status == "needs_confirmation"


def test_disagreeing_figures():
    """One figure alone is disputed. A sentence that reports both says what the source says."""
    before, summary, note = "Before the pilot", "The summary reports", "A later note gives"
    text = "The median time fell from 48 to 30 hours."
    result = check(store_of(PILOT), text, "sources_disagree", [before, summary], [note])
    assert result.status == "conflicting"
    text = "The median time fell from 48 to 30 hours, though a later note suggests 36 hours."
    result = check(store_of(PILOT), text, "fully_stated", [before, summary, note])
    assert result.status == "supported"


# --- limits of the rule


def test_another_source_that_backs_the_claim_makes_it_a_conflict():
    store = store_of(PILOT, "We counted 500 users in the pilot.")
    result = check(store, USERS, "fully_stated", [USERS, "We counted 500 users"])
    assert result.status == "conflicting"
    assert result.conflicting[0].quote.startswith("Not established")


def test_a_passage_of_the_same_source_about_something_else_does_not_help():
    text = "The team recorded forty requests, and the pilot proves this works for everyone."
    result = check(store_of(PILOT), text, "fully_stated", ["The team recorded", EVERYWHERE])
    assert result.status == "unsupported"


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("The document describes one 12-person team.", NO_USERS),
        ("The document doesn't establish that productivity rose by 40%.", INCREASE),
        ("The claim of 500 users is unverified.", USERS),
        ("The team recorded forty requests.", "The team recorded forty requests."),
    ],
)
def test_true_sentences_beside_such_claims_are_not_flagged(text, quote):
    assert check(store_of(PILOT), text, "fully_stated", [quote]).status == "supported"


@pytest.mark.parametrize(
    "others", [[NO_USERS], ["This describes a pilot"], [NO_USERS, "This describes a pilot"]]
)
def test_a_claim_quoted_without_need_does_not_flag_a_true_sentence(others):
    """The judge did this in three of five orders of the same questions."""
    text = "The pilot ran at a 12-person business."
    if others == [NO_USERS]:
        text = "The document describes one 12-person team."
    result = check(store_of(PILOT), text, "fully_stated", [*others, USERS])
    assert result.status == "supported"
    assert USERS not in [q.quote for q in result.supporting]


def test_another_source_with_the_same_words_is_still_a_conflict():
    result = check(store_of(PILOT, USERS), USERS, "fully_stated", [USERS])
    assert result.status == "conflicting"


@pytest.mark.parametrize(
    ("text", "following", "expected"),
    [
        ("The hall seats 300.", "Not established.", True),
        ("The hall seats 300.", "This has not been verified.", True),
        ("The hall seats 300.", "This figure hasn't been confirmed; ask the owner.", True),
        ("The hall seats 300.", "Unconfirmed.", True),
        ("The hall seats 300. | Not verified", "", True),  # a DOCX table row
        ("The hall seats 300 (unverified).", "", True),
        ("The hall seats 300.", "Not confirmed until May, the plan then changed.", False),
        ("The hall seats 300.", "Not confirmed: the name of the caterer.", False),
        ("The hall seats 300.", "The caterer is not confirmed.", False),
        ("The hall seats 300.", "It was confirmed.", False),
        ("The hall seats 300.", "", False),
    ],
)
def test_wording(text, following, expected):
    assert is_taken_back(text, following) is expected


def test_wording_of_a_sentence():
    assert reports_doubt("Nobody has verified this, and it isn't proven.")
    assert not reports_doubt("The pilot proves this works.")
    assert not takes_back("The note is established.")
