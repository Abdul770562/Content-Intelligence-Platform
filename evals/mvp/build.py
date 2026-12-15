"""Make the source files from content.py, with programs that Windows already has.

    uv run --project backend python evals/mvp/build.py            # development material
    uv run --project backend python evals/mvp/build.py final      # final test, content_final.py

Edge prints the PDFs and images. The Windows voices read the voice notes, so the recordings are
synthetic until a person records the scripts in VOICE-NOTES.md.
"""

import html
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import av
import content
import content_final
from content import Source

EDGE = Path(os.environ["PROGRAMFILES(X86)"]) / "Microsoft/Edge/Application/msedge.exe"
VOICES = {"mine": "Microsoft David Desktop", "someone_else": "Microsoft Zira Desktop"}


def edge(page: str, *options: str) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file = Path(folder) / "page.html"
        file.write_text(page, encoding="utf-8")
        profile = f"--user-data-dir={folder}/profile"
        command = [EDGE, "--headless", "--disable-gpu", profile, *options, file.as_uri()]
        subprocess.run(command, check=True, capture_output=True, timeout=90)


def pdf(source: Source, target: Path) -> None:
    pages = "".join(
        f"<section>{f'<h1>{html.escape(source.title)}</h1>' if n == 0 else ''}"
        f"<p>{html.escape(part)}</p></section>"
        for n, part in enumerate(source.parts)
    )
    style = (
        "section{break-after:page}section:last-child{break-after:auto}"
        "body{font:14pt/1.6 Georgia}h1{font-size:22pt}"
    )
    page = f"<!doctype html><meta charset=utf-8><style>{style}</style>{pages}"
    edge(page, "--no-pdf-header-footer", f"--print-to-pdf={target}")


def swim_log(source: Source) -> str:
    title, *lines = source.parts
    rows = "".join(f"<p>{html.escape(line)}</p>" for line in lines)
    return (
        "<!doctype html><meta charset=utf-8><style>body{margin:0;padding:40px 60px;"
        "background:#fbf6e6;font:30px/1.7 'Segoe Print';color:#1d2b55}h1{font-size:40px}</style>"
        f"<h1>{html.escape(title)}</h1>{rows}"
    )


def poster(source: Source) -> str:
    name, season, hours, chart, *months, sauna, water, quote = source.parts
    bars = ""
    for month in months:
        label, value = month.split()
        bars += (
            f"<div class=bar><b>{value}</b><i style='height:{int(value) // 2}px'></i>"
            f"<span>{label}</span></div>"
        )
    ring = "".join(
        f"<circle cx=100 cy=100 r=70 fill=none stroke={colour} stroke-width=36 {dash}/>"
        for colour, dash in (("white", ""), ("#d22", "stroke-dasharray='55 55'"))
    )
    ladder = "<path d='M260 20V190M320 20V190M260 60H320M260 100H320M260 140H320' "
    ladder += "stroke=#f2c200 stroke-width=10 fill=none />"
    style = (
        "body{margin:0;padding:30px 50px;background:#0b6e8f;color:#fff;font:26px/1.4 'Segoe UI'}"
        "h1{font-size:64px;margin:0}.chart{display:flex;gap:40px;align-items:flex-end;"
        "background:#fff;color:#123;padding:20px 40px;margin:10px 0}"
        ".bar{text-align:center}.bar i{display:block;width:90px;margin:auto;background:#0b6e8f}"
    )
    return (
        f"<!doctype html><meta charset=utf-8><style>{style}</style><h1>{name}</h1>"
        f"<div>{season}</div><p>{hours}</p><b>{chart}</b><div class=chart>{bars}</div>"
        f"<p>{sauna}</p><p>{water}</p><p><em>{quote}</em></p>"
        f"<svg width=360 height=200>{ring}{ladder}</svg>"
    )


def race_poster(source: Source) -> str:
    name, date, start, chart, *years, entry, parking, quote = source.parts
    rows = ""
    for year in years:
        label, value = year.split()
        rows += (
            f"<div class=row><span>{label}</span><i style='width:{int(value)}px'></i>"
            f"<b>{value}</b></div>"
        )
    trees = "".join(
        f"<rect x={x - 8} y=110 width=16 height=60 fill=#6b4423 />"
        f"<circle cx={x} cy=75 r=48 fill=#2e7d32 />"
        for x in (120, 260, 400)
    )
    sun = "<circle cx=660 cy=60 r=40 fill=#ffb300 />"
    river = "<rect x=0 y=170 width=800 height=40 fill=#2a7de1 />"
    style = (
        "body{margin:0;padding:30px 50px;background:#fff7e0;color:#222;font:26px/1.4 'Segoe UI'}"
        "h1{font-size:68px;margin:0;color:#b3261e}.row{display:flex;gap:16px;align-items:center}"
        ".row i{display:block;height:30px;background:#b3261e}"
    )
    return (
        f"<!doctype html><meta charset=utf-8><style>{style}</style><h1>{name}</h1>"
        f"<div>{date}</div><div>{start}</div><p><b>{chart}</b></p>{rows}"
        f"<p>{entry}</p><p>{parking}</p><p><em>{quote}</em></p>"
        f"<svg width=800 height=210>{sun}{trees}{river}</svg>"
    )


IMAGES = {
    "swim-log.png": (swim_log, "1100,780"),
    "lido-poster.png": (poster, "900,1130"),
    "run-diary.png": (swim_log, "1250,860"),
    "race-poster.png": (race_poster, "900,1010"),
}


def image(source: Source, target: Path) -> None:
    draw, size = IMAGES[source.file]
    page = draw(source)
    edge(page, f"--screenshot={target}", f"--window-size={size}", "--hide-scrollbars")


def speech(source: Source, target: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        text, sound = Path(folder) / "text.txt", Path(folder) / "sound.wav"
        text.write_text("\n\n".join(source.parts), encoding="utf-8")
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SelectVoice('{VOICES[source.ownership]}'); $s.SetOutputToWaveFile('{sound}');"
            f"$s.Speak([IO.File]::ReadAllText('{text}')); $s.Dispose()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True
        )
        with av.open(str(sound)) as spoken, av.open(str(target), "w", format="mp4") as out:
            stream = out.add_stream("aac", rate=44_100)
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=44_100)
            stream.codec_context.layout = "mono"
            for frame in spoken.decode(audio=0):
                for part in resampler.resample(frame):
                    out.mux(stream.encode(part))
            out.mux(stream.encode(None))


def main() -> None:
    material = content_final if "final" in sys.argv else content
    folder = Path(__file__).parent / getattr(material, "FOLDER", "sources")
    folder.mkdir(exist_ok=True)
    for source in [s for sources, _ in material.SETS.values() for s in sources] + [material.FLYER]:
        target = folder / source.file
        if target.suffix == ".txt":
            target.write_text("\n\n".join(source.parts) + "\n", encoding="utf-8", newline="\n")
        else:
            {".pdf": pdf, ".png": image, ".m4a": speech}[target.suffix](source, target)
        print(f"{target.name}: {target.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
