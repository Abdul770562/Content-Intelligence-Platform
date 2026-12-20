"""Build the human-labelled development set: sample statements, anonymise them, write workbooks.

Run from the repository root:

    uv run --project backend python evals/human/build.py

Everything goes to `evals/human/work/`, which Git ignores:
- `private/mapping.json`: anonymised IDs -> original IDs, categories, AI labels, sources, seeds.
  Never give it to a labeller.
- `blank/`: the three empty workbooks, with `media/` beside them.
- `send/<name>.zip`: what each person receives: their workbook, the media and the guide.
- `returned/`: where the filled workbooks go. This script never writes there.

The pool is the statements of Gate B sets 1 to 3 and of the MVP development, final and remediation
material. All of it is fictional and already in Git. Nothing comes from `evals/private/` or the
owner's own runs. The same seeds give byte-identical files.
"""

import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
sys.path[:0] = [str(HERE), str(EVALS / "mvp")]

import content  # noqa: E402
import content_final  # noqa: E402
import content_remediation  # noqa: E402
import labelling as lab  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

from groundwork.textcheck import count_words, is_first_person, normalise, numbers  # noqa: E402

SAMPLE_SIZE = 200
SAMPLE_SEED = 20261220
PACKET_SEED = 20261221
ORDER_SEEDS = {"owner": 1101, "labeller-1": 2202, "labeller-2": 3303}
OUT = HERE / "work"

GATE_B = [
    ("gate_b_1", "verification/gate_b/dataset.json"),
    ("gate_b_2", "verification/gate_b/dataset-2.json"),
    ("gate_b_3", "verification/gate_b/dataset-3.json"),
]
MVP = [("mvp_dev", content, "sources"), ("mvp_final", content_final, content_final.FOLDER)]
# Labels of a second AI model for Gate B set 3. Optional: the file isn't in Git.
REVIEW = EVALS / "verification" / "gate_b" / "independent-review-3-labels.csv"

KINDS = {"text": "Text", "pdf": "PDF document", "audio": "Recording", "image": "Image"}
PARTS = {
    "text": "Paragraph",
    "pdf": "Page",
    "audio": "Spoken part",
    "image": "Text in the image, part",
}
OWNERS = {"mine": "The author's own", "someone_else": "Someone else's"}


@dataclass
class Src:
    title: str
    ownership: str
    kind: str
    parts: list[str]
    file: str | None = None  # relative to evals/, for PDFs, recordings and images


@dataclass
class Packet:
    key: str
    dataset: str
    set: str
    sources: list[Src]


@dataclass
class Item:
    dataset: str
    original_id: str
    set: str
    packet: str
    text: str
    before: list[str]
    input_type: str
    category: str
    evidence: list[str]
    raw_ai: dict
    ai_label: str | None  # in the four-label schema, where the original label says which
    ai_basis: str
    ai_flagged: bool
    extra: dict = field(default_factory=dict)


def _figure_changed(text: str, evidence: list[str]) -> bool:
    """True if the statement has a number that its deciding source words don't have."""
    return bool(numbers(text) - numbers(" ".join(evidence)))


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]


def gate_b() -> tuple[list[Packet], list[Item]]:
    review = {}
    if REVIEW.is_file():
        with REVIEW.open(encoding="utf-8-sig", newline="") as f:
            review = {row["id"]: row["label"] for row in csv.DictReader(f)}
    packets, items = [], []
    for dataset, file in GATE_B:
        data = json.loads((EVALS / file).read_text(encoding="utf-8"))
        for s in data["sets"]:
            sources = [
                Src(x["title"], x["ownership"], "text", _paragraphs(x["text"]))
                for x in s["sources"]
            ]
            packets.append(Packet(f"{dataset}:{s['id']}", dataset, s["id"], sources))
        for st in data["statements"]:
            c, text, evidence = st["category"], st["text"], st["evidence"]
            if c == "supported":
                category = "first_person_true" if is_first_person(text) else "ordinary_true"
            elif c == "contradictory":
                category = "altered_figure" if _figure_changed(text, evidence) else "altered_fact"
            else:
                category = {
                    "unsupported": "invented_fact",
                    "misleading_paraphrase": "reworded",
                    "semantic_conflict": "reworded",
                    "sources_disagree": "conflict",
                    "author_confirmable": "first_person_invented",
                    "first_person_fabrication": "first_person_invented",
                }[c]
            extra = {"ai_review_label": review[st["id"]]} if st["id"] in review else {}
            items.append(
                Item(
                    dataset,
                    st["id"],
                    st["set"],
                    f"{dataset}:{st['set']}",
                    text,
                    [],
                    "text",
                    category,
                    evidence,
                    {"category": c, "expected": st["expected"], "note": st["note"]},
                    lab.FROM_APP[st["expected"]],
                    "expected",
                    st["expected"] != "supported",
                    extra,
                )
            )
    return packets, items


def mvp() -> tuple[list[Packet], list[Item]]:
    packets, items = [], []
    for dataset, module, folder in MVP:
        for kind, (sources, statements) in module.SETS.items():
            key = f"{dataset}:{kind}"
            packets.append(
                Packet(
                    key,
                    dataset,
                    kind,
                    [
                        Src(
                            s.title,
                            s.ownership,
                            kind,
                            list(s.parts),
                            None if kind == "text" else f"mvp/{folder}/{s.file}",
                        )
                        for s in sources
                    ],
                )
            )
            for n, st in enumerate(statements, start=1):
                ev = [st.evidence] if st.evidence else []
                if st.kind == "altered":
                    category = "altered_figure" if _figure_changed(st.text, ev) else "altered_fact"
                    label, basis = (
                        None,
                        "kind=altered: should be flagged; which flag isn't recorded",
                    )
                elif st.kind == "invented":
                    category = "first_person_invented"
                    label, basis = (
                        "needs_confirmation",
                        "kind=invented: I or we without a mine source",
                    )
                else:
                    first = st.kind == "own" or is_first_person(st.text)
                    category = "first_person_true" if first else "ordinary_true"
                    label, basis = "supported", f"kind={st.kind}"
                items.append(
                    Item(
                        dataset,
                        f"{dataset}/{kind}/{n:02d}",
                        kind,
                        key,
                        st.text,
                        [],
                        kind,
                        category,
                        ev,
                        {"kind": st.kind, "change": st.change},
                        label,
                        basis,
                        st.kind in ("altered", "invented"),
                    )
                )
    return packets, items


def remediation() -> tuple[list[Packet], list[Item]]:
    folder = EVALS / "mvp" / content_remediation.FOLDER
    packets = [
        Packet(
            f"mvp_remediation:{name}",
            "mvp_remediation",
            name,
            [
                Src(title, owner, "text", _paragraphs((folder / file).read_text(encoding="utf-8")))
                for file, title, owner in files
            ],
        )
        for name, files in content_remediation.SETS.items()
    ]
    items = []
    for n, st in enumerate(content_remediation.STATEMENTS, start=1):
        if st.category == "ordinary":
            if st.fine:
                category = "first_person_true" if is_first_person(st.text) else "ordinary_true"
            else:
                changed = _figure_changed(st.text, st.decisive)
                category = "altered_figure" if changed else "altered_fact"
        else:
            category = st.category
        items.append(
            Item(
                "mvp_remediation",
                f"mvp_remediation/{n:03d}",
                st.set,
                f"mvp_remediation:{st.set}",
                st.text,
                list(st.before),
                "text",
                category,
                list(st.decisive),
                {"category": st.category, "fine": st.fine, "note": st.note},
                "supported" if st.fine else None,
                "fine=True: a correct checker accepts it"
                if st.fine
                else "fine=False: should be flagged; which flag isn't recorded",
                not st.fine,
            )
        )
    return packets, items


def pool() -> tuple[dict[str, Packet], list[Item], list[str]]:
    """All statements once, in a fixed order, and the original IDs of duplicates left out."""
    packets: dict[str, Packet] = {}
    items: list[Item] = []
    for found_packets, found_items in (gate_b(), mvp(), remediation()):
        packets |= {p.key: p for p in found_packets}
        items += found_items
    seen, unique, duplicates = set(), [], []
    for item in items:
        key = (item.packet, normalise(item.text), normalise(" ".join(item.before)))
        if key in seen:
            duplicates.append(item.original_id)
        else:
            seen.add(key)
            unique.append(item)
    return packets, unique, duplicates


def sample(items: list[Item], size: int, seed: int) -> tuple[list[Item], dict[str, int]]:
    """Even category shares, as far as material allows; inside a category, input types in turn."""
    rng = random.Random(seed)
    by_category: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        by_category[item.category].append(item)
    categories = sorted(by_category)
    for c in categories:
        rng.shuffle(by_category[c])
    quota = dict.fromkeys(categories, 0)
    left = min(size, len(items))
    while left:
        open_ = [c for c in categories if quota[c] < len(by_category[c])]
        share = max(1, left // len(open_))
        for c in open_:
            add = min(share, len(by_category[c]) - quota[c], left)
            quota[c] += add
            left -= add
            if not left:
                break
    chosen = []
    for c in categories:
        by_type: dict[str, list[Item]] = defaultdict(list)
        for item in by_category[c]:
            by_type[item.input_type].append(item)
        queues = [by_type[t] for t in sorted(by_type)]
        picked: list[Item] = []
        while len(picked) < quota[c]:
            for queue in queues:
                if queue and len(picked) < quota[c]:
                    picked.append(queue.pop(0))
        chosen += picked
    rng.shuffle(chosen)
    return chosen, quota


# --- files


def _sources_rows(packets: dict[str, Packet], names: dict[str, str]) -> list[list[str]]:
    rows = []
    for key in sorted(names, key=names.get):
        packet = packets[key]
        for number, src in enumerate(packet.sources, start=1):
            media = f"media/{names[key]}-{number}{Path(src.file).suffix}" if src.file else ""
            for part, text in enumerate(src.parts, start=1):
                rows.append(
                    [
                        names[key],
                        str(number),
                        OWNERS[src.ownership],
                        KINDS[src.kind],
                        src.title,
                        f"{PARTS[src.kind]} {part}",
                        text,
                        media if part == 1 else "",
                    ]
                )
    return rows


def write_workbook(
    path: Path,
    order: list[str],
    items: dict[str, Item],
    names: dict[str, str],
    sources: list[list[str]],
) -> None:
    wb = Workbook()
    readme = wb.active
    readme.title = "Read me"
    for line in [
        "Groundwork statement labelling",
        "",
        "1. Read LABELLING_GUIDE.md before you start. It explains the four labels and the rules.",
        "2. In the Statements sheet, each row is one statement from a social media post.",
        "   'Sources' names its source packet, for example P03. Read that packet in the Sources",
        "   sheet. PDFs, images and recordings are in the media folder beside this file.",
        "   'Earlier in the post' is the text a reader saw just before the statement, if any.",
        "3. Choose one label in column E from the list. Notes are optional. In hard cases, name",
        "   the guide rule you used (R1 to R9) and say briefly why.",
        "4. Don't change IDs, statements or columns, and don't sort, add or delete rows.",
        "5. Work alone. Don't discuss statements with other labellers until all files are back.",
        "6. Save the file under the same name and send it back.",
    ]:
        readme.append([line])
    readme.column_dimensions["A"].width = 100

    sheet = wb.create_sheet(lab.STATEMENTS)
    sheet.append(lab.HEADERS)
    for sid in order:
        item = items[sid]
        sheet.append([sid, item.text, " ".join(item.before), names[item.packet], None, None])
    for column, width in zip("ABCDEF", (8, 60, 45, 9, 26, 45), strict=True):
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows(min_row=1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "B2"
    choice = DataValidation(
        type="list",
        formula1='"' + ",".join(lab.LABELS) + '"',
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="Not a label",
        error="Choose one of the four labels from the list.",
    )
    sheet.add_data_validation(choice)
    choice.add(f"E2:E{len(order) + 1}")

    shown = wb.create_sheet(lab.SOURCES)
    shown.append(
        ["Packet", "Source", "Whose material", "Type", "Title", "Part", "Text", "Original file"]
    )
    for row in sources:
        shown.append(row)
        if row[7]:
            shown.cell(shown.max_row, 8).hyperlink = row[7]
    for column, width in zip("ABCDEFGH", (8, 7, 16, 13, 30, 14, 90, 20), strict=True):
        shown.column_dimensions[column].width = width
    for row in shown.iter_rows(min_row=1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in shown[1]:
        cell.font = Font(bold=True)
    shown.freeze_panes = "A2"
    lab.save_workbook(wb, path)


def _zip(target: Path, files: list[tuple[str, Path]]) -> None:
    with zipfile.ZipFile(target, "w") as archive:
        for name, path in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out: Path = OUT, size: int = SAMPLE_SIZE) -> dict:
    """Write everything and return the mapping."""
    packets, items, duplicates = pool()
    chosen, quota = sample(items, size, SAMPLE_SEED)
    ids = {f"H{n:03d}": item for n, item in enumerate(chosen, start=1)}
    used = sorted({item.packet for item in chosen})
    random.Random(PACKET_SEED).shuffle(used)
    names = {key: f"P{n:02d}" for n, key in enumerate(used, start=1)}
    sources = _sources_rows(packets, names)

    blank, media, send, private = (out / d for d in ("blank", "blank/media", "send", "private"))
    for folder in (blank, media, send, private, out / "returned"):
        folder.mkdir(parents=True, exist_ok=True)
    copies: list[tuple[str, Path]] = []
    for key, name in names.items():
        for number, src in enumerate(packets[key].sources, start=1):
            if src.file:
                copy = media / f"{name}-{number}{Path(src.file).suffix}"
                shutil.copyfile(EVALS / src.file, copy)
                copies.append((f"media/{copy.name}", copy))

    orders, hashes = {}, {}
    for person, seed in ORDER_SEEDS.items():
        order = sorted(ids)
        random.Random(seed).shuffle(order)
        orders[person] = order
        path = blank / f"{person}.xlsx"
        write_workbook(path, order, ids, names, sources)
        hashes[person] = _sha(path)
        folder = f"groundwork-labelling-{person}"
        _zip(
            send / f"{person}.zip",
            [
                (f"{folder}/{person}.xlsx", path),
                (f"{folder}/LABELLING_GUIDE.md", HERE / "LABELLING_GUIDE.md"),
            ]
            + [(f"{folder}/{name}", file) for name, file in copies],
        )

    mapping = {
        "about": "Private. Links anonymised statements to their origin. Never give to a labeller.",
        "seeds": {"sample": SAMPLE_SEED, "packets": PACKET_SEED, "workbook_order": ORDER_SEEDS},
        "sample_size": len(chosen),
        "pool": dict(Counter(i.dataset for i in items)),
        "duplicates_excluded": duplicates,
        "quota": quota,
        "excluded_datasets": {
            "verification/dev-paraphrases.json": "not one of the sets named for this step",
            "evals/private and the owner's own runs": "private material",
        },
        "review_labels_found": REVIEW.is_file(),
        "workbook_sha256": hashes,
        "workbook_order": orders,
        "packets": {
            names[k]: {
                "origin": k,
                "sources": [asdict(s) | {"parts": len(s.parts)} for s in packets[k].sources],
                "words": sum(count_words(p) for s in packets[k].sources for p in s.parts),
            }
            for k in sorted(names, key=names.get)
        },
        "statements": [
            asdict(item) | {"anon_id": sid, "packet_id": names[item.packet]}
            for sid, item in ids.items()
        ],
    }
    (private / "mapping.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
    )
    return mapping


def summary(mapping: dict) -> str:
    rows = mapping["statements"]
    lines = [
        f"Sampled {len(rows)} statements from {sum(mapping['pool'].values())} unique ones; "
        f"{len(mapping['duplicates_excluded'])} duplicates excluded.",
        "By category: "
        + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r["category"] for r in rows).items())),
        "By input type: "
        + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r["input_type"] for r in rows).items())),
        "By origin: "
        + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r["dataset"] for r in rows).items())),
    ]
    words = sum(p["words"] for p in mapping["packets"].values())
    lines.append(
        f"{len(mapping['packets'])} source packets with {words} words of source text, "
        f"{sum(count_words(r['text']) for r in rows)} words of statements."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=OUT, help="output folder (default: work/)")
    args = parser.parse_args(argv)
    mapping = build(args.out)
    print(summary(mapping))
    print(f"Workbooks: {args.out / 'blank'}. Send: {args.out / 'send'}.")


if __name__ == "__main__":
    main()
