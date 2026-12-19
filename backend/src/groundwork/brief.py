"""What the author wants of one post beyond its subject: platform, form, readers and voice.

The brief shapes how a post is written, never what it may claim. The agent and the writer see
it; the checker doesn't, so a voice or a platform can't make a sentence count as supported.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from groundwork.config import Shape, WordLimits
from groundwork.platforms import Format, Platform, find, guide
from groundwork.textcheck import NEUTRAL_EMOJIS, without_emojis, without_hashtags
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
    def emojis(self) -> frozenset[str]:
        """The emojis that may appear. None, unless the voice or the platform uses them."""
        used = self.voice.uses_emojis if self.voice else self.format_spec.emojis
        return NEUTRAL_EMOJIS if used else frozenset()


def clean(text: str, brief: Brief) -> str:
    """A sentence as the writer may give it: hashtags only in their own line, and only emojis
    that point or mark. Others can say what nobody wrote: a trophy, a heart."""
    return without_emojis(without_hashtags(text), brief.emojis)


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
    if brief.tone:
        lines.append(f"Wishes for the tone: {brief.tone}")
    if brief.voice:
        lines.append("The writer will also follow the author's voice profile.")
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
        parts.append(
            "The author's wishes for this post. They come before the voice and the platform:\n"
            + "\n".join(wishes)
        )
    if brief.hashtags:
        parts.append(
            f"Hashtags: up to {brief.format_spec.max_hashtags} in `hashtags`, each made of a name "
            "or term that the passages use. Never in the sentences."
        )
    else:
        parts.append("No hashtags.")
    if brief.emojis:
        allowed = " ".join(sorted(brief.emojis))
        parts.append(f"Emojis: at most one now and then, only these: {allowed}")
    else:
        parts.append("No emojis.")
    if brief.voice:
        parts.append(voice_text(brief.voice))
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
        lines.append(f"- {trait.instruction}{_BASES[trait.basis]}")
    return "\n".join(lines)
