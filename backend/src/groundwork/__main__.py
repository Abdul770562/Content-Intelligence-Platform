"""Starts Groundwork on this computer only: python -m groundwork"""

import threading
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from groundwork import embed, verifier
from groundwork.api import create_app
from groundwork.config import (
    SpeechSettings,
    data_folder,
    model_settings_from_env,
    verifier_settings_from_env,
)
from groundwork.db import Database
from groundwork.facts import FactExtractor
from groundwork.llm import OllamaModel
from groundwork.media import MediaReader
from groundwork.notes import model_id
from groundwork.verify import ModelJudge
from groundwork.writer import Writer

# Built with "npm run build". Without it, only the API is available.
INTERFACE = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def _load_verifier() -> None:
    verifier.shared().ensure_ready()  # a failure is kept, and checks go on without it, as before


def main() -> None:
    model = OllamaModel(model_settings_from_env())
    media = MediaReader(model, SpeechSettings())
    facts = FactExtractor(model, model_id(model))  # the fact graph (D-046)
    app = create_app(
        Database(data_folder(), facts=facts),
        model,
        ModelJudge(model),
        model.problem,
        media,
        Writer(model),
    )
    if INTERFACE.is_dir():
        app.mount("/", StaticFiles(directory=INTERFACE, html=True), name="interface")
    # The small embedding model loads once, in the background, and stays (D-046, D-047), and so
    # does MiniCheck when it is on, instead of during the first run's checks (D-048).
    threading.Thread(target=embed.shared, name="embedding", daemon=True).start()
    if verifier_settings_from_env().mode != "qwen":
        threading.Thread(target=_load_verifier, name="minicheck", daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
