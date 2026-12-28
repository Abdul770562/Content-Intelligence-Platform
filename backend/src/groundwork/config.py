"""Model names and limits. Values can be overridden with GROUNDWORK_* environment variables."""

import os
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ModelSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = "qwen3.5:4b"
    base_url: str = "http://127.0.0.1:11434"
    num_ctx: int = Field(default=16_384, ge=2_048)
    max_output_tokens: int = Field(default=3_072, ge=128)
    call_timeout_s: float = Field(default=90, gt=0)
    think: bool = True
    temperature: float = 0.6
    top_p: float = 0.95
    top_k: int = 20
    seed: int = 0

    @field_validator("base_url")
    @classmethod
    def _local_only(cls, value: str) -> str:
        if urlparse(value).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("the model runtime must run on this computer")
        return value.rstrip("/")


class SpeechSettings(BaseModel):
    """The speech model is only loaded from this computer, never downloaded."""

    model_config = ConfigDict(frozen=True)

    name: str = "base"
    max_seconds: int = Field(default=900, ge=1)


class Limits(BaseModel):
    """Enforced by the runner, outside the model."""

    model_config = ConfigDict(frozen=True)

    max_steps: int = Field(default=20, ge=1)
    max_searches: int = Field(default=8, ge=0)
    max_draft_saves: int = Field(default=4, ge=1)
    max_repairs: int = Field(default=3, ge=0)
    max_revisions: int = Field(default=6, ge=0)
    max_revisions_per_sentence: int = Field(default=2, ge=0)
    max_invalid_in_a_row: int = Field(default=3, ge=1)
    max_run_seconds: float = Field(default=600, gt=0)
    max_result_chars: int = Field(default=6_000, ge=500)


# Step 16: what a missing or damaged pinned model asks the author to do.
SETUP_HINT = (
    "From the Groundwork folder, run: "
    "powershell -ExecutionPolicy Bypass -File scripts/setup-models.ps1"
)


class ContextSettings(BaseModel):
    """Contextual chunks (D-035). Each flag adds one thing wherever passages are shown to a model:
    a location header, a section note, or neighbouring sentences. All off by default."""

    model_config = ConfigDict(frozen=True)

    headers: bool = False
    headers_pdf_only: bool = False  # Step 16: location headers only on PDF passages
    section_notes: bool = False
    neighbour_windows: bool = False
    window_sentences: int = Field(default=2, ge=0, le=2)

    @property
    def active(self) -> bool:
        return self.headers or self.section_notes or self.neighbour_windows


VerifierMode = Literal["qwen", "verifier_only", "either_flags", "verifier_clears"]


class VerifierSettings(BaseModel):
    """The independent verifier (D-036). `qwen` is the checker as before and never loads the
    model. `threads` caps PyTorch's CPU threads, so that the agent and Ollama stay
    responsive."""

    model_config = ConfigDict(frozen=True)

    mode: VerifierMode = "verifier_clears"  # the only mode that qualified (D-036)
    threads: int = Field(default=4, ge=1, le=32)
    timeout_s: float = Field(default=60, gt=0)


class InjectionSettings(BaseModel):
    """The ingestion-time injection classifier (D-040). On by default; without its model in the
    local cache, sources can't be added until it is there or this is switched off. Its threshold
    is fixed in `groundwork.injection`, never configured, so that it can't be tuned."""

    model_config = ConfigDict(frozen=True)

    classifier: bool = True
    threads: int = Field(default=4, ge=1, le=32)


def injection_settings_from_env() -> InjectionSettings:
    values = {
        field: os.environ[key]
        for field in InjectionSettings.model_fields
        if (key := f"GROUNDWORK_INJECTION_{field.upper()}") in os.environ
    }
    return InjectionSettings.model_validate(values)


def spotlight_from_env() -> bool:
    """`GROUNDWORK_SPOTLIGHT`: mark source text in prompts as data (D-040). Off by default."""
    value = os.environ.get("GROUNDWORK_SPOTLIGHT", "false").strip().lower()
    if value not in ("true", "false", "1", "0", "yes", "no", "on", "off"):
        raise ValueError("GROUNDWORK_SPOTLIGHT must be true or false")
    return value in ("true", "1", "yes", "on")


def decompose_from_env() -> bool:
    """`GROUNDWORK_DECOMPOSE`: check sentences that state several facts fact by fact (D-037).
    Off by default."""
    value = os.environ.get("GROUNDWORK_DECOMPOSE", "false").strip().lower()
    if value not in ("true", "false", "1", "0", "yes", "no", "on", "off"):
        raise ValueError("GROUNDWORK_DECOMPOSE must be true or false")
    return value in ("true", "1", "yes", "on")


class WordLimits(BaseModel):
    """How long a run's draft should be. A bound that is left out doesn't apply."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_words: int | None = Field(default=None, ge=1)
    max_words: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.min_words and self.max_words and self.min_words > self.max_words:
            raise ValueError("min_words must not be greater than max_words")
        return self


# The default before platforms were added (D-034). The frozen evaluations still use it.
LINKEDIN_POST = WordLimits(min_words=50, max_words=400)


class Shape(BaseModel):
    """What a platform allows beyond the word count. A part is a post of a thread or a slide.

    A draft's paragraphs are its parts when `max_parts` is set.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_chars: int | None = Field(default=None, ge=1)  # the whole text, hashtags included
    min_parts: int | None = Field(default=None, ge=1)
    max_parts: int | None = Field(default=None, ge=1)
    part_max_chars: int | None = Field(default=None, ge=1)
    part_max_words: int | None = Field(default=None, ge=1)
    part_label: str = "part"


def model_settings_from_env() -> ModelSettings:
    values = {
        field: os.environ[key]
        for field in ModelSettings.model_fields
        if (key := f"GROUNDWORK_MODEL_{field.upper()}") in os.environ
    }
    return ModelSettings.model_validate(values)


# Step 16 (D-042): location headers on PDF passages are on by default; the class itself keeps every
# flag off, as the evaluations' baseline.
DEFAULT_CONTEXT = {"headers": True, "headers_pdf_only": True}


def context_settings_from_env() -> ContextSettings:
    values: dict[str, object] = dict(DEFAULT_CONTEXT)
    values |= {
        field: os.environ[key]
        for field in ContextSettings.model_fields
        if (key := f"GROUNDWORK_CONTEXT_{field.upper()}") in os.environ
    }
    return ContextSettings.model_validate(values)


def verifier_settings_from_env() -> VerifierSettings:
    values = {
        field: os.environ[key]
        for field in VerifierSettings.model_fields
        if (key := f"GROUNDWORK_VERIFIER_{field.upper()}") in os.environ
    }
    return VerifierSettings.model_validate(values)


def data_folder() -> Path:
    """Where the database and original files are kept. Excluded from Git."""
    default = Path(__file__).resolve().parents[3] / "data"
    return Path(os.environ.get("GROUNDWORK_DATA_DIR", default))
