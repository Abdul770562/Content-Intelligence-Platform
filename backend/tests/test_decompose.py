"""Claim decomposition (D-037), with scripted Qwen and verifier answers: no real model runs."""

import pytest

from groundwork import decompose as dc
from groundwork import verify
from groundwork.agent.records import Sentence, SentenceCheck
from groundwork.config import decompose_from_env
from groundwork.llm import ModelError, ModelTimeout
from groundwork.verify import Finding, Judgement, Verifier
from test_verifier import shop, verifier

SENTENCE = "The bakery opens at 7 on weekdays and bakes rye bread only on Thursdays."
CLAIMS = ["The bakery opens at 7 on weekdays.", "The bakery bakes rye bread only on Thursdays."]
JOINED = " ".join(CLAIMS)


@pytest.fixture(autouse=True)
def _fresh_cache():
    dc.forget()
    yield
    dc.forget()


class Judge:
    """Answers by what a text is about; proposes `split`, or raises it if it is an exception."""

    def __init__(self, split=None, answers=None, model_id="qwen-test"):
        self.split = (
            split
            if split is not None
            else dc.Split(referent="", ambiguous=False, separable=True, claims=CLAIMS)
        )
        # (words in the text, verdict, supporting passage)
        self.answers = answers if answers is not None else [
            ("7", "fully_stated", "S1-1"), ("rye", "fully_stated", "S1-3")
        ]  # fmt: skip
        self.model_id = model_id
        self.judged: list[str] = []
        self.proposed: list[tuple[str, str]] = []

    def __call__(self, text, passages, timeout_s):
        self.judged.append(text)
        by_id = {p.id: p.text for p in passages}
        found = [(v, s) for words, v, s in self.answers if all(w in text for w in words.split())]
        verdict, source = found[0] if len(found) == 1 else ("not_mentioned", None)
        supports = [Finding(id=source, quote=by_id[source])] if source in by_id else []
        return Judgement(reason="", claim_type="fact", contradicts=[], supports=supports,
                         verdict=verdict if supports or verdict != "fully_stated" else
                         "not_mentioned")  # fmt: skip

    def decompose(self, sentence, previous, timeout_s):
        self.proposed.append((sentence, previous))
        if isinstance(self.split, Exception):
            raise self.split
        return self.split


def scores(sentence=0.95, whole=0.95, other=0.1):
    """Support probabilities: the sentence for each claim, the claims for the sentence."""

    def support(document, claim):
        if document == SENTENCE or document.endswith(SENTENCE):
            return sentence(claim) if callable(sentence) else sentence
        if document == JOINED:
            return whole
        return other

    return support


def run(judge, support=None, text=SENTENCE, decompose=True, before=(), store=None, cites=()):
    second, backend = verifier("verifier_clears", support=support or scores())
    store = store or shop()
    sentence = Sentence(text=text, kind="fact", evidence_ids=list(cites))
    found = Verifier(store, judge, second=second, decompose=decompose).check(
        sentence, store.units, 30, before=list(before)
    )
    return found, backend


# --- which sentences


@pytest.mark.parametrize(
    "text",
    [
        SENTENCE,
        "The shop, which opened in 2019, sells bread.",
        "The event was free but tickets ran out in two days.",
        "We had 40 beds and 12 volunteers.",
        "Our team grew to 12 people, launched two products and raised 1.2 million pounds.",
    ],
)
def test_sentences_with_several_facts_are_picked(text):
    assert dc.eligible(text)


@pytest.mark.parametrize(
    "text",
    [
        "We sold bread, cakes and pies.",
        "Salt and pepper are on the table.",
        "The bakery opens at 7 in the morning on weekdays.",
        "The talk ran from 9 to 5.",
        "I finished the race in 2 hours and 21 minutes.",
        "The tour covers Paris, Rome and Berlin.",
    ],
)
def test_lists_and_single_facts_are_not_picked(text):
    assert not dc.eligible(text)


def test_a_simple_sentence_is_checked_as_before():
    judge = Judge(answers=[("7", "fully_stated", "S1-1")])
    found, _ = run(judge, text="The bakery opens at 7 on weekdays.")
    assert judge.proposed == [] and found.decomposition is None and found.status == "supported"


# --- the claims


def test_each_claim_is_checked_and_traced_to_its_evidence():
    judge = Judge()
    found, _ = run(judge)
    note = found.decomposition
    assert note.outcome == "decomposed" and [c.text for c in note.claims] == CLAIMS
    assert found.status == "supported"
    assert [[q.evidence_id for q in c.supporting] for c in note.claims] == [["S1-1"], ["S1-3"]]
    assert {q.evidence_id for q in found.supporting} == {"S1-1", "S1-3"}
    assert SENTENCE not in judge.judged and all(c in judge.judged for c in CLAIMS)
    assert note.scores == [0.95, 0.95, 0.95] and note.proposed == 2


def test_the_worst_claim_decides_and_is_named():
    judge = Judge(answers=[("7", "fully_stated", "S1-1")])  # nothing supports the rye claim
    found, _ = run(judge)
    assert found.status == "unsupported"
    assert any(r.startswith(f'"{CLAIMS[1]}"') for r in found.reasons)
    assert not any(CLAIMS[0] in r for r in found.reasons)
    statuses = [c.status for c in found.decomposition.claims]
    assert statuses == ["supported", "unsupported"]


class Contradicting(Judge):
    """Quotes S1-3 as saying otherwise about the rye claim."""

    def __call__(self, text, passages, timeout_s):
        found = super().__call__(text, passages, timeout_s)
        if "rye" in text:
            quote = next((p.text for p in passages if p.id == "S1-3"), None)
            if quote:
                against = [Finding(id="S1-3", quote=quote)]
                return found.model_copy(
                    update={"verdict": "contradicted", "supports": [], "contradicts": against}
                )
        return found


def test_a_contradicted_claim_makes_the_sentence_contradicted():
    found, _ = run(Contradicting())
    assert found.status == "contradicted"
    assert [c.status for c in found.decomposition.claims] == ["supported", "contradicted"]


def test_the_code_checks_on_the_whole_sentence_keep_the_last_word(monkeypatch):
    real = verify.decide

    def stricter(sentence, *args, **kwargs):
        result = real(sentence, *args, **kwargs)
        if sentence.text == SENTENCE:
            return result.model_copy(update={"status": "unsupported", "reasons": ["Code check."]})
        return result

    monkeypatch.setattr(verify, "decide", stricter)
    found, _ = run(Judge())
    assert found.status == "unsupported" and "Code check." in found.reasons
    assert found.decomposition.outcome == "decomposed"


def test_a_wrong_figure_in_the_whole_sentence_is_still_flagged():
    # The claims are each supported, but the whole sentence's code checks see every figure.
    text = "The bakery opens at 7 on weekdays and a loaf costs 6 pounds."
    claims = ["The bakery opens at 7 on weekdays.", "A loaf costs 6 pounds."]
    judge = Judge(
        split=dc.Split(referent="", ambiguous=False, separable=True, claims=claims),
        answers=[("7", "fully_stated", "S1-1"), ("loaf", "fully_stated", "S1-2")],
    )

    def support(document, claim):
        return 0.95 if document in (text, " ".join(claims)) else 0.1

    found, _ = run(judge, support=support, text=text)
    assert found.status == "contradicted"  # the source says 4 pounds
    assert found.decomposition.outcome == "decomposed"


def test_first_person_still_needs_the_authors_source():
    text = "We opened at 7 on weekdays and baked rye bread only on Thursdays."
    claims = ["We opened at 7 on weekdays.", "We baked rye bread only on Thursdays."]
    split = dc.Split(referent="", ambiguous=False, separable=True, claims=claims)

    def support(document, claim):
        return 0.95 if document in (text, " ".join(claims)) else 0.1

    found, _ = run(Judge(split=split), support=support, store=shop("someone_else"), text=text)
    assert found.decomposition.outcome == "decomposed"
    assert found.status == "needs_confirmation"


# --- validation


@pytest.mark.parametrize(
    ("claims", "problem"),
    [
        (["The bakery opens at 8 on weekdays.", CLAIMS[1]], "changes a number"),
        (["The bakery opens at 7 on weekdays.", "The bakery bakes rye bread on Thursdays."],
         'drops "only"'),
        (["The bakery opens at 7 on weekdays.", "The bakery bakes rye bread only on Fridays."],
         'adds "fridays"'),
        (["The bakery opens at 7 on weekdays.", "The bakery bakes rye bread."], "leave out"),
        ([SENTENCE, CLAIMS[0]], "repeats the whole sentence"),
        ([CLAIMS[0]], "1 claims"),
        (["The bakery opens at 7 on weekdays.", "The bakery opens at 7 on weekdays."], "same"),
        (["The famous bakery opens at 7 on weekdays.", CLAIMS[1]], 'adds "famous"'),
    ],
)  # fmt: skip
def test_code_grounding_catches_unfaithful_claims(claims, problem):
    assert problem in dc.grounding_problem(SENTENCE, claims)


@pytest.mark.parametrize(
    ("sentence", "claims", "problem"),
    [
        ("The cafe did not open in May and closed in June.",
         ["The cafe opened in May.", "The cafe closed in June."], 'adds "opened"'),
        ("The cafe did not open in May and closed in June.",
         ["The cafe did open in May.", "The cafe did not close in June."], "drops"),
        ("According to the council, the garden opened in May and has 40 beds.",
         ["The garden opened in May.", "According to the council, the garden has 40 beds."],
         'drops "according"'),
        ("The garden may open in May and could have 40 beds.",
         ["The garden will open in May.", "The garden could have 40 beds."], 'adds "will"'),
        ("The garden may open in May and could have 40 beds.",
         ["The garden open in May.", "The garden could have 40 beds."], 'drops "may"'),
        ("If it rains, the market moves indoors and closes at 4.",
         ["The market moves indoors.", "If it rains, the market closes at 4."], 'drops "if"'),
        ("Maria baked bread in March and Tom sold 30 loaves.",
         ["Maria baked bread.", "Tom sold 30 loaves."], "leave out the month"),
        ("Maria baked bread and Tom sold 30 loaves.",
         ["Maria baked bread.", "Anna sold 30 loaves."], 'adds "anna"'),
    ],
)  # fmt: skip
def test_numbers_dates_attribution_negation_and_qualifiers_are_kept(sentence, claims, problem):
    assert problem in dc.grounding_problem(sentence, claims)


def test_faithful_claims_pass_code_grounding():
    assert dc.grounding_problem(SENTENCE, CLAIMS) is None
    negated = "The cafe did not open in May and closed in June."
    assert dc.grounding_problem(negated, ["The cafe did not open in May.",
                                          "The cafe closed in June."]) is None  # fmt: skip


def test_failed_grounding_checks_the_sentence_whole():
    split = dc.Split(referent="", ambiguous=False, separable=True,
                     claims=["The bakery opens at 8 on weekdays.", CLAIMS[1]])  # fmt: skip
    judge = Judge(split=split, answers=[("7 rye", "fully_stated", "S1-1")])
    found, _ = run(judge)
    assert found.decomposition.outcome == "fallback"
    assert found.decomposition.reason.startswith("grounding:")
    assert judge.judged[0] == SENTENCE and not any(c in judge.judged for c in split.claims)


def test_the_sentence_must_entail_each_claim():
    found, _ = run(Judge(), support=scores(sentence=lambda c: 0.2 if "rye" in c else 0.95))
    assert found.decomposition.reason.startswith("semantic_claim:")
    assert found.decomposition.outcome == "fallback" and found.decomposition.claims == []


def test_the_claims_together_must_entail_the_sentence():
    found, _ = run(Judge(), support=scores(whole=0.3))
    assert found.decomposition.reason.startswith("semantic_whole:")


@pytest.mark.parametrize("which", ["sentence", "whole"])
def test_a_probability_of_exactly_one_half_fails(which):
    found, _ = run(Judge(), support=scores(**{which: 0.5}))
    assert found.decomposition.outcome == "fallback"
    assert found.decomposition.reason.startswith("semantic_")


def test_a_failed_decomposition_is_never_a_pass():
    # The proposal is discarded and the whole sentence isn't supported by any passage.
    found, _ = run(Judge(answers=[]), support=scores(whole=0.3))
    assert found.decomposition.outcome == "fallback" and found.status == "unsupported"


def test_semantic_validation_uses_the_loaded_verifier_in_order():
    _, backend = run(Judge())
    asked = [(d, c) for d, c in backend.calls]
    assert asked[:3] == [(SENTENCE, CLAIMS[0]), (SENTENCE, CLAIMS[1]), (JOINED, SENTENCE)]


# --- pronouns


def test_an_unambiguous_pronoun_is_resolved_from_the_sentence_before():
    text = "It opens at 7 on weekdays and bakes rye bread only on Thursdays."
    split = dc.Split(referent="The bakery", ambiguous=False, separable=True, claims=CLAIMS)
    before = "The bakery is on Mill Street."

    def support(document, claim):
        return 0.95 if document in (f"{before} {text}", JOINED) else 0.1

    found, _ = run(Judge(split=split), support=support, text=text, before=[before])
    assert found.decomposition.outcome == "decomposed"
    assert found.decomposition.referent == "The bakery"


@pytest.mark.parametrize(
    ("before", "ambiguous", "reason"),
    [
        ("The bakery is next to the cafe.", True, "the model found it unclear"),
        ("Tom walked past the bakery.", False, "isn't the subject"),
        ("", False, "no sentence before"),
    ],
)
def test_an_unclear_pronoun_is_not_guessed(before, ambiguous, reason):
    text = "It opens at 7 on weekdays and bakes rye bread only on Thursdays."
    split = dc.Split(referent="The bakery", ambiguous=ambiguous, separable=True, claims=CLAIMS)
    found, _ = run(Judge(split=split), text=text, before=[before] if before else [])
    assert found.decomposition.reason.startswith("ambiguous_pronoun:")
    assert reason in found.decomposition.reason


# --- model failures


@pytest.mark.parametrize(
    "failure",
    [ModelError("the answer doesn't have the required format"), ModelTimeout("timed out")],
    ids=["invalid-json", "timeout"],
)
def test_a_model_failure_checks_the_sentence_whole(failure):
    judge = Judge(split=failure, answers=[("7 rye", "fully_stated", "S1-1")])
    found, _ = run(judge)
    assert found.decomposition.reason.startswith("model_failed:")
    assert judge.judged == [SENTENCE]


def test_kept_whole_by_the_model():
    judge = Judge(split=dc.Split(referent="", ambiguous=False, separable=False, claims=[]))
    found, _ = run(judge)
    assert found.decomposition.reason.startswith("kept_whole:")


def test_no_opinion_from_the_verifier_checks_the_sentence_whole():
    def broken(document, claim):
        raise RuntimeError("inference failed")

    found, _ = run(Judge(), support=broken)
    assert found.decomposition.reason.startswith("no_opinion:")


def test_a_claim_without_an_answer_checks_the_sentence_whole(monkeypatch):
    real = Verifier._check_alone

    def flaky(self, sentence, *args):
        return None if sentence.text == CLAIMS[1] else real(self, sentence, *args)

    monkeypatch.setattr(Verifier, "_check_alone", flaky)
    found, _ = run(Judge())
    assert found.decomposition.reason.startswith("claim_unchecked:")
    assert found.decomposition.claims == []


# --- switched off, and the cache


def test_switched_off_nothing_changes():
    judge, inner = Judge(), Judge()

    def plain(text, passages, timeout_s):  # a judge that can't decompose at all
        return inner(text, passages, timeout_s)

    off, _ = run(judge, decompose=False)
    before, _ = run(plain, decompose=False)
    assert judge.proposed == [] and off.decomposition is None
    assert off.model_dump(exclude={"seconds"}) == before.model_dump(exclude={"seconds"})
    assert judge.judged == inner.judged and set(judge.judged) == {SENTENCE}


def test_the_setting_is_off_by_default(monkeypatch):
    monkeypatch.delenv("GROUNDWORK_DECOMPOSE", raising=False)
    assert decompose_from_env() is False
    monkeypatch.setenv("GROUNDWORK_DECOMPOSE", "true")
    assert decompose_from_env() is True
    monkeypatch.setenv("GROUNDWORK_DECOMPOSE", "perhaps")
    with pytest.raises(ValueError):
        decompose_from_env()


def test_a_validated_decomposition_is_asked_for_once():
    judge = Judge()
    run(judge)
    run(judge)  # a new verifier, as for the next check job
    assert len(judge.proposed) == 1


@pytest.mark.parametrize(
    "change", ["previous", "model"], ids=["other-sentence-before", "other-model"]
)
def test_the_cache_key_holds_the_context_and_the_model(change):
    judge = Judge()
    run(judge)
    if change == "model":
        judge.model_id = "another-model"
        run(judge)
    else:
        run(judge, before=["The bakery is on Mill Street."])
    assert len(judge.proposed) == 2


def test_failures_that_may_pass_are_asked_again():
    judge = Judge(split=ModelError("the answer doesn't have the required format"))
    run(judge)
    run(judge)
    assert len(judge.proposed) == 4  # twice per check, as every question is asked


def test_records_without_decomposition_still_load():
    old = {"status": "supported", "reasons": [], "supporting": [], "conflicting": []}
    assert SentenceCheck(**old).decomposition is None
