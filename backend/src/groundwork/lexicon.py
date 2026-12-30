"""Closed grammatical classes used by the alignment check (D-046), in one place.

Nothing here names a topic. Each set is a class of function words or of stance markers that a
grammar lists in full or nearly so: determiners, pronouns, prepositions, conjunctions, auxiliaries
and modals; hedges and boosters (Hyland's stance markers); degree intensifiers, quantifiers and
frequency adverbs, each on a scale of strength; and the connectives that state a relation between
two clauses (cause, purpose, concession). A word in one of these classes is never reported as an
added content word: the class's own rule judges it.
"""

import re

# --- function words: never content
DETERMINERS = frozenset(
    "a an the this that these those such what which whose another other others each either "
    "neither any no".split()
)
PRONOUNS = frozenset(
    "i me my mine myself we us our ours ourselves you your yours yourself yourselves he him his "
    "himself she her hers herself it its itself they them their theirs themselves one ones who "
    "whom whoever something anything nothing everything someone anyone everyone somebody anybody "
    "everybody there here".split()
)
PREPOSITIONS = frozenset(
    "about above across after against along amid among around as at before behind below beneath "
    "beside besides between beyond by despite down during except for from in inside into like "
    "near of off on onto out outside over past per since than through throughout till to toward "
    "towards under underneath until unto up upon via with within without".split()
)
CONJUNCTIONS = frozenset(
    "and but or nor yet so because although though while whereas if unless whether when whenever "
    "where wherever then also too either both not".split()
)
AUXILIARIES = frozenset(
    "be am is are was were been being have has had having do does did doing done get gets got "
    "will would shall should can could may might must ought".split()
)
CONTRACTIONS = frozenset("n't 's 're 've 'd 'll 'm".split())
# Nouns that only point back to what the text already said, after "this", "the" and so on.
SHELL_NOUNS = frozenset(
    "approach process way thing things part fact idea point case kind sort type example method "
    "result results aspect step steps".split()
)
# Words of the calendar and of order, and nouns for time and amount: they place or count a
# thing, never name a subject (hashtags, D-047).
CALENDAR = frozenset(
    "january february march april may june july august september october november december "
    "monday tuesday wednesday thursday friday saturday sunday today yesterday tomorrow morning "
    "afternoon evening night week weeks weekend month months year years day days".split()
)
ORDER = frozenset(
    "first second third fourth fifth last next previous final initial early earlier late later "
    "time times one ones lot lots number amount half whole rest".split()
)
# Reporting verbs say where a fact comes from, not what it is: "the sheet shows 38".
REPORTING = frozenset(
    "say says said shows showed shown state states stated report reports reported note notes "
    "noted write writes wrote record records recorded list lists listed mention mentions "
    "mentioned according".split()
)
# Focusing adverbs mark what a clause is about; the facts are in the other words.
FOCUSING = frozenset(
    "just only even also simply merely especially particularly mainly mostly largely "
    "exactly".split()
)
# Light verbs carry little meaning of their own: "took place", "made up", "kept asking".
LIGHT_VERBS = frozenset(
    "take takes took taken taking make makes made making give gives gave given giving go goes "
    "went gone going come comes came coming keep keeps kept keeping put puts putting set sets "
    "setting".split()
)
FUNCTION_WORDS = (
    DETERMINERS
    | PRONOUNS
    | PREPOSITIONS
    | CONJUNCTIONS
    | AUXILIARIES
    | REPORTING
    | FOCUSING
    | LIGHT_VERBS
)
# Time adverbs: a closed class, so they must be the passages' own words.
TIME_ADVERBS = frozenset(
    "soon later recently already still yet now eventually finally immediately instantly early "
    "earlier lately afterwards again once quickly promptly suddenly gradually shortly".split()
)
_NOT_ADVERBS = frozenset(
    "family supply reply apply rely july italy assembly anomaly monopoly holy ugly friendly "
    "daily weekly monthly yearly only early likely silly lovely lonely costly".split()
)


def is_adverb(word: str) -> bool:
    """A time adverb, or a manner adverb in -ly: "quickly", "smoothly", "carefully"."""
    word = word.lower()
    return word in TIME_ADVERBS or (
        word.endswith("ly") and len(word) > 4 and word not in _NOT_ADVERBS
    )


# --- stance: hedges and boosters
# A hedge in the passage that the sentence drops makes the sentence more certain than its source.
HEDGES = frozenset(
    "think thinks thought believe believes believed guess suppose supposed may might "
    "perhaps maybe probably possibly likely unlikely apparently seem seems seemed "
    "suggest suggests suggested estimate estimates estimated roughly "
    "approximately arguably presumably reportedly tend tends tended somewhat".split()
)
# Multi-word hedges, matched as phrases.
HEDGE_PHRASES = (
    "in my view", "in my opinion", "i think", "i believe", "i feel", "it seems",
    "as far as i know", "to some extent", "more or less", "sort of", "kind of",
)  # fmt: skip
# Boosters state more certainty than a plain statement. One the passages don't have is added.
BOOSTERS = frozenset(
    "proved proves proven prove clearly definitely certainly undoubtedly obviously surely "
    "truly indeed demonstrated demonstrates demonstrate "
    "guarantee guarantees guaranteed ensure ensures ensured ensuring prevent prevents prevented "
    "preventing eliminate eliminates eliminated eliminating impossible".split()
)

# --- scales: a word stronger than any of its class in the passages makes a stronger claim
INTENSIFIERS = {
    **dict.fromkeys("slightly somewhat fairly rather".split(), 1),
    **dict.fromkeys("much quite very considerably significantly substantially greatly".split(), 2),
    **dict.fromkeys(
        "far vastly dramatically hugely extremely enormously massively incredibly hugely "
        "tremendously immensely completely totally entirely fully".split(),
        3,
    ),
}
QUANTIFIERS = {
    **dict.fromkeys("few some several".split(), 1),
    **dict.fromkeys("many lots numerous plenty".split(), 2),
    **dict.fromkeys("most majority".split(), 3),
    **dict.fromkeys("all every everyone everybody none nobody".split(), 4),
}
# A frequency adverb makes one occasion into a habit; any the passages lack is a generalisation.
FREQUENCY = {
    **dict.fromkeys("sometimes occasionally rarely seldom".split(), 1),
    **dict.fromkeys("often frequently regularly commonly typically usually generally".split(), 2),
    **dict.fromkeys("always constantly invariably".split(), 3),
}
SCALES = {"intensifier": INTENSIFIERS, "quantifier": QUANTIFIERS, "frequency": FREQUENCY}

# --- connectives that state a relation between two clauses
RELATIONS = (
    # cause and result
    "because", "since", "as a result", "therefore", "thus", "hence", "so that", "which means",
    "leading to", "resulting in", "due to", "thanks to", "owing to",
    # purpose
    "in order to", "to ensure", "to make sure", "to help", "to keep", "to avoid",
    # concession
    "even when", "even though", "even if", "although", "despite", "in spite of",
)  # fmt: skip
# "to" before a verb also states a purpose: "used a model to split the document".
PURPOSE_TO = "to"
# Verbs and adjectives whose "to" introduces their own complement, not a purpose: "have to move",
# "want to learn", "able to finish" (catenatives and semi-modals).
CATENATIVES = frozenset(
    "have has had having need needs needed want wants wanted wanting plan plans planned "
    "planning hope hopes hoped try tries tried trying decide decides decided going used able "
    "unable start starts started begin began begun like likes liked love loved agree agreed "
    "promise promised expect expects expected learn learned learnt manage managed seem seems "
    "seemed tend tends tended choose chose chosen forget forgot remember remembered refuse "
    "refused fail failed continue continued ask asked asking allow allowed helps help helped "
    "ought got about likely unlikely ready willing keen eager first last next".split()
)

STANCE = HEDGES | BOOSTERS | set(INTENSIFIERS) | set(QUANTIFIERS) | set(FREQUENCY)

_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")


def words(text: str) -> list[str]:
    """Lower-case words, apostrophes made plain; numbers and symbols are left out."""
    return [w.lower().replace("’", "'") for w in _WORD.findall(text)]


def phrase_in(phrase: str, text: str) -> bool:
    """True if the phrase stands in the text as whole words."""
    return re.search(rf"(?<![\w'-]){re.escape(phrase)}(?![\w'-])", text.lower()) is not None


def hedges_in(text: str) -> set[str]:
    lowered = text.lower()
    found = {w for w in words(lowered) if w in HEDGES}
    found |= {p for p in HEDGE_PHRASES if phrase_in(p, lowered)}
    return found


def boosters_in(text: str) -> set[str]:
    return {w for w in words(text) if w in BOOSTERS}


def strongest(text: str, scale: dict[str, int]) -> tuple[int, str]:
    """The strongest word of a scale in a text, with its rank; (0, "") if there is none."""
    found = [(scale[w], w) for w in words(text) if w in scale]
    # "at all" only stresses a negation.
    found = [(rank, w) for rank, w in found if not (w == "all" and phrase_in("at all", text))]
    return max(found, default=(0, ""))


def relations_in(text: str) -> list[tuple[int, str]]:
    """Each relation connective with where it starts, in order."""
    lowered = text.lower()
    found = []
    for phrase in RELATIONS:
        for match in re.finditer(rf"(?<![\w'-]){re.escape(phrase)}(?![\w'-])", lowered):
            found.append((match.start(), phrase))
    # The longest phrase wins where two start at the same place ("so that" over "so").
    found.sort(key=lambda pair: (pair[0], -len(pair[1])))
    kept: list[tuple[int, str]] = []
    for start, phrase in found:
        if kept and start < kept[-1][0] + len(kept[-1][1]):
            continue
        kept.append((start, phrase))
    return kept


_LIGHT_ENDINGS = (
    ("ies", "y"), ("ied", "y"), ("ying", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""),
    ("ly", ""), ("er", ""), ("est", ""), ("ment", ""), ("ness", ""), ("ion", ""), ("ive", ""),
)  # fmt: skip


def forms(word: str) -> set[str]:
    """The word and the stems its endings allow: "moved" gives {"moved", "move", "mov"}, so it
    meets "move" and "moving"."""
    word = word.lower().strip("'-")
    if word.endswith("'s"):
        word = word[:-2]
    found = {word, lemma(word)}
    for ending, replacement in (("ies", "y"), ("ied", "y"), ("es", ""), ("s", ""), ("ed", ""),
                                ("d", ""), ("ing", ""), ("ing", "e")):  # fmt: skip
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            found.add(word[: -len(ending)] + replacement)
    return found | {f.rstrip("e") for f in found if len(f) > 3}


def lemma(word: str) -> str:
    """A light stem that joins inflections: "approves", "approval" and "approved" give "approv"."""
    word = word.lower().strip("'-")
    if word.endswith("'s"):
        word = word[:-2]
    for ending, replacement in _LIGHT_ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            word = word[: -len(ending)] + replacement
            break
    if word.endswith("al") and len(word) >= 7:  # approval, removal
        word = word[:-2]
    return word.rstrip("e")
