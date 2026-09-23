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
    python scripts/mutation/report.py ~/gcpsig-review 'results_*.jsonl' [mutants.jsonl]

With the campaign's mutant list as the third argument, a mutant with no record is
refused rather than left out of the ratio: ``run_slice`` opens its output before the
first verdict, so a shard cut short leaves a file that is present and incomplete.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:  # imported as a package by the tests; run as a script from the repository root
    from scripts.mutation.final_report import evidenced
except ImportError:
    from final_report import evidenced  # type: ignore[import-not-found,no-redef]

DECIDED = ("killed", "survived")

#: One result record as ``run_slice.py`` writes it (typed 2026-09-23, on entering mypy's scope).
Record = dict[str, Any]


def load(root: Path, pattern: str) -> list[Record]:
    """Read the result records matching ``pattern`` under ``root``, one per mutant.

    ``run_slice.py`` appends, so a re-run shard writes its mutants again. The last
    record written for a mutant wins, as within a pass in ``final_report.py``.
    Counting every line double-counted them: 624 records for 576 mutants on the
    audited ``timeouts`` pass (invariants lens I7, 2026-09-23). A ``killed`` the record
    shows ran no test is rescored by the one rule ``final_report.evidenced`` holds:
    ``unrun`` with no output at all, ``error`` if a test module failed to import.
    """
    by_mid: dict[str, Record] = {}
    for path in sorted(root.glob(pattern)):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rec = evidenced(json.loads(line))
                    by_mid[rec["mid"]] = rec
    return list(by_mid.values())


def _rate(counter: Counter[str]) -> tuple[int, float | None]:
    decided = sum(counter[s] for s in DECIDED)
    if decided == 0:
        return 0, None
    return decided, 100.0 * counter["killed"] / decided


def main(root_arg: str, pattern: str = "results_*.jsonl", mutants: str | None = None) -> None:
    """Print the campaign verdict.

    Raises
    ------
    SystemExit
        If ``mutants`` is given and a mutant it lists has no record (seams lens S5,
        2026-09-23).
    """
    root = Path(root_arg).expanduser()
    records = load(root, pattern)
    if mutants is not None:
        with open(Path(mutants).expanduser(), encoding="utf-8") as fh:
            expected = {json.loads(line)["mid"] for line in fh if line.strip()}
        absent = expected - {r["mid"] for r in records}
        if absent:
            raise SystemExit(
                f"report: {len(absent)} of the {len(expected)} mutants in {mutants} have no "
                f"record (e.g. {sorted(absent)[0]}); a shard is short."
            )
    if not records:
        print("no results yet")
        return

    overall = Counter(r["status"] for r in records)
    decided, rate = _rate(overall)

    print(f"mutants          : {len(records)}")
    print(f"  status         : {dict(overall)}")
    if rate is not None:
        print(f"  KILL RATE      : {rate:.1f}%  ({overall['killed']}/{decided} decided)")
    # A harness before 2026-09-23 appended a mirror DIRECTORY to covering selections, and a
    # would-be survivor paid for it into `timeout` (invariants lens I3). Pinned campaigns still
    # run that harness, so their timeouts are named, not silently left out (seams lens S4).
    # Appended means after other files: a lone directory is the mirror fallback itself, and
    # `["tests"]` is a whole-suite run.
    dir_timeouts = [
        r
        for r in records
        if r["status"] == "timeout"
        and len(r.get("tests") or []) > 1
        and any(not t.endswith(".py") for t in r["tests"])
    ]
    if dir_timeouts:
        print(
            f"  timeouts with a directory appended (may be the selection's cost): {len(dir_timeouts)}"
        )
    print()

    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for r in records:
        by_family[r["family"]][r["status"]] += 1
    print("=== by operator family ===")
    for fam, c in sorted(by_family.items()):
        d, pct = _rate(c)
        shown = f"{pct:5.1f}%" if pct is not None else "    -"
        print(f"  {fam:10s} {shown}  killed {c['killed']:5d}  survived {c['survived']:5d}  n={d}")
    print()

    by_op: dict[str, Counter[str]] = defaultdict(Counter)
    for r in records:
        by_op[r["operator"].split(":")[0]][r["status"]] += 1
    print("=== by operator ===")
    for op, c in sorted(by_op.items()):
        d, pct = _rate(c)
        shown = f"{pct:5.1f}%" if pct is not None else "    -"
        print(f"  {op:12s} {shown}  killed {c['killed']:5d}  survived {c['survived']:5d}  n={d}")
    print()

    by_file: dict[str, Counter[str]] = defaultdict(Counter)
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
    main(
        sys.argv[1],
        sys.argv[2] if len(sys.argv) > 2 else "results_*.jsonl",
        sys.argv[3] if len(sys.argv) > 3 else None,
    )
