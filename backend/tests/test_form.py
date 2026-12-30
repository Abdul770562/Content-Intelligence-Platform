"""Form only, by code (D-047): repeats, paragraphs, hashtags and emojis. Issues 2, 3, 5, 11, 12
and 18 of the v1 manual test."""

from itertools import pairwise

from groundwork import emoji, keyphrases, topics
from groundwork.agent.records import Sentence
from groundwork.agent.runner import _hashtags, _paragraphs
from groundwork.brief import Brief
from groundwork.config import Shape
from groundwork.evidence import EvidenceStore
from groundwork.platforms import PLATFORMS
from groundwork.textcheck import people
from groundwork.verify import Verifier
from test_writer import judge


class Table:
    """Similarities from a table of pairs; 1.0 for a text with itself, else `default`."""

    def __init__(self, pairs, default=0.5):
        self.pairs, self.default = pairs, default

    def similarities(self, left, right):
        def score(a, b):
            if a == b:
                return 1.0
            return self.pairs.get((a, b), self.pairs.get((b, a), self.default))

        return [[score(a, b) for b in right] for a in left]


def sentence(text, kind="fact", starts=False):
    s = Sentence(text=text, kind=kind, evidence_ids=[])
    s.starts_paragraph = starts
    return s


# --- repeats


def test_a_sentence_that_says_an_earlier_one_again_is_a_repeat():
    # R1: "Each student built a small chatbot…" and "The chatbot answers questions…", 0.792.
    a = "Each student built a small chatbot that answers questions about a PDF."
    b = "The chatbot answers questions by finding passages that match a question."
    assert topics.repeats_meaning(b, [a], Table({(a, b): 0.79}))
    assert not topics.repeats_meaning(b, [a], Table({(a, b): 0.70}))
    with_figure = "The chatbot answers questions about 7 of 10 student files."
    assert not topics.repeats_meaning(with_figure, [a], Table({(a, with_figure): 0.9}))
    # Close in meaning but about other things: one shared word (browser test, 0.758).
    c, d = "The market made the street safer.", "Markets like this are worth a visit."
    assert not topics.repeats_meaning(d, [c], Table({(c, d): 0.76}))


# --- paragraphs


def test_paragraphs_start_where_the_subject_changes_most():
    texts = [f"S{i}." for i in range(6)]
    # Strong links inside 0-2 and 3-5, a weak one between 2 and 3.
    pairs = {(texts[i], texts[i + 1]): 0.9 for i in range(5)} | {(texts[2], texts[3]): 0.2}
    assert topics.paragraph_starts(texts, Table(pairs)) == [True, False, False, True, False, False]


def test_two_to_four_paragraphs_and_short_drafts_keep_theirs():
    texts = [f"S{i}." for i in range(15)]
    assert sum(topics.paragraph_starts(texts, Table({}))) == 4
    assert topics.paragraph_starts(texts[:3], Table({})) == []


def test_threads_and_carousels_keep_their_parts():
    draft = [sentence(f"Part {i}.", starts=True) for i in range(5)]
    _paragraphs(draft, Brief(platform="instagram", format="carousel"))
    assert all(s.starts_paragraph for s in draft)


# --- hashtags

SOURCE = (
    "We ran a hands-on GenAI workshop in the Computer Department on Saturday. "
    "Each student used Python to build a chatbot with retrieval-augmented generation. "
    "The chatbot read one PDF. Retrieval-augmented generation reduces made-up answers. "
    "The students enjoyed it, and Aman got his chatbot working. Python and GenAI were new."
)


def test_hashtags_are_key_phrases_of_the_sources_in_camel_case():
    tags = keyphrases.hashtags([SOURCE], "A post about the workshop.", 5, Table({}))
    assert "#RetrievalAugmentedGeneration" in tags
    assert "#GenAI" in tags and "#Python" in tags and "#ComputerDepartment" in tags
    # No common word, short abbreviation, day or split name.
    assert not {"#PDF", "#Saturday", "#Students", "#Computer", "#Department"} & set(tags)
    assert "#Aman" not in tags  # a name mentioned once


PEOPLE = (
    'One student, Riya Desai, wrote: "This was the first time I built something." '
    "Riya Desai built a chatbot in Python, and Python was new to her. "
    "Prepared by: Prof. Anjali Mehta, Workshop Coordinator. "
    "In the end Aman got his chatbot working.\n"
    "By Ravi Kumar\n"
    "Six asked for more categories. My notes after the workshop. Sponsored by Google Cloud."
)


def test_the_people_named_in_sources_are_found():
    assert people([PEOPLE]) == {"riya", "desai", "anjali", "mehta", "aman", "ravi", "kumar"}


def test_no_hashtag_is_a_persons_name():
    # Rerun of R1 and R3: #RiyaDesai, a student quoted in the coordinator's report.
    tags = keyphrases.hashtags([PEOPLE, PEOPLE], "Riya Desai built a chatbot.", 5, Table({}))
    assert "#Python" in tags
    assert not [t for t in tags if any(n in t.lower() for n in ("riya", "desai", "aman"))]


def test_a_carousel_keeps_its_hashtags_on_the_last_slide():
    # R3: the carousel lost its hashtags.
    store = EvidenceStore()
    store.add_text("Notes", SOURCE, "mine")
    brief = Brief(platform="instagram", format="carousel", hashtags=True)
    draft = [sentence(f"Slide {i} says one thing.", starts=True) for i in range(5)]
    _hashtags(draft, brief, store)
    assert draft[-1].text.startswith("#") and not draft[-1].starts_paragraph


def test_a_source_word_with_inner_capitals_is_a_known_hashtag():
    store = EvidenceStore()
    store.add_text("Notes", SOURCE, "mine")
    tags = Sentence(text="#GenAI #Python", kind="other", evidence_ids=[])
    assert Verifier(store, judge).check(tags, store.units, 30).status == "not_checked"


def test_a_hashtag_that_spells_out_source_words_is_known():
    # Rerun of R1: #GenAIHandsOnWorkshop, from "hands-on GenAI workshop", needed confirmation.
    store = EvidenceStore()
    store.add_text("Notes", SOURCE, "mine")
    tags = "#HandsOnGenAIWorkshop #ComputerDepartment"
    known = Sentence(text=tags, kind="other", evidence_ids=[])
    assert Verifier(store, judge).check(known, store.units, 30).status == "not_checked"
    # The words must stand together in one passage, in that order.
    other = Sentence(text="#WorkshopGenAI #ChatbotWinners", kind="other", evidence_ids=[])
    found = Verifier(store, judge).check(other, store.units, 30)
    assert found.status == "needs_confirmation" and "#ChatbotWinners" in found.reasons[0]


# --- emojis

POST = PLATFORMS["linkedin"].format("post").emoji_limits
CAROUSEL = PLATFORMS["instagram"].format("carousel")


def test_no_emoji_ends_a_factual_sentence():
    # R1: "…attended the full three-hour session! 👉"
    draft = [sentence("42 students attended the session.", starts=True),
             sentence("We plan a second session in February.", starts=True)]  # fmt: skip
    emoji.decorate(draft, "expressive", POST, Shape())
    assert all(s.text.rstrip()[-1:] not in "👉📌🛠🔍💡📚" for s in draft)
    assert draft[1].text.startswith("📌")


def test_a_question_or_call_may_end_with_one():
    draft = [sentence("What will you build this term?", kind="other", starts=True)]
    emoji.decorate(draft, "few", POST, Shape())
    assert draft[0].text == "What will you build this term? 👇"


def test_slides_never_get_the_same_emoji_twice_in_a_row():
    # R3: the same 👉 on almost every slide.
    draft = [sentence(f"Fact number {w} is here.", starts=True) for w in "abcde"]
    emoji.decorate(draft, "expressive", CAROUSEL.emoji_limits, CAROUSEL.shape)
    marks = [emoji.emojis(s.text)[0] for s in draft if emoji.emojis(s.text)]
    assert len(marks) == 5 and all(a != b for a, b in pairwise(marks))
