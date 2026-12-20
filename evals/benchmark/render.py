"""Render generated sources into files with the project's conventions (evals/mvp/build.py).

text -> .txt; pdf -> Edge prints one page per passage; docx -> python-docx, one paragraph per
passage; image -> Edge screenshots handwritten-style notes (the author's) or a poster (someone
else's); audio -> the Windows voices read the passages (David for the author, Zira for others),
encoded as .m4a. An existing file is kept, never overwritten, so an interrupted render resumes.
"""

import html
import importlib.util
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MVP = HERE.parent / "mvp"
EXTENSIONS = {"text": ".txt", "pdf": ".pdf", "docx": ".docx", "image": ".png", "audio": ".m4a"}


def _mvp_build():
    sys.path.insert(0, str(MVP))
    loaded = importlib.util.spec_from_file_location("mvp_build", MVP / "build.py")
    module = importlib.util.module_from_spec(loaded)
    loaded.loader.exec_module(module)
    return module


def _as_mvp_source(source: dict, file: str):
    import content

    return content.Source(file, source["title"], source["ownership"], list(source["parts"]))


def page(source: dict) -> tuple[str, str]:
    """HTML for an image source, and the window size Edge should screenshot."""
    lines = sum(1 + len(p) // 48 for p in source["parts"])
    body = "".join(f"<p>{html.escape(p)}</p>" for p in source["parts"])
    title = html.escape(source["title"])
    if source["ownership"] == "mine":
        style = (
            "body{margin:0;padding:40px 60px;background:#fbf6e6;font:28px/1.6 'Segoe Print';"
            "color:#1d2b55}h1{font-size:38px}"
        )
        size = f"1100,{220 + lines * 48}"
    else:
        style = (
            "body{margin:0;padding:30px 50px;background:#fff7e0;color:#222;"
            "font:26px/1.45 'Segoe UI'}h1{font-size:56px;margin:0;color:#b3261e}"
        )
        size = f"1000,{240 + lines * 42}"
    return f"<!doctype html><meta charset=utf-8><style>{style}</style><h1>{title}</h1>{body}", size


def docx_bytes(source: dict) -> bytes:
    from docx import Document

    document = Document()
    document.add_heading(source["title"], level=1)
    for part in source["parts"]:
        document.add_paragraph(part)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def render_all(sources: list[dict], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    build = None
    made = []
    for source in sources:
        kind = source["modality"]
        target = folder / f"{source['id']}{EXTENSIONS[kind]}"
        made.append(target)
        if target.exists():
            continue
        if kind == "text":
            target.write_text("\n\n".join(source["parts"]) + "\n", encoding="utf-8", newline="\n")
        elif kind == "docx":
            target.write_bytes(docx_bytes(source))
        else:
            build = build or _mvp_build()
            if kind == "pdf":
                build.pdf(_as_mvp_source(source, target.name), target)
            elif kind == "audio":
                build.speech(_as_mvp_source(source, target.name), target)
            else:
                markup, size = page(source)
                build.edge(
                    markup, f"--screenshot={target}", f"--window-size={size}", "--hide-scrollbars"
                )
    return made
