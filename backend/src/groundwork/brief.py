"""What the author wants of one post beyond its subject: platform, form, readers and voice.

The brief shapes how a post is written, never what it may claim. The writer sees all of it;
the agent sees the platform, form, goal and readers, never the voice, tone, niche or emojis,
so that they can't steer what it searches (D-044); the checker sees none of it, so nothing
here can make a sentence count as supported.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from groundwork import emoji, niche
from groundwork.config import Shape, WordLimits
from groundwork.emoji import Level, Preference
from groundwork.niche import NicheProfile
from groundwork.platforms import Format, Platform, find, guide
from groundwork.textcheck import without_emojis, without_hashtags
from groundwork.voice import VoiceProfile

Goal = Literal["", "story", "explain", "announce", "discuss"]
GOALS = {
    "story": "share an experience and what it taught",
    "explain": "explain or teach something",
    "announce": "announce news or a result",
    "discuss": "start a discussion",
}
Wish = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class Brief(BaseModel):
    platform: str = "linkedin"
    format: str = "post"
    goal: Goal = ""
    audience: Wish = ""
    tone: Wish = ""  # the author's wishes for this post, before the voice profile
    hashtags: bool = False
    voice: VoiceProfile | None = None  # a copy, so that later changes don't rewrite this run
    # A few of the author's own sentences, picked by code when the run starts, for the
    # form-only rewrite in their voice (D-047). Never shown to the agent or the checker.
    voice_examples: list[str] = Field(default_factory=list, max_length=8)
    niche: NicheProfile | None = None  # a copy too; None when the author didn't ask for it
    emoji: Preference = emoji.DEFAULT
    # The number of posts or slides the author asks for, within what the form allows.
    min_parts: int | None = Field(default=None, ge=1, le=20)
    max_parts: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def _known(self) -> Self:
        shape = find(self.platform, self.format)[1].shape
        if self.min_parts is None and self.max_parts is None:
            return self
        if not shape.max_parts:
            raise ValueError(f"A {self.format} has no posts or slides to count.")
        low, high = self.min_parts or shape.min_parts or 1, self.max_parts or shape.max_parts
        if not (shape.min_parts or 1) <= low <= high <= shape.max_parts:
            raise ValueError(
                f"Ask for {shape.min_parts} to {shape.max_parts} {shape.part_label}s at most."
            )
        return self

    @property
    def platform_spec(self) -> Platform:
        return find(self.platform, self.format)[0]

    @property
    def format_spec(self) -> Format:
        return find(self.platform, self.format)[1]

    @property
    def shape(self) -> Shape:
        shape = self.format_spec.shape
        if self.min_parts is None and self.max_parts is None:
            return shape
        return shape.model_copy(
            update={
                "min_parts": self.min_parts or shape.min_parts,
                "max_parts": self.max_parts or shape.max_parts,
            }
        )

    @property
    def words(self) -> WordLimits:
        return self.format_spec.words

    @property
    def label(self) -> str:
        spec = self.format_spec
        name = self.platform_spec.name
        return f"{name} {spec.label.lower()}" if spec.label != "Post" else f"{name} post"

    @property
    def emoji_level(self) -> Level:
        """The preference for this draft; `match_voice` follows the voice's measured habit."""
        return emoji.level(self.emoji, self.voice.emoji_habit if self.voice else None)

    @property
    def emoji_caps(self) -> tuple[int | None, int | None]:
        """The most emojis in the whole draft and in each post or slide."""
        return emoji.limits(self.emoji_level, self.format_spec.emoji_limits)


def clean(text: str, brief: Brief) -> str:
    """A sentence as the writer may give it: hashtags only in their own line, and no emojis.
    Code places emojis after the agent has finished (`emoji.decorate`, D-044)."""
    return without_emojis(without_hashtags(text))


# Tone wishes that pull against each other, or against the voice (D-044).
_OPPOSITES = [
    (r"formal", r"casual|informal|chatty|relaxed|conversational|laid-back"),
    (r"serious|sober", r"playful|funny|humou?rous|light-?hearted|witty|jokey"),
    (r"concise|brief|short|punchy", r"detailed|thorough|in-depth|long-?form|elaborate"),
    (r"enthusiastic|excited|energetic|upbeat", r"calm|measured|understated|reserved|low-key"),
]


def _side(pattern: str, text: str) -> str:
    found = re.search(rf"(?<![\w-])(?:{pattern})(?![\w-])", text, re.IGNORECASE)
    return found.group().lower() if found else ""


def tone_notes(tone: str, voice: VoiceProfile | None) -> list[str]:
    """How conflicting wishes are settled, for the writer and the author to see."""
    notes = []
    styles = " ".join(
        t.instruction for t in (voice.traits if voice else []) if t.aspect in ("formality", "tone")
    )
    for one, other in _OPPOSITES:
        a, b = _side(one, tone), _side(other, tone)
        if a and b:
            notes.append(
                f"The wishes '{a}' and '{b}' pull against each other: balance them and lean "
                "to neither."
            )
            continue
        wish = a or b
        against = _side(other if a else one, styles) if wish else ""
        if wish and against:
            notes.append(
                f"For this post the wish '{wish}' replaces the voice's '{against}'; every other "
                "voice trait stays."
            )
    return notes


def _structure(brief: Brief) -> str:
    """The form's structure, with the number of posts or slides that the author asked for."""
    text = brief.format_spec.structure
    if brief.min_parts is None and brief.max_parts is None:
        return text
    shape = brief.shape
    count = (
        f"exactly {shape.max_parts}"
        if shape.min_parts == shape.max_parts
        else f"{shape.min_parts} to {shape.max_parts}"
    )
    return f"{text} The author wants {count} {shape.part_label}s, no more."


def for_agent(brief: Brief) -> str:
    """The part of the task that tells the agent what kind of post to plan."""
    lines = [f"Platform: {brief.label}. {_structure(brief)}"]
    if brief.goal:
        lines.append(f"Goal of the post: {GOALS[brief.goal]}.")
    if brief.audience:
        lines.append(f"Readers: {brief.audience}")
    return "\n".join(lines)


def for_writer(brief: Brief, short: bool = False) -> str:
    """How the post should read. `short` leaves out the platform's guide, for repairs."""
    parts = [f"Platform: {brief.label}. {_structure(brief)}"]
    if not short:
        parts.append(guide(brief.platform))
    wishes = []
    if brief.goal:
        wishes.append(f"Goal: {GOALS[brief.goal]}.")
    if brief.audience:
        wishes.append(f"Readers: {brief.audience}")
    if brief.tone:
        wishes.append(f"Tone: {brief.tone}")
    if wishes:
        notes = tone_notes(brief.tone, brief.voice)
        if brief.tone and brief.voice:
            notes.append(
                "Where a wish and a voice trait disagree, follow the wish for this post only and "
                "keep every other voice trait."
            )
        parts.append(
            "The author's wishes for this post. They come before the voice and the platform, "
            "and change how it reads, never what it says:\n" + "\n".join(wishes + notes)
        )
    # Hashtags are key phrases that code takes from the sources after writing (D-047).
    parts.append("No hashtags: leave `hashtags` empty and keep them out of the sentences.")
    parts.append("No emojis: code adds any after writing.")
    # The voice is applied afterwards, by a form-only rewrite that is checked again (D-047):
    # the writer first writes what the passages say.
    if brief.niche:
        parts.append(niche.for_writer(brief.niche))
    return "\n\n".join(parts)


_BASES = {"measured": "", "observed": "", "author": "", "tentative": " (seen once; use lightly)"}


def voice_text(voice: VoiceProfile) -> str:
    lines = [
        "The author's voice. It says how they write, never what happened: it adds no fact, "
        "experience, feeling or opinion to the passages. Where an instruction asks for a "
        "story, an experience, a feeling or a setback, use only one the passages tell; if they "
        "tell none, leave that instruction out."
    ]
    # The quotes stay in the profile for the author to see. Shown to the writer, they lent
    # it their situations ("I had exactly that week") in live runs.
    for trait in voice.traits:
        if trait.aspect == "emojis":  # the emoji preference says this (D-044)
            continue
        lines.append(f"- {trait.instruction}{_BASES[trait.basis]}")
    return "\n".join(lines)
