"""Composes the post. The agent decides what it is about and what it uses; this only writes.

Writing has its own model call with nothing but the material in its context. Inside a tool call,
between rules, results and evidence IDs, the same model only rearranges the source's sentences.
Nothing here decides whether a sentence is true: that is the checker's job, in `verify`.
"""

import base64
from collections.abc import Iterable, Mapping, Sequence
from importlib.resources import files
from typing import Literal, NamedTuple

from pydantic import BaseModel, Field

from groundwork.agent.records import Sentence
from groundwork.brief import Brief, clean, for_writer, tone_notes, voice_text
from groundwork.context import WRITER_CONTEXT_CHARS, attach
from groundwork.evidence import EvidenceStore
from groundwork.ingest import sentences
from groundwork.llm import JsonModel
from groundwork.niche import borrowed
from groundwork.sources import EvidenceUnit
from groundwork.spotlight import mark
from groundwork.textcheck import (
    Length,
    claims_a_feeling,
    count_words,
    is_first_person,
    is_instruction,
    named_things,
    tells_the_story,
    without_ids,
    without_instructions,
)

TEMPERATURE = 0.5  # a higher one invents more, a lower one copies the sources
MAX_MATERIAL_CHARS = 16_000
MAX_NOTES_PER_IMAGE = 4
MAX_PICTURES = 2
MAX_NAMES = 25


def _prompt(name: str) -> str:
    return files("groundwork").joinpath(f"prompts/{name}.md").read_text(encoding="utf-8")


WRITE_PROMPT, REPAIR_PROMPT, EXTEND_PROMPT, SHORTEN_PROMPT, RESTYLE_PROMPT = map(
    _prompt, ("write", "repair", "extend", "shorten", "restyle")
)


class Written(BaseModel):
    text: str = Field(max_length=600)
    kind: Literal["source", "thought"]
    evidence_ids: list[str] = Field(max_length=10)


class Post(BaseModel):
    paragraphs: list[list[Written]] = Field(min_length=1, max_length=12)
    hashtags: list[str] = Field(default=[], max_length=15)


class Fix(BaseModel):
    """`problem` isn't used. Naming it first keeps the model from repeating the claim."""

    number: int
    problem: str = Field(max_length=300)
    text: str = Field(max_length=600)
    kind: Literal["source", "thought"]
    evidence_ids: list[str] = Field(max_length=10)


class Fixes(BaseModel):
    sentences: list[Fix] = Field(max_length=25)


class Addition(Written):
    after: int


class Additions(BaseModel):
    sentences: list[Addition] = Field(max_length=12)


class Restyled(BaseModel):
    number: int
    text: str = Field(max_length=600)


class Restyle(BaseModel):
    sentences: list[Restyled] = Field(max_length=40)


class Material(NamedTuple):
    """What the writer may use: passages that the agent has read, and the images among them."""

    text: str
    names: list[str]  # in the passages that the agent chose
    pictures: list[bytes]
    ids: frozenset[str]


class Writer:
    def __init__(self, model: JsonModel):
        self._model = model

    def write(
        self,
        objective: str,
        idea: str,
        notes: str,
        words: int,
        material: Material,
        timeout_s: float,
        brief: Brief | None = None,
        length: Length | None = None,
    ) -> list[Sentence]:
        """The post. `length` holds the author's own limits (Step 15b, Step 16)."""
        brief = brief or Brief()
        task = [
            f"How the post should read:\n{for_writer(brief)}",
            f"What the author wants:\n{objective}",
            f"Idea of the post: {idea}",
        ]
        if notes:
            task.append(f"Notes: {notes}")
        if material.names:
            task.append(
                f"Names in the chosen passages: {', '.join(material.names)}. Keep those that tell "
                "a reader what was used, made or visited. Don't paraphrase them away."
            )
        if limit := describe_length(length):
            task.append(f"Length: {limit}, as the author asked. Plan about {words} words.")
        else:
            task.append(f"Length: {words} words, in about {max(1, round(words / 18))} sentences.")
        return self._post(self._ask(WRITE_PROMPT, material, task, Post, timeout_s), material, brief)

    def shorten(
        self,
        objective: str,
        draft: Mapping[int, Sentence],
        length: Length,
        material: Material,
        timeout_s: float,
        brief: Brief | None = None,
    ) -> list[Sentence]:
        """The whole draft again within the author's limits, in one answer (Step 15b)."""
        brief = brief or Brief()
        task = [
            f"How the post should read:\n{for_writer(brief, short=True)}",
            f"What the author wants:\n{objective}",
            _numbered(draft),
            f"Length allowed: {describe_length(length)}.",
        ]
        answer = self._ask(SHORTEN_PROMPT, material, task, Post, timeout_s)
        return self._post(answer, material, brief)

    def _post(self, post: Post, material: Material, brief: Brief) -> list[Sentence]:
        found = []
        for paragraph in post.paragraphs:
            new = [s for written in paragraph for s in _as_sentences(written, material, brief)]
            if new:
                new[0].starts_paragraph = True
            found += new
        return found  # hashtags come from code after the run (D-047)

    def repair(
        self,
        objective: str,
        notes: str,
        draft: Mapping[int, Sentence],
        problems: Mapping[int, str],
        material: Material,
        timeout_s: float,
        brief: Brief | None = None,
    ) -> dict[int, list[Sentence]]:
        """New sentences for the flagged ones. An empty list means that one should go."""
        brief = brief or Brief()
        task = [
            f"How the post should read:\n{for_writer(brief, short=True)}",
            f"What the author wants:\n{objective}",
            _numbered(draft),
        ]
        if notes:
            task.append(f"Notes: {notes}")
        listed = "\n".join(f"{number}: {problem}" for number, problem in problems.items())
        task.append(f"Flagged sentences and their problems:\n{listed}")
        answer = self._ask(REPAIR_PROMPT, material, task, Fixes, timeout_s)
        # A fix that borrows from the niche is left out, so the sentence stays as it was (D-044).
        return {
            f.number: _as_sentences(f, material, brief)
            for f in answer.sentences
            if not (brief.niche and borrowed(f.text, material.text, brief.niche))
        }

    def extend(
        self,
        objective: str,
        draft: Mapping[int, Sentence],
        missing_words: int,
        material: Material,
        timeout_s: float,
        brief: Brief | None = None,
    ) -> list[tuple[int, Sentence]]:
        """More sentences, each with the number of the sentence that it follows."""
        brief = brief or Brief()
        count = max(1, round(missing_words / 18) + 1)
        task = [
            f"How the post should read:\n{for_writer(brief, short=True)}",
            f"What the author wants:\n{objective}",
            _numbered(draft),
            f"Write {count} new sentences, with {missing_words} words or more in total.",
        ]
        answer = self._ask(EXTEND_PROMPT, material, task, Additions, timeout_s)
        return [(a.after, s) for a in answer.sentences for s in _as_sentences(a, material, brief)]

    def restyle(
        self, draft: Mapping[int, Sentence], brief: Brief, timeout_s: float
    ) -> dict[int, str]:
        """The same sentences in the author's voice, form only (D-047). No passages are sent:
        the checker decides afterwards whether each new wording still holds."""
        if not brief.voice:
            return {}
        wish = "\n".join(
            [
                f"The author's wish for this post, which comes before the voice: {brief.tone}",
                *tone_notes(brief.tone, brief.voice),
            ]
        )
        task = [
            voice_text(brief.voice) + (f"\n\n{wish}" if brief.tone else ""),
            "Sentences the author wrote elsewhere, for their way of writing only:\n"
            + "\n".join(f"- {s}" for s in brief.voice_examples),
            _numbered(draft),
        ]
        question = {"role": "user", "content": "\n\n".join(task)}
        messages = [{"role": "system", "content": RESTYLE_PROMPT}, question]
        answer = self._model.ask_json(messages, Restyle, timeout_s, 3_072, temperature=TEMPERATURE)
        return {s.number: " ".join(s.text.split()) for s in answer.sentences if s.number in draft}

    def _ask[T: BaseModel](
        self, prompt: str, material: Material, task: list[str], answer: type[T], timeout_s: float
    ) -> T:
        question: dict = {"role": "user", "content": "\n\n".join([material.text, *task])}
        if material.pictures:
            question["images"] = [base64.b64encode(p).decode() for p in material.pictures]
        messages = [{"role": "system", "content": prompt}, question]
        return self._model.ask_json(messages, answer, timeout_s, 3_072, temperature=TEMPERATURE)


def gather(
    store: EvidenceStore,
    seen: Iterable[EvidenceUnit],
    chosen: Sequence[str],
    looks: bool = True,
) -> Material:
    """The chosen passages and, as far as there is room, the others that the agent has read.

    Without `looks`, what images show is left out, though not what is written in them. Asked for
    a few more sentences, the model otherwise describes the photo.
    """
    wanted = set(chosen)
    room = MAX_MATERIAL_CHARS
    used: dict[str, list[EvidenceUnit]] = {}
    for unit in sorted(seen, key=lambda u: u.id not in wanted):  # the order is kept otherwise
        of_source = used.setdefault(unit.source_id, [])
        notes = sum(u.kind == "ai_description" for u in of_source)
        if is_instruction(unit.text) or (
            unit.kind == "ai_description" and (not looks or notes >= MAX_NOTES_PER_IMAGE)
        ):
            continue
        room -= len(unit.text)
        if room < 0 and any(used.values()):
            break
        of_source.append(unit)
    blocks, pictures = [], []
    windows = _windows(store, used)
    for source_id, units in used.items():
        if not units:
            continue
        source = store.sources[source_id]
        owner = "the author's own" if source.ownership == "mine" else "by somebody else"
        kind = source.details.get("image_kind") or source.kind
        lines = [f'Source "{source.title}" ({owner}, {kind}):']
        for u in _in_order(units):
            lines += _lines(u, windows.get(u.id))
        blocks.append("\n".join(lines))
        shown = wanted & {u.id for u in store.source_units(source_id)}
        if (
            looks
            and shown
            and len(pictures) < MAX_PICTURES
            and (picture := store.picture(source_id))
        ):
            pictures.append(picture)
    if pictures:
        blocks.append("The attached pictures are the image sources, in the same order.")
    ids = frozenset(u.id for units in used.values() for u in units)
    if known := _disagreements(store, ids):
        blocks.append(
            "The sources disagree about these values. If the post gives one of them, it must "
            f"give the others too and say which source gives which:\n{known}"
        )
    told = [store.units[i].text for i in chosen if store.units[i].kind != "ai_description"]
    names = named_things("\n".join(told))[:MAX_NAMES]
    return Material("Passages:\n" + "\n\n".join(blocks), names, pictures, ids)


_LABELS = {"visible_text": "Written in the image: ", "ai_description": "Can be seen: "}


def _disagreements(store: EvidenceStore, ids: frozenset[str]) -> str:
    """The fact graph's disagreements about the passages the writer is given (D-046)."""
    facts = getattr(store, "facts", None)
    if not facts:
        return ""
    from groundwork import embed
    from groundwork import facts as fact_graph

    found = fact_graph.disagreements(facts, embed.shared())
    found = [d for d in found if any(f.evidence_id in ids for f in d.facts)]
    titles = {s.id: s.title for s in store.list_sources()}
    return fact_graph.brief(found, titles)


def _windows(store: EvidenceStore, used: dict[str, list[EvidenceUnit]]) -> dict:
    """The context of each passage (D-035), within its own budget. Empty with every flag off."""
    context = getattr(store, "context", None)
    if context is None or not context.active:
        return {}
    units = [u for found in used.values() for u in found]
    return {u.id: u.window for u in attach(units, store, WRITER_CONTEXT_CHARS)}


def _lines(unit: EvidenceUnit, window) -> list[str]:
    """A passage's line, with its context around it. Context lines can't be cited."""
    line = f"[{unit.id}] {_LABELS.get(unit.kind, '')}{mark(without_instructions(unit.text))}"
    if window is None:
        return [line]
    if window.location:
        line += f" (from {window.location})"
    out = [f"Section note (context, not evidence): {window.note}"] if window.note else []
    out += [_context_line(t) for _, t in window.before]
    out.append(line)
    out += [_context_line(t) for _, t in window.after]
    return out


def _context_line(text: str) -> str:
    return f"(context, not to be cited) {mark(without_instructions(text))}"


def _in_order(units: list[EvidenceUnit]) -> list[EvidenceUnit]:
    return sorted(units, key=lambda u: u.position)


def describe_length(length: Length | None) -> str:
    """ "at most 2 sentences", "2 to 4 sentences and at most 99 words", or "" without limits.

    An exact count is told as a maximum, as Step 15b validated it."""
    parts = []
    for unit, low, high in (
        ("sentence", *(length or Length())[0:2]),
        ("word", *(length or Length())[2:4]),
        ("paragraph", *(length or Length())[4:6]),
    ):
        plural = f"{unit}s"
        if low and high and low < high:
            parts.append(f"{low} to {high} {plural}")
        elif high:
            parts.append(f"at most {high} {plural if high > 1 else unit}")
        elif low:
            parts.append(f"at least {low} {plural if low > 1 else unit}")
    return " and ".join(parts)


def _numbered(draft: Mapping[int, Sentence]) -> str:
    return "Post:\n" + "\n".join(f"{n}. {s.text}" for n, s in draft.items())


def _as_sentences(
    written: Written | Fix, material: Material, brief: Brief | None = None
) -> list[Sentence]:
    """The writer's labels only say what to check. "I" and "we" always make it a claim."""
    ids = [i for i in dict.fromkeys(written.evidence_ids) if i in material.ids]
    found = []
    cleaned = clean(without_ids(written.text).rstrip("]} \n"), brief or Brief())
    for text in sentences(cleaned):
        if count_words(text) < 2 or is_instruction(text):  # "(thought)", "Do not claim that…"
            continue
        if brief and brief.niche and borrowed(text, material.text, brief.niche):
            continue  # it says something only because the niche profile does (D-044)
        if is_first_person(text):
            kind = "experience"
        elif written.kind == "thought" and not ids and text.endswith("?"):
            kind = "other"
        elif (
            written.kind == "source"
            or ids
            or tells_the_story(text, material.text)
            or claims_a_feeling(text)  # "That outcome felt like a setback" is not a thought
        ):
            kind = "fact"
        else:
            kind = "opinion"
        found.append(Sentence(text=text, kind=kind, evidence_ids=ids))
    return found
