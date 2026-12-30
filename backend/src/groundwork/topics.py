"""Sentence meaning compared by the embedding model (D-047): repeats and paragraph breaks.

Both change only the form of a draft: a sentence that says again what an earlier one said is
left out, and posts and captions are split into paragraphs where the subject changes most. No
sentence is reworded and no check depends on either.
"""

from collections.abc import Sequence
from itertools import pairwise

from groundwork import embed
from groundwork import lexicon as lx
from groundwork.embed import Embedder
from groundwork.textcheck import numbers

# One sentence repeats another at this cosine or above, and with SHARED content words or more.
# Chosen on the v1 manual runs (D-047): the repeats there scored 0.748 to 0.811 and shared three
# to four content words; two claims about one market in a browser test scored 0.758 and shared
# one ("market").
DUPLICATE = 0.74
SHARED = 3
PARAGRAPHS = (2, 4)  # for a post or a caption of MIN_SENTENCES or more
MIN_SENTENCES = 4


def repeats_meaning(text: str, earlier: Sequence[str], embedder: Embedder | None = None) -> bool:
    """True if an earlier sentence says the same in other words: close in meaning, sharing
    content words, and this one adds no figure of its own."""
    mine = _content(text)
    near = [
        o for o in earlier if _shared(mine, _content(o)) >= SHARED and numbers(text) <= numbers(o)
    ]
    if not near:
        return False
    embedder = embedder or embed.shared()
    return max(embedder.similarities([text], near)[0]) >= DUPLICATE


def _content(text: str) -> list[frozenset[str]]:
    """Each content word as the set of its forms ("pdfs" meets "pdf")."""
    words = {w for w in lx.words(text) if w not in lx.FUNCTION_WORDS and len(w) > 2}
    return [frozenset(lx.forms(w)) for w in words]


def _shared(one: list[frozenset[str]], two: list[frozenset[str]]) -> int:
    return sum(any(a & b for b in two) for a in one)


def paragraph_starts(texts: Sequence[str], embedder: Embedder | None = None) -> list[bool]:
    """Where paragraphs start: at the weakest links between neighbouring sentences, two to four
    paragraphs, each of two sentences or more where the post is long enough. Empty for fewer
    than MIN_SENTENCES sentences, whose paragraphs stay as written."""
    n = len(texts)
    if n < MIN_SENTENCES:
        return []
    embedder = embedder or embed.shared()
    matrix = embedder.similarities(list(texts), list(texts))
    wanted = max(PARAGRAPHS[0], min(PARAGRAPHS[1], round(n / 3)))
    shortest = 2 if n >= 2 * wanted else 1
    breaks: list[int] = []
    for i in sorted(range(1, n), key=lambda i: (matrix[i - 1][i], i)):
        if len(breaks) == wanted - 1:
            break
        edges = sorted([0, *breaks, i, n])
        if all(b - a >= shortest for a, b in pairwise(edges)):
            breaks.append(i)
    return [i == 0 or i in breaks for i in range(n)]
