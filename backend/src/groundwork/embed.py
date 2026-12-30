"""Sentence embeddings for the alignment check, paragraph splitting and repetition (D-046).

BAAI/bge-small-en-v1.5 (MIT licence, 33M parameters, 133 MB), loaded once from the local Hugging
Face cache at a pinned revision, its SHA-256 checked as for the other local models, and kept in
memory. Nothing is downloaded here: `scripts/setup-models.ps1` does that. Vectors are the
normalised [CLS] embedding, as the model card prescribes, so a dot product is a cosine.

Embeddings only ever decide *for* a flag: a word or a sentence that isn't close enough to its
sources is reported. When the model can't be loaded, every comparison falls back to exact words
(`Lexical`), which aligns fewer words and so flags more, never less.
"""

import hashlib
import threading
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

REPO = "BAAI/bge-small-en-v1.5"  # MIT
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
WEIGHTS = "model.safetensors"
WEIGHTS_SHA256 = "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad"
FILES = (
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "vocab.txt",
    WEIGHTS,
)
MODEL_ID = f"{REPO}@{REVISION[:8]}#{WEIGHTS_SHA256[:12]}"
MAX_TOKENS = 128
BATCH_SIZE = 64


class Embedder(Protocol):
    name: str

    def similarities(self, left: Sequence[str], right: Sequence[str]) -> list[list[float]]:
        """The cosine of every text on the left with every text on the right."""
        ...


class Lexical:
    """Exact comparison: 1.0 for the same lower-case text, else 0.0. Used without the model."""

    name = "lexical"

    def similarities(self, left: Sequence[str], right: Sequence[str]) -> list[list[float]]:
        return [[float(a.lower() == b.lower()) for b in right] for a in left]


def model_folder() -> Path:
    from huggingface_hub import hf_hub_download

    paths = [hf_hub_download(REPO, f, revision=REVISION, local_files_only=True) for f in FILES]
    return Path(paths[-1]).parent


def check_weights(path: Path) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            digest.update(block)
    if digest.hexdigest() != WEIGHTS_SHA256:
        raise RuntimeError("The embedding model's weights don't match the pinned file.")


class BgeSmall:
    name = MODEL_ID

    def __init__(self, folder: Path | None = None):
        import torch
        from transformers import AutoModel, AutoTokenizer

        folder = folder or model_folder()
        check_weights(folder / WEIGHTS)
        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        self._model = AutoModel.from_pretrained(folder, local_files_only=True).eval()
        self._lock = threading.Lock()
        self._cache: dict[str, Any] = {}

    def _vectors(self, texts: Sequence[str]) -> Any:
        torch = self._torch
        missing = list(dict.fromkeys(t for t in texts if t not in self._cache))
        for start in range(0, len(missing), BATCH_SIZE):
            part = missing[start : start + BATCH_SIZE]
            encoded = self._tokenizer(
                part, padding=True, truncation=True, max_length=MAX_TOKENS, return_tensors="pt"
            )
            with torch.no_grad():
                found = self._model(**encoded).last_hidden_state[:, 0]
            found = torch.nn.functional.normalize(found, dim=-1)
            for text, vector in zip(part, found, strict=True):
                self._cache[text] = vector
        if len(self._cache) > 50_000:  # a long session: start again rather than grow
            kept = {t: self._cache[t] for t in texts}
            self._cache = kept
        return torch.stack([self._cache[t] for t in texts])

    def similarities(self, left: Sequence[str], right: Sequence[str]) -> list[list[float]]:
        if not left or not right:
            return [[] for _ in left]
        with self._lock:
            a, b = self._vectors(left), self._vectors(right)
        return (a @ b.T).tolist()


_SHARED: list[Embedder | None] = [None]
_STATUS: list[str] = ["not loaded"]
_LOCK = threading.Lock()


def shared() -> Embedder:
    """The embedder, loaded on first use and kept; `Lexical` if the model can't be loaded."""
    with _LOCK:
        if _SHARED[0] is None:
            try:
                _SHARED[0] = BgeSmall()
                _STATUS[0] = "ready"
            except Exception as error:  # not downloaded, or the weights don't match
                _SHARED[0] = Lexical()
                _STATUS[0] = f"unavailable ({type(error).__name__}); exact words only"
        return _SHARED[0]


def status() -> str:
    return _STATUS[0]


def use(embedder: Embedder | None) -> None:
    """Replace the shared embedder (tests, evaluation); None loads the model again on next use."""
    with _LOCK:
        _SHARED[0] = embedder
        _STATUS[0] = "ready" if embedder is not None else "not loaded"


@lru_cache(maxsize=1)
def available() -> bool:
    """True if the pinned model is in the cache, without loading it."""
    try:
        model_folder()
        return True
    except Exception:
        return False
