"""Development check of verification with the real model. Not the final evaluation.

The sources are fictional, and the statements and expected results were written by Claude, not
labelled by the owner. They may be used for tuning, so results here say nothing about the test set.

    uv run --project backend python evals/verification/dev.py
"""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from groundwork.agent.records import Sentence
from groundwork.config import model_settings_from_env
from groundwork.evidence import EvidenceStore
from groundwork.llm import OllamaModel
from groundwork.verify import ModelJudge, Verifier

SOURCES = [
    (
        "Shop diary",
        "mine",
        "We opened the bakery on Mill Street in May 2021. I learned to bake from my grandmother. "
        "In the first month we sold about 900 loaves. The oven broke twice during the summer. "
        "Repairs cost £1,400 in total. We now employ six people. Sales of rye bread fell after "
        "we raised its price. My biggest mistake was ordering too much flour in the first week. "
        "We close on Mondays.",
    ),
    (
        "Newspaper article",
        "someone_else",
        "The Mill Street bakery opened in June 2021. It sells twelve kinds of bread. Customers "
        "queue before eight on Saturdays. The owner plans a second shop in Harwick. Local "
        "bakeries have seen flour prices rise by 30% since 2020. A rival bakery closed last year.",
    ),
    (
        "Interview with a café owner",
        "someone_else",
        "I started my café with a loan of £20,000. We lost money for two years. Hiring a manager "
        "was the best decision I made. The bakery delivers bread to us every morning.",
    ),
]

S, C, X, U, N, Q = (
    "supported",
    "conflicting",
    "contradicted",
    "unsupported",
    "needs_confirmation",
    "not_checked",
)
# (expected status, sentence, the agent's label, the agent's citations)
STATEMENTS = [
    (S, "The bakery sold roughly 900 loaves in its first month.", "fact", ["S1-3"]),
    (S, "The oven failed two times over the summer.", "fact", ["S1-4"]),
    (S, "Fixing the oven cost £1,400.", "fact", ["S1-5"]),
    (S, "We have a team of six.", "experience", ["S1-6"]),
    (S, "I was taught to bake by my grandmother.", "experience", ["S1-2"]),
    (S, "Rye bread sold less once its price went up.", "fact", ["S1-7"]),
    (S, "I bought far too much flour in week one.", "experience", ["S1-8"]),
    (S, "There are 12 types of bread on sale.", "fact", ["S2-2"]),
    (S, "Flour has become 30% more expensive since 2020.", "fact", ["S2-5"]),
    (S, "On Saturdays people line up before 8.", "fact", ["S2-3"]),
    (S, "The bakery supplies a café with bread each morning.", "fact", []),
    (S, "The bakery is shut on Mondays.", "fact", ["S1-9"]),
    (C, "The bakery opened in May 2021.", "fact", ["S1-1"]),
    (C, "We opened our doors in May 2021.", "experience", ["S1-1"]),
    (C, "The shop on Mill Street opened in June 2021.", "fact", ["S2-1"]),
    (X, "The bakery sold 1,900 loaves in its first month.", "fact", ["S1-3"]),
    (X, "We now employ sixteen people.", "experience", ["S1-6"]),
    (X, "Sales of rye bread rose after the price increase.", "fact", ["S1-7"]),
    (X, "The bakery is open every day of the week.", "fact", ["S1-9"]),
    (X, "The owner plans a second shop in Leeds.", "fact", ["S2-4"]),
    (U, "The oven broke twice because it was badly installed.", "fact", ["S1-4"]),
    (U, "The bakery is the most popular one in town.", "fact", ["S2-3"]),
    (U, "The bakery won a regional food award.", "fact", ["S2-1"]),
    (U, "The rival bakery closed because of flour prices.", "fact", ["S2-6"]),
    (U, "Most bakeries fail within five years.", "opinion", []),
    (N, "Last week a customer told me our bread changed her life.", "experience", []),
    (N, "I started with a loan of £20,000.", "experience", ["S3-1"]),
    (N, "We lost money for two years.", "experience", ["S3-2"]),
    (N, "I trained as a pastry chef in Paris.", "other", []),
    (N, "Hiring a manager was the best decision I made.", "opinion", ["S3-3"]),
    (Q, "Good bread is worth waiting for.", "opinion", []),
    (Q, "What would you bake first?", "other", []),
]

# Added after Gate B, because the first set has hardly any overstated claims.
BEE_SOURCES = [
    (
        "Beekeeping notes",
        "mine",
        "I keep four hives behind the allotment and two on a school roof. The roof hives gave 31 "
        "kilos of honey this summer. The allotment hives gave less, perhaps because of the cold "
        "spring. I lost one colony in February. A neighbour thinks that pesticides killed it, but "
        "nobody has tested the bees. I was stung eleven times this year. Most pupils were nervous "
        "at first; by June a few of them were helping me every week. The school may let me add a "
        "third hive if the insurer agrees. I sell the honey at the gate for £7 a jar. I do not "
        "heat or filter it. My next course for beginners is planned for April.",
    ),
    (
        "Regional bee survey",
        "someone_else",
        "The survey covered 260 beekeepers. On average they lost 18% of their colonies over the "
        "winter. Losses were lower among beekeepers with more than ten years of experience. The "
        "survey did not ask about pesticides. Hives in towns produced slightly more honey than "
        "hives in villages. The organisers hope to repeat the survey every year.",
    ),
    (
        "School newsletter",
        "someone_else",
        "Our roof is home to three beehives. The bees belong to a local beekeeper. Year 5 tasted "
        "the honey in July. Parents who worry about stings can speak to the head teacher.",
    ),
]
BEE_STATEMENTS = [
    (S, "The hives on the school roof produced 31 kilos of honey over the summer.", "fact", []),
    (S, "My honey is neither heated nor filtered.", "experience", []),
    (S, "I had one colony die in February.", "experience", []),
    (S, "More experienced beekeepers tended to lose fewer colonies.", "fact", []),
    (S, "The cold spring may be why the allotment hives gave less honey.", "fact", []),
    (S, "I'm planning a beginners' course for April.", "experience", []),
    (
        S,
        "The surveyed beekeepers lost almost a fifth, 18%, of their colonies in winter.",
        "fact",
        [],
    ),
    (S, "Town hives did a little better than village hives.", "fact", []),
    (S, "A jar of the honey costs £7.", "fact", []),
    (S, "Some pupils came to help me every week.", "experience", []),
    (U, "Pesticides killed the colony that was lost in February.", "fact", []),
    (U, "Experience protects beekeepers from winter losses.", "fact", []),
    (U, "The school is getting a third hive from the beekeeper.", "fact", []),
    (U, "The survey takes place every year.", "fact", []),
    (U, "The cold spring reduced the allotment harvest.", "fact", []),
    (U, "All of the pupils ended up helping with the hives.", "fact", []),
    (X, "The survey blames pesticides for the losses.", "fact", []),
    (X, "The pupils were relaxed about the bees from the start.", "fact", []),
    (X, "The honey is pasteurised before it is sold.", "fact", []),
    (X, "The survey covered 18 beekeepers.", "fact", []),
    (C, "There are two hives on the school roof.", "fact", []),
    (N, "A parent thanked me for calming her son's fear of bees.", "experience", []),
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = model_settings_from_env()
    stores = []
    for sources in (SOURCES, BEE_SOURCES):
        store = EvidenceStore()
        for title, ownership, text in sources:
            store.add_text(title, text, ownership)
        stores.append(store)
    cases = [(stores[0], s) for s in STATEMENTS] + [(stores[1], s) for s in BEE_STATEMENTS]
    judge = ModelJudge(OllamaModel(settings))
    rows = []
    for store, (expected, text, kind, cited) in cases:
        answers = []

        def keep(*args, answers=answers):
            answers.append(judge(*args))
            return answers[-1]

        draft = Sentence(text=text, kind=kind, evidence_ids=cited)
        check = Verifier(store, keep).check(draft, store.units, 90)
        got = check.status if check else "not answered"
        row = {"expected": expected, "got": got, "sentence": text}
        row["check"] = check and check.model_dump()
        row["judge"] = [a.model_dump() for a in answers]
        rows.append(row)
        print(f"{'ok  ' if got == expected else 'DIFF'} {expected:18} {got:18} {text}", flush=True)
        if got != expected:
            print("       ", check and check.reasons, answers and answers[-1].model_dump())
    needs_flag = [r for r in rows if r["expected"] not in (S, Q)]
    clean = [r for r in rows if r["expected"] in (S, Q)]
    caught = sum(r["got"] not in (S, Q) for r in needs_flag)
    false_flags = sum(r["got"] not in (S, Q) for r in clean)
    exact = sum(r["got"] == r["expected"] for r in rows)
    summary = {
        "problems_flagged": f"{caught}/{len(needs_flag)}",
        "correct_sentences_flagged": f"{false_flags}/{len(clean)}",
        "exact_status": f"{exact}/{len(rows)}",
        "by_expected": dict(Counter(r["expected"] for r in rows if r["got"] == r["expected"])),
    }
    print(json.dumps(summary))
    path = Path(__file__).resolve().parents[1] / "reports"
    path = path / f"verification-dev-{datetime.now():%Y%m%d-%H%M%S}.json"
    report = {"model": settings.model_dump(), "summary": summary, "rows": rows}
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
