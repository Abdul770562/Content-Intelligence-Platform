"""The real API with a scripted model, for the browser tests. Nothing here is a real result.

Sources, storage, the agent loop, verification rules and the API are the product's own. Only the
model's answers are fixed: the objective picks a script, and marks in the sentences pick the
judge's answer. The independent verifier is off (`qwen` mode): a browser test must never load the
real MiniCheck model, whose loading took longer than the tests wait.
"""

import os
import sys
import tempfile
import time
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from groundwork import embed
from groundwork.__main__ import INTERFACE
from groundwork.api import create_app
from groundwork.config import SpeechSettings
from groundwork.db import Database
from groundwork.llm import ModelError, ModelReply, ToolCall
from groundwork.media import MediaReader, Word
from groundwork.verify import Finding, Judgement, Look
from groundwork.voice import VoiceReading
from groundwork.writer import Additions, Fixes, Post, Restyle, Writer


def call(name, **arguments):
    return ModelReply(
        content=f"I will use {name}.", tool_calls=[ToolCall(name=name, arguments=arguments)]
    )


def sentence(text, *ids, kind="source"):
    return {"text": text, "kind": kind, "evidence_ids": list(ids)}


DRAFT = [
    [
        sentence("The market had 40 stalls.", "S1-1"),
        sentence("The market made the street safer.", "S1-1"),
        sentence("Rain kept most visitors away.", "S1-2"),
        sentence("The market closed at six.", "S1-3"),
    ],
    [
        sentence("I baked the bread myself.", "S1-1"),
        sentence("Markets like this are worth a visit.", kind="thought"),
    ],
]


class Model:
    def chat(self, messages, tools, timeout_s):
        time.sleep(0.15)
        text = str(messages)
        turn = sum(m["role"] == "assistant" for m in messages)
        if "slow objective" in text:
            time.sleep(0.8)
            return call("search_evidence", query=f"market {turn}")
        if "broken objective" in text:
            raise ModelError("The local model gave no answer.")
        script = [call("list_sources"), call("read_source", source_id="S1")]
        if "impossible objective" in text:
            script.append(
                call(
                    "finish",
                    outcome="insufficient_evidence",
                    summary="Nothing about prices.",
                    open_issues=["What did a stall cost?"],
                )
            )
        else:
            idea = "repaired" if "repaired objective" in text else "The market"
            script.append(call("write_draft", idea=idea, evidence_ids=["S1-1"], words=60))
            done = call("finish", outcome="completed", summary="Drafted a post.", open_issues=[])
            # The first time, it is reminded of the flagged sentences.
            script += [done, call("repair_draft"), done] if idea == "repaired" else [done, done]
        return script[min(turn, len(script) - 1)]

    def ask_json(self, messages, schema, timeout_s, max_tokens, temperature=0):
        if schema is Post:
            return Post(paragraphs=DRAFT)
        if schema is Fixes:
            gone = {"problem": "", "text": "", "kind": "thought", "evidence_ids": []}
            fixed = sentence("There were 40 stalls at the market.", "S1-1") | {"problem": ""}
            return Fixes(
                sentences=[{"number": 2, **fixed}, *({"number": n, **gone} for n in (3, 4, 5))]
            )
        if schema is Additions:
            return Additions(sentences=[])
        if schema is Restyle:  # the voice rewrite (D-047): every sentence kept as it is
            return Restyle(sentences=[])
        if schema is VoiceReading:
            return VoiceReading(
                traits=[
                    {
                        "aspect": "openings",
                        "instruction": "Open with the moment itself, then say why it matters.",
                        "examples": ["Here is what happened"],
                    }
                ]
            )
        return schema(
            kind="photo",
            visible_text=["The tent seats 90 people."],
            labelled_values=[],
            description=["A white tent on grass."],
        )


def transcribe(sound):
    words = "We met at noon. I painted the sign myself.".split()
    return "en", [Word(f" {w}", n / 4, n / 4 + 0.2) for n, w in enumerate(words)]


def judge(text, passages, timeout_s):
    time.sleep(0.3)
    if "UNCHECKABLE" in text:
        raise ModelError("no usable answer")
    by_id = {p.id: p.text for p in passages}

    def answer(verdict, supports=(), contradicts=(), reason="", claim_type="fact"):
        find = lambda ids: [Finding(id=i, quote=by_id[i]) for i in ids if i in by_id]  # noqa: E731
        return Judgement(
            reason=reason,
            claim_type=claim_type,
            contradicts=find(contradicts),
            supports=find(supports),
            verdict=verdict,
        )

    for word in ("seats", "grass", "painted"):
        if word in text:
            return answer("fully_stated", [i for i, t in by_id.items() if word in t])
    if "40 stalls" in text or "of them" in text:  # "three of them": a wording rule flags it
        return answer("fully_stated", ["S1-1"])
    if "safer" in text:
        return answer("goes_beyond", ["S1-1"], reason="The passage doesn't mention safety.")
    if "Rain" in text:
        return answer("contradicted", contradicts=["S1-2"])
    if "closed at" in text:
        return answer("sources_disagree", ["S1-3"], ["S2-1"])
    if "worth a visit" in text:
        return answer("not_mentioned", claim_type="opinion")
    return answer("not_mentioned")


def look(text, picture, timeout_s):
    return Look(seen="A white tent on grass.", beyond="Nothing.", verdict="visible")


judge.look = look


def main() -> None:
    os.environ["GROUNDWORK_VERIFIER_MODE"] = "qwen"  # read when each run's checker is made
    os.environ["GROUNDWORK_INJECTION_CLASSIFIER"] = "false"  # no classifier model in browser tests
    model = Model()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        media = MediaReader(model, SpeechSettings(), transcribe)
        app = create_app(Database(Path(folder)), model, judge, media=media, writer=Writer(model))
        app.mount("/", StaticFiles(directory=INTERFACE, html=True), name="interface")
        embed.shared()  # the small embedding model, loaded before the first test as in the app
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")


if __name__ == "__main__":
    main()
