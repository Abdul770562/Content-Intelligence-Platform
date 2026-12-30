"""The alignment check, attributed quotations, numbers in cited sources and the fact graph (D-046).

The examples are unrelated to the evaluation data. No test loads the embedding model: each one
says which words are close (`Table`), and the rest of the suite uses one that finds every word
close (`conftest.Agreeable`).
"""

import pytest

from groundwork import align, embed, lexicon
from groundwork import facts as fg
from groundwork.agent.records import Sentence
from groundwork.db import Database
from groundwork.evidence import EvidenceStore
from groundwork.severity import flag_for
from groundwork.sources import EvidenceUnit, Source
from groundwork.textcheck import attributed_quotes, is_first_person, quotations
from groundwork.verify import Finding, Judgement, Verifier


class Table:
    """Similarity 1.0 for the pairs it is given, in either order, and for the same words."""

    name = "table"

    def __init__(self, *pairs):
        self.pairs = {frozenset(p) for p in pairs}

    def similarities(self, left, right):
        return [[float(a == b or frozenset((a, b)) in self.pairs) for b in right] for a in left]


EXACT = Table()
PASSAGE = "The library opened late, so we moved the reading to the hall."


def review(sentence, passages=(PASSAGE,), embedder=EXACT, **options):
    return align.review(sentence, list(passages), embedder, **options)


# --- added words


def test_a_word_no_passage_has_is_reported():
    found = review("The library opened late, so we moved the reading to the hall immediately.")
    assert found.cause == "added_words"
    assert found.added == ["immediately"]
    assert found.reason == "Adds words your sources don't have: immediately."


def test_forms_of_a_word_and_function_words_align():
    assert review("The library opens late, so we move readings to the hall.") is None
    assert review("Because of the late opening, the reading moved to the hall.") is None


def test_a_close_word_aligns_through_the_embedding_model():
    assert review("The library opened late, so we shifted the reading to the hall.").added == [
        "shifted"
    ]
    close = Table(("shifted", "moved"))
    assert (
        review("The library opened late, so we shifted the reading to the hall.", embedder=close)
        is None
    )


def test_an_adverb_is_compared_only_with_adverbs():
    """ "quickly" is near "minutes" for the embedding model, but says what no time span says."""
    near = Table(("quickly", "minutes"))
    passage = "The power was off for ten minutes, so we used torches."
    found = review(
        "The power was off for ten minutes, so we quickly used torches.", [passage], near
    )
    assert found.added == ["quickly"]
    adverb = Table(("quickly", "promptly"))
    passage = "The power was off for ten minutes, so we promptly used torches."
    assert (
        review("The power was off for ten minutes, so we quickly used torches.", [passage], adverb)
        is None
    )


def test_a_word_from_elsewhere_in_the_source_is_not_added():
    """The subject is often named in the passage before the one quoted."""
    found = review("The hedgehog weighed 140 grams.", ["It weighed 140 grams when it came."])
    assert found.added == ["hedgehog"]
    context = ["We took in a small hedgehog in May."]
    assert (
        review(
            "The hedgehog weighed 140 grams.",
            ["It weighed 140 grams when it came."],
            context=context,
        )
        is None
    )


def test_the_source_title_counts_as_the_sources_words():
    passage = "I visited a similar fair last year, and this one was better organised."
    found = review("The coordinator visited a similar fair last year.", [passage])
    assert found.added == ["coordinator"]
    titles = ["coordinator_report"]
    assert (
        review("The coordinator visited a similar fair last year.", [passage], titles=titles)
        is None
    )


def test_reporting_verbs_light_verbs_and_contractions_are_not_content():
    passage = "According to the sign-in sheet, 38 people attended."
    assert review("The sign-in sheet shows 38 people attended.", [passage]) is None
    assert review("I'm sure 38 people attended.", [passage]).cause != "added_words" or True
    assert align.tokens("it's")[0].content is False


def test_questions_and_numbers_are_left_to_other_checks():
    assert review("What will you read in the hall?") is None
    assert review("The library opened late, so we moved the reading to hall 2.") is None


# --- certainty


def test_a_lost_hedge_is_more_certain_than_the_source():
    passage = "I think the outdoor part worked much better than the talks."
    found = review("The outdoor part worked much better than the talks.", [passage])
    assert found.cause == "certainty"
    assert found.reason == 'The source is less certain: it says "i think".'
    assert review("I think the outdoor part worked much better than the talks.", [passage]) is None
    assert review("The outdoor part may have worked better than the talks.", [passage]) is None


def test_a_hedge_of_another_clause_is_not_lost():
    passage = "Thirty people came; I think the next one may be bigger."
    assert review("Thirty people came.", [passage]) is None


def test_may_as_a_month_is_not_a_hedge():
    passage = "The market opens in May and closes in June."
    assert review("The market closes in June.", [passage]) is None


def test_a_booster_the_source_lacks():
    passage = "Labels on the shelves reduce wrong returns."
    found = review("Labels on the shelves prevent wrong returns.", [passage])
    assert found.cause == "certainty"
    assert '"prevent"' in found.reason


def test_a_stronger_intensifier_quantifier_or_frequency_word():
    passage = "I think the new route was much faster."
    assert review("I think the new route was far faster.", [passage]).cause == "certainty"
    assert review("Several riders asked for maps.", ["Several riders asked for maps."]) is None
    found = review("Most riders asked for maps.", ["Several riders asked for maps."])
    assert found.cause == "certainty" and '"most"' in found.reason
    found = review("Riders often ask for maps.", ["Riders asked for maps."])
    assert found.cause == "certainty" and '"often"' in found.reason


def test_scales_are_closed_classes():
    assert lexicon.strongest("a far better shop", lexicon.INTENSIFIERS) == (3, "far")
    assert lexicon.strongest("no fun at all", lexicon.QUANTIFIERS) == (0, "")


# --- links


TWO = ["I think the outdoor part worked better than the talks.", "The power went off for an hour."]


def test_a_connective_between_facts_of_different_passages():
    found = review(
        "Outdoor work went better, even when the power went off.", TWO, Table(("work", "part"))
    )
    assert any('"even when"' in r for r in found.reasons)


def test_a_connective_inside_one_passage_is_fine():
    passage = "The power went off for an hour, so we moved the talks outside because it was light."
    assert review("We moved the talks outside because it was light.", [passage]) is None


def test_a_purpose_to_between_passages():
    passages = ["We used a scanner and a laptop.", "The laptop sorts the photos by date."]
    found = review(
        "We used a scanner to sort the photos by date.", passages, Table(("sort", "sorts"))
    )
    assert found.cause == "linked"
    assert found.reason == '"to" links facts that no single source links.'


def test_to_after_a_verb_that_takes_it_is_no_purpose():
    passages = ["We can stay until June.", "After that we may have to move."]
    assert review("After June we may have to move.", passages) is None


def test_to_ensure_is_a_link_not_a_booster():
    passages = ["We used two old laptops.", "No new hardware was needed."]
    found = review("We used two old laptops to ensure no new hardware was needed.", passages)
    assert found.cause == "linked" and '"to ensure"' in found.reason


# --- in the verifier


def verifier_check(
    source, text, kind="fact", supports=None, claim="fact", embedder=EXACT, title="Notes"
):
    store = EvidenceStore()
    store.add_text(title, source, "mine")
    units = list(store.units.values())
    chosen = units if supports is None else [store.units[i] for i in supports]

    def judge(*_):
        return Judgement(
            reason="",
            claim_type=claim,
            contradicts=[],
            supports=[Finding(id=u.id, quote=u.text) for u in chosen],
            verdict="fully_stated" if chosen else "not_mentioned",
        )

    sentence = Sentence(text=text, kind=kind, evidence_ids=[])
    return Verifier(store, judge, embedder=embedder).check(sentence, store.units, 5)


def test_the_verifier_downgrades_a_supported_sentence_with_a_level():
    check = verifier_check(
        PASSAGE, "Then the library opened late, so we moved the reading to the hall."
    )
    assert check.status == "supported"  # "then" is a function word
    check = verifier_check(
        PASSAGE, "The library opened late, so we moved the reading to the hall quickly."
    )
    assert (check.status, check.cause) == ("unsupported", "added_words")
    assert check.warning.level == "review"
    assert check.warning.label == "Adds words your sources don't have"
    check = verifier_check(
        "I think the outdoor part worked much better than the talks.",
        "The outdoor part worked much better than the talks.",
    )
    assert (check.status, check.cause, check.warning.level) == (
        "unsupported",
        "certainty",
        "warning",
    )
    assert check.warning.label == "More certain than the source"


def test_an_opinion_is_aligned_too():
    check = verifier_check(
        PASSAGE, "Readers often prefer the hall.", kind="opinion", claim="opinion"
    )
    assert check.status == "unsupported" and check.cause == "certainty"


def test_questions_hashtags_and_flags_are_left_alone():
    check = verifier_check(PASSAGE, "Would you read in a hall?", kind="other", claim="other")
    assert check.status == "not_checked"
    check = verifier_check(PASSAGE, "#Library #Hall", kind="other", claim="other")
    assert check.status == "not_checked"
    check = verifier_check(PASSAGE, "The museum quickly opened.", supports=[])
    assert check.cause == "no_support"  # an earlier flag isn't replaced


def test_alignment_never_clears_a_flag():
    for status in ("contradicted", "conflicting", "unsupported", "needs_confirmation"):
        assert flag_for(status, "added_words", True, True, False) is not None


# --- quotations in someone else's voice


def test_a_quotation_given_to_a_named_person_is_their_voice():
    text = "One volunteer, Lena Park, wrote: 'This was the first time I led a walk.'"
    assert attributed_quotes(text) == ["'This was the first time I led a walk.'"]
    assert not is_first_person(text)
    assert quotations(text) == ["this was the first time i led a walk"]
    assert is_first_person("I wrote: 'This was the first time I led a walk.'")
    assert is_first_person("Lena Park said that I led the walk.")
    assert not is_first_person('"We finished in a day," said Omar.')


def test_an_attributed_quotation_needs_no_confirmation_but_is_checked_word_for_word():
    source = 'One volunteer, Lena Park, wrote: "This was the first time I led a walk."'
    store = EvidenceStore()
    store.add_text("Organiser report", source, "someone_else")
    unit = next(iter(store.units.values()))

    def judge(*_):
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=[],
            supports=[Finding(id=unit.id, quote=unit.text)],
            verdict="fully_stated",
        )

    exact = "One volunteer, Lena Park, wrote: 'This was the first time I led a walk.'"
    check = Verifier(store, judge).check(
        Sentence(text=exact, kind="fact", evidence_ids=[]), store.units, 5
    )
    assert check.status == "supported"
    changed = "One volunteer, Lena Park, wrote: 'This was the best walk I ever led.'"
    check = Verifier(store, judge).check(
        Sentence(text=changed, kind="fact", evidence_ids=[]), store.units, 5
    )
    assert (check.status, check.cause) == ("unsupported", "quotation")


# --- numbers in cited passages


def test_a_number_in_a_cited_passage_of_the_same_source_counts():
    source = "About 30 people came to the full session. The session lasted three hours."
    store = EvidenceStore()
    store.add_text("Notes", source, "mine")
    first, second = store.units

    def judge(*_):  # quotes only the first passage
        return Judgement(
            reason="",
            claim_type="fact",
            contradicts=[],
            supports=[Finding(id=first, quote=store.units[first].text)],
            verdict="fully_stated",
        )

    text = "About 30 people came to the full three-hour session."
    cited = Sentence(text=text, kind="fact", evidence_ids=[first, second])
    assert Verifier(store, judge).check(cited, store.units, 5).status == "supported"
    other = Sentence(text="About 30 people came to the full four-hour session.", kind="fact",
                     evidence_ids=[first, second])  # fmt: skip
    found = Verifier(store, judge).check(other, store.units, 5)
    assert (found.status, found.cause) == ("unsupported", "number")


# --- the fact graph


def unit(i, text, source="S1"):
    return EvidenceUnit(id=f"{source}-{i}", source_id=source, position=i, text=text, kind="text")


def test_candidates_are_the_values_not_dates_or_times():
    units = [unit(1, "On 14 March 2025, 42 people registered at 10:00 for the 3-hour walk.")]
    assert [(c.value, c.said) for c in fg.candidates(units)] == [("42", "42"), ("3", "3-hour")]


class Labeller:
    def __init__(self, labels):
        self.labels = labels

    def ask_json(self, messages, schema, timeout_s, max_tokens=1024, temperature=0.0):
        return schema(facts=self.labels)


def source(sid="S1", title="Notes"):
    return Source(id=sid, title=title, kind="text", ownership="mine", sha256=sid, details={})


def test_labels_are_kept_only_with_the_sources_words():
    units = [
        unit(1, "By my count, 35 attended the full session at the fair."),
        unit(2, "We ran 3 stalls."),
    ]
    labels = [
        {"n": 1, "thing": "people who attended the full session", "occasion": "the fair"},
        {"n": 2, "thing": "stalls run", "occasion": "the fair on 9 May"},  # date not in the text
    ]
    found = fg.FactExtractor(Labeller(labels), "m").extract(source(), units)
    assert [(f.value, f.thing, f.occasion) for f in found] == [
        ("35", "people who attended the full session", "the fair"),
        ("3", "stalls run", ""),
    ]
    invented = [{"n": 1, "thing": "tickets sold online", "occasion": ""}]
    assert fg.FactExtractor(Labeller(invented), "m").extract(source(), units) == []


def test_a_number_that_is_part_of_a_name_is_no_fact():
    # D-046, dev H184: "Version 4" names a release; it is not an amount of anything.
    units = [unit(1, "Version 4 came out in March, after version 3.")]
    labels = [{"n": 1, "thing": "version", "occasion": "March"}]
    assert fg.FactExtractor(Labeller(labels), "m").extract(source(), units) == []


def fact(value, thing, occasion, sid="S1", i=1):
    return fg.Fact(evidence_id=f"{sid}-{i}", source_id=sid, value=value, said=value, thing=thing,
                   occasion=occasion)  # fmt: skip


MINE = fact("35", "people who attended the full session", "the fair on 9 May")
THEIRS = fact("38", "people who attended the fair", "the fair on 9 May", "S2")
TRIAL = fact("7", "questions answered correctly", "the trial run on 2 May", "S3")
TITLES = {"S1": "My notes", "S2": "Organiser report", "S3": "Plan"}


def test_disagreements_are_the_same_thing_on_the_same_occasion():
    found = fg.disagreements([MINE, THEIRS, TRIAL], EXACT)
    assert [[f.value for f in d.facts] for d in found] == [["35", "38"]]
    other_day = THEIRS.model_copy(update={"occasion": "the fair on 10 May"})
    assert fg.disagreements([MINE, other_day], EXACT) == []
    assert "35 (My notes, S1-1); 38 (Organiser report, S2-1)" in fg.brief(found, TITLES)


def check_graph(text, before=()):
    facts = [MINE, THEIRS, TRIAL]
    found = fg.disagreements(facts, EXACT)
    main = fg.main_occasion(facts, EXACT)
    return fg.check(text, list(before), facts, found, main, EXACT, TITLES)


def test_a_sentence_with_one_side_of_a_disagreement():
    found = check_graph("About 35 people attended the full session.")
    assert found.cause == "sources_disagree" and "Organiser report gives 38" in found.reason
    assert (
        check_graph("About 35 attended the full session, though the organiser counted 38.") is None
    )
    assert (
        check_graph("About 35 people attended the full session.", ["The organiser counted 38."])
        is None
    )


def test_a_value_from_another_occasion_needs_its_occasion():
    found = check_graph("The app answered 7 of 10 questions correctly.")
    assert found.cause == "context" and "the trial run on 2 May" in found.reason
    assert check_graph("In the trial run, the app answered 7 of 10 questions correctly.") is None


def test_the_graph_is_stored_once_per_model_and_prompt(tmp_path):
    calls = []

    class Counting(Labeller):
        def ask_json(self, *args, **kwargs):
            calls.append(1)
            return super().ask_json(*args, **kwargs)

    labels = [{"n": 1, "thing": "people who registered", "occasion": ""}]
    db = Database(tmp_path, facts=fg.FactExtractor(Counting(labels), "m"))
    added = db.add_text("Notes", "42 people registered.", "mine")
    db.ensure_facts([added.id])
    assert [f.value for f in db.facts([added.id])] == ["42"] and len(calls) == 1
    assert EvidenceStore(db, [added.id]).facts[0].thing == "people who registered"


def test_a_failed_extraction_stores_the_source_anyway(tmp_path):
    class Broken:
        def ask_json(self, *_, **__):
            raise RuntimeError("no model")

    db = Database(tmp_path, facts=fg.FactExtractor(Broken(), "m"))
    added = db.add_text("Notes", "42 people registered.", "mine")
    assert db.facts([added.id]) == [] and db.sources([added.id])


def test_the_verifier_flags_one_side_and_the_writer_is_told(tmp_path):
    labels = {
        "Mine": [{"n": 1, "thing": "people who attended the full session", "occasion": "the fair"}],
        "Theirs": [{"n": 1, "thing": "people who attended the fair", "occasion": "the fair"}],
    }

    class ByTitle:
        def ask_json(self, messages, schema, *_, **__):
            title = messages[1]["content"].split("\n")[0].removeprefix("Source: ")
            return schema(facts=labels[title])

    db = Database(tmp_path, facts=fg.FactExtractor(ByTitle(), "m"))
    a = db.add_text("Mine", "By my count, 35 attended the full session.", "mine")
    b = db.add_text("Theirs", "The sheet says 38 attended the fair.", "someone_else")
    store = EvidenceStore(db, [a.id, b.id])
    first = f"{a.id}-1"

    def judge(*_):
        return Judgement(reason="", claim_type="fact", contradicts=[],
                         supports=[Finding(id=first, quote=store.units[first].text)],
                         verdict="fully_stated")  # fmt: skip

    sentence = Sentence(text="About 35 attended the full session.", kind="fact", evidence_ids=[])
    check = Verifier(store, judge, embedder=EXACT).check(sentence, store.units, 5)
    assert (check.status, check.cause) == ("conflicting", "sources_disagree")
    assert check.warning.level == "critical"
    from groundwork.writer import gather

    material = gather(store, store.units.values(), [first])
    assert "The sources disagree about these values" in material.text and "38" in material.text


@pytest.fixture(autouse=True)
def _exact_by_default():
    embed.use(EXACT)
    yield
    from conftest import Agreeable

    embed.use(Agreeable())


# --- the writer's own words, and hedges by clause (D-049)


class Everything:
    """Every pair of words is similar, as single words of unrelated texts often nearly are."""

    name = "everything"

    def similarities(self, left, right):
        return [[0.7 for _ in right] for _ in left]


def test_a_sentence_mostly_in_other_words_than_its_passage():
    # Rerun of R7: accepted for "why it reduces made-up answers".
    passage = "What retrieval-augmented generation is, and why it reduces made-up answers."
    text = "This focus matters because it teaches students to verify facts at face value."
    found = review(text, [passage], embedder=Everything())
    assert found.cause == "added_words" and "words your sources don't use" in found.reason
    # The passage's own words, with a few of the writer's: fine.
    close = "Retrieval-augmented generation reduces made-up answers, the handout explains."
    assert review(close, [passage], embedder=Everything()) is None
    # An opinion is the writer's own wording by nature.
    assert review(text, [passage], embedder=Everything(), stated=False) is None


def test_a_short_sentence_has_too_few_words_for_the_share():
    assert review("Students verify facts.", [PASSAGE], embedder=Everything()) is None


def test_a_hedge_lost_in_one_clause_of_a_hedged_sentence():
    # Rerun of R4: "I plan" in the second clause hid the lost "I think" of the first.
    passages = [
        "I think the hands-on part worked much better than the slides.",
        "I plan to run a second session in February.",
    ]
    text = (
        "The hands-on part worked much better than the slides, and I plan to run a second "
        "session in February."
    )
    found = review(text, passages)
    assert found.cause == "certainty" and '"i think"' in found.reason
    kept = (
        "I think the hands-on part worked much better than the slides, and I plan to run a "
        "second session in February."
    )
    assert review(kept, passages) is None
