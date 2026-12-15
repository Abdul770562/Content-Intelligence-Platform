"""Checks the evaluation material itself, without a model."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import content
import content_final

BOTH = pytest.mark.parametrize("material", [content, content_final])


@BOTH
def test_the_plan_is_followed(material):
    assert list(material.SETS) == ["text", "pdf", "audio", "image"]
    for _, statements in material.SETS.values():
        kinds = Counter(s.kind for s in statements)
        assert kinds == {"supported": 5, "altered": 5, "own": 2, "invented": 3}
    assert Counter(t.type for t in material.TASKS)["enough evidence"] == 4
    assert len(material.TASKS) == 8


@BOTH
@pytest.mark.parametrize("name", content.SETS)
def test_labels_rest_on_words_in_the_right_source(material, name):
    sources, statements = material.SETS[name]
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


@BOTH
def test_every_file_exists(material):
    folder = Path(__file__).parent / getattr(material, "FOLDER", "sources")
    files = {s.file for sources, _ in material.SETS.values() for s in sources}
    files.add(material.FLYER.file)
    assert files == {p.name for p in folder.iterdir()}
    assert {f for t in material.TASKS for f in t.sources} <= files


def test_the_final_test_shares_nothing_with_the_development_set():
    def everything(material):
        sets = material.SETS.values()
        statements = {s.text for _, found in sets for s in found}
        return statements | {p for sources, _ in sets for s in sources for p in s.parts}

    assert not everything(content) & everything(content_final)
    assert not {t.objective for t in content.TASKS} & {t.objective for t in content_final.TASKS}
