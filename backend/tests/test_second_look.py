"""The second look may clear harmless rewording, and nothing else.

The last part repeats failures from the second Gate B run. It isn't an evaluation: the model's
answers are scripted, so it only shows what code does with them.
"""

import json
from pathlib import Path

import pytest

from groundwork.agent.records import Sentence
from groundwork.evidence import EvidenceStore
from groundwork.llm import ModelError, ModelTimeout
from groundwork.textcheck import lost_doubt, lost_exception, lost_limit, same_amount, stronger_words
from groundwork.verify import Difference, Finding, Judgement, Verifier

FOLDER = Path(__file__).resolve().parents[2] / "evals"


class ScriptedJudge:
    def __init__(self, verdict, supports=(), contradicts=(), kind="same", claim_type="fact"):
        self.first = Judgement(
            reason="It adds something.",
            claim_type=claim_type,
            contradicts=list(contradicts),
            supports=list(supports),
            verdict=verdict,
        )
        self.kind = kind
        self.compared = []

    def __call__(self, *_):
        return self.first

    def compare(self, text, passages, titles, timeout_s):
        self.compared.append([p.text for p in passages])
        if isinstance(self.kind, Exception):
            raise self.kind
        return Difference(meaning="", difference="Something else.", kind=self.kind)


def check(source, text, verdict="goes_beyond", kind="same", ownership="mine"):
    """The first answer quotes the first passage of the source."""
    store = EvidenceStore()
    store.add_text("Source", source, ownership)
    first = next(iter(store.units.values()))
    judge = ScriptedJudge(verdict, [Finding(id=first.id, quote=first.text)], kind=kind)
    sentence = Sentence(text=text, kind="fact", evidence_ids=[])
    return Verifier(store, judge).check(sentence, store.units, 5), judge


def test_other_wording_is_cleared_without_the_author():
    result, judge = check("The hall was let to us without charge.", "We didn't pay for the hall.")
    assert result.status == "supported"
    assert len(judge.compared) == 2  # with and without neighbours


def test_both_second_answers_must_agree():
    store = EvidenceStore()
    store.add_text("Source", "The fair was busy.", "mine")
    judge = ScriptedJudge("goes_beyond", [Finding(id="S1-1", quote="The fair was busy.")])
    answers = iter(["same", "detail"])
    judge.compare = lambda *_: Difference(meaning="", difference="", kind=next(answers))
    sentence = Sentence(text="The fair was full.", kind="fact", evidence_ids=[])
    assert Verifier(store, judge).check(sentence, store.units, 5).status == "unsupported"


@pytest.mark.parametrize(
    "kind", ["cause", "certainty", "scope", "quantity", "detail", "opposite", ModelError("x")]
)
def test_any_other_difference_keeps_the_flag(kind):
    result, _ = check("The fair was busy.", "The fair was a success.", kind=kind)
    assert result.status == "unsupported"


@pytest.mark.parametrize(
    ("source", "text"),
    [
        ("Dogs seem to like the new park.", "Dogs like the new park."),
        ("If it stays dry, we open on Monday.", "We open on Monday."),
        ("Walkers slept better. This doesn't prove that walking helped.", "Walkers slept better."),
        ("The lift was repaired and rents rose.", "Rents rose because the lift was repaired."),
        ("Some tenants complained.", "All the tenants complained."),
        ("We let the room only for weddings.", "We never let the room."),
        ("The room holds 40 people.", "The room holds 60 people."),
        ("The ferry may run in winter.", "The ferry runs in winter."),
    ],
)
def test_code_stops_a_second_look_that_is_too_generous(source, text):
    result, _ = check(source, text, kind="same")
    assert result.flagged


def test_someone_elses_experience_still_needs_the_author():
    result, _ = check(
        "I ran the race twice.", "I ran the race two times.", ownership="someone_else"
    )
    assert result.status == "needs_confirmation"


def test_a_contradiction_never_gets_a_second_look():
    result, judge = check("We kept one van.", "We sold all our vans.", verdict="contradicted")
    assert result.status == "contradicted"
    assert judge.compared == []


def test_an_accepted_sentence_is_compared_again_only_if_a_limit_is_missing():
    result, judge = check(
        "If it rains, the fair closes.", "The fair closes.", "fully_stated", "certainty"
    )
    assert result.status == "unsupported"
    assert "Something else." in result.reasons[0]
    result, judge = check(
        "If it rains, the fair closes.", "The fair closes if it rains.", "fully_stated"
    )
    assert result.status == "supported"
    assert judge.compared == []


def test_no_usable_second_answer_keeps_the_stricter_one():
    for problem in (ModelTimeout("x"), ModelError("x")):
        result, _ = check(
            "If it rains, the fair closes.", "The fair closes.", "fully_stated", problem
        )
        assert result.status == "unsupported"


def test_a_small_selection_is_read_in_full_when_the_search_finds_nothing():
    store = EvidenceStore()
    store.add_text("Diary", "I would do it again.", "mine")
    asked = []

    def judge(text, passages, timeout_s):
        asked.append([p.text for p in passages])
        quotes = [Finding(id=p.id, quote=p.text) for p in passages]
        verdict = "fully_stated" if quotes else "not_mentioned"
        return Judgement(
            reason="", claim_type="fact", contradicts=[], supports=quotes, verdict=verdict
        )

    sentence = Sentence(text="No regrets about moving.", kind="fact", evidence_ids=[])
    assert Verifier(store, judge).check(sentence, store.units, 5).status == "supported"
    assert asked == [[], ["I would do it again."]]


@pytest.mark.parametrize(
    ("text", "number", "evidence", "same"),
    [
        ("He left after two evenings.", "2", "He left after the second evening.", True),
        ("He left after three evenings.", "3", "He left after the second evening.", False),
        ("The bus runs every two hours.", "2", "The bus runs every second hour.", True),
        ("The bus runs every two hours.", "2", "The bus runs every other hour.", True),
        ("Two dogs won.", "2", "The second prize went to a dog.", False),
        ("One guest in three was late.", "3", "A third of the guests were late.", True),
        ("One guest in four was late.", "4", "A third of the guests were late.", False),
        ("Three guests were late.", "3", "A third of the guests were late.", False),
        ("The new oven is twice as fast.", "2", "The new oven takes half the time.", True),
        ("Two ovens are new.", "2", "The new oven takes half the time.", False),
    ],
)
def test_the_same_amount_in_another_form(text, number, evidence, same):
    assert same_amount(text, number, evidence) is same


def test_a_rule_with_may_is_not_a_doubt():
    assert lost_doubt("Dogs must stay outside.", ["No dogs may enter."]) is None
    assert lost_doubt("Dogs stay outside.", ["Dogs may stay outside."]) == "may"


def test_reading_everything_gets_no_second_look():
    store = EvidenceStore()
    store.add_text("Diary", "The soup was cold.", "mine")
    judge = ScriptedJudge("goes_beyond", [Finding(id="S1-1", quote="The soup was cold.")])
    first = judge.first
    answers = iter([first.model_copy(update={"verdict": "not_mentioned", "supports": []}), first])
    again = type("Judge", (ScriptedJudge,), {"__call__": lambda *_: next(answers)})("goes_beyond")
    sentence = Sentence(text="Crime novels sell best.", kind="fact", evidence_ids=[])
    assert Verifier(store, again).check(sentence, store.units, 5).status == "unsupported"
    assert again.compared == []


def test_an_accepted_sentence_with_a_reason_against_it_is_compared_again():
    store = EvidenceStore()
    store.add_text("Source", "The shop moved. Sales have grown since then.", "mine")
    judge = ScriptedJudge(
        "fully_stated", [Finding(id="S1-1", quote="The shop moved.")], kind="cause"
    )
    judge.first.reason = "The cause is not found in the text."
    sentence = Sentence(text="The move brought more sales.", kind="fact", evidence_ids=[])
    assert Verifier(store, judge).check(sentence, store.units, 5).status == "unsupported"


def test_limits_and_strong_words():
    assert lost_limit("It works.", ["It seems to work."]) == "seems"
    assert lost_limit("It might work.", ["It seems to work."]) is None
    assert lost_exception("We never close.", ["We close only on Mondays."]) == "only on"
    assert lost_exception("We never close.", ["We have never closed."]) is None
    assert lost_limit("Nobody knows if it works.", ["We can't say whether it works."]) is None
    assert stronger_words("It always works.", ["It worked."])
    assert stronger_words("Most visitors liked it.", ["A visitor liked it."])
    assert not stronger_words("What I like most is tea.", ["I like tea better than coffee."])
    assert not stronger_words("All of it works.", ["The whole of it works."])


# --- the second Gate B run


DATA = json.loads((FOLDER / "verification/gate_b/dataset-2.json").read_text(encoding="utf-8"))
REPORT = FOLDER / "reports/gate-b2-new-verifier-20261213-161156.json"
ROWS = {r["id"]: r for r in json.loads(REPORT.read_text(encoding="utf-8"))["rows"]}
WRONGLY_FLAGGED = [
    i for i, r in ROWS.items() if r["expected"] == "supported" and r["got"] != "supported"
]


@pytest.fixture(scope="module")
def stores():
    result = {}
    for source_set in DATA["sets"]:
        store = result[source_set["id"]] = EvidenceStore()
        for s in source_set["sources"]:
            store.add_text(s["title"], s["text"], s["ownership"])
    return result


def again(stores, i, verdict, kind):
    row = ROWS[i]
    quotes = [
        Finding(id=ids[0], quote=q)
        for q, ids in zip(row["evidence"], row["evidence_passages"], strict=True)
    ]
    judge = ScriptedJudge(verdict, quotes, kind=kind)
    sentence = Sentence(text=row["text"], kind="fact", evidence_ids=[])
    store = stores[row["set"]]
    return Verifier(store, judge).check(sentence, store.units, 5).status


@pytest.mark.parametrize("i", WRONGLY_FLAGGED)
def test_a_true_statement_can_now_be_cleared(stores, i):
    if i in ("tool_library-03", "board_game-07"):
        pytest.xfail("code can't calculate with the numbers in a source")
    assert again(stores, i, "goes_beyond", "same") == "supported"


@pytest.mark.parametrize("i", ["board_game-16", "school_breakfast-07"])
def test_a_missing_condition_or_caveat_is_looked_at_again(stores, i):
    assert again(stores, i, "fully_stated", "certainty") == "unsupported"


@pytest.mark.parametrize(
    "i",
    [
        i
        for i, r in ROWS.items()
        if r["expected"] in ("contradicted", "conflicting") and r["judge"]["contradicts"]
    ],
)
def test_a_reported_contradiction_stays_one(stores, i):
    row = ROWS[i]
    judge = ScriptedJudge("contradicted", contradicts=row["judge"]["contradicts"])
    sentence = Sentence(text=row["text"], kind="fact", evidence_ids=[])
    store = stores[row["set"]]
    result = Verifier(store, judge).check(sentence, store.units, 5)
    assert result.status in ("contradicted", "conflicting")
    assert judge.compared == []
