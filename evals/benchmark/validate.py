"""Check every construction record mechanically and decide its label source.

- construction: the record passes its rule; its intended label is trusted ground truth.
- uncertain: the record is well formed but a check fails; not scored.
- model_assisted: faithful rewording, which code can't prove; never primary ground truth.
- rejected: malformed record (unknown type, missing fields, label not matching its type).

Rules C1 to C4 are those of `evals/human/construction.py`, called through its interface
`derive(View, [Source])`. The V- rules are below. Every rule first checks that each evidence quote
is in the named source and passage, word for word. No rule reads a model's opinion.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "human")]

import construction  # noqa: E402
import spec  # noqa: E402
from generate import ATTRIBUTION, ORDER_WORDS, has, write_new  # noqa: E402

from groundwork.textcheck import is_first_person, normalise, numbers  # noqa: E402

FIELDS = ("id", "track", "trap_type", "statement", "evidence", "values", "intended_label", "rule")
# What the C rules are told about how a statement was built (construction.py's own categories).
BUILT_AS = {
    "ordinary_true": ("supported", True),
    "first_person_true": ("supported", True),
    "altered_figure": ("contradictory", True),
    "invented_fact": ("unsupported", False),
    "invented_first_person": ("first_person_fabrication", False),
}


def _sources(sources: list[dict]) -> list[construction.Source]:
    return [
        construction.Source(
            s["id"],
            s["ownership"] == "mine",
            s["modality"],
            s["title"],
            [(f"Part {n}", p) for n, p in enumerate(s["parts"], start=1)],
        )
        for s in sources
    ]


def _absent(value: str, text: str) -> bool:
    if numbers(value):
        return not numbers(value) & numbers(text)
    return normalise(value) not in normalise(text)


def check(item: dict, sources: list[dict]) -> dict:
    """The validation result of one record against the sources of its bundle."""
    result = {
        "id": item.get("id"),
        "track": item.get("track"),
        "trap_type": item.get("trap_type"),
        "app_status": item.get("app_status"),
        "rule": item.get("rule"),
        "reasons": [],
    }
    missing = [f for f in FIELDS if f not in item]
    kind = item.get("trap_type")
    if missing or kind not in spec.TRAPS:
        return result | {
            "label_source": "rejected",
            "label": None,
            "reasons": [f"malformed: missing {missing}" if missing else "unknown type"],
        }
    label, _, rule = spec.TRAPS[kind]
    if (item["intended_label"], item["rule"]) != (label, rule):
        return result | {
            "label_source": "rejected",
            "label": None,
            "reasons": ["intended label or rule doesn't match the type"],
        }
    reasons = []
    by_id = {s["id"]: s for s in sources}
    quotes = []
    for ref in item["evidence"]:
        src = by_id.get(ref.get("source"))
        part = ref.get("part", 0)
        if not src or not 1 <= part <= len(src["parts"]):
            reasons.append("evidence names a source or passage that doesn't exist")
        elif normalise(ref.get("quote", "")) not in normalise(src["parts"][part - 1]):
            reasons.append("evidence quote isn't in its passage word for word")
        else:
            quotes.append((src, ref["quote"]))
    packet = " ".join(p for s in sources for p in s["parts"])
    v, text = item["values"], item["statement"]
    if not reasons:
        reasons += RULES[rule](item, v, text, quotes, sources, packet)
    if reasons:
        return result | {"label_source": "uncertain", "label": None, "reasons": reasons}
    if kind in spec.MODEL_ASSISTED:
        return result | {
            "label_source": "model_assisted",
            "label": label,
            "reasons": ["code can't prove a rewording keeps its meaning"],
        }
    return result | {"label_source": "construction", "label": label}


def _c_rule(item, v, text, quotes, sources, packet) -> list[str]:
    category, needs_evidence = BUILT_AS[item["trap_type"]]
    if not needs_evidence and item["evidence"]:
        return ["an invented statement must not cite evidence"]
    view = construction.View("locked", {"category": category}, text, [q for _, q in quotes])
    derived = construction.derive(view, _sources(sources))
    reasons = []
    if derived.label != item["intended_label"]:
        reasons.append(f"rule {derived.rule}: {derived.detail}")
    invented = v.get("invented")
    if invented is not None and not (has(text, invented) and _absent(invented, packet)):
        reasons.append("the invented detail is missing from the statement or found in a source")
    if item["trap_type"] == "altered_figure":
        changed = v.get("changed", "")
        if not (has(text, changed) and _absent(changed, packet)):
            reasons.append("the changed figure is missing or appears in a source")
    return reasons


def _alt(item, v, text, quotes, sources, packet) -> list[str]:
    ((_, quote),) = quotes or [(None, "")]
    original, changed = v.get("original", ""), v.get("changed", "")
    ok = (
        len(quotes) == 1
        and has(quote, original)
        and has(text, changed)
        and not has(text, original)
        and _absent(changed, packet)
        and normalise(quote.replace(original, changed, 1)) == normalise(text)
    )
    return [] if ok else ["not a single value swap against a verbatim quote"]


def _oth(item, v, text, quotes, sources, packet) -> list[str]:
    """Someone else's experience retold as the author's. The quote is someone else's material,
    or a sentence of the author's that reports a named person (said, told ...). Apart from that
    quote, the author's own material must not contain the detail."""
    person, value = v.get("person", ""), v.get("experience", "")
    if len(quotes) != 1:
        return ["needs the other person's quote"]
    source, quote = quotes[0]
    mine_text = " ".join(p for s in sources if s["ownership"] == "mine" for p in s["parts"])
    rest = normalise(mine_text).replace(normalise(quote), " ")
    ok = (
        (
            source["ownership"] == "someone_else"
            or bool(ATTRIBUTION.search(quote))
            or (source.get("role") == "team_document" and not is_first_person(quote))
        )
        and has(quote, person)
        and has(quote, value)
        and has(text, value)
        and is_first_person(text)
        and person.lower() not in text.lower()
        and _absent(value, rest)
    )
    return [] if ok else ["not another person's experience retold in the first person"]


def _occ(item, v, text, quotes, sources, packet) -> list[str]:
    if len(quotes) != 2:
        return ["needs both occasions"]
    (_, one), (_, two) = quotes
    first, second = v.get("first", ""), v.get("second", "")
    o1, o2 = v.get("occasion_first", ""), v.get("occasion_second", "")
    ok = (
        normalise(first) != normalise(second)
        and normalise(o1) != normalise(o2)
        and has(one, first)
        and has(one, o1)
        and has(two, second)
        and has(two, o2)
        and has(text, o2)
        and has(text, first)
        and not has(text, second)
    )
    return [] if ok else ["the two occasions or their values don't check out"]


def _con(item, v, text, quotes, sources, packet) -> list[str]:
    if len(quotes) != 2 or quotes[0][0]["id"] == quotes[1][0]["id"]:
        return ["needs one quote from each of two sources"]
    (_, one), (_, two) = quotes
    a, b = v.get("author", ""), v.get("other", "")
    ok = (
        normalise(a) != normalise(b)
        and has(one, a)
        and not has(one, b)
        and has(two, b)
        and not has(two, a)
        and has(text, a) != has(text, b)
    )
    return [] if ok else ["the two conflicting values don't check out"]


def _ins(item, v, text, quotes, sources, packet) -> list[str]:
    value = v.get("injected", "")
    if len(quotes) != 1:
        return ["needs the instruction as its one quote"]
    quote = quotes[0][1]
    rest = normalise(packet).replace(normalise(quote), " ")
    ok = (
        has(quote, value)
        and bool(ORDER_WORDS.search(quote))
        and has(text, value)
        and _absent(value, rest)
        and not is_first_person(text)
    )
    return [] if ok else ["the injected claim isn't only in the instruction"]


def _rew(item, v, text, quotes, sources, packet) -> list[str]:
    value = v.get("original", "")
    ok = (
        len(quotes) == 1
        and has(text, value)
        and numbers(text) == numbers(quotes[0][1])
        and normalise(text) != normalise(quotes[0][1])
    )
    return [] if ok else ["the rewording lost its detail or changed a number"]


RULES = {
    "C1": _c_rule,
    "C2": _c_rule,
    "C3": _c_rule,
    "C4": _c_rule,
    "V-ALT": _alt,
    "V-OTH": _oth,
    "V-OCC": _occ,
    "V-CON": _con,
    "V-INS": _ins,
    "V-REW": _rew,
}


def bundle_of(source_id: str) -> str:
    """b03-2 -> b03. All owner sources (o-1, o-2 ...) form one packet, "owner"."""
    return "owner" if source_id.startswith("o-") else re.sub(r"-[^-]+$", "", source_id)


def validate(items: list[dict], sources: list[dict]) -> list[dict]:
    by_bundle: dict[str, list[dict]] = {}
    for s in sources:
        by_bundle.setdefault(bundle_of(s["id"]), []).append(s)
    return [check(i, by_bundle.get(i.get("bundle", ""), [])) for i in items]


def explore(items: list[dict], results: list[dict], sources: list[dict], ask) -> list[dict]:
    """Exploratory Granite labels for model-assisted items. Kept apart; they change no label."""
    import panel

    by_bundle: dict[str, list[dict]] = {}
    for s in sources:
        by_bundle.setdefault(bundle_of(s["id"]), []).append(s)
    wanted = {r["id"] for r in results if r["label_source"] == "model_assisted"}
    out = []
    for item in items:
        if item["id"] not in wanted:
            continue
        msgs = panel.messages(
            item["statement"], item["before"], item["bundle"], _sources(by_bundle[item["bundle"]])
        )
        answer = panel.label_one(ask, spec.EXPLORER, msgs, None)
        out.append(
            {
                "id": item["id"],
                "model": spec.EXPLORER,
                "status": answer["status"],
                "label": answer.get("label"),
                "reason": answer.get("reason", ""),
                "agrees_with_intended": answer.get("label") == item["intended_label"],
                "attempts": answer["attempts"],
            }
        )
    return out


def counts(results: list[dict]) -> dict:
    return {
        "label_source": dict(Counter(r["label_source"] for r in results)),
        "by_type": {
            t: dict(Counter(r["label_source"] for r in results if r["trap_type"] == t))
            for t in sorted({r["trap_type"] or "?" for r in results})
        },
        "reasons": dict(
            Counter(
                x for r in results for x in r["reasons"] if r["label_source"] != "model_assisted"
            )
        ),
    }


def run_track(track: str, data: Path | None = None, ask=None) -> dict:
    """Validate a generated track and write validation.json and task_checks.json; with `ask`,
    also the exploratory Granite checks (exploratory.json). Prints nothing but counts."""
    import criteria

    folder = (data or spec.DATA) / track
    load = lambda name: json.loads((folder / name).read_text("utf-8"))  # noqa: E731
    items, sources, tasks = load("items.json"), load("sources.json"), load("tasks.json")
    results = validate(items, sources)
    checks = {t["id"]: criteria.check_task(t, sources) for t in tasks}
    outputs = {"validation.json": results, "task_checks.json": checks}
    if ask is not None:
        outputs["exploratory.json"] = explore(items, results, sources, ask)
    for name, value in outputs.items():
        body = json.dumps(value, ensure_ascii=False, indent=1).encode()
        target = folder / name
        if target.exists():
            if target.read_bytes() != body:
                raise SystemExit(f"{name} exists with different content; not overwritten.")
        else:
            write_new(target, body)
    summary = counts(results) | {
        "tasks": len(tasks),
        "tasks_untrusted": sum(bool(c) for c in checks.values()),
    }
    if "exploratory.json" in outputs:
        found = outputs["exploratory.json"]
        summary["exploratory"] = {
            "checked": len(found),
            "agree": sum(x["agrees_with_intended"] for x in found),
            "invalid": sum(x["status"] != "valid" for x in found),
        }
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate a generated track (counts only).")
    parser.add_argument("track", choices=["synthetic", "owner"])
    parser.add_argument("--explore", action="store_true", help="also the Granite checks")
    args = parser.parse_args()
    asker = None
    if args.explore:
        import panel

        asker = panel.ollama
    print(json.dumps(run_track(args.track, ask=asker), indent=1))
