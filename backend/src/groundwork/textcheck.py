"""Plain text checks that need no model."""

import re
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

_DROPPED_SUBJECT = re.compile(
    r"\s*(?:(?:just|recently|finally|never|still|once)\s+)?(?:\w+ed|spent|built|went|got|made|took|"
    r"ran|led|quit|left|had|was|saw|met|lost|won|grew|wrote|taught|thought|felt|found|gave|became|"
    r"began|bought|sold|kept|came|knew|told|heard|been)\b",
    re.IGNORECASE,
)


def normalise(text: str) -> str:
    """Lower case, plain quotes and single spaces, so that copied text can be compared."""
    for fancy, plain in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(fancy, plain)
    return " ".join(text.lower().split())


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
        while i < len(tokens) and tokens[i].lower() in _SMALL | _TENS | _SCALES:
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


def _starts_number(token: str) -> bool:
    return token[0].isdigit() or token.lower() in _SMALL or token.lower() in _TENS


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
_ANY_DOUBT = re.compile(
    r"(?-i:\bmay\b|^May\b)|\b(?:might|perhaps|possibl[ey]|probabl[ey]|likely|hop(?:e|es|ing)|expect\w*|aim\w*|"
    r"plan\w*|consider\w*|think\w*|would|want\w*|depend\w*|could|can|should|if|unless|"
    r"intend\w*|potential\w*|not|no|undecided|uncertain|unclear|\w+n't)\b",
    re.IGNORECASE,
)


# "Nobody may enter" is a rule, not a doubt.
_RULE = re.compile(r"\b(?:nobody|no one|no \w+)\b[^.;]*?\bmay\b", re.IGNORECASE)


def lost_doubt(sentence: str, quotes: list[str]) -> str | None:
    """The word of doubt, such as "may", that every quote has while the sentence shows none."""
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
_ALWAYS = re.compile(
    r"\b(?:all|every|everyone|everybody|everything|always|never|nobody|no one|none|nothing)\b",
    re.IGNORECASE,
)
_EXCEPTION = re.compile(
    r"\b(?:only (?:for|if|when|on|in|at|with|after|before|during)|except|unless|apart from|"
    r"other than)\b",
    re.IGNORECASE,
)
_ALWAYS_TOO = re.compile(
    _ALWAYS.pattern + r"|\b(?:each|no|not|only|any|whole|entire|both|\w+n't|\w+est|most)\b",
    re.IGNORECASE,
)
_MOST = re.compile(r"\b(?:most (?!of all)(?:of|\w{3,}s|people)|majority|mostly)\b", re.IGNORECASE)
_MOST_TOO = re.compile(
    r"\b(?:most\w*|mainly|majority|minority|few|hardly|rarely|seldom|all|every\w*|nobody|none|half|"
    r"thirds?|quarters?|usually)\b|%|per ?cent|\d",
    re.IGNORECASE,
)
_CAUSE = re.compile(
    r"\b(?:because|thanks to|due to|owing to|caus(?:e[sd]?|ing)|leads? to|led to|"
    r"results? (?:in|of|from)|resulted|that's why|which is why|makes?|made|helps?|helped)\b",
    re.IGNORECASE,
)
_CAUSE_TOO = re.compile(
    _CAUSE.pattern + r"|\b(?:so|since|as|after|therefore|reason|why|for|from|through|to|"
    r"affect\w*|effects?|suffer\w*)\b",
    re.IGNORECASE,
)


def lost_limit(sentence: str, evidence: list[str]) -> str | None:
    """Words that limit the evidence, such as "if" or "I have no figures", without any in the
    sentence. This is only a reason to look again: the limit may be about something else."""
    if _ANY_DOUBT.search(sentence) or re.search(r"\b(?:nobody|no one)\b", sentence, re.I):
        return None
    found = (_LIMIT.search(normalise(text)) for text in evidence)
    return next((f.group() for f in found if f), None)


def lost_exception(sentence: str, evidence: list[str]) -> str | None:
    """The exception, such as "only for friends", that a sentence with "never" or "all" drops."""
    if (
        not _ALWAYS.search(sentence)
        or re.search(r"\bonly\b", sentence)
        or _EXCEPTION.search(sentence)
    ):
        return None
    found = [_EXCEPTION.search(normalise(text)) for text in evidence]
    return found[0].group() if found and all(found) else None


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

    def content(text: str) -> set[str]:
        return {_stem(t) for t in _TOKEN.findall(text) if _counts(t)} | numbers(text)

    return bool(content(sentence) & content(claim) - content(others))


def denies_proof(text: str) -> bool:
    """True if a passage says that something isn't shown, which isn't the same as the opposite."""
    return takes_back(text) or bool(_NO_PROOF.search(normalise(text)))


def reports_doubt(sentence: str) -> bool:
    """True if a sentence itself says that something isn't established."""
    return bool(_SAYS_SO.search(normalise(sentence)))


def stronger_words(sentence: str, evidence: list[str]) -> bool:
    """True if the sentence says "all", "never" or "because" and nothing like it is in the
    evidence."""
    text = " ".join(evidence)
    return any(
        strong.search(sentence) and not similar.search(text)
        for strong, similar in (
            (_ALWAYS, _ALWAYS_TOO),
            (_MOST, _MOST_TOO),
            (_CAUSE, _CAUSE_TOO),
        )
    )


def quotations(text: str) -> list[str]:
    """Quoted passages of at least three words. Shorter ones are usually just emphasis."""
    found = re.findall(r'"([^"]+)"', normalise(text))
    return [q.strip(" .,!?") for q in found if len(q.split()) >= 3]


def is_first_person(text: str) -> bool:
    if re.search(r"\bI\b", text):
        return True
    return any(word != "US" for word in _FIRST_PERSON.findall(text))


def drops_subject(text: str) -> bool:
    """True for "Spent ten years in sales", which says "I" without the word."""
    return bool(_DROPPED_SUBJECT.match(text))
