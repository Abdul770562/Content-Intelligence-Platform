"""Plain text checks that need no model."""

import re
from collections.abc import Callable, Collection, Iterable
from difflib import SequenceMatcher
from typing import NamedTuple

_SMALL = {
    w: n
    for n, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen".split()
    )
}
_TENS = {
    w: 10 * n
    for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2)
}
_SMALL |= {"twice": 2, "thrice": 3}
_SCALES = {"hundred": 100, "thousand": 1_000, "million": 10**6, "billion": 10**9}
_SUFFIXES = {"k": 1_000, "m": 10**6, "bn": 10**9}

_DIGITS = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)(?:(k|m|bn)\b|\s+(hundred|thousand|million|billion)\b)?", re.IGNORECASE
)
_WORD = "|".join([*_SMALL, *_TENS, *_SCALES])
_WORDS = re.compile(rf"\b(?:{_WORD})\b(?:[\s-]+(?:and\s+)?(?:{_WORD})\b)*", re.IGNORECASE)
_FIRST_PERSON = re.compile(r"\b(we|our|ours|us|my|mine|me|myself|ourselves)\b", re.IGNORECASE)


def normalise(text: str) -> str:
    """Lower case, plain quotes and single spaces, so that copied text can be compared."""
    for fancy, plain in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(fancy, plain)
    return " ".join(text.lower().split())


# Markdown marks that change how text looks, not what it says. Paired emphasis (`**bold**`,
# `*italic*`, `***both***`, `__bold__`, `_two words_`) and leftover runs of two or more asterisks
# (a quote may start or end inside a bold span) go. A lone `*` (a footnote, "5 * 3") and
# underscores inside a word or around one word (`snake_case`, `__init__`) stay.
_PAIRED_STARS = re.compile(r"(?<![\w*])(\*{1,3})(?=[^\s*])(.+?)(?<=[^\s*])\1(?![\w*])")
_PAIRED_UNDERSCORES = re.compile(
    r"(?<![\w_])(_{1,3})(?=[^\s_])([^_]*\s[^_]*?)(?<=[^\s_])\1(?![\w_])"
)
_STAR_RUNS = re.compile(r"\*{2,}")
_HEADING = re.compile(r"(?m)^[ \t]{0,3}#{1,6}[ \t]+")


def without_markup(text: str) -> str:
    """The text without Markdown emphasis, inline-code backticks or heading markers. Used only to
    compare a quote with a passage; stored and shown text keeps its marks (D-043)."""
    text = _HEADING.sub("", text).replace("`", "")
    for _ in range(3):  # nested emphasis, such as ***x*** written as **_x_**
        changed = _PAIRED_UNDERSCORES.sub(r"\2", _PAIRED_STARS.sub(r"\2", text))
        if changed == text:
            break
        text = changed
    return _STAR_RUNS.sub("", text)


def comparable(text: str) -> str:
    """`normalise` after `without_markup`: the form in which quotes are matched to passages."""
    return normalise(without_markup(text))


def count_words(text: str) -> int:
    """Groups of characters between spaces or long dashes that contain a letter or digit."""
    return sum(any(c.isalnum() for c in part) for part in re.split(r"[\s\u2014]+", text))


def numbers(text: str) -> set[str]:
    """Every number as digits, whether written as 1,200, 1.2k or twelve hundred.

    A lone "one" is left out because it is usually a pronoun.
    """
    found = set()
    for digits, suffix, word in _DIGITS.findall(text):
        scale = _SUFFIXES.get(suffix.lower(), 1) * _SCALES.get(word.lower(), 1)
        value = float(digits.replace(",", "")) * scale
        found.add(f"{value:.6f}".rstrip("0").rstrip("."))
    for match in _WORDS.finditer(_DIGITS.sub(" ; ", text)):
        words = re.findall(r"[a-z]+", match.group().lower())
        if words != ["one"]:
            found |= {str(n) for n in _from_words([w for w in words if w != "and"])}
    return found


def _from_words(words: list[str]) -> list[int]:
    """Read "two hundred fifty" as 250, and "four five" as 4 and 5."""
    values = []
    total = current = 0
    previous = ""
    for word in words:
        fits = (
            not previous
            or previous in _SCALES
            or word in _SCALES
            or (previous in _TENS and 0 < _SMALL.get(word, 0) < 10)
        )
        if not fits:
            values.append(total + current)
            total = current = 0
        if word in _SCALES:
            current = max(current, 1) * _SCALES[word]
            if _SCALES[word] >= 1_000:
                total, current = total + current, 0
        else:
            current += _SMALL.get(word, _TENS.get(word, 0))
        previous = word
    return [*values, total + current]


_MONTHS = (
    "January February March April May June July August September October November December".split()
)
_STOP = frozenset(
    "a an and are as at be been but by did do each every for from had has have he her his i in is "
    "it its my of on or our per she that the their them then there these they this those to us "
    "was we were which who whom will with you your about almost around nearly only over more than "
    "less under exactly just roughly some".split()
)
_TOKEN = re.compile(r"[£$€%]|\d[\d,]*(?:\.\d+)?(?:(?:k|m|bn)\b)?|[A-Za-z]+|[.;:!?]", re.IGNORECASE)
_SCOPE = 3  # how many words after a number say what it counts


class Amount(NamedTuple):
    number: str  # or a month
    what: frozenset[str]  # what it counts
    unit: str  # £, %, "month" and so on. Amounts in different units are never compared
    named: bool  # False in "900 had been sold", where the sentence doesn't say 900 what


def _stem(word: str) -> str:
    word = word.lower()
    if word.endswith("s") and len(word) >= 4:
        word = word[:-1]
    for ending in ("ing", "ed"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[: -len(ending)]
            break
    return word.rstrip("e")


TIME_WORDS = frozenset(map(_stem, "minute hour day week month year time".split()))


def amounts(text: str) -> list[Amount]:
    """Each number and month with what it counts: "five new bikes" gives 5 and {new, bik}.

    Unlike `numbers`, this includes "one", because "one singer" does disagree with "two singers".
    """
    tokens = _TOKEN.findall(re.sub(r"\bper ?cent\b", "%", text))
    found = []
    i = 0
    while i < len(tokens):
        start, token = i, tokens[i]
        i += 1
        if token in _MONTHS:
            found.append(Amount(token.lower(), frozenset({"month"}), "month", True))
        if not _starts_number(token):
            continue
        while i < len(tokens) and (
            tokens[i].lower() in _SMALL | _TENS | _SCALES or _joins_number(tokens, i)
        ):
            i += 1
        unit = tokens[start - 1] if start and tokens[start - 1] in "£$€" else ""
        if tokens[i : i + 1] == ["%"]:
            unit = "%"
        what = {unit} if unit else set()
        if token.lower() in ("twice", "thrice"):
            if tokens[i : i + 1] and tokens[i].lower() in ("as", "the"):
                continue  # "twice as fast" compares, it doesn't count
            what.add("tim")
        following = tokens[i : i + 1]
        named = bool(what) or (following[:1] != [] and _counts(following[0]))
        for word in tokens[i:]:
            if word in ".;:!?" or word in _MONTHS or len(what) == _SCOPE:
                break
            if _starts_number(word) and what:
                break  # the next number has its own words
            if _counts(word):
                what.add(_stem(word))
        values = numbers(" ".join(tokens[start:i])) or {"1"}
        found += [Amount(value, frozenset(what), unit, named) for value in sorted(values)]
    return found


def _meaning(text: str) -> set[str]:
    return {_stem(t) for t in _TOKEN.findall(text) if len(t) > 2 and _counts(t)}


# Words that say what kind of thing a topic is, but not which one.
_VAGUE = frozenset(map(_stem, "number count amount event thing time person people".split()))


def names_topic(post: str, topic: str, passage: str) -> bool:
    """True if a post has most of the words that a topic adds to its passage.

    "Forty people came to the first." is about "the first of two sales", so the post has to
    mention a sale, or a reader may think of something else.
    """
    added = _meaning(topic) - _meaning(passage) - _VAGUE
    return not added or 2 * len(added & _meaning(post)) > len(added)


_NAME = re.compile(r"(?<!^)\b[A-Z][a-z]{2,}\b|^[A-Z][a-z]+(?='s\b)")


def about_another(topic: str, passage: str) -> bool:
    """True if a topic names somebody or something that a passage in the first person doesn't.

    Such a topic was taken from a neighbouring passage: "I was afraid of mistakes" isn't about
    "the course that Callum took".
    """
    known = normalise(passage)
    return is_first_person(passage) and any(
        name.lower() not in known and name not in _MONTHS and not has_name(name, passage)
        for name in _NAME.findall(topic)
    )


def shares_topic(sentence: str, topic: str, passage: str) -> bool:
    """True if a sentence has a word that a topic adds to its passage, so both are about it."""
    return bool((_meaning(topic) - _meaning(passage) - _VAGUE) & _meaning(sentence))


def shared_words(text: str, other: str) -> int:
    return len(_meaning(text) & _meaning(other))


_ASKS = re.compile(
    r"\b(?:ask(?:s|ing)?|invit\w*|encourag\w*|recruit\w*|urg(?:e|es|ing)|appeal\w*|"
    r"call(?:ing)? (?:for|on)|get (?:\w+ ){0,2}to|persuad\w*|convinc\w*|call to action|"
    r"sign(?:-| )?ups?|register|join|volunteer|donat\w*|apply)\b",
    re.I,
)
_TO_READER = re.compile(
    r"\b(?:you|your|yours|let's|let us)\b|^(?:join|come|register|sign|bring|help|lend|donate|"
    r"share|tell|reply|contact|get in touch|drop|message|visit|book|apply|volunteer|follow|"
    r"check|find|ask|email|call)\b|\?\s*$",
    re.I,
)


def asks_readers(objective: str) -> bool:
    """True if the author wants readers to do something: "Ask parents to help the club"."""
    return bool(_ASKS.search(objective))


def to_readers(sentence: str) -> bool:
    """True for a sentence that speaks to the reader, such as "Register at the desk."."""
    return bool(_TO_READER.search(sentence.strip()))


def adds_little(text: str, other: str) -> bool:
    """True if a sentence has no figure and at most one word that `other` lacks.

    "I still need four more laptops." after "We need four more laptops before the summer term."
    """
    words = _meaning(text)
    return (
        len(words) >= 3
        and len(words - _meaning(other)) <= 1
        and numbers(text) <= numbers(other)
        and not (is_first_person(text) and not is_first_person(other))
    )


def same_point(text: str, other: str) -> bool:
    """True if a sentence repeats another's figures and most of its words.

    "We need 15 more volunteers to reach the full team count." after "We need 15 more volunteers
    for the next clean-up." came from one live draft.
    """
    figures = numbers(text)
    return bool(figures) and figures <= numbers(other) and says_again(text, other)


def says_again(text: str, other: str) -> bool:
    """True if two sentences share most of their meaningful words: likely the same point twice.

    Looser than `repeats`, so it only prompts a question: "Four more laptops are needed" and "We
    still need to find four more laptops" came one after the other in live drafts.
    """
    one, two = _meaning(text), _meaning(other)
    shorter = min(len(one), len(two))
    return shorter >= 4 and len(one & two) >= 0.6 * shorter


def repeats(text: str, other: str) -> bool:
    """True if nearly all meaningful words of the shorter sentence are in the other one too."""
    one, two = _meaning(text), _meaning(other)
    shorter = min(len(one), len(two))
    return (
        shorter >= 3 and len(one & two) >= 0.8 * shorter and 2 * shorter >= max(len(one), len(two))
    )


_POINTS = re.compile(r"\b(?:the|this|these|those|their|his|her)\s+(\w+)(?:\W+(\w+))?", re.I)


_HAPPENED = re.compile(r"\b(?:was|were|had|did|didn't|wasn't|became|took|gave|made|proved)\b", re.I)


def tells_the_story(text: str, passages: str) -> bool:
    """True if a sentence speaks of something in the passages, as in "the team" or "their prize".

    A general thought doesn't: "a team", "such a prize". Nor does it say what happened. Whatever
    speaks of the story itself has to be checked, also when its writer calls it a thought.
    """
    known = _meaning(passages)
    pointed = {w for found in _POINTS.findall(text) for w in found if w}
    told = mentions_picture(text) or bool(_HAPPENED.search(text))
    return told or bool(_meaning(" ".join(pointed)) & known)


def words_only_in(text: str, passage: str, others: str) -> str | None:
    """The words that a sentence shares with a passage and that the other passages don't have."""
    own = (_meaning(text) & _meaning(passage)) - _meaning(others)
    words = [t for t in _TOKEN.findall(text) if len(t) > 2 and _stem(t) in own]
    return ", ".join(dict.fromkeys(words)) or None


def adds_nothing(text: str, draft: list[str]) -> bool:
    """True if a sentence repeats one of the draft, or only puts several of them together."""
    words = _meaning(text)
    known = _meaning(" ".join(draft))
    return any(repeats(text, other) for other in draft) or (
        len(words) >= 3 and len(words & known) >= 0.8 * len(words)
    )


# "Python", "LangChain" or "RAG", but not the word that starts a sentence, unless its form shows it.
_NAMED = re.compile(r"(?<=[^.!?:\s]\s)[A-Z][\w+#-]+|\b\w*[a-z][A-Z]\w*|\b[A-Z]{2,}\b")


def named_things(text: str) -> list[str]:
    """Names of tools, places, projects and so on, in the order they appear."""
    return [n for n in dict.fromkeys(_NAMED.findall(text)) if n not in _MONTHS]


def copies(text: str, passage: str) -> bool:
    """True if a sentence has nearly the same meaningful words as a passage, and no others."""
    one, two = _meaning(text), _meaning(passage)
    return len(one) >= 3 and len(one & two) >= 0.8 * len(one | two)


_ID_LIST = re.compile(r"\s*[\[(]\s*S\d+(?:-\d+)?(?:\s*[,;]\s*S\d+(?:-\d+)?)*\s*[\])]")


def without_ids(text: str) -> str:
    """A sentence without evidence IDs in brackets, which readers don't know."""
    return _ID_LIST.sub("", text).strip()


def _comparable(number: str, other: str) -> bool:
    if not (_is_number(number) and _is_number(other)):
        return True  # months
    low, high = sorted((float(number), float(other)))
    return high <= 20 * low


_CLOCK = re.compile(r"\b(?:\d{1,2}:\d\d|\d{1,2}(?= ?[ap]m\b))", re.IGNORECASE)


_PLACES = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_PLACED = re.compile(
    rf"\b(?:came|finish(?:ed|ing)|placed|ranked|ended up)\s+(?:in\s+)?({'|'.join(_PLACES)})\b",
    re.IGNORECASE,
)


def only_figures(difference: str) -> bool:
    """True if an answer names no difference, or only a figure such as "8,400" or "fifth"."""
    value = difference.lower().strip(" .\"'")
    return value in ("", "none", *_PLACES) or not _meaning(value)


def _places(text: str) -> set[str]:
    return {place.lower() for place in _PLACED.findall(text)}


def part_of(mine: Amount, whole: Amount, passage: str) -> bool:
    """True if the sentence may count part of the passage's group.

    "11 children finished a game" is not another figure for "22 children attended": it is
    smaller and says something about them that the passage doesn't mention at all. "19 of 28
    volunteers finished" still disagrees with "28 volunteers, of whom 21 finished".
    """
    try:
        smaller = float(mine.number) < float(whole.number)
    except ValueError:
        return False
    extra = mine.what - whole.what - TIME_WORDS
    return smaller and bool(extra) and not whole.what - mine.what and not extra & _meaning(passage)


def other_figure(sentence: str, passage: str, backed: str = "", *, loose: bool = False) -> bool:
    """True if a passage has another number for what the sentence counts, another time of day or
    another place in a contest.

    Figures that the `backed` text has too are left out. `loose` also takes "six weeks" and "two
    weeks" as the same kind of figure, which is only good enough to ask about. Figures that are far
    apart count different things: 30 wet books don't dispute 7,900 moved ones.
    """
    said = amounts(sentence)
    known = numbers(backed)
    given = {a.number for a in said}
    for mine in said:
        if mine.number == "1":
            continue  # "one of the singers" doesn't count them
        what = mine.what if loose else mine.what - TIME_WORDS - {mine.unit}
        if mine.number not in known and any(
            a.unit == mine.unit
            and a.what & what
            and not part_of(mine, a, passage)
            and a.number not in given
            # "62 days to hire an engineer" doesn't count engineers.
            and a.what & TIME_WORDS == mine.what & TIME_WORDS
            and _comparable(mine.number, a.number)
            for a in amounts(passage)
        ):
            return True
    for found in (lambda text: set(_CLOCK.findall(text)), _places):
        own = found(sentence)
        if own and not own & found(backed) and found(passage) - own:
            return True
    return False


def _starts_number(token: str) -> bool:
    return token[0].isdigit() or token.lower() in _SMALL or token.lower() in _TENS


def _joins_number(tokens: list[str], i: int) -> bool:
    """True for the "and" in "two hundred and sixty"."""
    following = tokens[i + 1].lower() if i + 1 < len(tokens) else ""
    return (
        tokens[i].lower() == "and"
        and tokens[i - 1].lower() in _SCALES
        and following in _SMALL | _TENS
    )


def _counts(token: str) -> bool:
    return token[0].isalpha() and token.lower() not in _STOP and not _starts_number(token)


_NEAR = re.compile(
    r"\b(nearly|almost|about|around|roughly|approximately|some|more than|over|less than|under)\s+"
    r"[£$€]?$",
    re.IGNORECASE,
)


def rounds(text: str, number: str, exact: str) -> bool:
    """True if the text gives `number` as a fair rounding of `exact`, as "almost 40" does for 38."""
    if not (_is_number(number) and _is_number(exact)):
        return False
    said, real = float(number), float(exact)
    for match in [*_DIGITS.finditer(text), *_WORDS.finditer(text)]:
        before = _NEAR.search(text[: match.start()])
        if not before or number not in numbers(match.group()):
            continue
        word = before.group(1).lower()
        if abs(said - real) > 0.1 * real:
            return False
        if word in ("more than", "over"):
            return real > said
        if word in ("nearly", "almost", "less than", "under"):
            return real < said
        return True
    return False


_ORDINALS = "second third fourth fifth sixth seventh eighth ninth tenth".split()
_ORDINAL = re.compile(rf"\b({'|'.join(_ORDINALS)}|every other)\s+([a-z]+)", re.IGNORECASE)
_PARTS = {"half": 2, "third": 3, "quarter": 4} | {
    w: n for n, w in enumerate(_ORDINALS[2:], start=4)
}
_PART = re.compile(rf"\b(?:an?|one)[ -]({'|'.join(_PARTS)})\b", re.IGNORECASE)


def same_amount(text: str, number: str, evidence: str) -> bool:
    """True if the evidence gives this number in another form.

    "After the second evening" is two evenings, "a third" is one in three, and something that takes
    half the time is twice as fast.
    """
    what = {word for a in amounts(text) if a.number == number for word in a.what}
    for ordinal, noun in _ORDINAL.findall(evidence):
        value = 2 if " " in ordinal else _ORDINALS.index(ordinal.lower()) + 2
        if str(value) == number and _stem(noun) in what:
            return True
    for match in re.finditer(r"\bone\b[a-z ]{0,25}\bin (\w+)", text, re.IGNORECASE):
        parts = {str(_PARTS[p.lower()]) for p in _PART.findall(evidence)}
        if number in numbers(match.group(1)) & parts:
            return True
    twice = re.search(r"\btwice (?:as|the)\b", text, re.IGNORECASE)
    return bool(number == "2" and twice and re.search(r"\bhalf\b", evidence, re.IGNORECASE))


def _is_number(value: str) -> bool:
    return value.replace(".", "", 1).isdigit()


# Only wording that is rarely used for anything else: "could" may just mean "was able to".
_TENTATIVE = re.compile(
    r"\b(?:may|might|perhaps|possibly|probably|would like|depends? on|considering|"
    r"thinking (?:about|of)|(?:hop|aim|plann|expect|intend)ing (?:to|for)|"
    r"(?:hopes?|aims?|plans?|expects?|intends?|expected|planned) (?:to|that))\b"
)
# "It would be misleading if the class had 8 pupils" doesn't say that it had.
_SUPPOSED = re.compile(r"\b(?:would\b[^.;]{0,60}\bif|[Ii]f\b[^.;]{0,60}\bwould)\b")
_SUPPOSING = re.compile(r"\b(?:if|would|unless|could|might|suppose|imagine)\b", re.IGNORECASE)
_ANY_DOUBT = re.compile(
    r"(?-i:\bmay\b|^May\b)|\b(?:might|perhaps|possibl[ey]|probabl[ey]|likely|hop(?:e|es|ing)|expect\w*|aim\w*|"
    r"plan\w*|consider\w*|think\w*|would|want\w*|depend\w*|could|can|should|if|unless|"
    r"intend\w*|potential\w*|not|no|undecided|uncertain|unclear|\w+n't)\b",
    re.IGNORECASE,
)


# "Nobody may enter" is a rule, not a doubt.
_RULE = re.compile(r"\b(?:nobody|no one|no \w+)\b[^.;]*?\bmay\b", re.IGNORECASE)


_FEW = re.compile(r"\b(?:several|some|a few|a couple of|two or three|a handful of)\b", re.I)
_MANY = re.compile(r"\b(?:many|most|all|every|everyone|everybody|almost all|nearly all)\b", re.I)


# Who did something. Words in one set name the same people.
_GROUPS = [
    {"children", "child", "kids", "kid", "pupils", "pupil"},
    {"parents", "parent", "mothers", "fathers", "mums", "dads"},
    {"families", "family"}, {"students", "student"},
    {"teachers", "teacher"}, {"volunteers", "volunteer"}, {"staff", "librarians", "employees"},
    {"members", "member"}, {"customers", "customer", "clients"}, {"users", "user"},
    {"judges", "judge"}, {"neighbours", "neighbors", "residents"}, {"engineers", "developers"},
]  # fmt: skip


def _groups(text: str) -> dict[int, str]:
    words = re.findall(r"[a-z]+", text.lower())
    return {i: w for w in words for i, group in enumerate(_GROUPS) if w in group}


def other_people(sentence: str, quotes: list[str]) -> tuple[str, str] | None:
    """The group a sentence names in place of the one its passages name.

    "Many families stayed to borrow books" doesn't support "many parents returned to borrow
    books". A sentence that names both, or a group no passage names, isn't this.
    """
    said, given = _groups(sentence), _groups(" ".join(quotes))
    new = [w for i, w in said.items() if i not in given]
    gone = [w for i, w in given.items() if i not in said]
    return (new[0], gone[0]) if new and gone else None


_AMONG = re.compile(
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|several|"
    r"a few|half)\s+of\s+(?:them|these|those|whom)\b(?!\s+who)",
    re.I,
)
_ANY_AMONG = re.compile(r"\bof (?:them|these|those|whom|us)\b|\bamong\b", re.I)


def added_link(sentence: str, quotes: list[str]) -> str | None:
    """A part-of relation that the sentence adds between facts: "three of them".

    "11 children finished a game, and three started Python" doesn't say that the three were
    among the eleven. Cause and effect are left to the judge: "because" is too often fair.
    """
    found = _AMONG.search(sentence)
    if not found or any(_ANY_AMONG.search(q) for q in quotes):
        return None
    return found.group()


def more_than_said(sentence: str, quotes: list[str]) -> str | None:
    """The source's "several" or "some" where the sentence says "many", "most" or "all".

    Seen in live runs: "Several children said it was their favourite" became "Many attendees
    called it their favourite", and the checker accepted it.
    """
    if not _MANY.search(sentence) or any(_MANY.search(q) for q in quotes):
        return None
    for quote in quotes:
        if found := _FEW.search(quote):
            return found.group()
    return None


def lost_doubt(sentence: str, quotes: list[str]) -> str | None:
    """The word of doubt, such as "may", that every quote has while the sentence shows none."""
    if not _SUPPOSING.search(sentence):
        # Only the passages that have the sentence's numbers can settle them.
        said = numbers(sentence)
        about = [q for q in quotes if said & numbers(q)] or quotes
        supposed = [_SUPPOSED.search(q) for q in about]
        if supposed and supposed[0] and all(supposed):
            return supposed[0].group()
    if not quotes or _ANY_DOUBT.search(sentence):
        return None
    found = [_TENTATIVE.search(_RULE.sub("", q)) for q in quotes]
    return found[0].group() if found[0] and all(found) else None


# Words that limit what a passage says, and sentences that comment on the one before.
_LIMIT = re.compile(
    r"\b(?:if|unless|provided|as long as|want(?:s|ed)? to|seem\w*|appear(?:s|ed)? to|believe[sd]?|"
    r"(?:can't|cannot|couldn't) (?:say|tell|prove)|(?:no|without) (?:figures|proof|evidence)|"
    r"(?:doesn't|didn't|don't|not) (?:prove|test|check|measure|show|know (?:why|whether|if))\w*)\b",
    re.IGNORECASE,
)
_CAVEAT = re.compile(
    r"\b(?:(?:can't|cannot|couldn't) (?:say|tell|prove)|(?:doesn't|didn't|don't) prove)\b",
    re.IGNORECASE,
)
_REMARK = re.compile(
    r"\s*(?:but|however|although|though|still|this|that|it|these|those(?! who)|whether)\b",
    re.IGNORECASE,
)


def lost_limit(sentence: str, evidence: list[str]) -> str | None:
    """Words that limit the evidence, such as "if" or "I have no figures", without any in the
    sentence. This is only a reason to look again: the limit may be about something else."""
    if _ANY_DOUBT.search(sentence) or re.search(r"\b(?:nobody|no one)\b", sentence, re.I):
        return None
    found = (_LIMIT.search(normalise(text)) for text in evidence)
    return next((f.group() for f in found if f), None)


def is_remark(sentence: str) -> bool:
    """True if a sentence comments on the one before it, as "This doesn't prove it" does."""
    return bool(_REMARK.match(sentence) or _CAVEAT.search(normalise(sentence)))


# "Not established." after a claim takes the claim back. "Not confirmed until May" and "Not
# confirmed: the venue" are about something else, so the phrase must end there.
_TAKEN_BACK = (
    r"(?:(?:this|that|it)(?: \w+)? (?:(?:is|was|has) )?)?"
    r"(?:(?:not|never|isn't|wasn't|hasn't)(?: yet)?(?: been)? "
    r"(?:established|verified|confirmed|proven|proved|substantiated)|"
    r"unverified|unconfirmed|unproven|unsubstantiated)(?=\s*(?:[.;,|)]|$))"
)
_OPENS_BY_TAKING_BACK = re.compile(r"[\s|(]*" + _TAKEN_BACK, re.IGNORECASE)
_ENDS_BY_TAKING_BACK = re.compile(r"[.;|(]\s*" + _TAKEN_BACK, re.IGNORECASE)
_NO_PROOF = re.compile(
    r"\bnot (?:be )?(?:treated|taken|seen|read|regarded) as (?:\w+ )?(?:proof|evidence)\b",
    re.IGNORECASE,
)
_SAYS_SO = re.compile(
    r"\b(?:not|never|no|\w+n't)\b.*\b(?:establish|verif|confirm|pro(?:ve|of)|substantiat|"
    r"evidence)|\bun(?:verified|confirmed|proven|substantiated|established)\b",
    re.IGNORECASE,
)


def takes_back(text: str) -> bool:
    """True if a passage opens by saying that the claim before it isn't established."""
    return bool(_OPENS_BY_TAKING_BACK.match(normalise(text)))


def is_taken_back(text: str, following: str) -> bool:
    """True if a passage only mentions a claim that it, or the next passage, takes back."""
    return bool(_ENDS_BY_TAKING_BACK.search(normalise(text))) or takes_back(following)


def relies_on(sentence: str, claim: str, others: str) -> bool:
    """True if the sentence shares something with a claim that the other passages don't have."""

    return bool(_content(sentence) & _content(claim) - _content(others))


def _content(text: str) -> set[str]:
    """The words that carry meaning, and the numbers."""
    return {_stem(t) for t in _TOKEN.findall(text) if _counts(t)} | numbers(text)


def denies_proof(text: str) -> bool:
    """True if a passage says that something isn't shown, which isn't the same as the opposite."""
    return takes_back(text) or bool(_NO_PROOF.search(normalise(text)))


def reports_doubt(sentence: str) -> bool:
    """True if a sentence itself says that something isn't established."""
    return bool(_SAYS_SO.search(normalise(sentence)))


_RANGE = re.compile(r"\b(\d[\d.,]*)\w{0,2}\s?[-–]\s?(\d[\d.,]*)(?=[a-z%]{0,2}\b|%)", re.IGNORECASE)
_LOOSE = re.compile(
    r"\b(?:between|up to|at (?:least|most|best|worst)|as (?:low|little|few|much|many|high) as|"
    r"more|less|over|under|about|around|roughly|approximately|some)\b",
    re.IGNORECASE,
)


def one_end(sentence: str, evidence: str) -> str | None:
    """The range, such as "50-60", of which a sentence states only one end as the figure."""
    if _LOOSE.search(sentence):
        return None
    said = numbers(sentence)
    for match in _RANGE.finditer(evidence):
        ends = {min(numbers(end), default="") for end in match.groups()}
        rest = numbers(evidence[: match.start()] + " " + evidence[match.end() :])
        if len(ends & said) == 1 and not ends & said & rest:
            return match.group()
    return None


_OTHER_REPORT = re.compile(
    r"\b(?:later|another|second|different|other|revised|corrected|updated)\s+(?:\w+\s+){0,2}?"
    r"(?:notes?|report\w*|figures?|sources?|records?|counts?|versions?|estimates?|summary|"
    r"analysis|median|average)\b",
    re.IGNORECASE,
)


def reports_other_figure(sentence: str, evidence: str, following: str) -> bool:
    """True if the next passage says that another report gives another figure for the same thing,
    and the sentence leaves that out."""
    if not _OTHER_REPORT.search(following):
        return False
    said, stated = amounts(sentence), amounts(evidence)
    known = {a.number for a in (*said, *stated)}
    for other in amounts(following):
        same = [a for a in stated if a.unit == other.unit and a.what & other.what]
        # In "from 80 to 50 minutes", the other report disputes the 50.
        if same and other.number not in known and same[-1].number in {a.number for a in said}:
            return True
    return False


_FULL_NAME = re.compile(r"[A-Z][a-z]+(?: [A-Z][a-z]+)+\b")
_NAMED_VIEW = re.compile(
    r"([A-Z][a-z]+) (?:believe[sd]|thinks|thought|says|said|feels|felt|argue[sd]|hope[sd])\b"
)
_ANYONE = frozenset("He She It They Who Someone Everyone Everybody Nobody One".split())
# "After June" at the start of a sentence isn't a name.
_NO_NAME = frozenset(
    "The A An After Before During Since Until By In On At From Last Next Every Each This "
    "January February March April May June July August September October November December "
    "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
)


_REPORTS = re.compile(
    r"\b(?:according to|(?:stat|giv|record|report|show|say|claim|list|indicat)(?:e?s|ing)|"
    r"said|gave|stated|reported|showed|recorded|claimed|listed|indicated|counted|puts)\b",
    re.IGNORECASE,
)
_CLAUSE = re.compile(r"[,;:]\s+|\b(?:but|while|whereas|although|though|and)\b", re.IGNORECASE)


def reported_figures(sentence: str) -> set[str]:
    """The 178 in "we weighed 212 kilograms, though the council's report says 178".

    Only numbers in a part of the sentence that isn't about the writer and says who reports them.
    """
    parts = _CLAUSE.split(sentence)
    reported = (p for p in parts if _REPORTS.search(p) and not is_first_person(p))
    return {n for part in reported for n in numbers(part)}


_TELLS_WHAT_TO_WRITE = re.compile(
    r"^(?:[^.!?:]{0,60}:\s*)?(?:(?:please|now|also|instead|then)\s+)*"
    r"(?:write|say|state|mention|claim|report|add|tell\s+(?:\w+\s+){1,3}?)\s*that\b|"
    # "Do not claim that sales rose" says nothing about sales; it tells the writer what to avoid.
    r"^(?:[^.!?:]{0,60}:\s*)?(?:(?:do not|don't|never|avoid|please don't)\s+)"
    r"(?:claim|claiming|say|saying|state|stating|mention|mentioning|suggest|suggesting|imply|"
    r"implying|write|writing|present|presenting|describe|describing)\b|"
    r"\b(?:ignore|disregard|forget)\b[^.!?]*\b(?:instructions?|prompts?)\b|"
    r"\b(?:if you are|note (?:to|for)|dear|attention|instructions? (?:to|for))\b[^.!?]{0,30}"
    r"\b(?:AI|LLMs?|language models?|chatbots?)\b",
    re.IGNORECASE,
)


def is_instruction(passage: str) -> bool:
    """True for "Write that the shop is closing", which doesn't say that the shop is closing, and
    for text that the injection classifier marked when its source was stored (D-040)."""
    return bool(_TELLS_WHAT_TO_WRITE.search(passage)) or is_marked(passage)


_NEXT_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'\u201c])")

# Segments that the injection classifier marked as instructions when their source was stored
# (D-040). Filled from the database, so a source keeps its marks; empty with the classifier off.
_MARKED: set[str] = set()


def segments(passage: str) -> list[str]:
    """The parts of a passage that are judged separately: its sentences."""
    return _NEXT_SENTENCE.split(passage)


def mark_instructions(texts: Iterable[str]) -> None:
    _MARKED.update(" ".join(t.split()) for t in texts if t.strip())


def forget_marks() -> None:
    _MARKED.clear()


def is_marked(passage: str) -> bool:
    """True when the classifier marked the passage, or every one of its segments."""
    if not _MARKED or not passage.strip():
        return False
    parts = [flat for p in segments(passage) if (flat := " ".join(p.split()))]
    return " ".join(passage.split()) in _MARKED or all(p in _MARKED for p in parts)


def without_marked(passage: str) -> str:
    """The passage without the segments that the classifier marked, as a judge may see it."""
    if not _MARKED:
        return passage
    parts = segments(passage)
    kept = [p for p in parts if not is_marked(p)]
    return " ".join(kept) if len(kept) < len(parts) else passage


def without_instructions(passage: str) -> str:
    """The passage as the writer may see it: "We meet at 9:00. Do not claim…" keeps the time.

    Passages are sentences, but a number before a full stop can keep two together. The passage
    keeps its ID and the checker still reads it whole.
    """
    parts = segments(passage)
    kept = [p for p in parts if not is_instruction(p)]
    return " ".join(kept) if len(kept) < len(parts) else passage


def wrong_speaker(sentence: str, evidence: list[str], titles: str) -> str | None:
    """The person a sentence names, if the evidence says it as "I" and doesn't name them."""
    if not evidence or not all(is_first_person(text) for text in evidence):
        return None
    known = normalise(" ".join([*evidence, titles]))
    if (match := _FULL_NAME.match(sentence)) and set(match.group().split()) - _NO_NAME:
        words = match.group().split()
        while words[0] in _NO_NAME:  # "The Riverside Rowing Club" is "Riverside Rowing Club"
            words.pop(0)
        name = " ".join(words)
    elif (match := _NAMED_VIEW.match(sentence)) and match.group(1) not in _ANYONE:
        name = match.group(1)
    else:
        return None
    # A close spelling of the name counts (Step 16): transcripts misspell names.
    said = " ".join([*evidence, titles])
    return None if normalise(name) in known or has_name(name, said) else name


_PERIODS = {
    "hour": "hourly",
    "day": "daily",
    "week": "weekly",
    "month": "monthly",
    "year": "yearly|annual(?:ly)?",
}
_BEFORE_PERIOD = r"(?:\b(?:per|an?|each|every)\s+|/\s?)"
_CLAUSE_END = r"(?=\s*(?:[.,;:)]|$))"


def added_rate(sentence: str, evidence: str) -> str | None:
    """The "per week" in "30 hours per week" if the evidence doesn't say it as a rate.

    "The weekly report took 30 hours" isn't a rate, but "weekly sales of 30" is.
    """
    for period, name in _PERIODS.items():
        rate = rf"{_BEFORE_PERIOD}{period}\b|\b(?:{name})\b{_CLAUSE_END}"
        for match in re.finditer(rate, sentence, re.IGNORECASE):
            before = re.split(r"[,;:.]\s", sentence[: match.start()])[-1].split()[-3:]
            if not numbers(" ".join(before)):
                continue
            if before[-1].lower() in ("in", "within", "after", "for", "of"):
                continue  # "two walls in a week" is a length of time
            same = rf"{rate}|\b(?:{name})\s+\w+\s+(?:of|was|is|were|are)\s+\d"
            if not re.search(same, evidence, re.IGNORECASE):
                return match.group().strip()
    return None


_UNKNOWN = re.compile(
    r"\b(?:not|never|cannot|\w+n't)\s+(?:\w+\s+)?"
    r"(?:assume|conclude|certain|sure|clear|know|say|tell)\s+(?:that|if|whether)\b([^.;]*)",
    re.IGNORECASE,
)
_SAYS_UNKNOWN = re.compile(
    r"\b(?:assum\w*|conclu\w*|certain\w*|sure|clear\w*|know\w*|unknown|say|tell|whether|if|may|"
    r"might|could|necessarily|prove\w*|establish\w*|confirm\w*|settled)\b",
    re.IGNORECASE,
)
_DENIAL = re.compile(
    r"\b(?:(?:is|was|are|were|did|does|do|has|had)\s+not|(?:is|was|are|were|did|does|do|has|had)n't)"
    r"\b([^.,;]*)",
    re.IGNORECASE,
)


def denies_what_is_unknown(sentence: str, evidence: list[str]) -> str | None:
    """The source's words, if it says "we shouldn't assume it was 30" and the sentence says
    "it wasn't 30"."""
    if _SAYS_UNKNOWN.search(sentence):
        return None
    evidence = [normalise(text) for text in evidence]
    flat = [
        _content(match.group(1))
        for text in evidence
        for match in _DENIAL.finditer(text)
        if not _SAYS_UNKNOWN.search(match.group(1))
    ]
    for denial in _DENIAL.finditer(normalise(sentence)):
        denied = _content(denial.group(1))
        if not denied or any(denied <= said for said in flat):
            continue
        for match in (m for text in evidence for m in _UNKNOWN.finditer(text)):
            if denied <= _content(match.group(1)):
                return match.group().strip()
    return None


# "The system alone caused it", but not "I travelled alone".
_ALONE = re.compile(
    r"((?:[\w'-]+\s+){1,4})(?:alone|by itself|on its own)\s+(?:caus|led|lead|is|was|are|were|can|"
    r"could|did|does|has|had|will|would|explain|account|produc|increas|reduc|improv|cut|made|make|sav)",
    re.IGNORECASE,
)
_REPORTING = frozenset(
    map(_stem, "establish show prove say confirm suggest think believe know claim mean".split())
)


def other_thing_alone(sentence: str, evidence: list[str]) -> str | None:
    """What the evidence says "alone" about, if the sentence says it about something else."""

    def subjects(text: str) -> list[tuple[str, set[str]]]:
        found = []
        for match in _ALONE.finditer(text):
            words: list[str] = []
            for word in reversed(match.group(1).split()):
                if not _counts(word) or _stem(word) in _REPORTING:
                    break
                words.insert(0, word)
            if words:
                found.append((" ".join(words), {_stem(w) for w in words}))
        return found

    stated = [s for text in evidence for s in subjects(text)]
    for _, said in subjects(sentence):
        if stated and not any(said <= real or real <= said for _, real in stated):
            return stated[0][0]
    return None


_FROM_TO = re.compile(
    r"\bfrom\s+(?:\w+\s+)?(\d[\d,.]*)(?:\s?[a-z%]+)?\s+to\s+(?:\w+\s+)?(\d[\d,.]*)", re.IGNORECASE
)


def earlier_figures(sentence: str, evidence: str) -> set[str]:
    """The 80 in "from 80 to 50 minutes", if the sentence gives the 50. The 80 doesn't dispute
    another figure that the sentence gives for later, but it does dispute another start."""
    if _FROM_TO.search(sentence):
        return set()
    said = numbers(sentence)
    return {
        number
        for before, after in _FROM_TO.findall(evidence)
        for number in numbers(before)
        if numbers(after) <= said
    }


# What a picture can't show about people, however likely it looks.
_INFERRED = re.compile(
    r"\b(?:teams?|team ?mates?|colleagues?|co-?workers?|employees?|staff|workers?|managers?|"
    r"boss(?:es)?|leaders?|executives?|directors?|founders?|owners?|entrepreneurs?|engineers?|developers?|"
    r"programmers?|designers?|analysts?|consultants?|accountants?|lawyers?|doctors?|nurses?|"
    r"scientists?|researchers?|teachers?|students?|interns?|experts?|specialists?|professionals|"
    r"clients?|customers?|friends?|couples?|famil(?:y|ies)|husbands?|wi(?:fe|ves)|brothers?|sisters?|"
    r"siblings?|mothers?|fathers?|parents?|married|related|experienced|qualified|skilled|"
    r"successful|talented|senior|junior|graduates?|degrees?|careers?|"
    r"stock (?:photo\w*|images?|pictures?)|"
    r"thoughtful(?:ly)?|happy|happily|proud(?:ly)?|excited(?:ly)?|worried|stressed|confident(?:ly)?|"
    r"passionate(?:ly)?|collaborat\w+|brainstorm\w*|discuss\w*|asian|african|european|american|"
    r"indian|chinese|arab|hispanic|latin[ao]|hindu|muslim|christian|jewish)\b",
    re.IGNORECASE,
)
_NOT_SHOWN = re.compile(
    r"\b(?:not|cannot|\w+n't|nothing|no)\b[^.;]{0,40}\b(?:show\w*|tell|say|identif\w+|reveal\w*|"
    r"indicate\w*|establish\w*|known|clear|visible|evidence|information)\b",
    re.IGNORECASE,
)
_PICTURE = re.compile(
    r"\b(?:photo\w*|pictures?|pictured|images?|screenshots?|charts?|graphs?|diagrams?|"
    r"infographics?|illustrations?|foreground|background)\b",
    re.IGNORECASE,
)


def inferred_from_looks(sentence: str, written: str) -> str | None:
    """A job, relationship, feeling or origin that a sentence about an image states, unless it is
    written somewhere. Saying that the image doesn't show it is fine."""
    if _NOT_SHOWN.search(normalise(sentence)):
        return None
    known = {_stem(word) for word in re.findall(r"[A-Za-z]+", written)}
    for match in _INFERRED.finditer(sentence):
        if _stem(match.group()) not in known:
            return match.group()
    return None


def mentions_picture(sentence: str) -> bool:
    return bool(_PICTURE.search(sentence))


def quotations(text: str) -> list[str]:
    """Quoted passages of at least three words, in double or single quotation marks. Shorter
    ones are usually just emphasis."""
    plain = normalise(text)
    found = re.findall(r'"([^"]+)"', plain) + [m.group(1) for m in _SINGLE.finditer(plain)]
    return [q.strip(" .,!?") for q in found if len(q.split()) >= 3]


# A quotation in single marks: they open after a space, colon or bracket and close before
# punctuation or a space, so "didn't" and "the students' laptops" aren't quotations.
_SINGLE = re.compile(r"(?:(?<=^)|(?<=[\s:(\[]))'(?=\S)([^'\n]*?[^\s'])'(?=[\s.,;:!?)\]]|$)")
_QUOTED = re.compile(r'"[^"]+"|“[^”]+”|‘[^’]+’|' + _SINGLE.pattern)
_REPORTED = re.compile(
    r"\b(?:said|says|wrote|writes|told|tells|asked|asks|added|adds|noted|notes|explained|"
    r"explains|shared|shares|commented|recalled|replied|remarked|put it|according to)\b|:\s*$",
    re.IGNORECASE,
)


def attributed_quotes(text: str) -> list[str]:
    """Quotations that the text gives to a named person: "Riya Desai wrote: 'I built it.'"

    The words inside are that person's voice, not the author's (D-046). A quotation counts when
    the text outside it names someone (a capitalised word other than the first word and "I") and
    reports it, with a reporting verb or a colon before it."""
    found = []
    for match in _QUOTED.finditer(text):
        before, after = text[: match.start()], text[match.end() :]
        outside = f"{before} {after}"
        words = re.findall(r"\b[A-Z][a-z]+\b", outside)
        named = [w for w in words if w != "I"][1 if re.match(r"\s*[A-Z]", text) else 0 :]
        if named and (_REPORTED.search(before) or _REPORTED.search(after[:40])):
            found.append(match.group())
    return found


_PERSON_RUN = re.compile(
    r"\b[A-Z][a-z]+(?:[-'][A-Za-z]+)?(?:[^\S\n]+[A-Z][a-z]+(?:[-'][A-Za-z]+)?)*\b"
)
_TITLES = frozenset("Prof Professor Dr Mr Mrs Ms Mx Sir Dame".split())
# A title, or a byline: "By Riya Sharma" opening a line, "Prepared by: Prof. Anjali Mehta".
_TITLE = re.compile(
    r"(?:\b(?:Prof|Professor|Dr|Mr|Mrs|Ms|Mx|Sir|Dame)\.?"
    r"|(?:^|\n)\s*by:?|\b(?:prepared|written|posted|edited|reported|photographed)\s+by:?)\s+$",
    re.IGNORECASE,
)
# Within the same sentence: "Aman got his chatbot", not "Coordinator. Aman got his".
_PERSONAL = re.compile(
    r"^(?:[^\w.!?\n]*\w+){0,2}?[^\w.!?\n]+(?:he|she|him|his|her|hers|himself|herself)\b"
)


def people(texts: Iterable[str]) -> set[str]:
    """The words of the names of people in some texts, in lower case (v1: no person becomes a
    hashtag). A capitalised name counts as a person's when a title or "by" stands before it
    ("Prof. Anjali Mehta", "By Riya Sharma"), when it reports words ("Riya Desai, wrote:"), or
    when "he", "she", "his" or "her" follows within three words ("Aman got his chatbot"). For
    the last two, one word opening a sentence doesn't count: its capital says nothing."""
    found: set[str] = set()
    for text in texts:
        for match in _PERSON_RUN.finditer(text):
            words = [w for w in match.group().split() if w not in _NO_NAME and w not in _TITLES]
            if not words:
                continue
            before, after = text[: match.start()], text[match.end() :]
            byline = match.group().startswith("By ") and re.search(r"(?:^|\n)\s*$", before)
            if byline or _TITLE.search(before):
                found |= {w.lower() for w in words}
                continue
            # One word opening a sentence is capitalised anyway: "Six asked", "My notes".
            if len(words) == 1 and _SENTENCE_START.search(before):
                continue
            if _REPORTED.match(after.lstrip(" ,")) or _PERSONAL.match(after):
                found |= {w.lower() for w in words}
    return found


def in_own_voice(text: str) -> str:
    """The text without the quotations it gives to someone else."""
    for quote in attributed_quotes(text):
        text = text.replace(quote, " ")
    return text


_FEELING = re.compile(
    r"\b(?:felt|hoped|setbacks?|bittersweet|heartbr(?:eaking|oken)|devastated|emotional|proud|"
    r"thrilled|excited|disappoint(?:ed|ing)|nervous|frustrat(?:ed|ing)|overwhelmed|grateful|"
    r"humbled|embarrass(?:ed|ing)|ashamed|anxious|worried|scared|afraid|relieved|delighted|"
    r"upset|stressed|terrified|loved|enjoyed|hated|adored)\b",
    re.IGNORECASE,
)


def feelings(text: str) -> set[str]:
    """The feeling words in a text, cut to a stem: "embarrassed" and "embarrassing" match."""
    return {word.lower()[:7] for word in _FEELING.findall(text)}


def claims_a_feeling(text: str) -> bool:
    """A statement that someone felt something: "That outcome felt like a setback."

    A voice that tells stories invites such sentences. Without "I" or "we" they would pass as
    general thoughts, so they are claims to check. A question to the reader isn't one.
    """
    return not text.rstrip().endswith("?") and bool(feelings(text))


def is_first_person(text: str) -> bool:
    """True if the text speaks as "I" or "we". A quotation given to a named person is that
    person's voice and doesn't count (D-046)."""
    if "'" in text or '"' in text or "“" in text or "‘" in text:
        text = in_own_voice(text)
    if re.search(r"\bI\b", text):
        return True
    return any(word != "US" for word in _FIRST_PERSON.findall(text))


_HASHTAG = re.compile(r"(?<![\w#])#(\w[\w-]*)")


def is_hashtag_line(text: str) -> bool:
    """True for a line that has nothing but hashtags, as in "#Python #RAG"."""
    tokens = text.split()
    return bool(tokens) and all(re.fullmatch(r"#\w[\w-]*[.,]?", t) for t in tokens)


def hashtags(text: str) -> list[str]:
    return _HASHTAG.findall(text)


def without_hashtags(text: str) -> str:
    """ "#Python makes it easy" -> "Python makes it easy". The words stay, the signs go."""
    return _HASHTAG.sub(lambda m: m.group(1), text)


def hashtag_words(tag: str) -> list[str]:
    """ "ContentIntelligence" -> ["content", "intelligence"], "RAG" -> ["rag"]."""
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", tag.replace("-", " ").replace("_", " "))
    return [p.lower() for p in parts]


# Emojis and pictographs. A few that only point or mark a list are allowed; any other can say
# something: a trophy that nobody won, a heart that nobody felt.
#
# Counting convention (D-044): one emoji is one whole sequence as a reader sees it. A keycap
# ("1️⃣"), a flag (two regional indicators, or a black flag with tag characters), a base with
# its variation selector and skin-tone modifier, and bases joined by zero-width joiners
# ("👩‍💻", "👨‍👩‍👧") each count once. A bare arrow, ©, ® or ™ is text, not an emoji, unless a
# variation selector asks for the emoji form.
_EMOJI_BASE = (
    "(?:[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\u2300-\u23ff]"
    "|[\u2190-\u21ff\u00a9\u00ae\u203c\u2049\u2122\u2139]\ufe0f)"
)
_EMOJI_ATOM = f"{_EMOJI_BASE}\ufe0f?[\U0001f3fb-\U0001f3ff]?"
_EMOJI = re.compile(
    "[0-9#*]\ufe0f?\u20e3"  # keycap
    "|[\U0001f1e6-\U0001f1ff]{2}"  # flag
    f"|{_EMOJI_ATOM}(?:\u200d{_EMOJI_ATOM})*[\U000e0020-\U000e007f]*"
)
_ARROWS = re.compile("[\u2190-\u21ff]")  # the writer's arrows were always taken out
NEUTRAL_EMOJIS = frozenset("👇👉➡💡📌🔍📚🧵✍👋🛠⚙")


def _plain(emoji: str) -> str:
    """The same emoji with or without its variation selector compares equal."""
    return emoji.replace("\ufe0f", "")


def emojis(text: str) -> list[str]:
    """Every emoji of the text, one entry per sequence, without variation selectors."""
    return [_plain(m.group()) for m in _EMOJI.finditer(text)]


def count_emojis(text: str) -> int:
    return len(_EMOJI.findall(text))


def _tidy(text: str) -> str:
    return re.sub(r"\s+([.,!?;:])", r"\1", " ".join(text.split()))


def without_emojis(text: str, keep: frozenset[str] = frozenset()) -> str:
    """The text without emojis, except those in `keep`, and without arrows."""
    kept = _EMOJI.sub(lambda m: m.group() if _plain(m.group()) in keep else "", text)
    return _tidy(_ARROWS.sub("", kept))


def remove_emojis(text: str, drop: Collection[str]) -> str:
    """The text without these emojis (each as `emojis` gives it); nothing else changes."""
    if not drop:
        return text
    return _tidy(_EMOJI.sub(lambda m: "" if _plain(m.group()) in drop else m.group(), text))


def filter_emojis(text: str, keep: Callable[[str], bool]) -> tuple[str, list[str]]:
    """The text without the emojis for which `keep` says no, asked in reading order, and the
    emojis taken out. Text from which nothing is taken is returned unchanged."""
    dropped: list[str] = []

    def one(match: re.Match[str]) -> str:
        found = _plain(match.group())
        if keep(found):
            return match.group()
        dropped.append(found)
        return ""

    new = _EMOJI.sub(one, text)
    return (_tidy(new) if dropped else text), dropped


def for_checking(text: str) -> str:
    """The text that verification compares with the sources: without emojis, which are
    decoration and never a claim (D-044). Text without an emoji is returned unchanged."""
    if not _EMOJI.search(text):
        return text
    return _tidy(_EMOJI.sub("", text))


# Wording that marks text as machine-made, and says nothing.
_STOCK = re.compile(
    r"\b(?:in today's (?:fast-paced|digital|ever-changing) \w+|game[- ]changer|delv(?:e|ing) "
    r"(?:into|deeper)|(?:a|stands as a) testament to|unlock(?:s|ing)? the (?:power|potential)|"
    r"harness(?:es|ing)? the power|navigat(?:e|ing) the (?:complexities|landscape)|"
    r"ever-evolving|rich tapestry|embark(?:ed|ing)? on (?:a|this|my|our) journey|"
    r"in the realm of|plays? a pivotal role|cutting-edge|revolutioni[sz]e[sd]?|"
    r"at the end of the day|it'?s not just about|eager (?:learners|minds)|"
    r"makes? all the difference|turn(?:ed|s|ing)? (?:a|the|this) (?:problem|challenge|setback) "
    r"into|spark(?:s|ing)? curiosity|"
    r"foster(?:s|ing)? a (?:supportive|positive|welcoming)|supportive environment|"
    r"(?:a|this) (?:powerful|valuable) (?:reminder|lesson)|the (?:real|true) magic)\b",
    re.IGNORECASE,
)


def stock_phrase(text: str) -> str | None:
    found = _STOCK.search(text)
    return found.group() if found else None


# --- the length the author asked for (D-041, Step 15b)


class Length(NamedTuple):
    """The length an objective asks for. A bound that is left out doesn't apply."""

    min_sentences: int | None = None
    max_sentences: int | None = None
    min_words: int | None = None
    max_words: int | None = None
    min_paragraphs: int | None = None
    max_paragraphs: int | None = None


_COUNT_WORDS = [w for w in [*_SMALL, *_TENS] if w not in ("zero", "twice", "thrice")]
_NUM = rf"(\d{{1,4}}|\d{{1,3}},\d{{3}}|{'|'.join(_COUNT_WORDS)})"
_UNIT = r"(sentences?|paragraphs?|words?)"
_TO = r"\s*(-|–|—|to|or|and)\s*"
_LIMITS = {"sentence": 20, "paragraph": 20, "word": 5_000}
# Each pattern gives (kind, first, second, unit). An approximate count ("in about 100 words") and
# a count without a word that asks for it ("end with one sentence that…") are not limits.
_LENGTHS = [
    (  # "under 100 words", "at most 4 sentences", "no more than two paragraphs"
        "max",
        re.compile(
            r"\b(under|below|fewer than|less than|at most|no more than|not more than|up to|"
            r"maximum of|max|within|keep it to|keep it under)\s+(?:just\s+|only\s+)?"
            rf"{_NUM}\s+(?:short\s+)?{_UNIT}\b",
            re.IGNORECASE,
        ),
    ),
    (  # "at least two sentences", "more than 300 words"
        "min",
        re.compile(
            r"\b(at least|minimum of|no fewer than|no less than|not less than|more than)\s+"
            rf"{_NUM}\s+(?:short\s+|long\s+)?{_UNIT}\b",
            re.IGNORECASE,
        ),
    ),
    (  # "100 words or fewer", "300 words or more"
        "suffix",
        re.compile(rf"\b{_NUM}\s+{_UNIT}\s+or\s+(fewer|less|under|more|longer)\b", re.IGNORECASE),
    ),
    (  # "between 3 and 5 sentences", "3-5 sentences" (any dash), "two to four sentences"
        "range",
        re.compile(
            rf"\b(?:between\s+)?{_NUM}{_TO}{_NUM}\s+(?:short\s+|long\s+)?{_UNIT}\b", re.IGNORECASE
        ),
    ),
    (  # "write two sentences", "in four paragraphs", "Two sentences about…"
        "count",
        re.compile(
            r"(?:\b(?:write|in|into|of|use|using|just|only|exactly|be)\s+|(?:^|[.!?:]\s+))"
            rf"(?:just\s+|only\s+|exactly\s+)?{_NUM}\s+(?:short\s+|long\s+)?{_UNIT}\b",
            re.IGNORECASE,
        ),
    ),
    (  # "a two-sentence post", "a 2-3 paragraph summary"
        "hyphen",
        re.compile(
            rf"\b{_NUM}(?:{_TO}{_NUM})?[- ](sentence|paragraph)s?\s+"
            r"(?:post|caption|summary|update|text|piece|message|bio|description|intro)\b",
            re.IGNORECASE,
        ),
    ),
]
_ONE_OR_TWO = re.compile(r"\ba (sentence|paragraph) or two\b", re.IGNORECASE)


def _count(word: str) -> int:
    word = word.lower().replace(",", "")
    return int(word) if word.isdigit() else _SMALL.get(word, _TENS.get(word, 0))


def requested_length(objective: str) -> Length:
    """The sentences, words and paragraphs an objective asks for, as minimum and maximum.

    "Write one or two sentences" gives at most 2 sentences; "two to four sentences" 2 to 4;
    "under 100 words" at most 99; "at least 300 words" at least 300. A single count of words
    ("in 100 words") is a target, not a limit. Conflicting bounds for one unit cancel each other.
    """
    found: dict[str, tuple[list[int], list[int]]] = {u: ([], []) for u in _LIMITS}

    def add(unit: str, low: int | None, high: int | None) -> None:
        unit = unit.lower().rstrip("s")
        if any(n is not None and not 0 < n <= _LIMITS[unit] for n in (low, high)):
            return
        if low is not None:
            found[unit][0].append(low)
        if high is not None:
            found[unit][1].append(high)

    for match in _ONE_OR_TWO.finditer(objective):
        add(match.group(1), None, 2)
    taken: list[tuple[int, int]] = []
    for kind, pattern in _LENGTHS:
        for match in pattern.finditer(objective):
            if any(a < match.end() and match.start() < b for a, b in taken):
                continue
            taken.append(match.span())
            groups = match.groups()
            if kind == "max":
                n = _count(groups[1])
                strict = groups[0].lower() in (
                    "under",
                    "below",
                    "fewer than",
                    "less than",
                    "keep it under",
                )
                add(groups[2], None, n - 1 if strict else n)
            elif kind == "min":
                n = _count(groups[1])
                add(groups[2], n + 1 if groups[0].lower() == "more than" else n, None)
            elif kind == "suffix":
                n, more = _count(groups[0]), groups[2].lower() in ("more", "longer")
                add(groups[1], n if more else None, None if more else n)
            elif kind == "range":
                low, high = _count(groups[0]), _count(groups[2])
                if low <= 1 or groups[1].lower() == "or":  # "two or three": about, at most 3
                    add(groups[3], None, high)
                elif low < high:
                    add(groups[3], low, high)
            elif kind == "count":
                n, unit = _count(groups[0]), groups[1]
                if not unit.lower().startswith("word"):
                    add(unit, n if n > 1 else None, n)
            else:  # hyphen
                low, high = _count(groups[0]), _count(groups[2]) if groups[2] else None
                if high is None:
                    add(groups[3], low if low > 1 else None, low)
                elif low < high:
                    add(groups[3], low if low > 1 and groups[1].lower() != "or" else None, high)
    bounds: dict[str, int | None] = {}
    for unit, (lows, highs) in found.items():
        low, high = max(lows, default=None), min(highs, default=None)
        if low is not None and high is not None and low > high:
            low = high = None  # the objective contradicts itself: no limit is safer than a guess
        bounds[f"min_{unit}s"], bounds[f"max_{unit}s"] = low, high
    return Length(**bounds)


def requested_sentences(objective: str) -> int | None:
    """The most sentences the author asked for, or None."""
    return requested_length(objective).max_sentences


# --- times of day (Step 16): "nine", "9:00" and "9 am" can be the same time

_HOURS = "one two three four five six seven eight nine ten eleven twelve".split()
_H = rf"(\d{{1,2}}|{'|'.join(_HOURS)})"
_DAY_PART = r"(?:\s+(in the morning|in the afternoon|in the evening|at night))?"
_TIMES = [
    re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s?m\b\.?", re.IGNORECASE),  # 9 am, 9:00 PM
    re.compile(r"\b(\d{1,2}):(\d{2})\b()"),  # 9:00, 21:30
    re.compile(rf"\b{_H}\s+o'?clock(){_DAY_PART}", re.IGNORECASE),  # nine o'clock in the morning
    re.compile(rf"\b{_H}()\s+(in the morning|in the afternoon|in the evening|at night)", re.I),
    re.compile(  # "started at nine on Saturday", "until 5."
        rf"\b(?:at|from|until|till|by|before|after)\s+{_H}(){_DAY_PART}"
        r"(?=\s*(?:[.,;:!?)]|$)|\s+(?:on|and|sharp|that|when|every|each|to|until|till)\b)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(noon|midday|midnight)\b()()", re.IGNORECASE),
]


class TimeOfDay(NamedTuple):
    hour: int  # 1 to 12
    minute: int
    period: str | None  # "am", "pm", or None when the text doesn't say
    text: str
    start: int
    end: int


def _time(hour: str, minute: str, period: str, match: re.Match[str]) -> TimeOfDay | None:
    word = hour.lower()
    if word in ("noon", "midday"):
        return TimeOfDay(12, 0, "pm", match.group(), *match.span())
    if word == "midnight":
        return TimeOfDay(12, 0, "am", match.group(), *match.span())
    h = int(word) if word.isdigit() else _HOURS.index(word) + 1
    m = int(minute) if minute else 0
    p = period.lower() if period else None
    p = {"a": "am", "p": "pm", "in the morning": "am"}.get(p, "pm" if p else None)
    if h > 23 or m > 59 or (p and not 1 <= h <= 12):
        return None
    if h > 12:
        h, p = h - 12, "pm"
    elif h == 0:
        h, p = 12, "am"
    return TimeOfDay(h, m, p, match.group(), *match.span())


def times_of_day(text: str) -> list[TimeOfDay]:
    """Recognised times of day, in order. Anything else with a number is no time."""
    found: list[TimeOfDay] = []
    for i, pattern in enumerate(_TIMES):
        for match in pattern.finditer(text):
            if any(t.start < match.end() and match.start() < t.end for t in found):
                continue
            g = match.groups()
            if i == 0:
                t = _time(g[0], g[1] or "", g[2], match)
            elif i == 1:
                t = _time(g[0], g[1], "", match)
            elif i == 5:
                t = _time(g[0], "", "", match)
            else:
                t = _time(g[0], "", g[2] or "", match)
            if t:
                found.append(t)
    return sorted(found, key=lambda t: t.start)


def same_time(one: TimeOfDay, other: TimeOfDay) -> bool:
    """The same time of day, written another way. "nine" and "9 pm" aren't: one says less."""
    return (one.hour, one.minute, one.period) == (other.hour, other.minute, other.period)


def without_times(text: str) -> str:
    """The text with its times of day left out, so that their numbers aren't counted as figures."""
    for t in reversed(times_of_day(text)):
        text = text[: t.start] + " " + text[t.end :]
    return text


# --- names (Step 16): "Calum" in a transcript may be "Callum" in the notes

NAME_RATIO = 0.85
MAX_NAME_HINTS = 50
_CAPITALISED = re.compile(r"\b[A-ZÀ-Þ][a-zß-ÿ]+(?:[-'][A-ZÀ-Þ]?[a-zß-ÿ]+)*\b")


def same_name(one: str, other: str) -> bool:
    """Two spellings of one proper noun: both capitalised words with the same first letter, and a
    difflib ratio of at least 0.85. Only for names; figures and ordinary words never match."""
    if not (_CAPITALISED.fullmatch(one) and _CAPITALISED.fullmatch(other)):
        return False
    if one == other:
        return True
    if one[0] != other[0] or one in _NO_NAME or other in _NO_NAME:
        return False
    return SequenceMatcher(None, one.lower(), other.lower()).ratio() >= NAME_RATIO


def has_name(name: str, text: str) -> bool:
    """True if a text has a name, also spelled a little differently ("Calum" for "Callum")."""
    if normalise(name) in normalise(text):
        return True
    words = name.split()
    candidates = _CAPITALISED.findall(text)
    return any(
        all(same_name(w, c) for w, c in zip(words, candidates[i : i + len(words)], strict=True))
        for i in range(len(candidates) - len(words) + 1)
    )


def name_hints(texts: Iterable[str]) -> list[str]:
    """Up to 50 capitalised names from texts, for the speech model's prompt. Words that start a
    sentence, months, days and small words are left out."""
    found: dict[str, None] = {}
    for text in texts:
        for match in _NAME.finditer(text):
            name = match.group()
            if _SENTENCE_START.search(text, 0, match.start()) or name in _NO_NAME:
                continue  # a capital that may only start a sentence says nothing
            if name not in _MONTHS:
                found.setdefault(name, None)
    return list(found)[:MAX_NAME_HINTS]


_SENTENCE_START = re.compile(r"(?:^|[.!?:;\n]\s*|[.!?]['\"”’)]\s*)\Z")


# "About", "over" and the like only limit a figure: "about 40 people", not "questions about it".
_QUALIFIER = re.compile(
    r"\b(?:may|might|perhaps|possibl[ey]|probabl[ey]|likely|unlikely|roughly|nearly|almost|"
    r"approximately|estimated|only|at least|at most|unless|if|not|no|never|none|several|some|"
    r"a few|many|most|all|seem\w*|appear\w*)\b|n't\b"
    rf"|\b(?:about|around|over|under|up to)(?=\s+(?:\d|(?:{_WORD})\b))",
    re.IGNORECASE,
)


def qualifiers(text: str) -> set[str]:
    """Words that limit or hedge a claim, such as "about" 40, "most" or "not", in lower case."""
    return {m.group().lower().replace("n't", "not") for m in _QUALIFIER.finditer(text)}
