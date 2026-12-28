"""The independent verifier (D-036): MiniCheck-Flan-T5-Large, on the CPU, as a second opinion.

`score(sentence, passages)` gives the probability that the passages support the sentence, as the
model's reference code computes it (`minicheck_web/inference.py` at the pinned revision): the
passages are packed, whole, into chunks of about 500 words; each chunk is joined to the sentence
with the end-of-sequence token after the prefix "predict: "; one decoder step is run, and the
softmax over token 3 (no support) and token 209 (support) is the chunk's support probability. The
score is the maximum over chunks, and a sentence counts as supported when it is above 0.5.

Nothing is truncated: a chunk that wouldn't fit in 2,048 tokens with the sentence is split, and a
passage that can't fit alone gives no opinion. So does anything else that goes wrong: the model
missing, a failed integrity or self-check, a timeout or an error. No opinion is never support.

Loading: the weights come from the local Hugging Face cache at a pinned revision, their SHA-256 is
checked, and they are read with `torch.load(weights_only=True)`. Transformers 5.27.1 reads this
model's `tie_word_embeddings: false` as true, which ties the output layer to the input embeddings
and makes every score 1.0, so the setting is forced from the file and the output layer checked;
two fixed claims, one supported and one not, must land on the right sides of 0.5 before any
sentence is scored.
"""

import hashlib
import json
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from groundwork.config import SETUP_HINT, VerifierSettings, verifier_settings_from_env

REPO = "lytang/MiniCheck-Flan-T5-Large"
REVISION = "96eafd01cee2d16cf81aaa2fb226b14f422a37b3"
WEIGHTS = "pytorch_model.bin"
WEIGHTS_SHA256 = "41291881e13c6235ed47149cec903bee9493e45d9d7325587a9fa2e266c526c0"
FILES = (
    "config.json",
    "generation_config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "added_tokens.json",
    "spiece.model",
    "tokenizer.json",
    WEIGHTS,
)
THRESHOLD = 0.5  # documented: supported when probability > 0.5
CLEAR_THRESHOLD = 0.9  # D-036, fixed before the evaluation: verifier_clears needs at least this
CHUNK_WORDS = 500
MAX_TOKENS = 2_048
NO_SUPPORT, SUPPORT = 3, 209  # output tokens of the reference code
SCORING = "minicheck-flan-t5-reference-v1"  # change when the scoring changes: it keys the cache
MODEL_ID = f"{REPO}@{REVISION}#{WEIGHTS_SHA256[:12]}"
CACHE_SIZE = 4_096

# Fixed self-check, written for it and used nowhere else.
SELF_CHECK_EVIDENCE = "The community garden opened in May. It has forty raised beds and a shed."
SELF_CHECK_SUPPORTED = "The community garden has forty raised beds."
SELF_CHECK_UNSUPPORTED = "The community garden closed after one season."
SELF_CHECK_MARGIN = 0.2


# One local CPU model in memory at a time (D-040): the verifier holds this while it loads or
# scores, and the injection classifier for a whole ingestion batch, after releasing the verifier.
LOCAL_MODELS = threading.RLock()


class VerifierError(Exception):
    """The verifier can't give an opinion. The message says why."""


@dataclass(frozen=True)
class Opinion:
    """`probability` is None when there is no opinion; `reason` then says why. `best` lists the
    passages of the chunk with the highest score."""

    probability: float | None
    reason: str = ""
    best: tuple[str, ...] = ()
    chunks: int = 0

    @property
    def supported(self) -> bool:
        return self.probability is not None and self.probability > THRESHOLD

    @property
    def clears(self) -> bool:
        return self.probability is not None and self.probability >= CLEAR_THRESHOLD


class Backend(Protocol):
    def tokens(self, document: str, claim: str) -> int:
        """Tokens of the model input for one chunk and the claim."""
        ...

    def support(self, document: str, claim: str) -> float:
        """The support probability of one chunk."""
        ...


def pack(
    passages: Sequence[tuple[str, str]],
    claim: str,
    tokens: Callable[[str, str], int],
    words: int = CHUNK_WORDS,
    limit: int = MAX_TOKENS,
) -> list[list[tuple[str, str]]]:
    """Whole passages in chunks of about `words` words, as the reference code packs sentences. A
    chunk too long for `limit` tokens with the claim is split in two; a single passage that is
    still too long raises VerifierError, because cutting it could drop the evidence."""
    chunks: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    count = 0
    for passage in passages:
        size = len(passage[1].split())
        if current and count + size > words:
            chunks.append(current)
            current, count = [], 0
        current.append(passage)
        count += size
    if current:
        chunks.append(current)
    fitted: list[list[tuple[str, str]]] = []
    while chunks:
        chunk = chunks.pop(0)
        if tokens(_document(chunk), claim) <= limit:
            fitted.append(chunk)
        elif len(chunk) == 1:
            raise VerifierError(f"Passage {chunk[0][0]} is too long for the verifier.")
        else:
            half = len(chunk) // 2
            chunks[:0] = [chunk[:half], chunk[half:]]
    return fitted


def _document(chunk: Sequence[tuple[str, str]]) -> str:
    return " ".join(text for _, text in chunk)


def cache_key(claim: str, passages: Sequence[tuple[str, str]]) -> str:
    body = {
        "claim": claim,
        "passages": [list(p) for p in passages],
        "model": MODEL_ID,
        "threshold": THRESHOLD,
        "scoring": SCORING,
        "chunk_words": CHUNK_WORDS,
        "max_tokens": MAX_TOKENS,
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def self_check(backend: Backend) -> tuple[float, float]:
    """Both fixed claims on the right sides of the threshold and clearly apart, or VerifierError."""
    good = backend.support(SELF_CHECK_EVIDENCE, SELF_CHECK_SUPPORTED)
    bad = backend.support(SELF_CHECK_EVIDENCE, SELF_CHECK_UNSUPPORTED)
    if not (good > THRESHOLD >= bad and good - bad >= SELF_CHECK_MARGIN):
        raise VerifierError(
            f"Self-check failed: supported claim {good:.3f}, unsupported claim {bad:.3f}."
        )
    return good, bad


@dataclass
class Stats:
    load_seconds: float | None = None
    self_check: tuple[float, float] | None = None
    calls: int = 0
    cached: int = 0
    scored: int = 0
    inference_seconds: float = 0.0
    no_opinion: dict[str, int] = field(default_factory=dict)


class IndependentVerifier:
    """Loads its backend once, on first use, and scores one request at a time."""

    def __init__(
        self,
        settings: VerifierSettings | None = None,
        backend: Callable[[VerifierSettings], Backend] | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self.settings = settings or verifier_settings_from_env()
        self._make = backend or MiniCheckBackend
        self._clock = clock or time.perf_counter
        self._backend: Backend | None = None
        self._failure: str | None = None
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="verifier")
        self._cache: OrderedDict[str, Opinion] = OrderedDict()
        self.stats = Stats()

    @property
    def status(self) -> str:
        if self._failure:
            return f"failed: {self._failure}"
        return "ready" if self._backend else "not loaded"

    def ensure_ready(self) -> bool:
        """Load and self-check the model once. False, with the reason in `status`, if it failed."""
        with LOCAL_MODELS, self._lock:
            if self._backend is None and self._failure is None:
                started = self._clock()
                try:
                    backend = self._make(self.settings)
                    self.stats.self_check = self_check(backend)
                    self._backend = backend
                except Exception as error:  # any failure: not operational
                    self._failure = f"{type(error).__name__}: {error}"[:300]
                    if _missing_or_damaged(error):
                        self._failure += f" The model is missing or damaged. {SETUP_HINT}"
                self.stats.load_seconds = self._clock() - started
        return self._backend is not None

    def release(self) -> bool:
        """Drop the model, so that its memory can be freed; it loads again on next use. True if it
        was loaded. Called with LOCAL_MODELS held, before another model loads."""
        with self._lock:
            loaded, self._backend = self._backend is not None, None
        return loaded

    def score(
        self, sentence: str, passages: Sequence[tuple[str, str]], timeout_s: float | None = None
    ) -> Opinion:
        """The support probability of `sentence` given `passages` ((ID, text) pairs)."""
        self.stats.calls += 1
        passages = [(i, " ".join(t.split())) for i, t in passages if t.strip()]
        if not passages:
            return self._none("no evidence")
        key = cache_key(sentence, passages)
        if (hit := self._cache.get(key)) is not None:
            self._cache.move_to_end(key)
            self.stats.cached += 1
            return hit
        if not self.ensure_ready():
            return self._none("not available")
        timeout = self.settings.timeout_s
        if timeout_s is not None:
            timeout = min(timeout, timeout_s)
        if timeout <= 0:
            return self._none("timeout")
        started = self._clock()
        future = self._pool.submit(self._run, sentence, passages)
        try:
            opinion = future.result(timeout=timeout)
        except FutureTimeout:
            return self._none("timeout")
        except VerifierError as error:
            return self._none("too long" if "too long" in str(error) else "error", str(error))
        except Exception as error:  # inference failed: no opinion, never a pass
            return self._none("error", type(error).__name__)
        self.stats.scored += 1
        self.stats.inference_seconds += self._clock() - started
        self._cache[key] = opinion
        if len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return opinion

    def _run(self, sentence: str, passages: list[tuple[str, str]]) -> Opinion:
        with LOCAL_MODELS:  # not released while it scores
            if not self.ensure_ready():
                raise VerifierError("The verifier could not be loaded again.")
            backend = self._backend
            assert backend is not None
            return self._scored(backend, sentence, passages)

    def _scored(self, backend: Backend, sentence: str, passages: list[tuple[str, str]]) -> Opinion:
        chunks = pack(passages, sentence, backend.tokens)
        probabilities = [backend.support(_document(c), sentence) for c in chunks]
        for p in probabilities:
            if not 0.0 <= p <= 1.0 or p != p:
                raise VerifierError(f"Not a probability: {p!r}")
        best = max(range(len(chunks)), key=lambda k: probabilities[k])
        ids = tuple(i for i, _ in chunks[best])
        if probabilities[best] > THRESHOLD and len(chunks[best]) > 1:
            # Which passages: those that support the claim alone, or else those that share its
            # words. The probability stays the chunk's, as the reference code gives it.
            alone = tuple(i for i, t in chunks[best] if backend.support(t, sentence) > THRESHOLD)
            ids = alone or tuple(sharing(sentence, chunks[best])) or ids
        return Opinion(probability=probabilities[best], best=ids, chunks=len(chunks))

    def _none(self, kind: str, detail: str = "") -> Opinion:
        self.stats.no_opinion[kind] = self.stats.no_opinion.get(kind, 0) + 1
        reason = f"The independent verifier gave no opinion ({kind})."
        return Opinion(probability=None, reason=f"{reason} {detail}".strip())


# --- the model


def model_folder() -> Path:
    """The pinned snapshot in the local Hugging Face cache. Nothing is downloaded here."""
    from huggingface_hub import hf_hub_download

    paths = [hf_hub_download(REPO, f, revision=REVISION, local_files_only=True) for f in FILES]
    return Path(paths[-1]).parent


def _missing_or_damaged(error: Exception) -> bool:
    """The pinned files aren't in the cache, or their weights don't match."""
    from huggingface_hub.errors import LocalEntryNotFoundError

    return isinstance(error, (LocalEntryNotFoundError, FileNotFoundError)) or "pinned file" in str(
        error
    )


def check_weights(path: Path) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            digest.update(block)
    if digest.hexdigest() != WEIGHTS_SHA256:
        raise VerifierError("The verifier's weights don't match the pinned file.")


def load_config(folder: Path) -> Any:
    """The model's configuration with `tie_word_embeddings` as the file says: false."""
    from transformers import AutoConfig

    raw = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    if raw.get("tie_word_embeddings") is not False:
        raise VerifierError("The pinned configuration should have tie_word_embeddings false.")
    config = AutoConfig.from_pretrained(folder, local_files_only=True)
    config.tie_word_embeddings = False  # Transformers 5 reads it as true (D-036)
    if config.tie_word_embeddings is not False:
        raise VerifierError("tie_word_embeddings could not be set to false.")
    return config


def check_head(model: Any) -> None:
    """The output layer must be its own weights, not the input embeddings, and fully loaded."""
    import torch

    head, shared = model.lm_head.weight, model.shared.weight
    if head is shared or head.data_ptr() == shared.data_ptr() or torch.equal(head, shared):
        raise VerifierError("The output layer is tied to the input embeddings.")
    if model.config.tie_word_embeddings:
        raise VerifierError("The model was built with tied embeddings.")
    if any(p.is_meta for p in model.parameters()):
        raise VerifierError("Some weights were not loaded.")


def build(config: Any, state: dict) -> Any:
    """The model, built empty and filled with the loaded weights, then checked."""
    import torch
    from transformers import T5ForConditionalGeneration

    with torch.device("meta"):
        model = T5ForConditionalGeneration(config)
    model.load_state_dict(state, strict=True, assign=True)
    check_head(model)
    model.eval()
    return model


class MiniCheckBackend:
    def __init__(self, settings: VerifierSettings, folder: Path | None = None):
        import torch
        from transformers import AutoTokenizer

        torch.set_num_threads(settings.threads)
        folder = folder or model_folder()
        weights = folder / WEIGHTS
        check_weights(weights)
        config = load_config(folder)
        state = torch.load(weights, map_location="cpu", weights_only=True, mmap=True)
        self._model = build(config, state)
        self._tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        self._torch = torch

    def _text(self, document: str, claim: str) -> str:
        return "predict: " + self._tokenizer.eos_token.join([document, claim])

    def tokens(self, document: str, claim: str) -> int:
        return len(self._tokenizer(self._text(document, claim))["input_ids"])

    def support(self, document: str, claim: str) -> float:
        torch = self._torch
        encoded = self._tokenizer(self._text(document, claim), return_tensors="pt")
        if encoded["input_ids"].shape[1] > MAX_TOKENS:
            raise VerifierError("A chunk is too long for the verifier.")
        with torch.no_grad():
            logits = self._model(
                **encoded, decoder_input_ids=torch.zeros((1, 1), dtype=torch.long)
            ).logits[0, 0]
        pair = logits[[NO_SUPPORT, SUPPORT]].float()
        return torch.softmax(pair, dim=-1)[1].item()


_SHARED: IndependentVerifier | None = None
_SHARED_LOCK = threading.Lock()


def shared(settings: VerifierSettings | None = None) -> IndependentVerifier:
    """The one verifier of this process, so the model is loaded once."""
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None:
            _SHARED = IndependentVerifier(settings)
        return _SHARED


def release_shared() -> bool:
    """Release the shared verifier's model, if it is loaded. Called with LOCAL_MODELS held."""
    with _SHARED_LOCK:
        found = _SHARED
    return found.release() if found is not None else False


_WORD = re.compile(r"\w+")
_COMMON = frozenset(
    "a an and are as at be been but by for from had has have in is it its of on or that the "
    "their there these they this to was we were with".split()
)


def sharing(claim: str, chunk: Sequence[tuple[str, str]]) -> list[str]:
    """Passages that share at least one word with the claim, beyond the most common ones."""
    words = set(_WORD.findall(claim.lower())) - _COMMON
    return [i for i, t in chunk if words & set(_WORD.findall(t.lower()))]


def ranked(claim: str, ids: Sequence[str], texts: dict[str, str], count: int = 8) -> list[str]:
    """Up to `count` passages of the best chunk, most words shared with the claim first."""
    words = set(_WORD.findall(claim.lower()))
    order = sorted(
        ids, key=lambda i: (-len(words & set(_WORD.findall(texts[i].lower()))), ids.index(i))
    )
    return order[:count]
