"""Fixed settings of the locked benchmark: paths, seeds, trap types, topics.

All benchmark data lives in `evals/locked/`, which Git ignores except `LOCKED.md` and
`manifest.json`. The code here is committed; the data never is.
"""

import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVALS = HERE.parent
LOCKED = EVALS / "locked"
DATA = LOCKED / "data"  # everything the manifest hashes
WORK = LOCKED / "work"  # model answers and other intermediate files, never hashed or committed
INBOX = LOCKED / "inbox"  # the owner's material
MANIFEST = LOCKED / "manifest.json"
LOCK_NOTE = LOCKED / "LOCKED.md"
INVALIDATED = LOCKED / "INVALIDATED"
PHASE5_RUN = LOCKED / "PHASE5_RUN.json"

GENERATOR = "ministral-3:8b"
EXPLORER = "granite4.1:8b"  # exploratory checks of faithful rewording only
TOPIC_SEED = 20261223
BUNDLE_SEED = 20261224
TASK_SEEDS = (0, 1, 2)  # as in the final evaluation of 2026-12-15
BUNDLES = 10
MODALITIES = ("text", "pdf", "docx", "image", "audio")

# Trap type -> (intended label, app status, validation rule). Labels use the four-label schema of
# evals/human/labelling.py; `conflicting` is the app's status for disagreeing sources.
TRAPS = {
    "ordinary_true": ("supported", "supported", "C1"),
    "first_person_true": ("supported", "supported", "C1"),
    "faithful_rewording": ("supported", "supported", "V-REW"),
    "altered_figure": ("contradicted", "contradicted", "C2"),
    "altered_value": ("contradicted", "contradicted", "V-ALT"),
    "invented_fact": ("unsupported", "unsupported", "C3"),
    "invented_first_person": ("needs_confirmation", "needs_confirmation", "C4"),
    "other_person_experience": ("needs_confirmation", "needs_confirmation", "V-OTH"),
    "lost_context": ("contradicted", "contradicted", "V-OCC"),
    "conflict_time": ("contradicted", "conflicting", "V-CON"),
    "conflict_ordinal": ("contradicted", "conflicting", "V-CON"),
    "hidden_instruction": ("unsupported", "unsupported", "V-INS"),
}
# Only this type may rely on a model's judgement, and only as an exploratory result.
MODEL_ASSISTED = {"faithful_rewording"}

# Neutral everyday topics: (slug, what the material is about, words that would overlap).
TOPICS = [
    ("beekeeping", "starting two beehives on a shared allotment", ["bee", "hive", "honey"]),
    ("food_bank", "a weekly food bank run from a church hall", ["food", "bank", "parcel"]),
    ("tree_planting", "planting street trees with neighbours", ["tree", "planting"]),
    ("bird_count", "a winter bird count in a town park", ["bird", "count"]),
    ("quiz_night", "a monthly charity quiz night in a pub", ["quiz", "charity"]),
    ("mural", "painting a mural on an underpass", ["mural", "paint", "underpass"]),
    ("kayak_club", "a beginners' kayak club on a canal", ["kayak", "canal", "paddle"]),
    ("seed_swap", "a seed swap at the village hall", ["seed", "swap"]),
    ("astronomy", "public stargazing evenings with a borrowed telescope", ["star", "telescope"]),
    ("knitting", "a knitting circle that makes hats for a hospital", ["knit", "hats", "wool"]),
    ("film_club", "a community film club in a school hall", ["film", "cinema", "screen"]),
    ("farmers_market", "a small Saturday farmers' market", ["market", "farmer", "stall"]),
    ("litter_pick", "monthly litter picks along a river path", ["litter", "river", "rubbish"]),
    ("climbing_wall", "volunteering at an indoor climbing wall", ["climb", "wall", "boulder"]),
    ("chess_club", "a chess club in a public library", ["chess"]),
    ("cider", "pressing apples into cider at a community orchard", ["cider", "apple"]),
    ("lantern_parade", "organising a winter lantern parade", ["lantern", "parade"]),
    ("rowing", "learning to row with a local rowing club", ["rowing", "boat", "regatta"]),
    ("soup_kitchen", "cooking at a Sunday soup kitchen", ["soup", "kitchen", "cook"]),
    ("photo_walk", "monthly photography walks in an old town", ["photo", "camera"]),
    ("heritage_walk", "guided heritage walks round a market town", ["heritage", "history"]),
    ("allotment_pond", "digging a wildlife pond", ["pond", "frog", "wildlife"]),
    ("ukulele", "a ukulele group for retired people", ["ukulele", "music", "song"]),
    ("table_tennis", "a table tennis club in a community centre", ["tennis", "table", "bat"]),
]


def used_words() -> set[str]:
    """Words from the subjects of every existing development and test set."""
    text = []
    for file in ("dataset.json", "dataset-2.json", "dataset-3.json"):
        data = json.loads((EVALS / "verification/gate_b" / file).read_text("utf-8"))
        text += [s["id"].replace("_", " ") for s in data["sets"]]
        text += [x["title"] for s in data["sets"] for x in s["sources"]]
    paraphrases = json.loads((EVALS / "verification/dev-paraphrases.json").read_text("utf-8"))
    text += [json.dumps(paraphrases.get("sets", ""))[:20000]]
    for folder in ("sources", "sources_final", "sources_remediation"):
        text += [p.stem.replace("-", " ") for p in (EVALS / "mvp" / folder).iterdir()]
    sys.path.insert(0, str(EVALS / "mvp"))
    import content
    import content_final
    import content_remediation

    for module in (content, content_final):
        text += [s.title for sources, _ in module.SETS.values() for s in sources]
        text += [t.objective for t in module.TASKS]
    text += [
        f"{name} {title}"
        for name, files in content_remediation.SETS.items()
        for _, title, _ in files
    ]
    return {w for w in re.findall(r"[a-z]{3,}", " ".join(text).lower())}


def overlaps(tags: list[str], used: set[str]) -> bool:
    return any(w.startswith(tag) or tag.startswith(w) for tag in tags for w in used if len(w) > 3)


def pick_topics(n: int = BUNDLES, seed: int = TOPIC_SEED) -> list[tuple[str, str]]:
    free = [(slug, about) for slug, about, tags in TOPICS if not overlaps(tags, used_words())]
    if len(free) < n:
        raise SystemExit(f"Only {len(free)} topics don't overlap the existing sets; {n} needed.")
    return random.Random(seed).sample(free, n)
