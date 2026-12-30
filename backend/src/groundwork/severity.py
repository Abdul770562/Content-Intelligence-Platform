"""How a flagged sentence is shown to the author: three warning levels and a confirmation (D-039).

This is the only place that turns a check into what the author is told. The interface shows the
`Flag` it gets from the API and has no rules of its own. A flag never changes a check's status,
and every level counts as a flag in the evaluation.

- supported, not_checked: no flag.
- contradicted, conflicting: critical, "A source says otherwise".
- needs_confirmation: confirm, "Needs your confirmation", a type of its own, not a lower level.
- unsupported with only a wording rule (`WORDING`) behind it, a quoted passage backing it and none
  against it: review, "Worded differently — quick check".
- any other unsupported: warning, "No support found"; a sentence that couldn't be checked is a
  warning labelled "Couldn't be checked".
- the alignment check's findings (D-046): words no passage has, review, "Adds words your
  sources don't have"; a stronger claim or an added link, warning, "More certain than the source"
  or "Links facts no source links".

`cause` names the check that set a status (see `CAUSES`). Only four wording rules qualify for
review. They run after the model found the whole sentence stated in a quoted passage and object to
one phrase: "two of them", "per week", "many" for "several", "alone" said of something else.
A doubt, limit, number, quotation, person, feeling, image or first-person claim never qualifies,
and neither does a sentence the model itself found to go beyond its source.
"""

from typing import Literal

from pydantic import BaseModel

Level = Literal["critical", "warning", "review", "confirm"]

# The check that set a sentence's status. Empty: a supported sentence, or a check stored before
# Step 11, which can't be shown as review.
CAUSES = {
    "contradiction": "a passage says otherwise",
    "sources_disagree": "one passage supports it and another says otherwise",
    "not_backed": "a source mentions it but doesn't back it",
    "no_support": "no passage supports it",
    "partial": "the model found that it goes beyond its passages",
    "range": "the source gives a range",
    "not_yours": "a first-person claim that only someone else's source supports",
    "image_note": "only an AI description of an image supports it",
    "only_in_picture": "a first-person claim that only an image shows",
    "looks": "inferred from how something looks",
    "image": "compared with the original image",
    "doubt": "the source is less certain",
    "more_than_said": "many, most or all where the source says several or some",
    "other_people": "another group than the source names",
    "added_link": "a part-of relation that the source doesn't make",
    "wrong_speaker": "names a person where the source says I",
    "denies_unknown": "denies what the source leaves open",
    "other_thing_alone": "alone, said of something else than in the source",
    "added_rate": "a rate that the source doesn't give",
    "number": "a number that isn't in the evidence",
    "quotation": "a quotation that isn't in the evidence",
    "feeling": "a feeling that no source gives",
    "citation": "cites passages that weren't retrieved",
    "context": "a reader will connect it with something else",
    "hashtag": "a hashtag that isn't made of the sources' words",
    "unchecked": "the model gave no usable answer",
    "opinion": "an opinion, question or call to action",
    # Alignment of words with the passages (D-046)
    "added_words": "words that no passage has",
    "certainty": "more certain than the passages",
    "linked": "a link between facts that no passage makes",
}
# Alignment findings have labels of their own (D-046): added words are a quick check (review),
# a stronger or linked claim a warning.
_BY_CAUSE: dict[str, tuple["Level", str]] = {
    "added_words": ("review", "Adds words your sources don't have"),
    "certainty": ("warning", "More certain than the source"),
    "linked": ("warning", "Links facts no source links"),
}
WORDING = frozenset({"added_link", "added_rate", "more_than_said", "other_thing_alone"})

ORDER: tuple[Level, ...] = ("critical", "warning", "review", "confirm")
LABELS: dict[Level, str] = {
    "critical": "A source says otherwise",
    "warning": "No support found",
    "review": "Worded differently — quick check",
    "confirm": "Needs your confirmation",
}
_MEANINGS = {
    "contradicted": "At least one passage seems to say something different. Compare the two "
    "before you decide which is right.",
    "conflicting": "One passage backs this up and another seems to say something different. You "
    "can pick one, or mention both.",
    "unsupported": "The checker found no passage that fully says this. It may still be true: the "
    "wording may go further than the source, or the source may be missing.",
    "unchecked": "The local model gave no usable answer, so nothing is known about this sentence. "
    "Check it again, or compare it with your sources yourself.",
    "review": "A passage backs this up, but one phrase says it differently. Check that the words "
    "still mean what the source says.",
    "needs_confirmation": "This is about you, and none of the sources marked as yours fully says "
    "it. Only you can tell whether it's true.",
    "added_words": "Some words of this sentence are in none of its passages. They may only "
    "rephrase the source, or they may add something it doesn't say.",
    "certainty": "The passages say this less firmly: they hedge it, or use a weaker word. Keep the "
    "source's strength, or confirm the stronger claim yourself.",
    "linked": "Each part has a source, but no source says that one led to, caused or happened "
    "despite the other.",
}


class Flag(BaseModel):
    """What the author is told about a flagged sentence. `rank` orders flags, most urgent first."""

    level: Level
    label: str
    meaning: str
    rank: int


def _flag(level: Level, meaning: str, label: str = "") -> Flag:
    return Flag(
        level=level,
        label=label or LABELS[level],
        meaning=_MEANINGS[meaning],
        rank=ORDER.index(level),
    )


def flag_for(
    status: str, cause: str, checked: bool, supported: bool, contradicted: bool
) -> Flag | None:
    """The flag for a check: its status, cause, whether the model answered, and whether it has
    supporting and contradicting passages. None for a sentence that isn't flagged."""
    if status in ("supported", "not_checked"):
        return None
    if status in ("contradicted", "conflicting"):
        return _flag("critical", status)
    if status == "needs_confirmation":
        return _flag("confirm", status)
    if not checked:
        return _flag("warning", "unchecked", "Couldn't be checked")
    if cause in _BY_CAUSE:
        level, label = _BY_CAUSE[cause]
        return _flag(level, cause, label)
    if cause in WORDING and supported and not contradicted:
        return _flag("review", "review")
    return _flag("warning", "unsupported")
