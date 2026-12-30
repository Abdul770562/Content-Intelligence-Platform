"""Word-level alignment of a sentence with the passages behind it (D-046).

The checking model reads a sentence as a whole and accepts small additions: "switched to phone
hotspots immediately", "proved far more effective" for "I think … worked much better". This
module compares the sentence with its passages word by word, in code, after the model has
answered. It can only add a flag, never remove one.

The passages are cut into clauses. Each content word of the sentence (not a function word,
number or stance marker; see `lexicon`) must align with a word of a clause, or with a two-word
phrase of one: the same lemma, or, through the embedding model, a cosine similarity of at least
`THRESHOLD`. Then three findings, most serious first:

- **certainty** (warning): the sentence is more certain than its passages. A hedge ("I think",
  "may", "probably") of a clause the sentence draws on is gone; or the sentence adds a booster
  ("proved", "prevents"), or a stronger intensifier, quantifier or frequency word than its
  passages have.
- **linked** (warning): a connective of cause, purpose or concession ("because", "to ensure",
  "even when", "to" before a verb) joins two parts that different passages ground, and no single
  passage grounds both.
- **added_words** (review): content words that align with nothing in the passages.

Questions and hashtag lines are not aligned. Numbers are left to the number check, quotations
to the quotation check.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from groundwork import lexicon as lx
from groundwork.embed import Embedder

# Chosen on the development set (D-046), the one threshold of this module: a content word aligns
# with a clause word or two-word phrase whose cosine similarity reaches it. 0.62 is the highest
# value at which the development replay keeps its false flags (10/75); 0.63 gives 12/75.
THRESHOLD = 0.62
# A sentence whose content words mostly match its passages only by meaning, none by form, is the
# writer's own wording of them: "this matters because it teaches students to verify facts" for
# "why it reduces made-up answers" (rerun of R7, D-049). Word similarity can't tell such
# sentences apart: single words of unrelated texts score 0.6 to 0.7 against each other.
OWN_WORDS = 1 / 3  # the least share of content words found by form
OWN_WORDS_MIN = 5  # content words a sentence needs before the share counts
NUMBER_WORDS = frozenset(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty "
    "ninety hundred thousand million billion twice thrice half dozen first second third".split()
)
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’]*(?:-[A-Za-z0-9][A-Za-z0-9'’]*)*|\d[\d,.:]*")
_CLAUSE = re.compile(
    r";|:\s|,\s+(?=(?:and|but|so|while|whereas|although|though|because|if|which)\b)|\bbut\b"
)
_MODALS = frozenset("may might could would should can plan plans planned planning hope".split())
# Two-word phrases with these say little of their own: "a second", "I plan", "approves it".
_NO_PHRASE = lx.DETERMINERS | lx.PRONOUNS


@dataclass
class Token:
    text: str  # as written, lower case
    start: int
    content: bool


@dataclass
class Finding:
    cause: str  # the most serious: certainty, linked or added_words
    reason: str
    added: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)  # every finding, most serious first


def tokens(text: str) -> list[Token]:
    found: list[Token] = []
    previous = ""
    for match in _TOKEN.finditer(text):
        word = match.group().lower().replace("’", "'")
        found.append(Token(word, match.start(), _is_content(word, previous)))
        previous = word
    return found


def _is_content(word: str, previous: str) -> bool:
    if word[0].isdigit() or word in lx.FUNCTION_WORDS or word in lx.STANCE:
        return False
    if word in NUMBER_WORDS or word in lx.CONTRACTIONS or len(word) < 2 or word.endswith("n't"):
        return False
    if "'" in word and word.split("'")[0] in lx.FUNCTION_WORDS:  # "i'm", "it's", "we've"
        return False
    if word in lx.SHELL_NOUNS and previous in lx.DETERMINERS:
        return False
    return lx.lemma(word) not in _MODALS


def _parts(word: str) -> list[str]:
    """A hyphenated word's parts that are content: "three-hour" gives ["hour"]."""
    pieces = [p for p in word.split("-") if p and p not in NUMBER_WORDS and not p[0].isdigit()]
    return [p for p in pieces if p not in lx.FUNCTION_WORDS and len(p) > 1]


def clauses(passages: Sequence[str]) -> tuple[list[str], list[int]]:
    """The clauses of the passages, and the passage each one comes from."""
    found, owner = [], []
    for index, passage in enumerate(passages):
        for clause in _CLAUSE.split(passage):
            if clause.strip():
                found.append(clause)
                owner.append(index)
    return found, owner


class Vocabulary:
    """The words and two-word phrases of some texts, and which text has each."""

    def __init__(self, texts: Sequence[str]):
        self.lemmas: list[set[str]] = []
        phrases: dict[str, set[int]] = {}
        for index, text in enumerate(texts):
            toks = [t.text for t in tokens(text)]
            lemmas = set()
            for word in toks:
                lemmas |= lx.forms(word) | {word.replace("-", "")}
                for part in _parts(word):
                    lemmas |= lx.forms(part)
            self.lemmas.append(lemmas)
            for word in toks:
                if word not in lx.FUNCTION_WORDS and not word[0].isdigit():
                    phrases.setdefault(word, set()).add(index)
            for a, b in pairwise(toks):
                if not ({a, b} & _NO_PHRASE or a[0].isdigit() or b[0].isdigit()) and not (
                    a in lx.FUNCTION_WORDS and b in lx.FUNCTION_WORDS
                ):
                    phrases.setdefault(f"{a} {b}", set()).add(index)
        self.phrases = phrases
        self.adverbs = [p for p in phrases if " " not in p and lx.is_adverb(p)]

    def lexical(self, word: str) -> set[int]:
        """The texts that have the word itself, or one of its forms."""
        wanted = lx.forms(word) | {word.replace("-", "")}
        found = {i for i, lemmas in enumerate(self.lemmas) if wanted & lemmas}
        parts = _parts(word)
        if not found and len(parts) > 1:
            each = [{i for i, ls in enumerate(self.lemmas) if lx.forms(p) & ls} for p in parts]
            if all(each):
                found = set.union(*each)
        if not found and len(parts) == 1 and parts[0] != word:  # "three-hour": "hour"
            found = {i for i, ls in enumerate(self.lemmas) if lx.forms(parts[0]) & ls}
        stem = lx.lemma(word)
        if not found and len(stem) >= 6:  # "organised" and "organisation"
            found = {
                i
                for i, lemmas in enumerate(self.lemmas)
                if any(len(o) >= 6 and (o.startswith(stem) or stem.startswith(o)) for o in lemmas)
            }
        return found


def align(
    sentence: str,
    texts: Sequence[str],
    embedder: Embedder,
    threshold: float = THRESHOLD,
    context: Sequence[str] = (),
) -> tuple[list[Token], dict[int, set[int]], list[str]]:
    """The sentence's tokens, the texts each content token aligns with (by token index), and
    the content words that align with none.

    `context`: the rest of the passages' sources. A word found there as it is, such as the
    subject that an earlier passage names, isn't added; it grounds nothing, though."""
    toks = tokens(sentence)
    vocabulary = Vocabulary(texts)
    around = Vocabulary([" ".join(context)]) if context else None
    grounded: dict[int, set[int]] = {}
    waiting: list[int] = []
    for i, token in enumerate(toks):
        if not token.content:
            continue
        if found := vocabulary.lexical(token.text):
            grounded[i] = found
        elif around is not None and around.lexical(token.text):
            grounded[i] = set()
        elif _parts(token.text) or "-" not in token.text:
            waiting.append(i)
    # An adverb is compared only with the passages' adverbs: "quickly" is near "minutes" but
    # says something no time span says.
    adverbs = [i for i in waiting if lx.is_adverb(toks[i].text)]
    if adverbs and vocabulary.adverbs:
        scores = embedder.similarities([toks[i].text for i in adverbs], vocabulary.adverbs)
        for i, row in zip(adverbs, scores, strict=True):
            for k, score in enumerate(row):
                if score >= threshold:
                    grounded.setdefault(i, set()).update(vocabulary.phrases[vocabulary.adverbs[k]])
    others = [i for i in waiting if i not in adverbs]
    if others and vocabulary.phrases:
        candidates = list(vocabulary.phrases)
        asked: list[str] = []
        owners: list[int] = []
        for i in others:
            asked.append(toks[i].text)
            owners.append(i)
            # With a particle or preposition beside it: "showed up", "went down". A content
            # neighbour would lend the word its own match.
            for j in (i - 1, i + 1):
                if 0 <= j < len(toks) and toks[j].text in lx.PREPOSITIONS:
                    asked.append(f"{toks[min(i, j)].text} {toks[max(i, j)].text}")
                    owners.append(i)
        scores = embedder.similarities(asked, candidates)
        for owner, row in zip(owners, scores, strict=True):
            for k, score in enumerate(row):
                if score >= threshold:
                    grounded.setdefault(owner, set()).update(vocabulary.phrases[candidates[k]])
    added = [toks[i].text for i in waiting if not grounded.get(i)]
    return toks, grounded, list(dict.fromkeys(added))


def _hedges(text: str) -> set[str]:
    """Hedges of a text; "May" as a month is not one."""
    found = lx.hedges_in(text)
    if "may" in found and not re.search(r"(?-i:\bmay\b)", text):
        found.discard("may")
    return found


def _drawn_on(toks: list[Token], grounded: dict[int, set[int]], texts: list[str]) -> list[str]:
    """The clauses the sentence draws on: two of its content words or more, or all of a short
    clause's content words."""
    hits: dict[int, int] = {}
    for found in grounded.values():
        for c in found:
            hits[c] = hits.get(c, 0) + 1
    kept = []
    for c, n in hits.items():
        words = [t for t in tokens(texts[c]) if t.content]
        if n >= 2 or (words and n >= len(words)):
            kept.append(texts[c])
    return kept


def _hedged(text: str) -> bool:
    plain = text.lower().rstrip(" !.?")
    return bool(_hedges(text) or {w for w in lx.words(plain) if lx.lemma(w) in _MODALS})


def _lost_hedge(sentence: str, drawn: list[str]) -> str | None:
    if not _hedged(sentence):
        for clause in drawn:
            if lost := sorted(_hedges(clause)):
                return f'The source is less certain: it says "{lost[0]}".'
    return None


def _certainty(sentence: str, drawn: list[str], evidence: str, linked: str) -> str | None:
    """Why the sentence is more certain than its passages, or None."""
    if reason := _lost_hedge(sentence, drawn):
        return reason
    boosters = lx.boosters_in(sentence) - lx.boosters_in(evidence)
    boosters -= set(lx.words(linked))  # "to ensure" is a link, reported as one
    if boosters:
        return f'The sentence says "{sorted(boosters)[0]}", which the source doesn\'t.'
    for name, scale in lx.SCALES.items():
        mine, word = lx.strongest(sentence, scale)
        theirs, given = lx.strongest(" ".join(drawn) or evidence, scale)
        if not mine or mine <= theirs:
            continue
        if (
            name == "frequency"
            or theirs
            or mine == max(scale.values())
            or (name == "intensifier" and mine >= 3)
        ):
            said = f'"{given}"' if given else "nothing of the kind"
            return f'The sentence says "{word}" where the source says {said}.'
    return None


def _linked(
    sentence: str,
    toks: list[Token],
    grounded: dict[int, set[int]],
    owner: list[int],
    passages: Sequence[str],
) -> tuple[str, str] | None:
    """A connective that joins parts that only different passages ground: (phrase, reason)."""
    splits = list(lx.relations_in(sentence))
    for i, token in enumerate(toks[:-1]):
        after = toks[i + 1]
        if i and toks[i - 1].text in lx.CATENATIVES:
            continue
        # A verb's base form follows a purpose "to": "to split", not "to questions".
        base = lx.lemma(after.text) == after.text.rstrip("e")
        purpose = token.text == lx.PURPOSE_TO and after.content and base
        if purpose and after.text.isalpha() and sentence[after.start].islower():
            splits.append((token.start, lx.PURPOSE_TO))
    by_passage = {i: {owner[c] for c in found if owner[c] >= 0} for i, found in grounded.items()}
    by_passage = {i: found for i, found in by_passage.items() if found}
    for start, phrase in sorted(splits):
        end = start + len(phrase)
        left = [found for i, found in by_passage.items() if toks[i].start < start]
        right = [found for i, found in by_passage.items() if toks[i].start >= end]
        if not left or not right:
            continue
        if phrase != lx.PURPOSE_TO and any(lx.phrase_in(phrase, p) for p in passages):
            continue
        if _best(left) & _best(right):
            continue
        return phrase, f'"{phrase}" links facts that no single source links.'
    return None


def _best(sides: list[set[int]]) -> set[int]:
    counts: dict[int, int] = {}
    for found in sides:
        for p in found:
            counts[p] = counts.get(p, 0) + 1
    top = max(counts.values())
    return {p for p, n in counts.items() if n == top}


def review(
    sentence: str,
    passages: Sequence[str],
    embedder: Embedder,
    threshold: float = THRESHOLD,
    titles: Sequence[str] = (),
    context: Sequence[str] = (),
    stated: bool = True,
) -> Finding | None:
    """What the alignment finds wrong with a sentence, most serious first, or None.

    `titles`: the titles of the passages' sources, whose words also count as the sources' own
    ("the coordinator" from "coordinator_report"); they ground no link and hold no hedge.
    `context`: the other passages of the same sources, matched by exact words only.
    `stated`: the sentence was found stated in the passages, not taken as an opinion; only such
    a sentence must keep a share of their words (OWN_WORDS)."""
    if not passages or sentence.rstrip().endswith("?"):
        return None
    texts, owner = clauses(passages)
    named = [" ".join(re.split(r"[_\W]+", t)) for t in titles if t.strip()]
    texts, owner = texts + named, owner + [-1] * len(named)
    toks, grounded, added = align(sentence, texts, embedder, threshold, context)
    link = _linked(sentence, toks, grounded, owner, passages)
    drawn = _drawn_on(toks, grounded, texts)
    found: list[tuple[str, str]] = []
    reason = _certainty(sentence, drawn, " ".join(passages), link[0] if link else "")
    if reason is None and _hedged(sentence):
        reason = _clause_lost_hedge(sentence, texts, embedder, threshold, context)
    if reason:
        found.append(("certainty", reason))
    if link:
        found.append(("linked", link[1]))
    if added:
        found.append(("added_words", f"Adds words your sources don't have: {', '.join(added)}."))
    elif stated and (own := _own_words(toks, texts, context)):
        found.append(("added_words", own))
    if not found:
        return None
    return Finding(found[0][0], found[0][1], added, [reason for _, reason in found])


def _clause_lost_hedge(
    sentence: str,
    texts: list[str],
    embedder: Embedder,
    threshold: float,
    context: Sequence[str],
) -> str | None:
    """A hedge lost in one clause of a sentence that has a hedge in another: "The hands-on part
    worked much better, and I plan a second session" for "I think the hands-on part worked much
    better" (rerun of R4, D-049)."""
    parts = [p for p in _CLAUSE.split(sentence) if p.strip()]
    if len(parts) < 2:
        return None
    for part in parts:
        toks, grounded, _ = align(part, texts, embedder, threshold, context)
        if reason := _lost_hedge(part, _drawn_on(toks, grounded, texts)):
            return reason
    return None


def _own_words(toks: list[Token], texts: list[str], context: Sequence[str]) -> str | None:
    """Why the sentence is mostly the writer's own words, or None (see OWN_WORDS)."""
    content = [t.text for t in toks if t.content]
    if len(content) < OWN_WORDS_MIN:
        return None
    vocabulary = Vocabulary(texts)
    around = Vocabulary([" ".join(context)]) if context else None
    known = [w for w in content if vocabulary.lexical(w) or (around and around.lexical(w))]
    if len(known) >= OWN_WORDS * len(content):
        return None
    return (
        f"Mostly in words your sources don't use: {len(content) - len(known)} of "
        f"{len(content)} words."
    )
