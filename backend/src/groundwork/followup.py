"""Short questions about a sentence that the first check would accept.

The first question asks for everything at once, and the model then tends to stop at a passage with
the same words. Each question here asks for one thing only. The answers can only make a result
stricter; see `Verifier`.
"""

from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, Field

from groundwork.context import as_text
from groundwork.llm import JsonModel
from groundwork.sources import EvidenceUnit
from groundwork.spotlight import for_judge, mark


def _prompt(name: str) -> str:
    return files("groundwork").joinpath(f"prompts/{name}.md").read_text(encoding="utf-8")


SPEAKS_PROMPT = _prompt("followup_speaks")
TOPIC_PROMPT = _prompt("followup_topic")
CONNECTS_PROMPT = _prompt("followup_connects")
DISAGREES_PROMPT = _prompt("followup_disagrees")


class Speaks(BaseModel):
    does: str = Field(max_length=300)
    kind: Literal["states", "orders_text"]


class Topic(BaseModel):
    """`unclear` isn't used. Naming those words first makes the topic better."""

    unclear: str = Field(max_length=200)
    topic: str = Field(max_length=200)


class Connection(BaseModel):
    source: str = Field(max_length=400)
    reader: str = Field(max_length=400)
    same: Literal["same", "other"]


class Comparison(BaseModel):
    """`difference` is written before the decision, so that "last year" isn't overlooked."""

    other_passage: str = Field(max_length=500)
    sentence_about: str = Field(max_length=300)
    other_about: str = Field(max_length=300)
    difference: str = Field(max_length=300)
    same_subject: Literal["yes", "no"]
    both_true: Literal["yes", "no"]


class ModelFollowUp:
    def __init__(self, model: JsonModel):
        self._model = model

    def speaks(self, passage: EvidenceUnit, timeout_s: float) -> Speaks:
        """Does the passage say something, or tell a writer what to say?"""
        return self._ask(SPEAKS_PROMPT, f"Passage:\n{_text(passage)}", Speaks, timeout_s)

    def topic(self, passage: EvidenceUnit, around: list[EvidenceUnit], timeout_s: float) -> Topic:
        """What the passage belongs to, judging by its neighbours. The model doesn't see the
        sentence here, or it would describe the passage in the sentence's words."""
        before = " ".join(_text(u) for u in around if u.position < passage.position)
        after = " ".join(_text(u) for u in around if u.position > passage.position)
        shown = f"Before it:\n{before}\n\nPassage:\n{_text(passage)}\n\nAfter it:\n{after}"
        return self._ask(TOPIC_PROMPT, shown, Topic, timeout_s)

    def connects(self, sentence: str, before: str, source: str, timeout_s: float) -> Connection:
        """Will a reader connect the sentence with what the source is about?"""
        source = mark(" ".join(source.split()))
        shown = f"Source:\n{source}\n\nPost:\n{before} [{sentence}]"
        return self._ask(CONNECTS_PROMPT, shown, Connection, timeout_s)

    def disagrees(
        self, sentence: str, other: EvidenceUnit, topic: str, timeout_s: float
    ) -> Comparison:
        """Compare with one passage alone. Beside the passage that has the sentence's words, the
        model overlooks the one that says otherwise."""
        about = f" (This is about {topic}.)" if topic else ""
        question = f"Sentence:\n{sentence}\n\nOther source:\n{_text(other)}{about}"
        return self._ask(DISAGREES_PROMPT, question, Comparison, timeout_s)

    def _ask[T: BaseModel](self, prompt: str, shown: str, answer: type[T], timeout_s: float) -> T:
        messages = [{"role": "system", "content": prompt}, {"role": "user", "content": shown}]
        return self._model.ask_json(messages, answer, timeout_s)


def _text(passage: EvidenceUnit) -> str:
    """The passage's text, with its context and a marker if context is attached (D-035)."""
    return as_text(passage, for_judge(" ".join(passage.text.split())))
