"""Emojis in a draft: the author's preference, the form's limits, and what an emoji implies.

Emojis are decoration, never evidence (D-044). Neither the agent nor the writer chooses them:
the writer's emojis are taken out, and after the agent has finished, `decorate` places neutral
or structural ones, deterministically, at the start or end of paragraphs, never inside a
sentence. `enforce` keeps the limits and the rule that an emoji implying an event, a feeling,
an achievement or a launch needs a passage that says so. Verification never sees emojis
(`textcheck.for_checking`), so nothing here can change a check.
"""

import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Literal

from groundwork.config import Shape
from groundwork.platforms import EmojiLimits
from groundwork.textcheck import (
    NEUTRAL_EMOJIS,
    emojis,
    filter_emojis,
    is_hashtag_line,
    to_readers,
)

if TYPE_CHECKING:  # records import the brief, which imports this module
    from groundwork.agent.records import Sentence, SentenceCheck

Preference = Literal["none", "few", "expressive", "match_voice"]
Level = Literal["none", "few", "expressive"]
PREFERENCES: tuple[Preference, ...] = ("none", "few", "expressive", "match_voice")
DEFAULT: Preference = "match_voice"
FALLBACK: Level = "none"  # match_voice with no measured habit: nothing to match


def level(preference: Preference, voice_style: Level | None) -> Level:
    """What the preference means for this draft. `voice_style` is the voice profile's
    measured habit, or None if there is no profile or it can't tell."""
    if preference != "match_voice":
        return preference
    return voice_style or FALLBACK


def limits(lvl: Level, form: EmojiLimits) -> tuple[int | None, int | None]:
    """The most emojis in the whole draft and in each part. 0 is none."""
    if lvl == "none":
        return 0, 0
    if lvl == "few":
        return form.few_post, form.few_part
    return form.post, form.part


def allowed(lvl: Level, emoji: str) -> bool:
    """`few` keeps to emojis that only point or mark; `expressive` allows decoration too."""
    return lvl == "expressive" or (lvl == "few" and emoji in NEUTRAL_EMOJIS)


# --- what an emoji can imply, and the words in a passage that bear it out

_FACES_GOOD = set("😀😃😄😁😆😊🙂😍🥰😘😂🤣🤩😎🥹☺😇🤗")
_FACES_BAD = set("😢😭😞😔😟🙁☹😩😫😣😖😿💔😠😡🤬😤😰😨😱")
_HEARTS = set("❤🧡💛💚💙💜🤎🖤🤍💕💞💓💗💖💘💝🥹🫶")
_PARTY = set("🎉🎊🥳🍾🥂🎈🎆🎇")
_WIN = set("🏆🥇🥈🥉🏅🎖👑💯")
_LAUNCH = set("🚀")
_IMPLIES: list[tuple[set[str], str, re.Pattern[str]]] = [
    (
        _FACES_GOOD,
        "a good feeling",
        re.compile(
            r"\b(?:happ(?:y|ier|iness)|glad|delight\w*|joy\w*|excit\w*|thrill\w*|enjoy\w*|fun|"
            r"laugh\w*|smil\w*|proud|pride|grateful|thank\w*|love[ds]?|pleased)\b"
        ),
    ),
    (
        _FACES_BAD,
        "a bad feeling",
        re.compile(
            r"\b(?:sad\w*|disappoint\w*|upset|sorry|miss(?:ed)?|grie\w*|cr(?:y|ied)|tears|"
            r"frustrat\w*|angr\w*|worr\w*|setback|loss|lost|hard|difficult|fail\w*)\b"
        ),
    ),
    (
        _HEARTS,
        "affection or thanks",
        re.compile(r"\b(?:lov\w*|thank\w*|grateful|gratitude|appreciat\w*|care[ds]?|heart\w*)\b"),
    ),
    (
        _PARTY,
        "a celebration or milestone",
        re.compile(
            r"\b(?:celebrat\w*|launch\w*|releas\w*|milestone\w*|anniversar\w*|won|win\w*|"
            r"award\w*|congrat\w*|part(?:y|ies)|record|achiev\w*|complet\w*|finish\w*|opened)\b"
        ),
    ),
    (
        _WIN,
        "an award or achievement",
        re.compile(
            r"\b(?:won|win\w*|award\w*|prize\w*|champion\w*|medal\w*|first place|record|"
            r"achiev\w*|top|best|ranked|trophy)\b"
        ),
    ),
    (
        _LAUNCH,
        "a launch",
        re.compile(
            r"\b(?:launch\w*|releas\w*|shipp\w*|went live|go(?:es)? live|introduc\w*|"
            r"announc\w*|opened|start\w*|kick(?:ed)? off)\b"
        ),
    ),
]


def implies(emoji: str) -> str:
    """What the emoji says beyond decoration, or "" for one that only decorates."""
    return next((what for kinds, what, _ in _IMPLIES if emoji in kinds), "")


def borne_out(emoji: str, passages: Sequence[str]) -> bool:
    """True if one of these passages says what the emoji implies."""
    for kinds, _, words in _IMPLIES:
        if emoji in kinds:
            return any(words.search(p.lower()) for p in passages)
    return True


# --- enforcement over a draft


def enforce(
    draft: Sequence["Sentence"],
    checks: Sequence["SentenceCheck | None"],
    passage: Callable[[str], str],
    lvl: Level,
    form: EmojiLimits,
    in_parts: bool,
) -> list[tuple[int, str, str]]:
    """Take out what the preference, the limits or the evidence don't allow. Changes the
    sentences' text in place and returns (index, emoji, why) for each emoji removed.

    Order: emojis the preference doesn't allow; implying emojis that no supporting passage bears
    out; then, in reading order, any over the limit of the part or of the whole draft.
    `passage` gives an evidence unit's text by its ID.
    """
    removed: list[tuple[int, str, str]] = []
    post_cap, part_cap = limits(lvl, form)
    for index, (sentence, check) in enumerate(zip(draft, checks, strict=True)):
        support = [passage(q.evidence_id) for q in check.supporting] if check else []

        def keep(emoji: str, support: list[str] = support) -> bool:
            return allowed(lvl, emoji) and (not implies(emoji) or borne_out(emoji, support))

        sentence.text, dropped = filter_emojis(sentence.text, keep)
        for emoji in dropped:
            why = "not allowed by the emoji preference"
            if allowed(lvl, emoji):
                why = f"implies {implies(emoji)} that no supporting passage states"
            removed.append((index, emoji, why))
    total, in_part = 0, 0
    for index, sentence in enumerate(draft):
        if in_parts and sentence.starts_paragraph and not is_hashtag_line(sentence.text):
            in_part = 0

        def under(_: str) -> bool:
            nonlocal total, in_part
            if (post_cap is not None and total >= post_cap) or (
                in_parts and part_cap is not None and in_part >= part_cap
            ):
                return False
            total, in_part = total + 1, in_part + 1
            return True

        sentence.text, dropped = filter_emojis(sentence.text, under)
        removed += [(index, e, "over the emoji limit") for e in dropped]
    return removed


def count_parts(draft: Sequence["Sentence"], in_parts: bool) -> list[int]:
    """Emojis per post or slide (one entry for a single post), as `enforce` counts them."""
    counts: list[int] = []
    for sentence in draft:
        if not counts or (
            in_parts and sentence.starts_paragraph and not is_hashtag_line(sentence.text)
        ):
            counts.append(0)
        counts[-1] += len(emojis(sentence.text))
    return counts


# --- placement after writing (D-044, Step 23 fixes; by sentence role, D-047)

FEW_AT_MOST = 2
_FACTUAL = ("fact", "experience")  # kinds that state something a source has to bear out
# The role of a sentence, from its words, and the emoji that marks it. Only neutral or
# structural emojis: none says that something happened or was felt.
_ROLES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:next|plan\w*|upcoming|soon|will|coming|hope)\b", re.I), "📌"),
    (re.compile(r"\b(?:learn\w*|lesson\w*|idea\w*|tip\w*|insight\w*|why|think)\b", re.I), "💡"),
    (re.compile(r"\b(?:buil\w*|made|tool\w*|project\w*|fix\w*|code\w*|python)\b", re.I), "🛠"),
    (
        re.compile(r"\b(?:review\w*|found|data\w*|analy\w*|search\w*|test\w*|answer\w*)\b", re.I),
        "🔍",
    ),
    (re.compile(r"\b(?:read\w*|course\w*|book\w*|guide\w*|session\w*|class\w*)\b", re.I), "📚"),
]
_PLAIN_MARKS = ("👉", "➡", "✍", "⚙")  # for a sentence with no role of its own, in turn


def _factual(sentence: "Sentence") -> bool:
    text = sentence.text.rstrip()
    return sentence.kind in _FACTUAL and not text.endswith("?") and not to_readers(text)


def _marks(sentence: "Sentence", first: bool, threaded: bool) -> list[str]:
    """The emojis that fit a sentence's role, best first."""
    text = sentence.text
    if first and threaded:
        return ["🧵"]
    if text.rstrip().endswith("?") or to_readers(text):
        return ["👇", "👉"]
    if sentence.kind == "opinion":
        return ["💡", *(m for words, m in _ROLES if words.search(text) and m != "💡")]
    return [m for words, m in _ROLES if words.search(text)]


def _paragraphs(draft: Sequence["Sentence"]) -> list[list[int]]:
    groups: list[list[int]] = []
    for index, sentence in enumerate(draft):
        if is_hashtag_line(sentence.text):
            continue
        if not groups or sentence.starts_paragraph:
            groups.append([])
        groups[-1].append(index)
    return groups


def _fits(draft: Sequence["Sentence"], group: list[int], shape: Shape) -> bool:
    whole = "\n".join(s.text for s in draft)
    part = " ".join(draft[i].text for i in group)
    return (shape.max_chars is None or len(whole) <= shape.max_chars) and (
        shape.part_max_chars is None or len(part) <= shape.part_max_chars
    )


def decorate(
    draft: Sequence["Sentence"], lvl: Level, form: EmojiLimits, shape: Shape
) -> list[tuple[int, str]]:
    """Place emojis by the preference, in place; returns (sentence index, emoji) for each.

    none: nothing. few: one or two, for the first and the last paragraph. expressive: as many as
    the form allows, one per paragraph, then a second. Each emoji is chosen by the role of the
    sentence it marks (D-047): a plan 📌, a lesson or opinion 💡, something built 🛠, a finding
    🔍, a reading or session 📚, a question or a call to readers 👇. It goes at the end of a
    sentence only if that sentence states no fact (a question, a call, an opinion), otherwise at
    the start of the paragraph; never at the end of a factual sentence. The same emoji never
    marks two paragraphs in a row. One that would break a length limit isn't placed. Emojis
    already in the text count towards the limits.
    """
    if lvl == "none":
        return []
    post_cap, part_cap = limits(lvl, form)
    groups = _paragraphs(draft)
    if not groups:
        return []
    in_parts = bool(shape.max_parts)
    threaded = in_parts and shape.part_label == "post"
    used = [sum(len(emojis(draft[i].text)) for i in g) for g in groups]
    total = sum(used)
    wanted = post_cap if post_cap is not None else (part_cap or 1) * len(groups)
    if lvl == "few":
        wanted = min(wanted, FEW_AT_MOST)
        order = [0, len(groups) - 1] if len(groups) > 1 else [0]
    else:
        order = list(range(len(groups))) * 2
    part_limit = part_cap if in_parts else (1 if lvl == "few" else 2)
    placed: list[tuple[int, str]] = []
    last_mark: dict[int, str] = {}  # paragraph -> the emoji placed there
    plain_turn = 0
    for g in order:
        if total >= wanted:
            break
        if part_limit is not None and used[g] >= part_limit:
            continue
        group = groups[g]
        closing = draft[group[-1]]
        at_end = not _factual(closing) and not emojis(closing.text)
        index = group[-1] if at_end else group[0]
        sentence = draft[index]
        if not at_end and emojis(sentence.text[:4]):
            continue  # one mark at the start of a paragraph
        present = {e for i in group for e in emojis(draft[i].text)}
        avoid = present | {last_mark.get(g - 1, ""), last_mark.get(g + 1, "")}
        choices = [m for m in _marks(sentence, g == 0, threaded) if m not in avoid]
        if not choices:
            plain = [m for m in _PLAIN_MARKS if m not in avoid]
            if not plain:
                continue
            choices = [plain[plain_turn % len(plain)]]
            plain_turn += 1
        mark = choices[0]
        old = sentence.text
        sentence.text = f"{old} {mark}" if at_end else f"{mark} {old}"
        if not _fits(draft, group, shape):
            sentence.text = old
            continue
        used[g] += 1
        total += 1
        last_mark[g] = mark
        placed.append((index, mark))
    return placed
