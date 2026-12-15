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
from groundwork.evidence import EvidenceStore
from groundwork.ingest import sentences
from groundwork.llm import JsonModel
from groundwork.sources import EvidenceUnit
from groundwork.textcheck import (
    count_words,
    is_first_person,
    is_instruction,
    named_things,
    tells_the_story,
    without_ids,
)

TEMPERATURE = 0.5  # a higher one invents more, a lower one copies the sources
MAX_MATERIAL_CHARS = 16_000
MAX_NOTES_PER_IMAGE = 4
MAX_PICTURES = 2
MAX_NAMES = 25


def _prompt(name: str) -> str:
    return files("groundwork").joinpath(f"prompts/{name}.md").read_text(encoding="utf-8")


WRITE_PROMPT, REPAIR_PROMPT, EXTEND_PROMPT = map(_prompt, ("write", "repair", "extend"))


class Written(BaseModel):
    text: str = Field(max_length=600)
    kind: Literal["source", "thought"]
    evidence_ids: list[str] = Field(max_length=10)


class Post(BaseModel):
    paragraphs: list[list[Written]] = Field(min_length=1, max_length=12)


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
    ) -> list[Sentence]:
        task = [f"What the author wants:\n{objective}", f"Idea of the post: {idea}"]
        if notes:
            task.append(f"Notes: {notes}")
        if material.names:
            task.append(
                f"Names in the chosen passages: {', '.join(material.names)}. Keep those that tell "
                "a reader what was used, made or visited. Don't paraphrase them away."
            )
        task.append(f"Length: {words} words, in about {max(1, round(words / 18))} sentences.")
        post = self._ask(WRITE_PROMPT, material, task, Post, timeout_s)
        found = []
        for paragraph in post.paragraphs:
            new = [s for written in paragraph for s in _as_sentences(written, material)]
            if new:
                new[0].starts_paragraph = True
            found += new
        return found

    def repair(
        self,
        objective: str,
        notes: str,
        draft: Mapping[int, Sentence],
        problems: Mapping[int, str],
        material: Material,
        timeout_s: float,
    ) -> dict[int, list[Sentence]]:
        """New sentences for the flagged ones. An empty list means that one should go."""
        task = [f"What the author wants:\n{objective}", _numbered(draft)]
        if notes:
            task.append(f"Notes: {notes}")
        listed = "\n".join(f"{number}: {problem}" for number, problem in problems.items())
        task.append(f"Flagged sentences and their problems:\n{listed}")
        answer = self._ask(REPAIR_PROMPT, material, task, Fixes, timeout_s)
        return {f.number: _as_sentences(f, material) for f in answer.sentences}

    def extend(
        self,
        objective: str,
        draft: Mapping[int, Sentence],
        missing_words: int,
        material: Material,
        timeout_s: float,
    ) -> list[tuple[int, Sentence]]:
        """More sentences, each with the number of the sentence that it follows."""
        count = max(1, round(missing_words / 18) + 1)
        task = [
            f"What the author wants:\n{objective}",
            _numbered(draft),
            f"Write {count} new sentences, with {missing_words} words or more in total.",
        ]
        answer = self._ask(EXTEND_PROMPT, material, task, Additions, timeout_s)
        return [(a.after, s) for a in answer.sentences for s in _as_sentences(a, material)]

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
    for source_id, units in used.items():
        if not units:
            continue
        source = store.sources[source_id]
        owner = "the author's own" if source.ownership == "mine" else "by somebody else"
        kind = source.details.get("image_kind") or source.kind
        lines = [f'Source "{source.title}" ({owner}, {kind}):']
        lines += [f"[{u.id}] {_LABELS.get(u.kind, '')}{u.text}" for u in _in_order(units)]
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
    told = [store.units[i].text for i in chosen if store.units[i].kind != "ai_description"]
    names = named_things("\n".join(told))[:MAX_NAMES]
    return Material("Passages:\n" + "\n\n".join(blocks), names, pictures, ids)


_LABELS = {"visible_text": "Written in the image: ", "ai_description": "Can be seen: "}


def _in_order(units: list[EvidenceUnit]) -> list[EvidenceUnit]:
    return sorted(units, key=lambda u: u.position)


def _numbered(draft: Mapping[int, Sentence]) -> str:
    return "Post:\n" + "\n".join(f"{n}. {s.text}" for n, s in draft.items())


def _as_sentences(written: Written | Fix, material: Material) -> list[Sentence]:
    """The writer's labels only say what to check. "I" and "we" always make it a claim."""
    ids = [i for i in dict.fromkeys(written.evidence_ids) if i in material.ids]
    found = []
    for text in sentences(without_ids(written.text).rstrip("]} \n")):
        if count_words(text) < 2:  # "(thought)"
            continue
        if is_first_person(text):
            kind = "experience"
        elif written.kind == "thought" and not ids and text.endswith("?"):
            kind = "other"
        elif written.kind == "source" or ids or tells_the_story(text, material.text):
            kind = "fact"
        else:
            kind = "opinion"
        found.append(Sentence(text=text, kind=kind, evidence_ids=ids))
    return found
