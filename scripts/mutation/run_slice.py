"""Execute a slice of mutants and record whether the test suite kills each one.

Status recorded per mutant:

``killed``
    At least one selected test FAILED. The suite has power against this defect.
``survived``
    Every selected test PASSED with the code deliberately broken.
``no_tests``
    No test covers this line at all, or pytest collected nothing to run (exit 5 — every
    selected test deselected by ``-m "not network"``). Not a survivor — an absence. With a
    coverage map, a mutant on a line the map says no test executes still runs its file's
    tests; if one fails, the line ran and the kill stands, and otherwise it is ``no_tests``.
``error``
    No test ran to a verdict because of the *mutant or its record*: a test module failed to
    import (the mutation broke something at import time — whatever pytest's exit code, see
    :func:`run_tests`), or the recorded span is not in this source (drift, raised by
    :func:`apply_mutant`). Re-running it here gives the same answer.
``unrun``
    No test ran to a verdict because of the *machine*: an environment fault, or an exit with
    no output. Re-running it can decide it. Split from ``error`` on 2026-09-23, because one
    word for five causes left the only distinction in ``detail`` prose, and the owed re-run
    of the audited campaign could not be selected from the records (seams lens S1).
``timeout``
    Exceeded the per-mutant budget, usually an induced infinite loop.

``survived`` is the finding that matters, but it is not automatically a test
gap: a mutant can be semantically equivalent to the original, in which case no
test could ever kill it. Survivors are adjudicated downstream.

Driver scripts
--------------
A mutant under ``scripts/`` is applied, selected and scored exactly as one under
``src/gcpsig/``: the coverage map keys both trees (``covmap.MEASURED``), and only the
mirror differs, because a driver has no package to mirror
(:func:`script_mirror_candidates`). Since 2026-12-08, when the test-vacuity lens that
had hand-mutated the drivers was retired (``docs/review_process.md``).

Isolation
---------
Each worker runs in its own copy of the repository, so a mutation can never leak
into another worker or into the user's tree.

The editable-install hazard
---------------------------
``gcpsig`` is installed editable and ``_editable_impl_gcpsig.pth`` hard-codes the
*original* source path. Without ``PYTHONPATH`` pointing at the working copy, the
tests import unmutated code, every mutant reports ``survived``, and the harness
prints a flawless suite while measuring nothing. :func:`assert_import_provenance`
makes that failure loud. Do not remove it.

Usage
-----
    python scripts/mutation/run_slice.py --repo . --mutants out/mutants.jsonl \
        --out out/results.jsonl --start 0 --count 200
"""

from __future__ import annotations

import argparse
import ast
import fcntl
import functools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

try:  # imported as a package by the tests; run as a script from the repository root
    from scripts.mutation.generate import collect_file, source_lines
except ImportError:
    from generate import (  # type: ignore[import-not-found,no-redef]
        collect_file,
        source_lines,
    )

COPY_IGNORE = shutil.ignore_patterns(
    ".git",
    "__pycache__",
    "*.pyc",
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "data",
    "results",
    "notebooks",
)


def apply_mutant(repo: Path, mutant: Mutant) -> str:
    """Splice the mutant into the working copy; return the original file text.

    Every way the recorded span can fail to exist in the deployed source raises
    ``ValueError``, and that uniformity is the point. Mutants are generated
    against one checkout and applied against another, so drift is expected and
    is a per-mutant `error`, not a shard-level failure.

    The bounds check below is not defensive padding. Without it a line number
    past EOF reached ``offs[line - 1]`` and raised ``IndexError``, which the
    caller did not catch: on the Atlas fullsuite array, shard 5 hit a stale
    ``gcam.py:591`` at mutant 10 of 16 and the traceback took the loop with it.
    One mutant had genuinely drifted; the six behind it were in six unrelated
    files and were lost to nothing but position in the queue.
    """
    target = repo / mutant["file"]
    try:
        src = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"unreadable source for {mutant['mid']}: {exc}") from exc

    offs, total = [0], 0
    for line in source_lines(src):
        total += len(line)
        offs.append(total)

    nlines = len(offs) - 1
    for key in ("line", "end_line"):
        if not 1 <= mutant[key] <= nlines:
            raise ValueError(
                f"{key} {mutant[key]} out of range for {mutant['file']} "
                f"({nlines} lines) applying {mutant['mid']}"
            )

    start = offs[mutant["line"] - 1] + mutant["col"]
    end = offs[mutant["end_line"] - 1] + mutant["end_col"]

    if src[start:end] != mutant["original"]:
        raise ValueError(
            f"span mismatch for {mutant['mid']}: "
            f"expected {mutant['original']!r}, found {src[start:end]!r}"
        )

    mutated = src[:start] + mutant["mutated"] + src[end:]
    try:
        compile(mutated, str(target), "exec")
    except SyntaxError as exc:
        # A module that does not parse is a defect of the GENERATOR, not a mutant, so it is
        # refused before any test runs. What pytest does with one depends on the selection: a
        # test importing it at module level fails COLLECTION, which under `-x` exits 1 when
        # another selected file is collected after it and 2 when it is the last or only one; a
        # lazy import inside a test fails that test, exit 1. On the l2/ chunk-2 campaign exactly
        # one of 303 mutants did this, two files were selected, and it was scored `killed`
        # (generate.py's byte-vs-character column defect). `run_tests` now scores a collection
        # error `error` at either exit code; the lazy-import case is why this guard stays.
        raise ValueError(
            f"mutant {mutant['mid']} does not compile: {exc.msg} (line {exc.lineno})"
        ) from exc
    _write_atomically(target, mutated)
    return str(src)


def _write_atomically(path: Path, text: str) -> None:
    """Replace a file's contents in one step, so a write that fails leaves the old file whole.

    ``Path.write_text`` truncates before it writes. A mutant write that failed part-way —
    a quota error on the shared ``/hpctmp`` every campaign's scratch lives on — left a
    truncated file that nothing restored, because the caller learns the original only
    when this function returns; the next mutant, in another file, then failed on it and
    scored ``killed`` (invariants lens I4, 2026-09-23, measured with an injected
    ``EDQUOT``). A rename either happens or does not.
    """
    tmp = path.with_name(f"{path.name}.mutation-tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


#: One mutant record as it travels through this module: the JSONL row `generate.py` wrote,
#: plus whatever `_slim` keeps. Values are heterogeneous (str / int), so this is the honest
#: annotation rather than a false `dict[str, str]`. Added 2026-09-13, when a test importing
#: this module brought it into `mypy src tests`' scope for the first time.
Mutant = dict[str, Any]


#: The tree a driver script lives in, beside ``src/gcpsig``. A path under it is a *script*.
SCRIPTS: Final = "scripts"


def is_script(source_file: str) -> bool:
    """Whether a mutant's file is under ``scripts/`` rather than the ``gcpsig`` package."""
    return Path(source_file).parts[:1] == (SCRIPTS,)


def mirror_candidates(source_file: str, repo: Path | None = None) -> list[str]:
    """Mirror a source path onto its plausible test files, widest match last.

    CLAUDE.md states tests mirror the ``src/gcpsig/`` layout, but the mapping is
    not literal: a private module ``_verdict.py`` is tested by ``test_verdict.py``,
    not ``test__verdict.py``. Getting that wrong reports "no test reaches this
    line" for a module that is in fact tested — a fabricated finding, which is
    worse than a missed one in an audit whose whole purpose is trustworthiness.

    The directory fallback is deliberately broad. Selecting too many tests costs
    time; selecting too few invents survivors.

    Only a path under ``src/gcpsig/`` mirrors by this rule. It strips two leading parts, so
    a ``scripts/`` path mapped to the whole ``tests/`` tree (three parts) or to nothing
    (two or four), neither of them its test (invariants lens I8, 2026-09-23). A driver
    script has its own rule, :func:`script_mirror_candidates`, which needs ``repo`` to find
    its tests; a ``src/gcpsig/`` path ignores ``repo``, so its candidates are what they were.
    """
    if is_script(source_file):
        return script_mirror_candidates(source_file, repo)
    parts = Path(source_file).parts
    if len(parts) < 3 or parts[:2] != ("src", "gcpsig"):
        return []
    sub = Path(*parts[2:])
    stem = sub.name.removesuffix(".py")
    out = [
        str(Path("tests") / sub.parent / f"test_{stem}.py"),
        str(Path("tests") / sub.parent / f"test_{stem.lstrip('_')}.py"),
        # `strip`, not `lstrip`: a DUNDER module's mirror has no trailing underscores either.
        # `"__main__".lstrip("_")` is `"main__"`, so `l2/__main__.py` matched neither
        # `test___main__.py` nor `test_main__.py` and fell through to the whole-package sweep —
        # measured on the l2/ chunk-2 campaign (2026-09-13): all 122 `__main__.py` mutants ran
        # the entire `tests/study2/gdelt/l2` directory, ~30 min each, and 28 of the first 54
        # results came back `timeout` at a 900 s budget, i.e. UNDECIDED. `test_main.py` is the
        # module's real mirror and the covmap lists it. Narrowing the fallback from a directory
        # to a file that exists can only make selection more precise; the covmap still supplies
        # every other covering file.
        str(Path("tests") / sub.parent / f"test_{stem.strip('_')}.py"),
        str(Path("tests") / sub.parent),  # whole mirrored package
    ]
    seen: list[str] = []
    for c in out:
        if c not in seen:
            seen.append(c)
    return seen


def _driver_stem(name: str) -> str:
    """``study1_phase1_run.py`` -> ``phase1_run``: the name a driver's test file is named for."""
    stem = name.removesuffix(".py")
    for prefix in ("study1_", "study2_"):
        if stem.startswith(prefix):
            return stem.removeprefix(prefix)
    return stem


@functools.lru_cache(maxsize=8)
def _script_loaders(tests_root: str) -> dict[str, tuple[str, ...]]:
    """Map each name a test file gives a driver by path to the test files that give it.

    A driver's tests load it by path: ``_ROOT / "scripts" / "study1_phase1_run.py"`` for
    ``importlib``, or to copy it into a scratch repository and run it as a program. Either way
    the file holds a string literal equal to the driver's file name, or to ``scripts/`` and the
    name. An exact literal, not a substring, so a docstring that mentions a driver or a job
    script that runs it (``"SCRIPT=scripts/study1_phase1_run.py"``) does not count. Keys are
    the literals as written; values are paths relative to the repository, sorted. Cached per
    tests tree: a campaign mutates sources, never its tests.
    """
    root = Path(tests_root)
    found: dict[str, set[str]] = {}
    for test_file in sorted(root.rglob("test_*.py")):
        if "__pycache__" in test_file.parts:
            continue
        try:
            tree = ast.parse(test_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            continue
        rel = str(Path("tests") / test_file.relative_to(root))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.endswith(".py") and "\n" not in node.value:
                    found.setdefault(node.value, set()).add(rel)
    return {name: tuple(sorted(files)) for name, files in found.items()}


def script_mirror_candidates(source_file: str, repo: Path | None) -> list[str]:
    """Return the test files that mirror a driver script, each a file that exists in ``repo``.

    A driver has no package to mirror: ``scripts/study1_phase1_run.py`` is tested by
    ``tests/acquisition/test_phase1_run_driver.py``, ``scripts/study1_battery_run.py`` by
    ``tests/alternatives/test_battery_run_driver.py``. The convention, read off the tree on
    2026-12-08, is the driver's name without its ``study1_`` prefix, as
    ``test_<name>_driver.py``, in whichever test package holds the code the driver runs. 41 of
    the 105 top-level ``study1_*.py`` drivers have one; 45 more are loaded by path by some test,
    and 19 by none. Where it exists it is the mirror, as a package module's ``test_<module>.py``
    is: the narrowest candidate that exists.

    A driver without one is mirrored by every test file that loads it by path
    (:func:`_script_loaders`). ``study1_phase3_run.py`` has three in-process loaders under
    ``tests/supervised/phase3/``, which the coverage map sees, and
    ``tests/controls/runners/test_start_state_configs.py``, which runs it as a program from a
    scratch copy, in a ``subprocess`` coverage does not follow. There is no narrowest of them,
    so all are kept; each is a file, never a directory (invariants lens I3).

    Only a top-level driver (``scripts/<name>.py``) has candidates; a module under
    ``scripts/mutation/`` or ``scripts/hpc/`` is selected from the coverage map alone. Without
    ``repo`` there is no tree to find them in, and the list is empty.
    """
    parts = Path(source_file).parts
    if repo is None or len(parts) != 2 or parts[0] != SCRIPTS or not parts[1].endswith(".py"):
        return []
    tests_root = repo / "tests"
    if not tests_root.is_dir():
        return []
    name = parts[1]
    convention = sorted(
        str(p.relative_to(repo))
        for p in tests_root.rglob(f"test_{_driver_stem(name)}_driver.py")
        if "__pycache__" not in p.parts
    )
    if convention:
        return convention
    loaders = _script_loaders(str(tests_root.resolve()))
    return sorted({*loaders.get(name, ()), *loaders.get(f"{SCRIPTS}/{name}", ())})


#: Most covering test files to run for one mutant. The coverage map is exact but
#: unbounded: a line in a widely-imported module can be executed by 60 test files,
#: which makes one mutant cost a full suite run. Capping trades a little rigour for
#: a campaign that finishes. Ordering puts the mirror file and same-package files
#: first, because a killing test is far likelier to be near the code than far from
#: it, and `-x` stops at the first failure — so a *killed* verdict under the cap is
#: exactly as sound as it would be uncapped. Only a *survived* verdict is weakened,
#: and only for the mutants that exceed the cap. Every result records ``covering``
#: (the map's covering-set size) and ``cap`` beside the ``tests`` that ran, so a
#: capped survivor is identifiable from its record — before 2026-09-23 it was not,
#: and this comment said it was (claims lens C5). ``GCPSIG_MAX_COVERING_TESTS=0``
#: lifts the cap entirely; the ``uncapped`` cluster phase and the chunk campaigns'
#: task scripts set it, and the ``timeouts`` phase ran at the default 8.
MAX_COVERING_TESTS = int(os.environ.get("GCPSIG_MAX_COVERING_TESTS", "8"))

#: ``GCPSIG_FULL_SUITE=1`` ignores selection entirely and runs the whole ``tests/``
#: tree against every mutant. Prohibitively slow on one machine — roughly 2.5 h per
#: mutant — but it is the only way to turn "survived its covering tests" into
#: "survived every test in the project", which is also what settles equivalent-mutant
#: adjudication instead of leaving it to judgement.
FULL_SUITE = os.environ.get("GCPSIG_FULL_SUITE", "") not in ("", "0", "false")


def _mapped(mutant: Mutant, covmap: dict[str, list[str]]) -> list[str] | None:
    """Return the coverage map's covering set for this mutant's line (else its file), uncapped."""
    return covmap.get(f"{mutant['file']}:{mutant['line']}") or covmap.get(mutant["file"])


def selection_basis(mutant: Mutant, covmap: dict[str, list[str]]) -> str:
    """Name what :func:`select_tests` selected from, for the record.

    ``line`` — the tests that execute the mutant's statement. ``file`` — no test executes
    it (or coverage could not see the process that does), so the tests of its whole file
    ran: a ``survived`` there is not evidence that a test reached the line. ``mirror`` — no
    coverage map entry at all. ``fullsuite`` — every test. A reader could not tell these
    apart before 2026-09-23 (seams lens S6).
    """
    if FULL_SUITE:
        return "fullsuite"
    if covmap.get(f"{mutant['file']}:{mutant['line']}"):
        return "line"
    if covmap.get(mutant["file"]):
        return "file"
    return "mirror"


def _cap(tests: list[str], mutant: Mutant, repo: Path | None = None) -> list[str]:
    """Order covering tests by proximity to the mutated module, then cap.

    ``repo`` finds a driver script's mirrors (:func:`script_mirror_candidates`); a
    ``src/gcpsig/`` mutant's mirrors do not depend on it.
    """
    mirrors = set(mirror_candidates(mutant["file"], repo))
    parts = Path(mutant["file"]).parts
    pkg = str(Path("tests") / Path(*parts[2:]).parent) if len(parts) >= 3 else ""

    def rank(t: str) -> tuple[int, str]:
        if t in mirrors:
            return (0, t)
        if pkg and t.startswith(pkg):
            return (1, t)
        return (2, t)

    ordered = sorted(tests, key=rank)
    return ordered if MAX_COVERING_TESTS <= 0 else ordered[:MAX_COVERING_TESTS]


def select_tests(
    mutant: Mutant, covmap: dict[str, list[str]], repo: Path | None = None
) -> list[str]:
    """Test files that execute the mutated line.

    A coverage map, when supplied, is exact, and its entries run up to
    :data:`MAX_COVERING_TESTS` of them, nearest first (:func:`_cap`). Without a
    map entry the selection is the mirror alone — a heuristic that resolves to the
    *narrowest* candidate that actually exists, so the broad directory sweep fires
    only when no specific mirror file is present. A mirror can miss a killing test
    in another file, so ``survived`` under mirror selection is an *upper bound* on
    weakness, and nothing here re-checks it: a campaign run without ``--covmap``
    reports mirror-basis verdicts. That, not :func:`_cap`, is what put
    ``acquisition/`` chunk 3 and ``streaming/`` chunk 1 on a mirror basis — both
    ran with no coverage map (claims lens C8, 2026-09-23).

    The mirror file is **always** added to a coverage-map selection, never replaced
    by it. A coverage map is exact only about the tests that existed when it was
    built, and it is built once per campaign — so a test written *afterwards* for
    the very line under test is invisible to it, and the mutant it kills is
    reported ``survived``. That is not hypothetical: during Tier 2 the map listed
    only ``test_outcome8_control.py`` for ``_interp_threshold_crossing``, a new
    ``TestInterpThresholdCrossing`` was added to ``test_power_sweep.py``, and the
    harness scored 0 of 17 on mutants that a direct run killed 17 of 17. The bias
    runs against newly-written tests specifically, which is exactly backwards for a
    campaign whose purpose is to check whether new tests add anything.

    Only a mirror *file* is added. Appended tests run last, and under ``-x`` a kill
    stops at the first failure, so only a would-be survivor ever pays for them: an
    appended directory pushed survivors past the budget into ``timeout``, which
    leaves the denominator — the flattering direction (invariants lens I3,
    2026-09-23; 572 of 12,833 mutants had a whole package appended). A mirror file
    can still turn ``survived`` into ``killed``, or, if it alone outruns the budget,
    into ``timeout``.

    Under :data:`FULL_SUITE` no selection happens at all — the entire suite runs,
    so a ``survived`` verdict carries no selection caveat whatsoever.

    A driver script's mirror is **every** file :func:`script_mirror_candidates` returns: its
    ``_driver`` test, or, without one, each test that loads it by path, among them the ones that
    run it as a program, where coverage cannot see. Each is a file, never a directory, so I3's
    cost does not return: only a would-be survivor pays for them, and each is a test of that
    driver.
    """
    if FULL_SUITE:
        return ["tests"]

    mirror: list[str] = []
    if is_script(mutant["file"]):
        mirror = script_mirror_candidates(mutant["file"], repo)
    else:
        candidates = mirror_candidates(mutant["file"])
        if repo is None:
            mirror = candidates[:1]
        else:
            for cand in candidates:
                if (repo / cand).exists():
                    mirror = [cand]
                    break

    mapped = _mapped(mutant, covmap)
    if mapped is not None:
        selected = _cap(mapped, mutant, repo)
        return selected + [m for m in mirror if m.endswith(".py") and m not in selected]
    return mirror


def _subprocess_env(repo: Path) -> dict[str, str]:
    """Environment forcing imports to resolve inside the working copy.

    BLAS threading is pinned to one thread per worker. numpy/scipy otherwise
    spawn a thread pool per process, so N mutation workers become N x cores
    runnable threads: five workers drove load average past 50 on a 12-core box
    and every run slowed down together. One thread each keeps the campaign
    throughput-bound on worker count, which is the thing we actually control.

    ``PY_COLORS=0``: the verdict is parsed from pytest's text, and pytest colours it whenever the
    caller's environment says so (``FORCE_COLOR``, set by some terminals). A coloured
    ``ERROR collecting`` header misses the ``^_+`` anchor, and a collection error scored
    ``killed`` — round 1's defect, reopened by a terminal setting (measured 2026-09-24).
    ``PY_COLORS`` takes precedence over ``FORCE_COLOR`` in pytest. Atlas sets neither.
    """
    return dict(
        os.environ,
        PY_COLORS="0",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=str(repo / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        VECLIB_MAXIMUM_THREADS="1",
    )


def _kill_group(proc: subprocess.Popen[str]) -> None:
    """Kill every process in ``proc``'s session group, then reap ``proc``."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.communicate()


def run_tests(repo: Path, tests: list[str], timeout: int) -> tuple[str, str]:
    """Run the selected tests against the mutated tree."""
    existing = [t for t in tests if (repo / t).exists()]
    if not existing:
        return "no_tests", "no covering test file exists"

    # No --timeout flag: pytest-timeout is not in the pinned environment, and the
    # subprocess timeout below is the authority anyway.
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        *existing,
        "-x",
        "-q",
        "--no-header",
        "-p",
        "no:cacheprovider",
        "-m",
        "not network",
    ]
    # Its own session, so the whole group can be killed. `subprocess.run(timeout=)` kills the
    # direct child only: a mutant that hangs a pool worker left the worker spinning on the
    # shard's one core, every later selection ran slower, and a would-be survivor was pushed
    # into `timeout` — out of the denominator (linear lens L4, 2026-09-24, measured 3.3x).
    proc = subprocess.Popen(
        cmd,
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=_subprocess_env(repo),
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        return "timeout", f"exceeded {timeout}s"
    _kill_group(proc)  # anything the run started and did not wait for

    # Capture BOTH streams. Recording only stdout hid a compute-node failure in
    # which pytest exited 1 in 0.09s having printed nothing at all: `detail` came
    # back empty, so 1,121 mutants were logged `killed` with no evidence that a
    # single test had run. A verdict with no diagnostic attached is not a verdict,
    # and `killed` is the direction that flatters the suite.
    out = stdout or ""
    err = stderr or ""
    tail = out[-1200:]
    if err.strip():
        tail = f"{tail}\n--- stderr ---\n{err[-800:]}"

    if proc.returncode == 0:
        return "survived", tail[-600:]
    if proc.returncode == 1:
        # pytest exits 1 for "tests failed", but also prints a summary when it
        # does. Exit 1 with no stdout means it never got as far as running
        # anything, which is an error in the harness or environment, not a kill.
        if not out.strip():
            return "unrun", f"exit 1 with empty stdout (nothing ran){tail}"
        infra = _infrastructure_failure(out, err)
        if infra is not None:
            return "unrun", f"environment failure, not a kill: {infra}\n{tail[-600:]}"
        broken = _COLLECTION_ERROR.search(out)
        if broken is not None:
            return "error", f"{broken.group(1)} failed to import; no test ran\n{tail[-600:]}"
        return "killed", tail[-800:]
    if proc.returncode == 5:
        return "no_tests", "pytest collected nothing"
    return "error", tail[-800:]


#: Failures of the machine, not of the code under test. pytest exits 1 for these
#: exactly as it does for a real assertion failure, and prints plenty of output, so
#: neither the exit code nor the empty-stdout guard separates them.
_INFRASTRUCTURE_SIGNATURES: Final = (
    "could not create numbered dir",  # tmpdir root exhausted / unwritable
    "No usable temporary directory",
    "No space left on device",
    "OSError: [Errno 28]",
    "Cannot allocate memory",
    "MemoryError",
    "Read-only file system",
    # The same conditions under other names (invariants lens I5, 2026-09-23). A full
    # disk on a quota-managed filesystem — /hpctmp, where every campaign's scratch
    # lives — is EDQUOT, not ENOSPC; each of these scored `killed`.
    "Disk quota exceeded",
    "[Errno 122]",
    "Input/output error",
    "Stale file handle",
    "Too many open files",
    # A TMPDIR longer than ~75 characters overflows the forkserver's socket path: every test
    # that starts a process pool fails, and a no-op mutant scored `killed` (seams lens S7,
    # 2026-09-23, measured at 116 characters). The per-shard control in `main` catches the
    # faults this list does not name.
    "AF_UNIX path too long",
)


#: A test MODULE that failed to import: pytest heads its traceback ``ERROR collecting <path>``.
#: A test that errored in setup is headed ``ERROR at setup of <test>`` and is a kill — its fixture
#: called the mutated code and raised (47 of the audited campaign's kills are that). The header,
#: not the short-summary line ``ERROR <path>.py``: that line's shape also appears in a failing
#: test's captured stdout, above the summary, and matching it would score a real kill ``error``
#: (measured on pytest 9.0.3 output, 2026-09-23).
#:
#: A collection error means no test ran, and the verdict must not depend on which files were
#: selected or in what order. It did: under ``-x`` pytest exits 1 — the kill code — when another
#: selected file is collected after the one that failed, and 2 when that one is the last or only
#: file. So the same mutant was ``error`` in the audited campaign (20 of them, every one a
#: single-file selection) and ``killed`` in the ``l2/`` chunk-1 campaign (5, each first of seven
#: files), and exit 2 already scored ``error``. Measured 2026-09-23 on the records and on pytest
#: 9.0.3 (claims lens C7, corrected: the lens reproduced the one-file case and predicted the
#: other; the order dependence is the invariants lens's).
_COLLECTION_ERROR: Final = re.compile(r"^_+ ERROR collecting (.+?) _+$", re.MULTILINE)


def _infrastructure_failure(out: str, err: str) -> str | None:
    """Name the environment fault in a failing run, or ``None`` if it looks genuine.

    This exists because of a measured, headline-sized error. The Atlas ``fullsuite``
    array first ran as job 979356, which exhausted the compute nodes' ``/var/tmp``;
    pytest then failed to create its ``tmp_path`` roots and exited 1 with a full
    traceback. Every one of those runs was recorded ``killed``. 393 of those verdicts
    were preserved into the merge as "legitimate", and they carried **310 kills at a
    78.9% rate** — against **35 kills at 2.4%** in the clean re-run (job 979382) of the
    *other* 1,535 mutants; the two sets are disjoint, and the 393 were never re-run
    cleanly (claims lens C1, 2026-09-23). The contaminated set alone moved the campaign
    headline from 75.3% to 79.5%.

    The tell was runtime: the clean run produced **no kill faster than 60 seconds**,
    because reaching a genuine failure means running a large part of a ~40 minute
    suite. The contaminated run produced 109 kills under 60 seconds and 81 under 30.

    So: an environment fault must never score as a kill. It is the one direction that
    flatters the suite, and the audit's whole value is that its errors do not run that
    way. Runtime is deliberately *not* used as a criterion here — a fast kill is
    legitimate when the mutant breaks an early import — only the fault signature is.
    """
    blob = f"{out}\n{err}"
    for sig in _INFRASTRUCTURE_SIGNATURES:
        if sig in blob:
            return sig
    return None


def assert_import_provenance(repo: Path) -> None:
    """Abort unless the interpreter can run the suite against THIS working copy.

    Two separate things must hold, and the second was learned the hard way.

    1. ``import gcpsig`` must resolve inside the copy, or mutations are applied
       to a file nobody imports.
    2. ``pytest`` must be importable **by this same interpreter**. Checking (1)
       alone is not enough: ``PYTHONPATH`` makes ``import gcpsig`` succeed in
       *any* Python, so the provenance check passed on a cluster interpreter
       that had no pytest at all. Every mutant then came back ``killed`` in
       0.09s having run nothing — 1,920 of them — because pytest exited 1
       before printing a byte. A guard that validates the input while ignoring
       the tool is worse than no guard, since it manufactures confidence.

    A mutant under ``scripts/`` needs nothing more, and the reason is structural, not
    assumed (checked 2026-12-08 over every test that names one of the four drivers rounds 1,
    8 and 11 left to the vacuity lens). A driver is not imported through any installed path,
    so no ``.pth`` can point its tests elsewhere: they load it from their own location,
    ``Path(__file__).resolve().parents[k] / "scripts" / name``, or copy it from there into a
    scratch repository, and the tests run from this copy, so that is this copy's file. What a
    driver imports in turn is ``gcpsig``, which (1) covers, or a sibling script from its own
    directory. Whether the run can tell a broken driver from a sound one is the self-check's
    question, not this guard's (:func:`selfcheck` with ``scripts=True``).
    """
    proc = subprocess.run(
        [sys.executable, "-c", "import gcpsig; print(gcpsig.__file__)"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_subprocess_env(repo),
        timeout=180,
        check=False,
    )
    resolved = (proc.stdout or "").strip()
    expected = str(repo.resolve())
    if not resolved.startswith(expected):
        raise SystemExit(
            "ABORT: `import gcpsig` resolves to\n"
            f"    {resolved}\n"
            f"but this worker mutates\n    {expected}/src/gcpsig\n"
            "Every mutant would report `survived` against unmutated code. "
            "Fix PYTHONPATH / the editable install before running the campaign."
        )

    probe = subprocess.run(
        [sys.executable, "-c", "import pytest; print(pytest.__version__)"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_subprocess_env(repo),
        timeout=180,
        check=False,
    )
    if probe.returncode != 0:
        raise SystemExit(
            f"ABORT: {sys.executable} cannot import pytest\n"
            f"    {(probe.stderr or '').strip()[:300]}\n"
            "Every mutant would exit 1 before running a test and be recorded as "
            "`killed`. Point the campaign at an interpreter with the dev extra "
            "installed."
        )
    print(
        f"import provenance OK: {resolved}\n"
        f"pytest {(probe.stdout or '').strip()} via {sys.executable}",
        flush=True,
    )


def _slim(mutant: Mutant) -> Mutant:
    keys = ("mid", "file", "line", "operator", "family", "original", "mutated", "context")
    return {k: mutant[k] for k in keys}


#: The script self-check's break: ``(driver, enclosing function, the call it drops)``. The Phase-1
#: driver's end check, ``unmoved``, refuses to write a record whose code moved during the step;
#: ``tests/acquisition/test_phase1_run_driver.py``'s ``test_code_that_moved_writes_no_record``
#: substitutes an ``unmoved`` that raises and asserts the step exits 1 with no record, so with the
#: call dropped the step exits 0 and that test fails. A guard's call site, the defect class
#: ``docs/testing_instructions.md`` §2.5 names, and the operator (``stmt:drop-call``) the harness
#: generates for it.
SCRIPT_SELFCHECK: Final = (
    "scripts/study1_phase1_run.py",
    "_end_check",
    "unmoved(commit, Path(__file__))",
)


def _script_selfcheck(repo: Path, covmap: dict[str, list[str]], timeout: int) -> bool:
    """Run :data:`SCRIPT_SELFCHECK`'s mutant as a campaign runs one; True if it reads right.

    Every step is the campaign's own: :func:`generate.collect_file` makes the mutant from the
    driver, :func:`select_tests` selects for it, :func:`apply_mutant` splices it in, and
    :func:`run_tests` scores it. The unmutated selection must read ``survived`` and the mutant
    ``killed``. A driver that no longer holds the call has shown nothing, so the check fails.
    """
    target, context, call = SCRIPT_SELFCHECK
    found = []
    if (repo / target).is_file():
        found = [
            m
            for m in collect_file(repo / target, repo)
            if m.operator == "stmt:drop-call" and m.context == context and m.original == call
        ]
    if len(found) != 1:
        print(f"  {target}: NOT RUN, {len(found)} drop-call mutants of `{call}` in {context}")
        return False
    mutant = asdict(found[0])
    tests = select_tests(mutant, covmap, repo)
    print(f"  {target}: {mutant['mid']}, selection {tests}")

    status, _ = run_tests(repo, tests, timeout)
    print(f"  unmutated driver -> {status}  (want: survived)")
    ok = status == "survived"

    original = apply_mutant(repo, mutant)
    try:
        status, detail = run_tests(repo, tests, timeout)
    finally:
        _write_atomically(repo / target, original)
    failed = next((ln for ln in detail.splitlines() if ln.startswith("FAILED ")), "")
    print(f"  call dropped     -> {status}  (want: killed)  {failed}".rstrip())
    return ok and status == "killed"


def selfcheck(repo: Path, covmap: dict[str, list[str]], timeout: int, scripts: bool = False) -> int:
    """Verify the harness reports ``killed`` for a real break and ``survived`` for a no-op.

    Without this, a harness that silently fails to apply mutations reports a
    flawless suite — the exact false reassurance this review exists to avoid.

    The break is in *behaviour*: the function stays importable and returns the wrong
    value, so a covering test must fail and the verdict must be ``killed``. Until
    2026-09-23 it renamed the function instead, which fails the test module's import —
    ``error`` with one file selected — and the check accepted ``error``, so the path
    that scores a kill was never exercised (claims lens C6).

    With ``scripts`` it also runs :func:`_script_selfcheck`: a driver mutant goes through the
    harness the way a campaign's does, which the package check cannot show, since a driver is
    selected by its own mirror rule and loaded by path. :func:`main` sets it when the mutants
    list names a script, so a campaign that mutates drivers checks them before it runs.
    """
    print("=== harness self-check ===")
    target = "src/gcpsig/mmd/statistic.py"
    src = (repo / target).read_text(encoding="utf-8")
    probe = {"file": target, "line": 1}
    tests = select_tests(probe, covmap, repo)
    ok = True

    status, _ = run_tests(repo, tests, timeout)
    print(f"  unmutated tree -> {status}  (want: survived)")
    ok &= status == "survived"

    if "\ndef linear_mmd_squared(" in src:
        broken = src + (
            "\n\n_selfcheck_original = linear_mmd_squared\n\n\n"
            "def linear_mmd_squared(X, Y):  # type: ignore[no-redef]\n"
            "    return _selfcheck_original(X, Y) + 1.0\n"
        )
        _write_atomically(repo / target, broken)
        try:
            status, _ = run_tests(repo, tests, timeout)
        finally:
            _write_atomically(repo / target, src)
        print(f"  wrong value    -> {status}  (want: killed)")
        ok &= status == "killed"
    else:
        # A self-check that cannot apply its break has shown nothing, so it does not pass.
        print("  wrong value    -> NOT RUN: `def linear_mmd_squared(` not found")
        ok = False

    if scripts:
        ok &= _script_selfcheck(repo, covmap, timeout)
    else:
        print("  scripts: not checked, the mutants list names no script")

    print(f"=== self-check {'PASSED' if ok else 'FAILED'} ===")
    return 0 if ok else 1


def _control(
    repo: Path, mutants: list[Mutant], covmap: dict[str, list[str]], timeout: int
) -> str | None:
    """Run the shard's first runnable selection on the UNMUTATED copy; say why it failed, if it did.

    A kill means a selected test failed because of the mutant, which holds only if the same
    selection passes without it — here, in this copy, under this environment. The campaigns'
    baseline ran once in the source clone, under another stage's environment, so a fault
    local to a shard's copy (a TMPDIR too long for the forkserver socket; seams lens S7,
    2026-09-23) scored every mutant ``killed``. One unmutated run per shard, before any
    mutant, refuses the shard instead. A selection that collects nothing (exit 5) says
    nothing either way, so the next mutant's is tried.
    """
    for mutant in mutants:
        tests = select_tests(mutant, covmap, repo)
        status, detail = run_tests(repo, tests, timeout)
        if status == "survived":
            return None
        if status != "no_tests":
            return (
                f"the unmutated selection for {mutant['mid']} scored {status!r}, so no "
                f"verdict in this shard could be read as a kill.\n{detail[-600:]}"
            )
    return None


def main() -> int:
    """Run one slice of the mutation campaign."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True, help="pristine source repo to copy")
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--covmap", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--count", type=int, default=10**9)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    with open(args.mutants, encoding="utf-8") as fh:
        mutants = [json.loads(line) for line in fh]
    sl = mutants[args.start : args.start + args.count]

    covmap: dict[str, list[str]] = {}
    if args.covmap:
        # A named map that is not there is refused, not skipped: skipping ran every mutant on
        # its mirror alone and exited 0 (seams lens S6, 2026-09-23).
        if not Path(args.covmap).is_file():
            print(f"REFUSING: --covmap {args.covmap} is not a file", file=sys.stderr)
            return 2
        with open(args.covmap, encoding="utf-8") as fh:
            covmap = json.load(fh)

    base = Path(args.workdir or tempfile.mkdtemp(prefix="mut-"))
    repo = base / "repo"

    # A shard OWNS its working copy. Two run_slice processes sharing one --workdir
    # interleave mutations into a single tree and append to a single results file,
    # and the wreckage reads as GOOD NEWS: a mutant fails the suite because some
    # other process's mutation is live, and gets recorded `killed`. The audit then
    # reports a suite with power it does not have -- the exact inversion this
    # harness exists to prevent.
    #
    # It happened on 2026-09-01. A `nohup ... &` inside a backgrounded shell let
    # the wrapper exit 0 while the job kept running; a second launch against the
    # same --workdir then ran alongside it for ten minutes. The damage was visible
    # only because six mutants happened to land on spans another process had
    # already rewritten and raised `span mismatch`. Had the collisions been on
    # disjoint lines the run would have finished clean and reported a number.
    #
    # The lock is held for the process lifetime and released by exit, including on
    # SIGTERM/SIGKILL, because the fd dies with the process.
    base.mkdir(parents=True, exist_ok=True)
    lockfile = base / ".run_slice.lock"
    _lock_fd = os.open(lockfile, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        holder = os.read(_lock_fd, 64).decode(errors="replace").strip() or "unknown"
        print(
            f"REFUSING: another run_slice already holds {base} (pid {holder}).\n"
            "Two shards must not share a --workdir: they corrupt each other's working\n"
            "copy and the corruption is recorded as `killed`. Give this shard its own.",
            file=sys.stderr,
        )
        return 2
    os.ftruncate(_lock_fd, 0)
    os.write(_lock_fd, f"{os.getpid()}\n".encode())

    if repo.exists():
        shutil.rmtree(repo)
    repo.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.repo, repo, ignore=COPY_IGNORE)

    assert_import_provenance(repo)

    if args.selfcheck:
        return selfcheck(
            repo, covmap, args.timeout, scripts=any(is_script(m["file"]) for m in mutants)
        )

    control = _control(repo, sl, covmap, args.timeout)
    if control is not None:
        print(f"REFUSING: {control}", file=sys.stderr)
        return 3

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "a", encoding="utf-8") as out:
        for i, mutant in enumerate(sl):
            started = time.time()
            # A shard is a queue of independent experiments, so one mutant must
            # never be able to cancel the ones behind it. `error` stays reserved
            # for the recognised condition (the span is not in this source);
            # anything else the harness did not anticipate is recorded distinctly
            # as `harness_error` so it can never be quietly read as a survivor.
            # Both are outside DECIDED in final_report.py and so score neither way.
            original: str | None = None
            try:
                tests = select_tests(mutant, covmap, repo)
                original = apply_mutant(repo, mutant)
                status, detail = run_tests(repo, tests, args.timeout)
                mapped = None if FULL_SUITE else _mapped(mutant, covmap)
                basis = selection_basis(mutant, covmap)
                if basis == "file" and status == "survived":
                    # The map says no test executes this line, and nothing it ran killed the
                    # mutant: unreached, as the legend defines it — the audited campaign's
                    # zero-coverage pass scored these `no_tests`, and chunk campaigns had been
                    # counting them survivors (linear lens L3, 2026-09-24). A kill is kept:
                    # a failing test proves the line ran, so the map missed it.
                    status = "no_tests"
                    detail = f"no test executes this line (coverage map); its file's tests passed\n{detail}"
                record = {
                    **_slim(mutant),
                    "status": status,
                    "detail": detail,
                    "tests": tests,
                    "basis": basis,
                    # What the selection was cut from: a `survived` with covering > cap > 0
                    # passed only the nearest `cap` of its covering files.
                    "covering": None if mapped is None else len(mapped),
                    "cap": MAX_COVERING_TESTS,
                }
            except ValueError as exc:
                record = {**_slim(mutant), "status": "error", "detail": str(exc)}
            except Exception as exc:  # broad on purpose: not dying here IS the fix
                record = {
                    **_slim(mutant),
                    "status": "harness_error",
                    "detail": f"{type(exc).__name__}: {exc}",
                }
            finally:
                # Guaranteed even on the unexpected path: a mutated file left in
                # place would silently contaminate every mutant after it.
                if original is not None:
                    _write_atomically(repo / mutant["file"], original)

            status = record["status"]
            record["seconds"] = round(time.time() - started, 2)
            out.write(json.dumps(record) + "\n")
            out.flush()
            if (i + 1) % 25 == 0:
                print(f"  [{args.start + i + 1}] {status}  {mutant['mid']}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
