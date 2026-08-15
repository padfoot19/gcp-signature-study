"""Merge every campaign pass into one authoritative verdict per mutant.

The campaign ran in two passes and they do not carry equal weight:

*Pass 1* selected tests by the **mirror heuristic** (``src/gcpsig/a/b.py`` is
tested by ``tests/a/test_b.py``). Cheap, and wrong often enough to matter: a
mutant killed only by a test in another file is recorded ``survived``, and a
module whose mirror does not exist is recorded ``no_tests``.

*Pass 2* re-ran every non-killed mutant against an **exact coverage map**, plus
recorded — without executing anything — the mutants whose line no test touches
at all. Where the two disagree, pass 2 wins by construction.

A ``killed`` verdict is never revisited: killing is monotone in the test set, so
a mutant killed by a subset stays killed.

Statuses, and what each is evidence of:

``killed``    the suite has power against this defect
``survived``  every covering test passed with the code deliberately broken
``no_tests``  no test executes the line — an absence, not a failure to notice
``timeout``   the mutation made covering tests hang; reachable, but undecided
``error``     the recorded span is not in the deployed source (generation drift)
``harness_error``  the harness itself failed on this mutant; says nothing about
              the suite, and is kept a separate word from ``error`` so a defect
              in this tooling can never be mistaken for a defect in the code

Timeouts are excluded from the headline ratio rather than scored either way: an
induced infinite loop proves the line is reachable, not that an assertion would
have caught a wrong value. Counting them as kills would flatter the suite.

Usage
-----
    python scripts/mutation/final_report.py ~/gcpsig-review
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

PASS1 = ("results_%d.jsonl",)
PASS2 = ("recheck_res_%d.jsonl", "rc2_res_%d.jsonl", "rc3_res_%d.jsonl")
PASS2_EXTRA = ("recheck_res_zero.jsonl",)
DECIDED = ("killed", "survived")


def _load(root: Path, patterns: tuple[str, ...], n: int = 6) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for pat in patterns:
        names = [pat % i for i in range(n)] if "%d" in pat else [pat]
        for name in names:
            path = root / name
            if not path.exists():
                continue
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        rec = json.loads(line)
                        out[rec["mid"]] = rec
    return out


def merge(root: Path) -> tuple[dict[str, dict], Counter]:
    """Authoritative status per mutant, plus the pass1 -> pass2 transitions."""
    first = _load(root, PASS1)
    second = _load(root, PASS2)
    second.update(_load(root, PASS2_EXTRA))

    final = dict(first)
    transitions: Counter = Counter()
    for mid, rec in second.items():
        was = first.get(mid, {}).get("status")
        # Killing is monotone in the test set: never downgrade a kill.
        if was == "killed":
            continue
        transitions[(was, rec["status"])] += 1
        final[mid] = rec
    return final, transitions


def _rate(counter: Counter) -> tuple[int, float | None]:
    decided = sum(counter[s] for s in DECIDED)
    return (decided, 100.0 * counter["killed"] / decided) if decided else (0, None)


def main(root_arg: str) -> None:
    """Print the authoritative campaign verdict."""
    root = Path(root_arg).expanduser()
    final, transitions = merge(root)
    records = list(final.values())

    overall = Counter(r["status"] for r in records)
    decided, rate = _rate(overall)

    print(f"mutants                : {len(records)}")
    print(f"  {dict(overall)}")
    print(f"  KILL RATE (decided)  : {rate:.1f}%   ({overall['killed']}/{decided})")
    print(f"  lines no test reaches: {overall['no_tests']}")
    print(f"  undecided (timeout)  : {overall['timeout']}")
    print()

    print("=== corrections applied by the coverage-exact pass ===")
    for (was, now), n in sorted(transitions.items(), key=lambda kv: -kv[1]):
        if was != now:
            print(f"   {was!s:9s} -> {now:9s} {n:5d}")
    print()

    by_family: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        by_family[r["family"]][r["status"]] += 1
    print("=== by operator family ===")
    for fam, c in sorted(by_family.items()):
        _d, pct = _rate(c)
        print(f"  {fam:8s} {pct:5.1f}%   killed {c['killed']:5d}  survived {c['survived']:5d}")
    print()

    by_file: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        by_file[r["file"]][r["status"]] += 1

    scored = []
    for f, c in by_file.items():
        d, pct = _rate(c)
        if d >= 10:
            scored.append((pct or 0.0, d, f, c))
    scored.sort()

    print("=== weakest modules (>=10 decided) ===")
    for pct, _d, f, c in scored[:20]:
        nt = f"  unreached {c['no_tests']:3d}" if c["no_tests"] else ""
        print(f"  {pct:5.1f}%  {f:56s} k{c['killed']:4d} s{c['survived']:4d}{nt}")
    print()
    print("=== strongest modules ===")
    for pct, _d, f, c in scored[-12:]:
        print(f"  {pct:5.1f}%  {f:56s} k{c['killed']:4d} s{c['survived']:4d}")
    print()

    unreached = Counter(r["file"] for r in records if r["status"] == "no_tests")
    print(f"=== modules with unreached lines ({overall['no_tests']} mutants) ===")
    for f, n in unreached.most_common(15):
        print(f"  {n:4d}  {f}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "~/gcpsig-review")
