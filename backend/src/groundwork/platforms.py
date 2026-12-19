"""Where a post is published, and what each format allows.

To add a platform: one entry in PLATFORMS and its guide in prompts/platforms/<key>.md. Nothing
else changes: the writer reads the guide and the format, and code checks the format's limits.
"""

from functools import cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict

from groundwork.config import Shape, WordLimits


class Format(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    words: WordLimits  # the default, which the author can change
    shape: Shape  # always applies
    structure: str  # what the writer is told about the form
    max_hashtags: int
    emojis: bool  # whether a few neutral ones are usual, when no voice profile says otherwise


class Platform(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    name: str
    formats: list[Format]

    def format(self, key: str) -> Format:
        for found in self.formats:
            if found.key == key:
                return found
        raise ValueError(f"{self.name} has no format {key!r}.")


PLATFORMS = {
    p.key: p
    for p in (
        Platform(
            key="linkedin",
            name="LinkedIn",
            formats=[
                Format(
                    key="post",
                    label="Post",
                    words=WordLimits(min_words=80, max_words=400),
                    shape=Shape(max_chars=3_000),
                    structure="One post of two to five short paragraphs.",
                    max_hashtags=5,
                    emojis=False,
                )
            ],
        ),
        Platform(
            key="x",
            name="X",
            formats=[
                Format(
                    key="post",
                    label="Single post",
                    words=WordLimits(),
                    shape=Shape(max_chars=280),
                    structure="One post of at most 280 characters, hashtags included: one "
                    "paragraph of one to three sentences that make one point.",
                    max_hashtags=2,
                    emojis=False,
                ),
                Format(
                    key="thread",
                    label="Thread",
                    words=WordLimits(min_words=90, max_words=350),
                    shape=Shape(min_parts=3, max_parts=8, part_max_chars=270, part_label="post"),
                    structure="A thread of 3 to 8 posts. Each paragraph is one post of at most "
                    "270 characters and can be read on its own. The first post makes the reader "
                    "want the rest.",
                    max_hashtags=2,
                    emojis=False,
                ),
            ],
        ),
        Platform(
            key="instagram",
            name="Instagram",
            formats=[
                Format(
                    key="caption",
                    label="Caption",
                    words=WordLimits(min_words=60, max_words=250),
                    shape=Shape(max_chars=2_200),
                    structure="A caption of three to six short paragraphs. Only its first line "
                    "shows before 'more', so that line has to carry the post.",
                    max_hashtags=10,
                    emojis=True,
                ),
                Format(
                    key="carousel",
                    label="Carousel text",
                    words=WordLimits(min_words=80, max_words=320),
                    shape=Shape(min_parts=3, max_parts=10, part_max_words=45, part_label="slide"),
                    structure="Text for a carousel of 3 to 10 slides. Each paragraph is one "
                    "slide of at most 45 words with one thought. The first slide is the hook, "
                    "the last one sums up or asks.",
                    max_hashtags=10,
                    emojis=True,
                ),
            ],
        ),
    )
}


def find(platform: str, format_key: str) -> tuple[Platform, Format]:
    """Raises ValueError for an unknown platform or format."""
    if platform not in PLATFORMS:
        raise ValueError(f"Unknown platform {platform!r}.")
    found = PLATFORMS[platform]
    return found, found.format(format_key)


@cache
def guide(platform: str) -> str:
    path = files("groundwork").joinpath(f"prompts/platforms/{platform}.md")
    return path.read_text(encoding="utf-8").strip()
