"""Hashtags as key phrases of the run's sources, chosen by code (D-047).

KeyBERT-style: candidate phrases are runs of up to three content words taken from the passages;
each is scored by the embedding model's similarity to the draft, and maximal marginal relevance
keeps the chosen ones apart. A single word counts only if the sources write it as a name
("Python", "GenAI"), never a common word ("department") or a short abbreviation ("PDF"). Tags
are written in CamelCase. Hashtags state nothing, so none can bring in a fact: every word of a
tag is a word of the sources.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence

from groundwork import embed
from groundwork import lexicon as lx
from groundwork.embed import Embedder
from groundwork.textcheck import people

MAX_WORDS = 3
FREQUENT = 0.03  # added to the similarity per doubling of a phrase's count in the sources
DIVERSITY = 0.5  # maximal marginal relevance: 1 is relevance only, 0 is difference only
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'-]*[A-Za-z]|[A-Za-z]")
_BREAK = re.compile(r"[.,;:!?()\[\]\"“”‘’…—–/]|\s-\s|\n")


def _prose(texts: Sequence[str]) -> list[str]:
    """Sentences written as prose: most of their words in lower case, so a capital means a name.
    Titles, headings and poster lines are left out."""
    found = []
    for text in texts:
        for line in re.split(r"(?<=[.!?])\s+|\n", text):
            words = _TOKEN.findall(line)
            if len(words) >= 4 and sum(w[:1].islower() for w in words) * 2 > len(words):
                found.append(line)
    return found


def _named(phrase: str, prose: Sequence[str], texts: Sequence[str] = ()) -> bool:
    """A phrase the sources write as a name: one word with a capital inside ("GenAI"), or every
    word capitalised in the middle of a prose sentence ("Python", "Computer Department"), and
    not only as part of a longer name; no abbreviation of three letters or fewer alone."""
    words = phrase.split()
    if len(words) == 1 and phrase.isupper() and len(phrase) <= 3:
        return False
    if len(words) == 1 and re.search(r"[a-z][A-Z]", phrase):
        return True
    if not all(w[:1].isupper() for w in words):
        return False
    # After a word in lower case or a figure, and not followed by another capitalised word.
    mid = re.compile(rf"(?:^|\s)[a-z\d][\w'-]*[,;:]?\s+{re.escape(phrase)}\b(?!\s+[A-Z])")
    if not any(mid.search(line) for line in prose):
        return False
    # Never written right before another capitalised word: "Aman" of "Aman Mehta".
    after = re.compile(rf"\b{re.escape(phrase)}\s+[A-Z][a-z]")
    if any(after.search(t) for t in texts):
        return False
    word = phrase
    # And mostly written with its capital: "students" is no name for one "Students".
    lower = sum(len(re.findall(rf"\b{re.escape(word.lower())}\b", line)) for line in prose)
    upper = sum(len(re.findall(rf"\b{re.escape(word)}\b", line)) for line in prose)
    return upper > lower


def _generic(word: str) -> bool:
    plain = re.sub(r"'s$", "", word.lower())
    return plain in lx.CALENDAR or plain in lx.ORDER or plain in lx.SHELL_NOUNS


def _verb_like(word: str) -> bool:
    """Past forms and adverbs head no phrase worth a hashtag ("lasted", "quickly")."""
    plain = word.lower()
    return "-" not in plain and (plain.endswith("ed") or plain.endswith("ly")) and len(plain) > 4


def candidates(texts: Sequence[str]) -> Counter[str]:
    """Phrases of one to three content words with their counts, whatever their case, each in
    its most frequent written form ("retrieval-augmented generation", not the form that
    starts a sentence)."""
    written = _written(texts)
    counts: Counter[str] = Counter()
    for phrase, n in written.items():
        counts[phrase.lower()] += n
    forms: dict[str, str] = {}
    for phrase, _ in sorted(written.items(), key=lambda item: -item[1]):
        forms.setdefault(phrase.lower(), phrase)
    return Counter({forms[key]: n for key, n in counts.items()})


def _written(texts: Sequence[str]) -> Counter[str]:
    found: Counter[str] = Counter()
    for text in texts:
        for piece in _BREAK.split(text):
            run: list[str] = []
            for word in [*_TOKEN.findall(piece), ""]:
                if (
                    word
                    and word.lower() not in lx.FUNCTION_WORDS
                    and not lx.is_adverb(word)
                    and not _verb_like(word)
                    and not _generic(word)
                ):
                    run.append(word)
                    continue
                for size in range(1, MAX_WORDS + 1):
                    for start in range(len(run) - size + 1):
                        found[" ".join(run[start : start + size])] += 1
                run = []
    return found


def _usable(phrase: str, count: int, prose: Sequence[str], texts: Sequence[str]) -> bool:
    """A name of one word found at least twice; or two or three words, one of them four letters
    or longer, without a short abbreviation, either written as a name or found at least twice."""
    words = phrase.split()
    if len(words) == 1:  # a name the sources come back to, not one mentioned in passing
        return count >= 2 and _named(phrase, prose, texts)
    if not any(len(w) >= 4 for w in words) or any(w.isupper() and len(w) <= 3 for w in words):
        return False
    return count >= 2 or _named(phrase, prose, texts)


def _words(phrase: str) -> set[str]:
    return {w.lower() for w in re.split(r"[\s'-]+", phrase) if w}


def camel(phrase: str) -> str:
    """ "retrieval-augmented generation" -> "RetrievalAugmentedGeneration"; "GenAI" stays."""
    parts = re.split(r"[\s'-]+", phrase)
    return "".join(p if re.search(r"[A-Z]", p[1:]) else p[:1].upper() + p[1:] for p in parts if p)


def hashtags(
    texts: Sequence[str], draft: str, count: int, embedder: Embedder | None = None
) -> list[str]:
    """Up to `count` hashtags for the draft from the sources' phrases, best first."""
    if count <= 0 or not draft.strip():
        return []
    found = candidates(texts)
    prose = _prose(texts)
    # A person's name is never a hashtag: tagging people isn't the author's to decide (v1).
    persons = people(texts)
    usable = {
        p: n for p, n in found.items() if _usable(p, n, prose, texts) and not _words(p) & persons
    }
    seen: dict[str, str] = {}
    for phrase, n in usable.items():
        # A part of a longer phrase that the sources use nearly as often gives way to it.
        inside = re.compile(rf"(?:^|\s){re.escape(phrase)}(?:\s|$)")
        if any(len(o) > len(phrase) and inside.search(o) and 2 * m >= n for o, m in usable.items()):
            continue
        seen.setdefault(camel(phrase).lower(), phrase)
    phrases = list(seen.values())
    if not phrases:
        return []
    embedder = embedder or embed.shared()
    relevance = embedder.similarities(phrases, [draft])
    between = embedder.similarities(phrases, phrases)
    # Relevance to the draft, and a little for a phrase the sources use often.
    score = {
        i: relevance[i][0] + FREQUENT * math.log2(found[phrases[i]]) for i in range(len(phrases))
    }
    chosen: list[int] = []
    while score and len(chosen) < count:

        def mmr(i: int) -> tuple[float, int, int]:
            closest = max((between[i][j] for j in chosen), default=0.0)
            value = DIVERSITY * score[i] - (1 - DIVERSITY) * closest
            return value, found[phrases[i]], -i

        best = max(score, key=mmr)
        chosen.append(best)
        del score[best]
        # A phrase inside a chosen one, or containing it, adds nothing.
        for i in list(score):
            a, b = phrases[i].lower(), phrases[best].lower()
            if a in b or b in a:
                del score[i]
    return [f"#{camel(phrases[i])}" for i in chosen]
