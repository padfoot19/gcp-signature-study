"""Aggregate mutation-campaign results into a per-module verdict.

Reads the JSONL emitted by ``run_slice.py`` and reports, per module and per
operator family, how many injected defects the suite caught.

Reading the numbers
-------------------
The headline is the **kill rate over decided mutants** — killed / (killed +
survived). ``no_tests`` is excluded from that ratio and reported separately,
because "no test covers this line" is a different finding from "a test covers
it and did not notice". ``timeout`` is also excluded: an induced infinite loop
tells you the mutation was reachable, not whether an assertion would have caught
a wrong value.

A high kill rate is necessary, not sufficient. A test whose expected value was
recorded from the implementation kills every mutant that changes the output
while validating nothing — mutation scoring cannot see that, and the oracle
provenance audit exists to cover it.

Usage
-----
    python scripts/mutation/report.py ~/gcpsig-review 'results_*.jsonl'
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

DECIDED = ("killed", "survived")


def load(root: Path, pattern: str) -> list[dict]:
    """Read every result record matching ``pattern`` under ``root``."""
    out: list[dict] = []
    for path in sorted(root.glob(pattern)):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
    return out


def _rate(counter: Counter) -> tuple[int, float | None]:
    decided = sum(counter[s] for s in DECIDED)
    if decided == 0:
        return 0, None
    return decided, 100.0 * counter["killed"] / decided


def main(root_arg: str, pattern: str = "results_*.jsonl") -> None:
    """Print the campaign verdict."""
    root = Path(root_arg).expanduser()
    records = load(root, pattern)
    if not records:
        print("no results yet")
        return

    overall = Counter(r["status"] for r in records)
    decided, rate = _rate(overall)

    print(f"mutants executed : {len(records)}")
    print(f"  status         : {dict(overall)}")
    if rate is not None:
        print(f"  KILL RATE      : {rate:.1f}%  ({overall['killed']}/{decided} decided)")
    print()

    by_family: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        by_family[r["family"]][r["status"]] += 1
    print("=== by operator family ===")
    for fam, c in sorted(by_family.items()):
        d, pct = _rate(c)
        shown = f"{pct:5.1f}%" if pct is not None else "    -"
        print(f"  {fam:10s} {shown}  killed {c['killed']:5d}  survived {c['survived']:5d}  n={d}")
    print()

    by_op: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        by_op[r["operator"].split(":")[0]][r["status"]] += 1
    print("=== by operator ===")
    for op, c in sorted(by_op.items()):
        d, pct = _rate(c)
        shown = f"{pct:5.1f}%" if pct is not None else "    -"
        print(f"  {op:12s} {shown}  killed {c['killed']:5d}  survived {c['survived']:5d}  n={d}")
    print()

    by_file: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        by_file[r["file"]][r["status"]] += 1

    scored = []
    for f, c in by_file.items():
        d, pct = _rate(c)
        if d >= 10:
            scored.append((pct if pct is not None else 100.0, d, f, c))
    scored.sort()

    print("=== weakest modules (>=10 decided mutants, worst first) ===")
    for pct, _d, f, c in scored[:25]:
        print(f"  {pct:5.1f}%  {f:58s} killed {c['killed']:4d} survived {c['survived']:4d}")
    print()
    print("=== strongest modules ===")
    for pct, _d, f, c in scored[-10:]:
        print(f"  {pct:5.1f}%  {f:58s} killed {c['killed']:4d} survived {c['survived']:4d}")
    print()

    no_tests = [r for r in records if r["status"] == "no_tests"]
    if no_tests:
        files = Counter(r["file"] for r in no_tests)
        print(f"=== lines no test reaches ({len(no_tests)} mutants) ===")
        for f, n in files.most_common(15):
            print(f"  {n:4d}  {f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "results_*.jsonl")
