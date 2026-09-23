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
``error``     no test ran to a verdict because of the mutant or its record: a
              test module failed to import (the mutant broke something at
              import time), or the recorded span is not in the deployed source
              (generation drift). Of the audited campaign's 34, 20 are import
              failures and 6 drift (claims lens C6, 2026-09-23)
``unrun``     no test ran to a verdict because of the machine: an environment
              fault, or a kill with no test output — re-running can decide it
              (split from ``error`` 2026-09-23, seams lens S1)
``harness_error``  the harness itself failed on this mutant; says nothing about
              the suite, and is kept a separate word from ``error`` so a defect
              in this tooling can never be mistaken for a defect in the code

Timeouts are excluded from the headline ratio rather than scored either way: an
induced infinite loop proves the line is reachable, not that an assertion would
have caught a wrong value. Counting them as kills would flatter the suite.

``PASSES`` below is the 2026-08 campaign's own file layout, and nothing else:
``results_%d.jsonl``, the coverage-exact re-checks, ``hpc_results/`` and
``fullsuite/`` under one root. A campaign written anywhere else is not read, and
:func:`main` refuses rather than print a rate from whatever subset it found —
the layout ``scripts/hpc/mutation/README.md`` once described printed 71.0% with
576 undecided, silently, against an audited 75.3% (claims lens C2, 2026-09-23).
For a chunk campaign's single results directory, use ``report.py``.

Usage
-----
    python scripts/mutation/final_report.py ~/gcpsig-review
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

#: One result record as ``run_slice.py`` writes it. Values are heterogeneous, so this is the
#: honest annotation; added 2026-09-23, when a test importing this module brought it into
#: ``mypy src tests``' scope for the first time.
Record = dict[str, Any]

DECIDED = ("killed", "survived")

# Passes in the order they were run, each strictly stronger than the last on the
# mutants it touches. Later passes overwrite earlier ones only under the rule in
# `_supersedes`.
#
#   1 mirror          tests guessed from the source path
#   2 coverage-exact  tests that actually execute the mutated line
#   3 timeouts        the 576 the laptop could not finish, on a 1 h budget
#   4 uncapped        the 173 survivors whose covering set exceeded MAX_COVERING_TESTS=8
#   5 fullsuite       every remaining survivor against the ENTIRE suite
#
# Passes 3-5 ran on Atlas; see scripts/hpc/mutation/README.md. `fullsuite`
# arrives in two places: the 96-shard array (job 979382[]) and the 7 recovered
# after shard 5 crashed (job 979843[]). The 393 verdicts once preserved from the
# /var/tmp-exhausted attempt (979356[]) are quarantined as
# `fullsuite/fullsuite_keep.jsonl.QUARANTINED` and are NOT read: their pattern was
# removed on 2026-09-23, so restoring the file cannot re-merge 310 environment
# faults as kills. Those 393 mutants therefore have no clean whole-suite verdict
# (claims lens C1).
# The final field is the override policy, and the two are not interchangeable.
#
# "reselect" — this pass chose its tests from scratch and better, so its verdict
# replaces the earlier one outright (kills excepted). Pass 2 must be this: a
# mirror-heuristic `survived` for a line the mirror test never executes is an
# artifact, and pass 2 correctly rewrites it to `no_tests`. Blocking that
# rewrite leaves 1,145 phantom survivors in the denominator.
#
# "refine" — this pass reuses the same coverage-exact selection and only removes
# a limit, so it may sharpen a verdict but never un-decide one. See _supersedes.
#
# Each pattern carries the EXACT number of files the campaign wrote for it, so a
# layout missing one shard is refused rather than merged: a presence-only check
# printed 73.4% from one `timeouts` shard of 24 (invariants lens I6, 2026-09-23).
PASSES: tuple[tuple[str, tuple[tuple[str, int], ...], str], ...] = (
    ("mirror", (("results_%d.jsonl", 5),), "reselect"),
    (
        "coverage-exact",
        (
            ("recheck_res_%d.jsonl", 4),
            ("rc2_res_%d.jsonl", 5),
            ("rc3_res_%d.jsonl", 4),
            ("recheck_res_zero.jsonl", 1),
        ),
        "reselect",
    ),
    ("timeouts", (("hpc_results/timeouts_%d.jsonl", 24),), "refine"),
    ("uncapped", (("hpc_results/uncapped_%d.jsonl", 12),), "refine"),
    (
        "fullsuite",
        (("fullsuite/fullsuite_%d.jsonl", 96), ("fullsuite/lost7/fullsuite_%d.jsonl", 7)),
        "refine",
    ),
)


def _files(patterns: tuple[tuple[str, int], ...]) -> list[str]:
    """Every file a pass's patterns name, shard by shard."""
    return [pat % i if "%d" in pat else pat for pat, n in patterns for i in range(n)]


#: A test module named in pytest's short summary — ``ERROR <path>.py`` with no ``::<test>``.
_MODULE_ERROR = re.compile(r"^ERROR \S+\.py(?: - .*)?$", re.MULTILINE)


def _is_collection_error(detail: str) -> bool:
    """Whether a stored ``detail`` tail records a test module failing to import, and no failure.

    The run-time rule in ``run_slice.run_tests`` reads pytest's ``ERROR collecting`` header in
    the full output; a record keeps an 800-character tail, where the header may be gone but
    the summary survives. A tail whose last line counts no failed test and whose summary
    names a module, not a test, ran no test.
    """
    lines = detail.strip().splitlines()
    last = lines[-1] if lines else ""
    named = "ERROR collecting" in detail or _MODULE_ERROR.search(detail) is not None
    return named and "failed" not in last and re.search(r"\d+ errors? in ", last) is not None


def evidenced(rec: Record) -> Record:
    """Rescore a ``killed`` whose record shows no test ran.

    ``unrun`` if nothing ran at all; ``error`` if a test module failed to import.

    ``run_slice.run_tests`` has refused exit 1 with empty output since ``2fa2eda``
    (2026-08-12). The rule has to be applied here as well, because records written
    before it are frozen by :func:`_supersedes`' "a kill is never revisited": the
    ``timeouts`` and ``uncapped`` cluster phases (979296[], 979297[]) ran under an
    interpreter with no pytest and wrote 717 such kills — empty ``detail``, 0.07–0.38 s
    each, on selections of up to 47 test files — and the audited 75.3% counted all of
    them. The clean ``fullsuite`` run let 78 of the 147 ``uncapped`` ones survive the
    entire suite (invariants lens I1, 2026-09-23).

    The collection rule is here for the same reason: ``run_slice`` scores a collection error
    ``error`` since round 1 (claims lens C7), but a harness pinned before it — the two
    queued ``acquisition/`` campaigns — scored one ``killed`` whenever another selected file
    was collected after the failing one, and ``report.py`` read those as kills (seams lens S4).
    """
    if rec["status"] != "killed":
        return rec
    detail = str(rec.get("detail") or "")
    if not detail.strip():
        return {**rec, "status": "unrun", "detail": "killed with no test output: nothing ran"}
    if _is_collection_error(detail):
        return {**rec, "status": "error", "detail": f"a test module failed to import\n{detail}"}
    return rec


def _load(root: Path, patterns: tuple[tuple[str, int], ...]) -> dict[str, Record]:
    """One pass's records, keyed by mutant; within a pass the last record written wins."""
    out: dict[str, Record] = {}
    for name in _files(patterns):
        path = root / name
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rec = evidenced(json.loads(line))
                    out[rec["mid"]] = rec
    return out


def _supersedes(was: str | None, now: str, policy: str) -> bool:
    """Decide whether a later pass's verdict replaces an earlier one.

    A ``killed`` verdict is never revisited, under either policy. Killing is
    monotone in the test set, so a mutant killed by a subset stays killed
    however a later pass selected its tests.

    Beyond that the policies differ, and the difference is load-bearing in both
    directions:

    ``reselect`` replaces anything else. Pass 2 rewrote 1,145 mirror-heuristic
    ``survived`` verdicts to ``no_tests`` — those lines have no covering test at
    all, and keeping them as survivors would have inflated the denominator with
    mutants no test could ever have caught.

    ``refine`` additionally refuses to un-decide. The cluster phases report
    ``error`` when the recorded span is absent from the *deployed* checkout — 49
    across the three phases, 43 of them in ``fullsuite``, from the disclosed
    working-tree drift in `fields.py`, `gcam.py` and `human_impact.py`.
    That is a fact about which source the cluster had, not about the tests, so
    the laptop verdict stands rather than being deleted from the denominator.
    """
    if was is None:
        return True
    if was == "killed":
        return False
    if policy == "reselect":
        return True
    return now in DECIDED or was not in DECIDED


def merge(root: Path) -> tuple[dict[str, Record], dict[str, Counter[tuple[str, str]]]]:
    """Authoritative status per mutant, plus each pass's transitions.

    A pass that loads nothing has no entry in the transitions. :func:`main`
    refuses an incomplete layout; this function does not, since it is also read
    on partial layouts (``scripts/hpc/mutation/prepare_phases.py`` merges before
    the cluster ran).
    """
    final: dict[str, Record] = {}
    transitions: dict[str, Counter[tuple[str, str]]] = {}

    for name, patterns, policy in PASSES:
        loaded = _load(root, patterns)
        if not loaded:
            continue
        moves: Counter[tuple[str, str]] = Counter()
        for mid, rec in loaded.items():
            was = final.get(mid, {}).get("status")
            if not _supersedes(was, rec["status"], policy):
                continue
            if was is not None:
                moves[(was, rec["status"])] += 1
            final[mid] = rec
        transitions[name] = moves
    return final, transitions


def _rate(counter: Counter[str]) -> tuple[int, float | None]:
    decided = sum(counter[s] for s in DECIDED)
    return (decided, 100.0 * counter["killed"] / decided) if decided else (0, None)


def main(root_arg: str) -> None:
    """Print the authoritative campaign verdict.

    Raises
    ------
    SystemExit
        If any file a pass in ``PASSES`` names is absent under ``root``, or if any
        mutant in ``root/mutants.jsonl`` has no record. A merge over part of the
        layout prints a different rate with no other sign.
    """
    root = Path(root_arg).expanduser()
    missing = [n for _, patterns, _ in PASSES for n in _files(patterns) if not (root / n).exists()]
    if missing:
        shown = ", ".join(missing[:6]) + (
            f" and {len(missing) - 6} more" if len(missing) > 6 else ""
        )
        raise SystemExit(
            f"final_report: {len(missing)} file(s) of the layout absent under {root}: {shown}. "
            "PASSES is the 2026-08 campaign's layout, shard by shard; a merge "
            "without every file is not the audited verdict. For one results "
            "directory, use scripts/mutation/report.py."
        )
    final, transitions = merge(root)
    # Every file present is not every record present: run_slice opens its output before the
    # first verdict, so a shard killed early leaves a short file, and an emptied one printed
    # 67.5% with exit 0 (seams lens S5, 2026-09-23). The campaign's own mutant list says
    # what a complete merge holds.
    with open(root / "mutants.jsonl", encoding="utf-8") as fh:
        expected = {json.loads(line)["mid"] for line in fh if line.strip()}
    absent = expected - final.keys()
    if absent:
        raise SystemExit(
            f"final_report: {len(absent)} of the {len(expected)} mutants in mutants.jsonl have "
            f"no record under {root} (e.g. {sorted(absent)[0]}); a shard is short."
        )
    records = list(final.values())

    overall = Counter(r["status"] for r in records)
    decided, rate = _rate(overall)

    print(f"mutants                : {len(records)}")
    print(f"  {dict(overall)}")
    shown_rate = f"{rate:.1f}%" if rate is not None else "-"
    print(f"  KILL RATE (decided)  : {shown_rate}   ({overall['killed']}/{decided})")
    unreached_lines = {(r["file"], r["line"]) for r in records if r["status"] == "no_tests"}
    print(
        f"  mutants on unreached lines: {overall['no_tests']}"
        f"  ({len(unreached_lines)} distinct lines)"
    )
    undecided = {
        s: overall[s] for s in ("timeout", "error", "unrun", "harness_error") if overall[s]
    }
    print(f"  undecided            : {sum(undecided.values())}  {undecided}")
    print()

    for name, moves in transitions.items():
        real = {k: v for k, v in moves.items() if k[0] != k[1]}
        if not real:
            continue
        print(f"=== corrections applied by the {name} pass ===")
        for (was, now), n in sorted(real.items(), key=lambda kv: -kv[1]):
            print(f"   {was!s:9s} -> {now:9s} {n:5d}")
        print()

    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for r in records:
        by_family[r["family"]][r["status"]] += 1
    print("=== by operator family ===")
    for fam, c in sorted(by_family.items()):
        _d, pct = _rate(c)
        # A family with nothing decided has no rate (it crashed here; linear lens, 2026-09-24).
        shown = f"{pct:5.1f}%" if pct is not None else "    -"
        print(f"  {fam:8s} {shown}   killed {c['killed']:5d}  survived {c['survived']:5d}")
    print()

    by_file: dict[str, Counter[str]] = defaultdict(Counter)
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
