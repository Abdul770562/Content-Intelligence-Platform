"""Record every model call of a development run, and replay them without the models (Step 10).

A recording holds each Qwen request as Ollama received it (the whole JSON body: model, options,
messages, schema) with Ollama's whole reply, each MiniCheck `tokens` and `support` call with its
document and claim, and each speech transcription keyed by the SHA-256 of its audio. Every key
also covers the model's identity: Ollama's model digest and version, MiniCheck's model ID and
scoring version, the speech settings. A replay answers a call only from a recording made for the
very same request and model; one that isn't there is made live, appended to `live.jsonl` and
counted. The same request asked again gets its recorded answers in the order they were given,
then the last one again (counted as reused).

`RULES` lists the fuzzy rules a replay can switch off one at a time: each entry replaces a name
in `groundwork.verify` with what the rule returns when it finds nothing. D-038 tested these and
six more this way, and removed the six.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import httpx


def _none(*_: Any, **__: Any) -> None:
    return None


def _false(*_: Any, **__: Any) -> bool:
    return False


# name -> the replacements in groundwork.verify that switch the rule off
RULES: dict[str, dict[str, Any]] = {
    "lost_doubt": {"lost_doubt": _none},
    "lost_limit": {"lost_limit": _none},
    "more_than_said": {"more_than_said": _none},
    "other_people": {"other_people": _none},
    "added_link": {"added_link": _none},
    "denies_what_is_unknown": {"denies_what_is_unknown": _none},
    "other_thing_alone": {"other_thing_alone": _none},
    "added_rate": {"added_rate": _none},
    "feelings": {"claims_a_feeling": _false},
    "inferred_from_looks": {"inferred_from_looks": _none},
    "topic_named": {"names_topic": _false, "about_another": _false},
    "shares_topic": {"shares_topic": _false},
    "only_figures": {"only_figures": _false},
}


def switch_off(names: list[str]) -> None:
    from groundwork import verify

    for name in names:
        for attribute, replacement in RULES[name].items():
            if not hasattr(verify, attribute):
                raise SystemExit(f"groundwork.verify has no {attribute}.")
            setattr(verify, attribute, replacement)


def _key(kind: str, identity: Any, request: Any) -> str:
    body = json.dumps([kind, identity, request], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


class Tape:
    """The recorded calls of one folder. Recording writes `calls.jsonl`; a replay reads it and
    `live.jsonl`, and appends to `live.jsonl` the calls it had to make."""

    def __init__(self, folder: Path, identity: dict, replay: bool):
        self.folder, self.identity, self.replay = folder, identity, replay
        self.counts: Counter = Counter()
        self._calls: dict[str, list[dict]] = {}
        self._served: Counter = Counter()
        folder.mkdir(parents=True, exist_ok=True)
        header = folder / "tape.json"
        if replay:
            recorded = json.loads(header.read_text("utf-8"))
            if recorded != identity:
                raise SystemExit("The recording was made with other models or settings.")
            for name in ("calls.jsonl", "live.jsonl"):
                path = folder / name
                for line in path.read_text("utf-8").splitlines() if path.exists() else []:
                    entry = json.loads(line)
                    self._calls.setdefault(entry["key"], []).append(entry["response"])
        else:
            if (folder / "calls.jsonl").exists():
                raise SystemExit(f"{folder} already holds a recording.")
            header.write_text(json.dumps(identity, sort_keys=True), encoding="utf-8")
        name = "live.jsonl" if replay else "calls.jsonl"
        self._out = (folder / name).open("a", encoding="utf-8")

    def lookup(self, kind: str, request: Any) -> dict | None:
        """The recorded answer; None while recording, so that every call there is live."""
        if not self.replay:
            return None
        key = _key(kind, self.identity[kind.split(".")[0]], request)
        recorded = self._calls.get(key)
        if not recorded:
            return None
        n = self._served[key]
        self._served[key] += 1
        self.counts[f"{kind} {'replayed' if n < len(recorded) else 'reused'}"] += 1
        return recorded[min(n, len(recorded) - 1)]

    def add(self, kind: str, request: Any, response: dict) -> None:
        key = _key(kind, self.identity[kind.split(".")[0]], request)
        entry = {"key": key, "kind": kind, "request": request, "response": response}
        self._out.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._out.flush()
        self._calls.setdefault(key, []).append(response)
        self._served[key] = len(self._calls[key])
        self.counts[f"{kind} {'live' if self.replay else 'recorded'}"] += 1

    def summary(self) -> dict:
        return dict(sorted(self.counts.items()))


class OllamaTape(httpx.BaseTransport):
    """The transport of the product's OllamaModel: records or replays each /api/chat call."""

    def __init__(self, tape: Tape, live_identity=None):
        self._tape = tape
        self._live = httpx.HTTPTransport()
        self._live_identity = live_identity  # () -> identity of the running Ollama
        self._checked = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.path != "/api/chat":
            return self._live.handle_request(request)
        body = json.loads(request.content)
        found = self._tape.lookup("ollama", body)
        if found is not None:
            if found.get("error") == "timeout":
                raise httpx.ReadTimeout(found["message"], request=request)
            return httpx.Response(
                found["status"],
                content=found["body"].encode(),
                headers={"content-type": "application/json"},
                request=request,
            )
        if self._tape.replay and not self._checked:
            # A live call must reach the model the recording was made with.
            live = self._live_identity() if self._live_identity else None
            if live != self._tape.identity["ollama"]:
                raise SystemExit("The running Ollama doesn't have the recorded model.")
            self._checked = True
        try:
            response = self._live.handle_request(request)
            content = response.read()
        except httpx.TimeoutException as error:
            self._tape.add("ollama", body, {"error": "timeout", "message": str(error)})
            raise
        self._tape.add("ollama", body, {"status": response.status_code, "body": content.decode()})
        return httpx.Response(
            response.status_code, content=content, headers=response.headers, request=request
        )


class MiniCheckTape:
    """A verifier backend that records or replays MiniCheck; the model loads only for a call that
    isn't recorded."""

    def __init__(self, tape: Tape, make_live):
        self._tape, self._make_live, self._live = tape, make_live, None

    def tokens(self, document: str, claim: str) -> int:
        return self._call("minicheck.tokens", document, claim)

    def support(self, document: str, claim: str) -> float:
        return self._call("minicheck.support", document, claim)

    def _call(self, kind: str, document: str, claim: str):
        from groundwork.verifier import VerifierError

        request = {"document": document, "claim": claim}
        found = self._tape.lookup(kind, request)
        if found is not None:
            if "error" in found:
                raise VerifierError(found["error"])
            return found["value"]
        if self._live is None:
            self._live = self._make_live()
        try:
            value = getattr(self._live, kind.split(".")[1])(document, claim)
        except VerifierError as error:
            self._tape.add(kind, request, {"error": str(error)})
            raise
        self._tape.add(kind, request, {"value": value})
        return value


def transcriber(tape: Tape, live):
    """The speech model's transcription, recorded or replayed by the audio's SHA-256."""
    from groundwork.media import Word

    def transcribe(sound, prompt=""):
        request = {
            "audio_sha256": hashlib.sha256(sound.tobytes()).hexdigest(),
            "shape": list(sound.shape),
            "dtype": str(sound.dtype),
        }
        if prompt:  # Step 16: names to expect; recordings without them keep their old key
            request["prompt"] = prompt
        found = tape.lookup("speech", request)
        if found is None:
            language, words = live(sound, prompt) if prompt else live(sound)
            found = {"language": language, "words": [list(w) for w in words]}
            tape.add("speech", request, found)
        return found["language"], [Word(*w) for w in found["words"]]

    return transcribe
