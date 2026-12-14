"""Checks the evaluation material itself, without a model."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import content


def test_the_plan_is_followed():
    assert list(content.SETS) == ["text", "pdf", "audio", "image"]
    for _, statements in content.SETS.values():
        kinds = Counter(s.kind for s in statements)
        assert kinds == {"supported": 5, "altered": 5, "own": 2, "invented": 3}
    assert Counter(t.type for t in content.TASKS)["enough evidence"] == 4
    assert len(content.TASKS) == 8


@pytest.mark.parametrize("name", content.SETS)
def test_labels_rest_on_words_in_the_right_source(name):
    sources, statements = content.SETS[name]
    text = {
        owner: " ".join(" ".join(s.parts) for s in sources if s.ownership == owner)
        for owner in ("mine", "someone_else")
    }
    for s in statements:
        if s.evidence in ("", "(picture)"):
            assert s.evidence or s.change == "made up"
            continue
        assert s.evidence in text["mine"] + text["someone_else"], s.text
        if s.kind == "own" or s.change == "against my source":
            assert s.evidence in text["mine"], s.text
        if s.change == "someone else's":
            assert s.evidence in text["someone_else"] and s.evidence not in text["mine"], s.text


def test_every_file_exists():
    folder = Path(__file__).parent / "sources"
    files = {s.file for sources, _ in content.SETS.values() for s in sources}
    files.add(content.FLYER.file)
    assert files == {p.name for p in folder.iterdir()}
    assert {f for t in content.TASKS for f in t.sources} <= files
