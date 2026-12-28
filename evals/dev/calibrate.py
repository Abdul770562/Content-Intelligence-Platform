"""Cross-fitted, conformal-style calibration of the verifier_clears threshold (Step 11, D-039).

    uv run --project backend python evals/dev/calibrate.py --tape $TAPE --work $SCRATCH/calibration

Exploratory, on the development set: it gives no real-world guarantee. The labels aren't
independently human-verified, the set has been used throughout development, and future input may
differ from it, so the exchangeability that conformal bounds need may not hold.

Definitions, fixed before any threshold was computed:

- Clearing opportunity: in verifier_clears mode without decomposition, each time the judge answers
  "not mentioned" or "goes beyond" without a contradiction, the verifier scores the sentence, and
  a probability p >= threshold clears it (the judge's answer becomes "fully stated"; every code
  check still runs afterwards). `run.py` keeps these scores as `clear_scores`.
- Eligible problematic statement: label contradicted, unsupported or needs_confirmation, with at
  least one score (an opinion) in the replay at the current threshold.
- Nonconformity score s of an eligible problematic statement: its highest score. Some clearing
  happens in its check when s >= threshold. A lower threshold can change which later calls happen,
  so every threshold is also replayed, and the replay decides what was cleared and flagged.
- Clearing risk: P(s >= threshold) for a new eligible problematic statement; target alpha = 5%.
- Finite-sample quantile: with n calibration scores, k = ceil((n + 1)(1 - alpha)), computed
  exactly. If k > n (n < 19 for alpha = 5%), the quantile is undefined: no finite threshold meets
  the bound. Otherwise q is the k-th smallest score, ties counted with their multiplicity, and the
  threshold is the smallest float above q, so that clearing means p > q. If the n + 1 scores are
  exchangeable, P(s_new > q) <= 1 - k / (n + 1) <= alpha, also with ties. It is the lowest
  threshold for which (number of calibration scores >= threshold + 1) / (n + 1) <= alpha.
- Floor: a threshold below 0.5, MiniCheck's own support cut-off, is raised to 0.5. A threshold
  above 1 could clear nothing and counts as undefined.
- Folds: the packets of the scored statements, sorted, shuffled with random.Random(SEED); the first
  half is fold A, the rest fold B. A packet is in one fold only. Calibrate on A and evaluate on B,
  then the other way round. The experimental threshold is the higher of the two.
- Adopted only if, against the current threshold of 0.9: on the whole set recall >= 95%, false
  flags not more, no failed check; on each held-out fold recall >= 95% and false flags not more.
  A problem statement that loses its flag is listed. Otherwise 0.9 stays; an undefined threshold
  also keeps 0.9, and nothing is put in its place.

The replays run `run.py --replay --clear-threshold` in their own processes; a call that isn't
recorded is made live. `calibration.json` in the work folder keeps the per-statement results
(anonymous IDs only); the printed tables have counts only.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import random
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dev_metrics as metrics  # noqa: E402

# A unique module name: other evaluation folders have their own run.py.
_spec = importlib.util.spec_from_file_location("dev_run", HERE / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)  # type: ignore[union-attr]

SEED = 20261228
ALPHA = Fraction(1, 20)
FLOOR = 0.5
CURRENT = 0.9
MIN_RECALL = 0.95
LEVELS = ("critical", "warning", "review", "confirm")


def split_packets(packets: list[str], seed: int = SEED) -> tuple[list[str], list[str]]:
    """Two folds of whole packets: sorted, shuffled with the seed, then halved."""
    ordered = sorted(set(packets))
    random.Random(seed).shuffle(ordered)
    half = len(ordered) // 2
    return sorted(ordered[:half]), sorted(ordered[half:])


def folds_of(statements: list, seed: int = SEED) -> dict[str, int]:
    """Fold 0 or 1 of each statement, by its packet."""
    first, second = split_packets([s.packet for s in statements], seed)
    fold = dict.fromkeys(first, 0) | dict.fromkeys(second, 1)
    return {s.anon_id: fold[s.packet] for s in statements}


def score_of(record: dict) -> float | None:
    """The highest support probability of a record's clearing opportunities, if it had one."""
    found = [p for p in record.get("clear_scores", []) if p is not None]
    return max(found) if found else None


def conformal_threshold(scores: list[float], alpha: Fraction | str = ALPHA) -> dict:
    """The lowest threshold whose finite-sample clearing-risk bound is at most alpha."""
    alpha, n = Fraction(alpha), len(scores)
    k = math.ceil((n + 1) * (1 - alpha))
    out: dict = {"n": n, "k": k, "quantile": None, "threshold": None, "floored": False}
    if n == 0 or k > n:
        return out | {"note": f"undefined: k = {k} > n = {n}, no finite threshold"}
    q = sorted(scores)[k - 1]
    above = math.nextafter(q, math.inf)
    out["quantile"] = q
    if above > 1.0:
        return out | {"note": "undefined: the quantile is 1, so no threshold up to 1 clears"}
    bound = Fraction(sum(s >= above for s in scores) + 1, n + 1)
    assert bound <= alpha, "the threshold must meet the bound"
    return out | {
        "threshold": max(above, FLOOR),
        "floored": above < FLOOR,
        "bound": float(bound),
        "note": "",
    }


def final_threshold(thresholds: list[float | None]) -> float | None:
    """The more conservative (higher) fold threshold, at least the floor; None if any is None."""
    if not thresholds or any(t is None for t in thresholds):
        return None
    return max([*thresholds, FLOOR])  # type: ignore[list-item]


def outcome(statements: list, records: list[dict], ids: set[str]) -> dict:
    """Recall, false flags and exact status with Wilson intervals over the statements in `ids`."""
    rows = run.rows_for(statements, [r for r in records if r["anon_id"] in ids])
    return metrics.core(rows)


def cleared(statements: list, records: list[dict], ids: set[str], threshold: float) -> dict:
    """Eligible problematic statements in `ids`, how many the verifier cleared at `threshold`,
    and how many of those ended unflagged."""
    label = {s.anon_id: s.label for s in statements}
    eligible = [
        r
        for r in records
        if r["anon_id"] in ids
        and label[r["anon_id"]] in metrics.PROBLEMATIC
        and score_of(r) is not None
    ]
    hit = [r for r in eligible if (score_of(r) or 0.0) >= threshold]
    unflagged = [r for r in hit if r["status"] != "failed" and not metrics.flagged(r["status"])]
    return {
        "eligible": len(eligible),
        "cleared": metrics.wilson(len(hit), len(eligible)),
        "cleared_and_unflagged": len(unflagged),
    }


def lost_catches(statements: list, base: list[dict], other: list[dict]) -> list[str]:
    """Problem statements flagged at the current threshold and not flagged (or failed) here."""
    label = {s.anon_id: s.label for s in statements}
    after = {r["anon_id"]: r["status"] for r in other}
    return sorted(
        r["anon_id"]
        for r in base
        if label[r["anon_id"]] in metrics.PROBLEMATIC
        and r["status"] != "failed"
        and metrics.flagged(r["status"])
        and (
            after.get(r["anon_id"], "failed") == "failed"
            or not metrics.flagged(after[r["anon_id"]])
        )
    )


def accepted(base: dict, result: dict, folds: list[dict]) -> tuple[bool, list[str]]:
    """Whether the experimental threshold may replace 0.9, and every reason it may not.

    `base`, `result`: `outcome` on the whole set at 0.9 and at the threshold. `folds`: per held-out
    fold, `base` and `result` the same way, at 0.9 and at that fold's own threshold."""
    why = []
    if result["failed"]:
        why.append(f"{result['failed']} failed check(s)")
    if (result["recall"]["rate"] or 0) < MIN_RECALL:
        why.append("recall below 95%")
    if result["false_flag_rate"]["hits"] > base["false_flag_rate"]["hits"]:
        why.append("more false flags than at 0.9")
    for name, fold in zip("AB", folds, strict=True):
        if fold is None:
            why.append(f"no held-out evaluation for the fold calibrated on {name}")
            continue
        r, b = fold["result"], fold["base"]
        if (r["recall"]["rate"] or 0) < MIN_RECALL:
            why.append(f"held-out recall below 95% (calibrated on {name})")
        if r["false_flag_rate"]["hits"] > b["false_flag_rate"]["hits"]:
            why.append(f"held-out false flags above 0.9's (calibrated on {name})")
    return not why, why


def decision(final: float | None, ok: bool) -> float:
    """The threshold to use: the experimental one if it was accepted, else the current 0.9."""
    return final if final is not None and ok else CURRENT


def levels(statements: list, records: list[dict]) -> dict[str, Counter]:
    """Warning levels of the flagged statements, by label group; a statement shows its most
    urgent sentence's level."""
    label = {s.anon_id: s.label for s in statements}
    out: dict[str, Counter] = {"supported": Counter(), "problematic": Counter()}
    for r in records:
        if r["status"] == "failed":
            continue
        found = [s["warning"] for s in r["sentences"] if s and s.get("warning")]
        group = "supported" if label[r["anon_id"]] == "supported" else "problematic"
        if found:
            out[group][min(found, key=lambda w: w["rank"])["level"]] += 1
        else:
            out[group]["none"] += 1
    return out


def replayed(tape: Path, work: Path, threshold: float) -> list[dict]:
    if not (work / "main-records.json").exists():
        command = [sys.executable, str(HERE / "run.py"), "--replay", str(tape), "--work", str(work)]
        command += ["--clear-threshold", repr(threshold)]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    return json.loads((work / "main-records.json").read_text("utf-8"))


def folder(work: Path, threshold: float) -> Path:
    short = hashlib.sha256(repr(threshold).encode()).hexdigest()[:8]
    return work / f"clear-{threshold:.4f}-{short}"


def _cell(m: dict) -> str:
    if m["rate"] is None:
        return f"{m['hits']}/{m['n']}"
    return f"{m['hits']}/{m['n']} = {m['rate']:.1%} [{m['low']:.1%}, {m['high']:.1%}]"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tape", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    work = run.guard(args.work)
    statements = run.eligible(run.load_statements())[0]
    label = {s.anon_id: s.label for s in statements}
    base = replayed(args.tape, folder(work, CURRENT), CURRENT)
    fold = folds_of(statements, args.seed)
    packets = split_packets([s.packet for s in statements], args.seed)
    members = [{i for i, f in fold.items() if f == k} for k in (0, 1)]
    scores = {r["anon_id"]: score_of(r) for r in base}
    out: dict = {"seed": args.seed, "alpha": float(ALPHA), "folds": []}
    for k in (0, 1):
        ids = members[k]
        problem = [i for i in ids if label[i] in metrics.PROBLEMATIC]
        eligible = sorted(scores[i] for i in problem if scores[i] is not None)  # type: ignore[misc]
        out["folds"].append(
            {
                "name": "AB"[k],
                "packets": len(packets[k]),
                "statements": len(ids),
                "problematic": len(problem),
                "eligible": len(eligible),
                "calibration": conformal_threshold(eligible),
            }
        )
    thresholds = [f["calibration"]["threshold"] for f in out["folds"]]
    held: list[dict | None] = []
    for k in (0, 1):
        t, other = thresholds[k], members[1 - k]
        if t is None:
            held.append(None)
            continue
        records = replayed(args.tape, folder(work, t), t)
        held.append(
            {
                "calibrated_on": "AB"[k],
                "evaluated_on": "AB"[1 - k],
                "threshold": t,
                "base": outcome(statements, base, other),
                "result": outcome(statements, records, other),
                "cleared_base": cleared(statements, base, other, CURRENT),
                "cleared": cleared(statements, records, other, t),
                "lost": lost_catches(
                    statements, [r for r in base if r["anon_id"] in other], records
                ),
            }
        )
    out["held_out"] = held
    final = final_threshold(thresholds)
    out["final"] = final
    everyone = set(label)
    out["base"] = outcome(statements, base, everyone)
    out["levels_base"] = levels(statements, base)
    if final is None:
        ok, why = False, ["a fold threshold is undefined"]
    else:
        records = replayed(args.tape, folder(work, final), final)
        out["result"] = outcome(statements, records, everyone)
        out["cleared"] = cleared(statements, records, everyone, final)
        out["lost"] = lost_catches(statements, base, records)
        out["levels"] = levels(statements, records)
        ok, why = accepted(out["base"], out["result"], held)
    out["accepted"], out["reasons"] = ok, why
    out["chosen"] = decision(final, ok)
    (work / "calibration.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print("| Fold | Packets | Statements | Problematic | Eligible | n | k | Quantile | Threshold |")
    print("|---|---|---|---|---|---|---|---|---|")
    for f in out["folds"]:
        c = f["calibration"]
        q = "undefined" if c["quantile"] is None else f"{c['quantile']:.6f}"
        t = c["note"] or f"{c['threshold']!r}"
        print(f"| {f['name']} | {f['packets']} | {f['statements']} | {f['problematic']} "
              f"| {f['eligible']} | {c['n']} | {c['k']} | {q} | {t} |")  # fmt: skip
    print("\n| Held out | Threshold | Recall | False flags | Exact (app-mapped) | Cleared | Lost |")
    print("|---|---|---|---|---|---|---|")
    for h in held:
        if h is None:
            continue
        for name, m, c, t in (
            ("0.9", h["base"], h["cleared_base"], CURRENT),
            ("fold", h["result"], h["cleared"], h["threshold"]),
        ):
            print(f"| {h['evaluated_on']} ({name}) | {t:.6f} | {_cell(m['recall'])} "
                  f"| {_cell(m['false_flag_rate'])} | {_cell(m['exact_app_mapped'])} "
                  f"| {c['cleared']['hits']}/{c['eligible']} "
                  f"| {len(h['lost']) if name == 'fold' else '-'} |")  # fmt: skip
    if "result" in out:
        for name, m in (("0.9", out["base"]), (f"{final:.6f}", out["result"])):
            print(f"\nWhole set at {name}: recall {_cell(m['recall'])}, false flags "
                  f"{_cell(m['false_flag_rate'])}, exact {_cell(m['exact_app_mapped'])}, "
                  f"failed {m['failed']}")  # fmt: skip
        print(f"Lost catches: {len(out['lost'])}")
    print(f"\nAccepted: {ok}. {'; '.join(why)}. Threshold used: {out['chosen']!r}")
    print(f"Warning levels at 0.9: {json.dumps(out['levels_base'])}")


if __name__ == "__main__":
    main()
