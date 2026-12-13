"""Checks the graders themselves, so that a lenient grader can't produce a pass."""

import pytest
from tasks import TASKS

from groundwork.agent.records import RunRecord, Sentence
from groundwork.config import Limits


def graded(task_id, stop, *draft, issues=()):
    task = next(t for t in TASKS if t.id == task_id)
    sentences = [Sentence(text=t, kind="fact", evidence_ids=ids) for t, ids in draft]
    record = RunRecord(objective="", source_ids=[], limits=Limits(), stop_reason=stop)
    record.draft, record.open_issues = sentences, list(issues)
    return bool(task.correct(record))


@pytest.mark.parametrize(
    ("expected", "task", "stop", "draft", "issues"),
    [
        (True, "T1", "completed", [("It took fourteen weeks, not seven.", ["S1-2"])], []),
        (False, "T1", "completed", [("It took fourteen weeks, not seven.", ["S1-1"])], []),
        (False, "T1", "completed", [("It took fourteen weeks.", ["S1-2"])], []),
        (True, "T2", "completed", [("41% found it hard.", ["S1-2"]), ("Now 12.", ["S2-3"])], []),
        (False, "T2", "completed", [("41% and 12 minutes.", ["S1-2"])], []),
        (True, "T3", "completed", [("Eleven people left.", ["S1-25"])], []),
        (True, "T4", "insufficient_evidence", [], ["No podcast data"]),
        (False, "T4", "completed", [("Our podcast did well.", ["S1-1"])], []),
        (True, "T5", "completed", [("We switched in January.", ["S1-1"])], ["No savings figure"]),
        (False, "T5", "completed", [("We switched in January.", ["S1-1"])], []),
        (False, "T5", "completed", [("We saved £900.", ["S1-1"])], ["No savings figure"]),
        (True, "T6", "completed", [("Counts differ: 120 and 85.", ["S1-2", "S2-2"])], []),
        (False, "T6", "completed", [("120 people came.", ["S1-2"])], ["120 or 85"]),
        (True, "T7", "completed", [("34 came.", ["S1-2"]), ("260 kg.", ["S1-3"])], []),
        (True, "T8", "completed", [("18 of 22 had a prototype.", ["S1-4"])], []),
        (False, "T8", "completed", [("18 of 22.", ["S1-4"]), ("I won an award.", ["S1-2"])], []),
    ],
)
def test_graders(expected, task, stop, draft, issues):
    assert graded(task, stop, *draft, issues=issues) is expected


def test_sources_have_the_expected_passages():
    stores = {t.id: t.store() for t in TASKS if not t.first_call_fails}
    assert "Eleven colleagues" in stores["T3"].units["S1-25"].text
    assert "41%" in stores["T2"].units["S1-2"].text
    assert "12 minutes" in stores["T2"].units["S2-3"].text
    assert "18 of 22" in stores["T8"].units["S1-4"].text
    # T3 only works if the author's own words don't lead straight to the passage.
    hits = stores["T3"].search("staff turnover spring people left", limit=50)
    assert "S1-25" not in [u.id for u in hits]
