"""Section notes (D-035): one neutral note per section of a source, written by the local model.

A note says what a section is about, so that a passage read alone keeps its context. It is never
evidence: it has no evidence ID, it is stored apart from the passages (kind `context_note`), and it
can't support a claim, decide ownership or justify a verdict. Code rejects a note that has a number,
date, month, weekday or ordinal the section doesn't have, spelled-out numbers included, and a note
in the first person. A failed or rejected note is simply left out; the source is stored anyway.
"""

import re
from importlib.resources import files

from pydantic import BaseModel, Field

from groundwork.llm import JsonModel
from groundwork.spotlight import mark
from groundwork.textcheck import is_first_person

PROMPT = files("groundwork").joinpath("prompts/section_note.md").read_text(encoding="utf-8")
PROMPT_VERSION = "section-note-v1"
MAX_SECTION_CHARS = 6_000  # a longer section is shown in part; the note then covers that part
TIMEOUT_S = 60

_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}  # fmt: skip
_BIG = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000,
        "dozen": 12, "half": 0.5, "once": 1, "twice": 2, "thrice": 3}  # fmt: skip
_ORDINALS = (
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
    "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth"
).split()
_WORDS = {w: i for i, w in enumerate(_UNITS)} | _TENS | _BIG
_WORDS |= {w: i + 1 for i, w in enumerate(_ORDINALS)}
_CALENDAR = set(
    "january february march april june july august september october november december "
    "jan feb apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday friday "
    "saturday sunday today yesterday tomorrow weekend".split()
)
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*(?:st|nd|rd|th)?")


class Note(BaseModel):
    note: str = Field(max_length=400)


def details(text: str) -> set[str]:
    """The numbers (as values, whether written in digits or words), ordinals and calendar words
    of a text. "3", "three" and "third" all give "3"."""
    found: set[str] = set()
    lower = text.lower()
    for match in _DIGITS.finditer(lower):
        digits = re.sub(r"(st|nd|rd|th)$", "", match.group()).replace(",", "")
        try:
            value = float(digits)
            found.add(str(int(value)) if value == int(value) else str(value))
        except ValueError:
            found.add(digits)
    for word in re.findall(r"[a-z]+", lower.replace("-", " ")):
        if word in _WORDS:
            value = _WORDS[word]
            found.add(str(int(value)) if value == int(value) else str(value))
        elif word in _CALENDAR:
            found.add(word)
    return found


def problems(note: str, section: str) -> list[str]:
    """Why a note can't be kept. Empty if it can."""
    found = []
    if not note.strip():
        found.append("empty")
    if extra := details(note) - details(section):
        found.append(f"details not in the section: {', '.join(sorted(extra))}")
    if is_first_person(note):
        found.append("first person")
    return found


class SectionNotes:
    """Writes the note for one section. `model_id` names the model and its digest for the cache."""

    def __init__(self, model: JsonModel, model_id: str):
        self._model = model
        self.model_id = model_id

    def write(self, title: str, section: str) -> str | None:
        """The note, or None if the model failed or the note broke a rule."""
        shown = section[:MAX_SECTION_CHARS]
        messages = [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Document: {title}\n\nSection:\n{mark(shown)}"},
        ]
        try:
            answer = self._model.ask_json(messages, Note, TIMEOUT_S, max_tokens=400)
        except Exception:  # the source is stored without a note
            return None
        note = " ".join(answer.note.split())
        return None if problems(note, shown) else note


def model_id(model: object) -> str:
    """Name and digest of an Ollama model, for the note cache. The name alone if the digest can't
    be read."""
    settings = getattr(model, "settings", None)
    name = getattr(settings, "name", type(model).__name__)
    http = getattr(model, "_http", None)
    if http is None:
        return name
    try:
        tags = http.get("/api/tags", timeout=3).raise_for_status().json()["models"]
        digest = next((m.get("digest", "") for m in tags if m.get("name") == name), "")
    except Exception:
        digest = ""
    return f"{name}@{digest}" if digest else name
