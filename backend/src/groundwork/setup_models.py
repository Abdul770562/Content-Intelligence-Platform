"""Download and check the pinned models that Groundwork loads from the Hugging Face cache.

Run by `scripts/setup-models.ps1`. The application itself never downloads anything: it loads the
same files with `local_files_only=True` and checks the same SHA-256. A model already in the cache
whose weights match is left alone; one whose weights don't match is downloaded again; nothing is
reported as ready before its weights match the pinned digest.
"""

import hashlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from groundwork import embed, injection, verifier


class Pinned(NamedTuple):
    label: str
    repo: str
    revision: str
    files: tuple[str, ...]
    weights: str
    sha256: str


MODELS = (
    Pinned(
        "MiniCheck-Flan-T5-Large (independent verifier)",
        verifier.REPO,
        verifier.REVISION,
        verifier.FILES,
        verifier.WEIGHTS,
        verifier.WEIGHTS_SHA256,
    ),
    Pinned(
        "DeBERTa v3 prompt-injection classifier",
        injection.REPO,
        injection.REVISION,
        injection.FILES,
        injection.WEIGHTS,
        injection.WEIGHTS_SHA256,
    ),
    Pinned(
        "bge-small-en-v1.5 (word and sentence similarity, D-046)",
        embed.REPO,
        embed.REVISION,
        embed.FILES,
        embed.WEIGHTS,
        embed.WEIGHTS_SHA256,
    ),
)

Download = Callable[..., str]  # huggingface_hub.hf_hub_download, or a stand-in in tests


class SetupError(Exception):
    pass


def digest(path: Path) -> str:
    found = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            found.update(block)
    return found.hexdigest()


def _cached(model: Pinned, download: Download) -> Path | None:
    """The weights in the cache if every file of the pinned revision is there, else None."""
    try:
        paths = [
            download(model.repo, f, revision=model.revision, local_files_only=True)
            for f in model.files
        ]
    except Exception:  # not in the cache, or only part of it
        return None
    return Path(paths[model.files.index(model.weights)])


def ensure(model: Pinned, download: Download, say: Callable[[str], Any] = print) -> str:
    """Make sure one model is in the cache and verified. Returns "cached" or "downloaded"."""
    weights = _cached(model, download)
    if weights is not None and digest(weights) == model.sha256:
        say(f"{model.label}: already in the cache, SHA-256 matches.")
        return "cached"
    if weights is not None:
        say(f"{model.label}: cached weights don't match the pinned SHA-256; downloading again.")
    else:
        say(f"{model.label}: downloading {model.repo} at revision {model.revision[:8]}…")
    try:
        for name in model.files:
            download(
                model.repo,
                name,
                revision=model.revision,
                force_download=weights is not None and name == model.weights,
            )
    except Exception as error:
        raise SetupError(f"{model.label}: the download failed: {error}") from error
    weights = _cached(model, download)
    if weights is None:
        raise SetupError(f"{model.label}: the download is incomplete.")
    if (found := digest(weights)) != model.sha256:
        raise SetupError(
            f"{model.label}: SHA-256 mismatch after download ({found[:12]}…, expected "
            f"{model.sha256[:12]}…). Nothing is usable; delete the file and run setup again."
        )
    say(f"{model.label}: downloaded, SHA-256 matches.")
    return "downloaded"


def main(download: Download | None = None) -> int:
    if download is None:
        from huggingface_hub import hf_hub_download

        download = hf_hub_download
    failed = False
    for model in MODELS:
        try:
            ensure(model, download)
        except SetupError as error:
            print(f"FAILED: {error}", file=sys.stderr)
            failed = True
    if failed:
        print("Setup did not finish. Check the connection and run it again.", file=sys.stderr)
        return 1
    print("All models are ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
