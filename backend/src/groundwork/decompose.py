"""Claim decomposition (D-037): a sentence that states several facts is checked fact by fact.

Code picks the sentences that probably state more than one fact, Qwen proposes the facts, and
the proposal is used only if it passes two kinds of validation:

- code grounding: every word, number, month and name comes from the sentence (or from the one
  allowed referent of a pronoun); negation, modality, qualifiers, conditions and attribution are
  kept where they belong; together the claims keep every number, month and name;
- semantic validation with the independent verifier: the sentence entails each claim, and the
  claims together entail the sentence (support probability strictly above 0.5 both ways).

Anything else, including a timeout, an unclear pronoun or a model that keeps the sentence
whole, discards the whole proposal; the sentence is then checked as before. Validation is a
practical safeguard, not a proof that the claims mean the same as the sentence.
"""

import hashlib
import json
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from importlib.resources import files

from pydantic import BaseModel, Field

from groundwork.textcheck import numbers

PROMPT = files("groundwork").joinpath("prompts", "decompose.md").read_text(encoding="utf-8")
VERSION = "decompose-v1"
PROMPT_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()[:12]
MIN_CLAIMS, MAX_CLAIMS = 2, 6
CACHE_SIZE = 4096


class Split(BaseModel):
    """Qwen's proposal. Filled in from top to bottom: the pronoun, the claims, then whether
    they are really separate facts."""

    referent: str = Field(
        max_length=120,
        description="What a pronoun that starts the sentence refers to, copied word for word "
        "from the sentence before; empty if no pronoun needs replacing",
    )
    ambiguous: bool = Field(description="True if the pronoun could refer to more than one thing")
    claims: list[str] = Field(max_length=MAX_CLAIMS)
    separable: bool = Field(
        description="True if the claims are facts that could each be true or false on their own"
    )


# --- which sentences are split

_WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?")
# A clause boundary: ", and", ", but", "; ", " but ", " while ", ", which", " and " before a
# word that starts a new statement. Commas alone never split.
_BOUNDARY = re.compile(
    r"\s*;\s*|,\s*(?:and|but|while|whereas|which|who)\s+|\s+(?:and|but|while|whereas)\s+",
    re.IGNORECASE,
)
_AUXILIARY = {
    "is", "are", "was", "were", "be", "been", "has", "have", "had", "will", "would", "can",
    "could", "may", "might", "must", "should", "shall", "does", "do", "did", "isn't", "aren't",
    "wasn't", "weren't", "hasn't", "haven't", "hadn't", "won't", "can't", "didn't", "doesn't",
}  # fmt: skip
_IRREGULAR = {
    "began", "begins", "grew", "grows", "rose", "rises", "fell", "falls", "sold", "sells",
    "made", "makes", "took", "takes", "won", "wins", "ran", "runs", "met", "meets", "said",
    "says", "told", "gave", "gives", "got", "gets", "went", "goes", "came", "comes", "built",
    "bought", "brought", "kept", "keeps", "left", "leaves", "lost", "paid", "pays", "spent",
    "spends", "wrote", "writes", "saw", "sees", "found", "finds", "held", "holds", "led",
    "leads", "felt", "became", "becomes", "opens", "closes", "costs", "lasts", "offers",
    "includes", "serves", "starts", "ends", "uses", "needs", "shows", "hosts", "employs",
    "covers", "reaches", "attracts", "drew", "draws", "cut", "cuts", "set", "sets", "put",
    "puts", "hit", "hits", "rang", "sang", "flew", "drove", "ate", "taught", "teaches", "thought",
    "knew", "knows", "chose", "spoke", "stood", "sat", "sent", "sends", "lent", "won't",
}  # fmt: skip
_NOT_VERBS = {"hundred", "need", "seed", "speed", "bed", "red", "shed", "feed", "indeed"}


def _verb(word: str) -> bool:
    w = word.lower()
    if w in _AUXILIARY or w in _IRREGULAR:
        return True
    return len(w) >= 5 and w.endswith("ed") and w not in _NOT_VERBS


def segments(text: str) -> list[str]:
    """Clause-like parts. A comma splits only before a verb, as in "The shop, which opened in
    2019, sells bread", never inside a list."""
    out = []
    for part in _BOUNDARY.split(text.strip().rstrip(".!?")):
        pieces = [p.strip() for p in re.split(r",(?!\d)", part)]  # not inside 3,000
        current = pieces[0]
        for piece in pieces[1:]:
            first = _WORD.findall(piece)[:1]
            if first and _verb(first[0]):
                out.append(current)
                current = piece
            else:
                current = f"{current}, {piece}"
        out.append(current)
    return [s for s in out if s.strip()]


# "2 hours and 21 minutes" is one measurement, not two facts.
_SMALLER_UNITS = {"minute", "minutes", "second", "seconds", "pence", "p", "cents", "inches",
                  "inch", "ounces", "oz", "metres", "meters", "centimetres", "grams"}  # fmt: skip


def _states_something(segment: str, later: bool = False) -> bool:
    """A clause that makes its own statement: a verb, or a number with at least one more word.
    A verb that starts the part ("sells bread") shares the subject of the sentence; in a later
    part of three words or more, a first word in -s ("and bakes rye bread") counts as one."""
    words = _WORD.findall(segment)
    if any(_verb(w) for w in words) and len(words) >= (2 if _verb(words[0]) else 3):
        return True
    if later and len(words) >= 3 and re.fullmatch(r"[a-z]{3,}s", words[0]):
        return True
    if len(words) == 2 and words[1].lower() in _SMALLER_UNITS:
        return False
    return bool(numbers(segment)) and len(words) >= 2


def eligible(text: str) -> bool:
    """True if a sentence probably states several independent facts.

    It needs at least two clause-like parts that each make a statement. Commas, lists and
    conjunctions between nouns ("bread, cakes and pies") are not enough.
    """
    parts = segments(text)
    stating = [_states_something(p, later=i > 0) for i, p in enumerate(parts)]
    return len(parts) >= 2 and sum(stating) >= 2


# --- code grounding

_FUNCTION = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that",
    "these", "those", "they", "them", "their", "there", "has", "have", "had", "of", "to", "in",
    "on", "at", "for", "with", "by", "and", "also", "both", "he", "she", "his", "her", "does",
    "do", "did", "but", "while", "whereas", "which", "who", "so", "then",
}  # fmt: skip
_NEGATION = {"not", "no", "never", "none", "nobody", "nothing", "neither", "nor", "without",
             "cannot", "n't"}  # fmt: skip
# Words that limit the next statement: each claim that has the word they limit must keep them.
_SCOPED = _NEGATION | {
    "may", "might", "can", "could", "must", "will", "would", "should", "shall", "likely",
    "probably", "possibly", "perhaps", "about", "around", "approximately", "nearly", "almost",
    "roughly", "over", "under", "least", "most", "only", "more", "fewer", "less", "than",
    "until", "since", "before", "after", "every", "all", "some", "each", "first", "last",
}  # fmt: skip
# Conditions and attribution govern the whole sentence: every claim must keep them.
_GLOBAL = {"if", "unless", "provided", "assuming", "whether", "according", "reportedly",
           "allegedly", "apparently", "said", "says", "say", "claimed", "claims", "estimated",
           "expected", "planned", "plans", "hopes", "hoped", "believes", "believed"}  # fmt: skip
_PRONOUNS = {"it", "its", "they", "them", "their", "this", "these", "that", "those", "he",
             "she", "his", "her"}  # fmt: skip
_DETERMINERS = {"the", "a", "an", "our", "my", "their", "this", "that", "these", "those"}
_MONTHS = {"january", "february", "march", "april", "may_month", "june", "july", "august",
           "september", "october", "november", "december", "monday", "tuesday", "wednesday",
           "thursday", "friday", "saturday", "sunday"}  # fmt: skip


def words(text: str) -> list[str]:
    """Lower-case words, with "didn't" as "did" and "n't", and the month "May" apart from "may"."""
    out = []
    for w in _WORD.findall(text.replace("’", "'")):
        if w == "May":
            out.append("may_month")
            continue
        w = w.lower()
        if w.endswith("n't"):
            out += (
                [w[:-3] or w, "n't"]
                if w not in ("can't", "won't")
                else [{"can't": "can", "won't": "will"}[w], "n't"]
            )
        else:
            out.append(w)
    return out


def _names(text: str) -> set[str]:
    """Capitalised words after the first word, and words with capitals inside or all capitals."""
    found = _WORD.findall(text)
    return {
        "may_month" if w == "May" else w.lower()
        for i, w in enumerate(found)
        if (i > 0 and w[:1].isupper()) or (len(w) > 1 and w.isupper()) or re.search("[a-z][A-Z]", w)
    }


def _limited(sentence: list[str]) -> list[tuple[str, str]]:
    """(marker, the next word that isn't a function word or another marker)."""
    pairs = []
    for i, w in enumerate(sentence):
        if w not in _SCOPED:
            continue
        nxt = next(
            (x for x in sentence[i + 1 : i + 5] if x not in _FUNCTION and x not in _SCOPED), None
        )
        if nxt:
            pairs.append((w, nxt))
    return pairs


def referent_problem(previous: str, referent: str, sentence: str) -> str | None:
    """A pronoun may be replaced only by the subject of the sentence before, copied exactly."""
    if not referent:
        return None
    if not previous:
        return "no sentence before to take the referent from"
    if not set(words(sentence)) & _PRONOUNS:
        return "the sentence has no pronoun to resolve"
    before = words(previous)
    named = words(referent)
    if not named:
        return "an empty referent"
    start = 1 if before[:1] and before[0] in _DETERMINERS else 0
    head = named[1:] if named[0] in _DETERMINERS else named
    if before[start : start + len(head)] != head:
        return "the referent isn't the subject of the sentence before"
    return None


def grounding_problem(sentence: str, claims: list[str], referent: str = "") -> str | None:
    """Why the claims aren't faithful to the sentence, or None. Code only, no model."""
    if not MIN_CLAIMS <= len(claims) <= MAX_CLAIMS:
        return f"{len(claims)} claims"
    said, extra = words(sentence), set(words(referent))
    allowed = set(said) | extra | _FUNCTION
    norm = [" ".join(words(c)) for c in claims]
    if len(set(norm)) < len(norm):
        return "two claims are the same"
    if " ".join(said) in norm:
        return "a claim repeats the whole sentence"
    for claim, own in zip(claims, (words(c) for c in claims), strict=True):
        if len(own) < 3:
            return f'"{claim}" is not a statement'
        if not numbers(claim) <= numbers(sentence):
            return f'"{claim}" changes a number'
        if new := [w for w in own if w not in allowed]:
            return f'"{claim}" adds "{new[0]}"'
        if added := ((set(own) & (_SCOPED | _GLOBAL)) - set(said)):
            return f'"{claim}" adds "{sorted(added)[0]}"'
        for marker in set(said) & _GLOBAL:
            if marker not in own:
                return f'"{claim}" drops "{marker}"'
        for marker, limited in _limited(said):
            if limited in own and marker not in own:
                return f'"{claim}" drops "{marker}" before "{limited}"'
        if not _names(claim) <= _names(sentence) | extra:
            return f'"{claim}" adds a name'
    together = [w for c in claims for w in words(c)]
    if missing := numbers(sentence) - set().union(*(numbers(c) for c in claims)):
        return f"the claims leave out {sorted(missing)[0]}"
    for kind, wanted in (("month or day", _MONTHS), ("negation", _NEGATION)):
        if lost := (set(said) & wanted) - set(together):
            return f"the claims leave out the {kind} {sorted(lost)[0]!r}"
    if lost := _names(sentence) - set(together):
        return f"the claims leave out {sorted(lost)[0]!r}"
    content = {w for w in said if w not in _FUNCTION and len(w) > 2}
    if lost := sorted(content - set(together)):
        return f"the claims leave out {lost[0]!r}"
    return None


# --- the outcome and its cache


@dataclass(frozen=True)
class Outcome:
    """A validated decomposition (`claims`), or why there is none (`reason`, "kind: detail")."""

    claims: tuple[str, ...] = ()
    referent: str = ""
    reason: str = ""
    proposed: int = 0
    scores: tuple[float, ...] = field(default=())  # each claim from the sentence, then together

    @property
    def kind(self) -> str:
        return self.reason.split(":", 1)[0] if self.reason else "decomposed"


# Kinds worth remembering: the same question gets the same answer. Timeouts, model errors and an
# unavailable verifier are tried again next time.
LASTING = {"kept_whole", "ambiguous_pronoun", "grounding", "semantic_claim", "semantic_whole"}
_CACHE: OrderedDict[str, Outcome] = OrderedDict()


def cache_key(sentence: str, previous: str, model_id: str, verifier_id: str) -> str:
    body = [VERSION, PROMPT_SHA, model_id, verifier_id, MIN_CLAIMS, MAX_CLAIMS, sentence, previous]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()


def remembered(key: str) -> Outcome | None:
    found = _CACHE.get(key)
    if found is not None:
        _CACHE.move_to_end(key)
    return found


def remember(key: str, outcome: Outcome) -> Outcome:
    if outcome.kind == "decomposed" or outcome.kind in LASTING:
        _CACHE[key] = outcome
        _CACHE.move_to_end(key)
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return outcome


def forget() -> None:
    _CACHE.clear()
