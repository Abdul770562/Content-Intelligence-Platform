"""Starts Groundwork on this computer only: python -m groundwork"""

from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from groundwork.api import create_app
from groundwork.config import SpeechSettings, data_folder, model_settings_from_env
from groundwork.db import Database
from groundwork.llm import OllamaModel
from groundwork.media import MediaReader
from groundwork.verify import ModelJudge
from groundwork.writer import Writer

# Built with "npm run build". Without it, only the API is available.
INTERFACE = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def main() -> None:
    model = OllamaModel(model_settings_from_env())
    media = MediaReader(model, SpeechSettings())
    app = create_app(
        Database(data_folder()), model, ModelJudge(model), model.problem, media, Writer(model)
    )
    if INTERFACE.is_dir():
        app.mount("/", StaticFiles(directory=INTERFACE, html=True), name="interface")
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
