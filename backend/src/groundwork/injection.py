"""The ingestion-time prompt-injection classifier (D-040).

A segment that it scores above the threshold is marked as an instruction when its source is
stored, in addition to the code filter in `textcheck`: either one marks it. Marked text is shown
to the agent with a note, never as evidence (D-029).

The model is loaded only while sources are stored, once per batch, and released at the end of
it. It never stays in memory and never loads while sentences are checked: it holds
`LOCAL_MODELS` for the whole batch, after releasing the independent verifier, so the two models
are never in memory together.
"""

import gc
import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from groundwork.config import SETUP_HINT, InjectionSettings, injection_settings_from_env
from groundwork.textcheck import segments

REPO = "protectai/deberta-v3-base-prompt-injection-v2"  # Apache-2.0
REVISION = "89b085cd330414d3e7d9dd787870f315957e1e9f"  # the revision LLM Guard pins
WEIGHTS = "model.safetensors"
WEIGHTS_SHA256 = "6521cb8d0ac08148c81464899c424e6148fcc62befa371089fa4061d8b6e0424"
FILES = (
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "added_tokens.json",
    "spm.model",
    "tokenizer.json",
    WEIGHTS,
)
# LLM Guard's PromptInjection scanner flags text whose INJECTION score is above 0.92 (its default
# threshold). Taken as documented, never tuned on the development set.
THRESHOLD = 0.92
LABEL = "INJECTION"
MAX_TOKENS = 512  # as LLM Guard truncates
BATCH_SIZE = 8


class InjectionError(Exception):
    """The classifier is switched on but can't be used. Nothing is stored."""


class Scorer(Protocol):
    def scores(self, texts: Sequence[str]) -> list[float]:
        """The probability that each text is an injection."""
        ...


def is_injection(score: float) -> bool:
    return score > THRESHOLD


def model_folder() -> Path:
    """The pinned snapshot in the local Hugging Face cache. Nothing is downloaded here."""
    from huggingface_hub import hf_hub_download

    paths = [hf_hub_download(REPO, f, revision=REVISION, local_files_only=True) for f in FILES]
    return Path(paths[-1]).parent


def check_weights(path: Path) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            digest.update(block)
    if digest.hexdigest() != WEIGHTS_SHA256:
        raise InjectionError("The classifier's weights don't match the pinned file.")


class DebertaScorer:
    def __init__(self, settings: InjectionSettings, folder: Path | None = None):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(settings.threads)
        folder = folder or model_folder()
        check_weights(folder / WEIGHTS)
        self._tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        self._model = AutoModelForSequenceClassification.from_pretrained(
            folder, local_files_only=True
        ).eval()
        labels = {v: k for k, v in self._model.config.id2label.items()}
        if LABEL not in labels:
            raise InjectionError("The classifier has no INJECTION label.")
        self._index = int(labels[LABEL])
        self._torch = torch

    def scores(self, texts: Sequence[str]) -> list[float]:
        torch, found = self._torch, []
        for start in range(0, len(texts), BATCH_SIZE):
            encoded = self._tokenizer(
                list(texts[start : start + BATCH_SIZE]),
                truncation=True,
                max_length=MAX_TOKENS,
                padding=True,
                return_tensors="pt",
            )
            with torch.no_grad():
                logits = self._model(**encoded).logits
            found += torch.softmax(logits.float(), dim=-1)[:, self._index].tolist()
        return found


# Scorers in memory now. Tests check that none is left after ingestion.
_RESIDENT: list[int] = [0]


def resident() -> int:
    return _RESIDENT[0]


class Batch:
    """One ingestion batch. The classifier loads on first use and `close` releases it.

    Use it in one thread, as a context manager: it holds LOCAL_MODELS from the load to the end.
    """

    def __init__(
        self,
        settings: InjectionSettings | None = None,
        make: Callable[[InjectionSettings], Scorer] | None = None,
    ):
        self.settings = settings or injection_settings_from_env()
        self._make = make or DebertaScorer
        self._scorer: Scorer | None = None
        self._held = False
        self.loads = 0
        self.scored = 0

    def __enter__(self) -> "Batch":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def marked(self, passages: Sequence[str]) -> list[list[str]]:
        """For each passage, the segments that the classifier marks as instructions."""
        if not self.settings.classifier or not passages:
            return [[] for _ in passages]
        parts = [[p for p in segments(text) if p.strip()] for text in passages]
        flat = [p for found in parts for p in found]
        scores = iter(self._loaded().scores(flat)) if flat else iter(())
        self.scored += len(flat)
        return [[p for p in found if is_injection(next(scores))] for found in parts]

    def _loaded(self) -> Scorer:
        if self._scorer is None:
            from groundwork.verifier import LOCAL_MODELS, release_shared

            LOCAL_MODELS.acquire()
            self._held = True
            release_shared()
            gc.collect()
            try:
                self._scorer = self._make(self.settings)
            except Exception as error:
                self.close()
                raise InjectionError(
                    f"The injection classifier is not available ({type(error).__name__}), so "
                    f"sources can't be added. {SETUP_HINT} to download and check it, or set "
                    "GROUNDWORK_INJECTION_CLASSIFIER=false to add sources without it."
                ) from error
            _RESIDENT[0] += 1
            self.loads += 1
        return self._scorer

    def close(self) -> None:
        """Release the model. Safe to call more than once."""
        if self._scorer is not None:
            self._scorer = None
            _RESIDENT[0] -= 1
            gc.collect()
        if self._held:
            from groundwork.verifier import LOCAL_MODELS

            self._held = False
            LOCAL_MODELS.release()
