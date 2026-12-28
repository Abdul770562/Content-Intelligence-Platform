"""Turns images and recordings into passages, with the local models.

The text of an image, an AI's notes on what it shows, and speech are kept as different kinds of
passages. All of it is what a model read or heard, so it can contain mistakes. The notes only help
to find an image: a sentence about what can be seen is compared with the image itself.
"""

import base64
import io
import re
from collections.abc import Callable, Iterator, Sequence
from fractions import Fraction
from functools import cache
from importlib.resources import files
from pathlib import PurePath
from typing import Any, Literal, NamedTuple

import av
import numpy as np
from pydantic import BaseModel, Field

from groundwork.config import SpeechSettings
from groundwork.ingest import Extracted, IngestError, Passage, split_passages
from groundwork.llm import JsonModel, ModelError, ModelTimeout
from groundwork.sources import EvidenceKind
from groundwork.textcheck import MAX_NAME_HINTS, normalise

PROMPT = files("groundwork").joinpath("prompts/image.md").read_text(encoding="utf-8")

# The format is fixed by the extension. If FFmpeg could choose it, a playlist with a false name
# could make it open other files or addresses.
IMAGES = {".png": "png_pipe", ".jpg": "jpeg_pipe", ".jpeg": "jpeg_pipe", ".webp": "webp_pipe"}
RECORDINGS = {".mp3": "mp3", ".wav": "wav", ".m4a": "mov", ".mp4": "mov", ".ogg": "ogg"}
MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
}
MAX_PIXELS = 50_000_000
MAX_SIDE = 1_600  # larger images are scaled down, so that they fit into the model's context
IMAGE_SECONDS = 90
VALUE_NOTE = "The image shows the value"  # starts the note about a labelled value
IMAGE_READING = 3  # raised when images are described better, so that adding one again updates it
_RATE = 16_000  # samples per second that the speech model expects


class LabelledValue(BaseModel):
    label: str
    value: str


class ImageReading(BaseModel):
    """The model fills this in from top to bottom: what is written, shown, and only guessed."""

    kind: Literal["photo", "screenshot", "chart", "diagram", "document", "other"]
    visible_text: list[str] = Field(max_length=200)
    labelled_values: list[LabelledValue] = Field(max_length=60)
    description: list[str] = Field(max_length=6)
    guesses: list[str] = Field(default=[], max_length=6)  # a place to put them, never stored


class Word(NamedTuple):
    text: str  # with the space before it
    start: float
    end: float


# Gives the language and the words. Called as (sound) or, with names to listen for, (sound, prompt).
Transcriber = Callable[..., tuple[str, list[Word]]]


class MediaReader:
    def __init__(
        self, model: JsonModel, speech: SpeechSettings, transcribe: Transcriber | None = None
    ):
        self._model = model
        self._speech = speech
        self._transcribe = transcribe or _whisper(speech.name)

    def reads(self, file_name: str) -> bool:
        return PurePath(file_name).suffix.lower() in MEDIA_TYPES

    def read(self, data: bytes, file_name: str, names: Sequence[str] = ()) -> Extracted:
        """`names` come from the other sources added with a recording (Step 16): the speech model
        is told to expect them. They change what it hears, never the evidence after it."""
        if not data:
            raise IngestError("The file is empty.")
        extension = PurePath(file_name).suffix.lower()
        if extension in IMAGES:
            return self._read_image(data, IMAGES[extension])
        return self._read_recording(data, RECORDINGS[extension], names)

    def _read_image(self, data: bytes, kind: str) -> Extracted:
        picture, size = prepare_image(data, kind)
        question = {
            "role": "user",
            "content": "Read this image.",
            "images": [base64.b64encode(picture).decode()],
        }
        messages = [{"role": "system", "content": PROMPT}, question]
        try:
            reading = self._model.ask_json(messages, ImageReading, IMAGE_SECONDS, 4_096)
        except ModelTimeout as error:
            raise IngestError("The local model took too long to read the image.") from error
        except ModelError as error:
            raise IngestError(f"The local model couldn't read the image. {error}") from error
        text, passages = image_passages(reading)
        if not passages:
            raise IngestError("The local model found nothing to describe in the image.")
        details = {"width": size[0], "height": size[1], "reading": IMAGE_READING}
        details["image_kind"] = reading.kind
        return Extracted("image", text, passages, details)

    def _read_recording(self, data: bytes, kind: str, names: Sequence[str] = ()) -> Extracted:
        sound = decode_sound(data, kind, self._speech.max_seconds)
        names = list(names)[:MAX_NAME_HINTS]
        if names:
            language, words = self._transcribe(sound, f"Names: {', '.join(names)}.")
        else:
            language, words = self._transcribe(sound)
        if language != "en":
            raise IngestError(f"The recording seems to be in another language ({language}).")
        text, passages = speech_passages(words)
        if not passages:
            raise IngestError("No speech was found in the recording.")
        details: dict[str, Any] = {
            "seconds": round(len(sound) / _RATE, 1),
            "speech_model": self._speech.name,
        }
        if names:
            details["name_hints"] = names
        return Extracted("audio", text, passages, details)


# --- images


def prepare_image(data: bytes, kind: str) -> tuple[bytes, tuple[int, int]]:
    """Check an image, turn it upright and scale it down if needed. Also gives its size."""
    try:
        with av.open(io.BytesIO(data), format=kind) as container:
            codec = container.streams.video[0].codec_context
            if codec.width * codec.height > MAX_PIXELS:
                raise IngestError("The image is too large. The limit is 50 megapixels.")
            frame = next(container.decode(video=0))
    except IngestError:
        raise
    except Exception as error:  # FFmpeg raises many types for damaged files
        raise IngestError("The image is damaged or isn't what its extension says.") from error
    width, height = frame.width, frame.height
    turns = round(frame.rotation / 90) % 4  # phones often store photos on their side
    scale = min(1, MAX_SIDE / max(width, height))
    if scale == 1 and not turns and kind != "webp_pipe":
        return data, (width, height)
    frame = frame.reformat(
        width=max(1, round(width * scale)), height=max(1, round(height * scale)), format="rgb24"
    )
    pixels = np.ascontiguousarray(np.rot90(frame.to_ndarray(), turns))
    upright = av.VideoFrame.from_ndarray(pixels, format="rgb24")
    encoder: Any = av.CodecContext.create("png", "w")
    encoder.width, encoder.height, encoder.pix_fmt = upright.width, upright.height, "rgb24"
    encoder.time_base = Fraction(1, 1)
    packets = [*encoder.encode(upright), *encoder.encode(None)]
    size = (height, width) if turns % 2 else (width, height)
    return b"".join(map(bytes, packets)), size


def image_passages(reading: ImageReading) -> tuple[str, list[Passage]]:
    """Text in the image first, then what the AI says about it, marked as such."""
    written = _blocks(reading.visible_text)
    seen = normalise(" ".join(written))
    described = [
        f'{VALUE_NOTE} "{v.value.strip()}" for "{v.label.strip()}".'
        for v in reading.labelled_values
        # A label or value that isn't in the text was made up.
        if all(part.strip() and normalise(part.strip()) in seen for part in (v.label, v.value))
    ]
    # Figures belong to the text. A description that repeats them may change their meaning.
    described += [d.strip() for d in reading.description if d.strip() and not re.search(r"\d", d)]
    text = ""
    passages: list[Passage] = []
    kinds: list[tuple[list[str], EvidenceKind]] = [
        (written, "visible_text"),
        (described, "ai_description"),
    ]
    for blocks, kind in kinds:
        for block in blocks:
            for passage in split_passages(block, len(text)):
                passage.kind = kind
                passages.append(passage)
            text += block + "\n\n"
    return text, passages


def _blocks(lines: list[str]) -> list[str]:
    """Join what belongs together: a sentence that wraps, and a row of bare numbers on an axis."""
    blocks: list[str] = []
    for line in (" ".join(line.split()) for line in lines):
        if not line:
            continue
        before = blocks[-1] if blocks else ""
        wraps = before[-1:] not in (".", "!", "?", ":") and line[0].islower()
        axis = _is_bare(before) and _is_bare(line)
        if before and (wraps or axis):
            blocks[-1] = f"{before} {line}"
        else:
            blocks.append(line)
    return blocks


def _is_bare(text: str) -> bool:
    return bool(re.fullmatch(r"[\d.,%\s–-]+", text))


# --- recordings


def decode_sound(data: bytes, kind: str, max_seconds: int) -> np.ndarray:
    """The recording as one channel of samples between -1 and 1."""
    parts: list[np.ndarray] = []
    length = 0
    try:
        with av.open(io.BytesIO(data), format=kind) as container:
            if kind == "mov" and container.streams.video:
                raise IngestError("This is a video. Only recordings of sound can be added.")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=_RATE)
            for frame in _and_end(container.decode(audio=0)):
                for part in resampler.resample(frame):
                    parts.append(part.to_ndarray().reshape(-1))
                    length += len(parts[-1])
                if length > max_seconds * _RATE:
                    minutes = max_seconds // 60
                    raise IngestError(f"The recording is longer than {minutes} minutes.")
    except IngestError:
        raise
    except Exception as error:
        raise IngestError("The recording is damaged or isn't what its extension says.") from error
    if not length:
        raise IngestError("There is no sound in the recording.")
    return np.concatenate(parts).astype(np.float32) / 32_768


def _and_end(frames: Iterator[Any]) -> Iterator[Any]:
    """The frames, then None, which makes the resampler return what it still holds."""
    yield from frames
    yield None


def speech_passages(words: list[Word]) -> tuple[str, list[Passage]]:
    """One passage per spoken sentence, with the time of its first and last word."""
    text = ""
    places: list[tuple[int, int, Word]] = []
    for word in words:
        start = len(text)
        text += word.text if text else word.text.lstrip()
        places.append((start, len(text), word))
    passages = split_passages(text)
    for passage in passages:
        inside = [w for start, end, w in places if start < passage.end and end > passage.start]
        passage.kind = "speech"
        passage.start_seconds = round(inside[0].start, 2)
        passage.end_seconds = round(inside[-1].end, 2)
    return text, passages


def _whisper(name: str) -> Transcriber:
    """faster-whisper on the CPU, so that the GPU stays free for the language model."""

    @cache
    def load() -> Any:
        from faster_whisper import WhisperModel  # slow to import, and rarely needed

        try:
            return WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True)
        except Exception as error:
            raise IngestError(
                f"The speech model {name!r} isn't on this computer, so recordings can't be read."
            ) from error

    def transcribe(sound: np.ndarray, prompt: str = "") -> tuple[str, list[Word]]:
        segments, info = load().transcribe(
            sound, word_timestamps=True, vad_filter=True, initial_prompt=prompt or None
        )
        words = [Word(w.word, float(w.start), float(w.end)) for s in segments for w in s.words]
        return info.language, words

    return transcribe
