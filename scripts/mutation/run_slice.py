"""Execute a slice of mutants and record whether the test suite kills each one.

Status recorded per mutant:

``killed``
    At least one selected test FAILED. The suite has power against this defect.
``survived``
    Every selected test PASSED with the code deliberately broken.
``no_tests``
    No test covers this line at all. Not a survivor — an absence.
``error``
    Collection or import error; the mutation broke something structurally.
``timeout``
    Exceeded the per-mutant budget, usually an induced infinite loop.

``survived`` is the finding that matters, but it is not automatically a test
gap: a mutant can be semantically equivalent to the original, in which case no
test could ever kill it. Survivors are adjudicated downstream.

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
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Final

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
    for line in src.splitlines(keepends=True):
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
        # A module that does not parse fails at test COLLECTION and pytest exits 1 with a full
        # report, so neither the exit code nor the empty-stdout guard in `run_tests` separates it
        # from a kill. On the l2/ chunk-2 campaign exactly one of 303 mutants did this, and was
        # scored `killed` (generate.py's byte-vs-character column defect). Refused here too, so a
        # shard generated before that fix cannot score one either.
        raise ValueError(
            f"mutant {mutant['mid']} does not compile: {exc.msg} (line {exc.lineno})"
        ) from exc
    target.write_text(mutated, encoding="utf-8")
    return str(src)


#: One mutant record as it travels through this module: the JSONL row `generate.py` wrote,
#: plus whatever `_slim` keeps. Values are heterogeneous (str / int), so this is the honest
#: annotation rather than a false `dict[str, str]`. Added 2026-09-13, when a test importing
#: this module brought it into `mypy src tests`' scope for the first time.
Mutant = dict[str, Any]


def mirror_candidates(source_file: str) -> list[str]:
    """Mirror a source path onto its plausible test files, widest match last.

    CLAUDE.md states tests mirror the ``src/gcpsig/`` layout, but the mapping is
    not literal: a private module ``_verdict.py`` is tested by ``test_verdict.py``,
    not ``test__verdict.py``. Getting that wrong reports "no test reaches this
    line" for a module that is in fact tested — a fabricated finding, which is
    worse than a missed one in an audit whose whole purpose is trustworthiness.

    The directory fallback is deliberately broad. Selecting too many tests costs
    time; selecting too few invents survivors.
    """
    parts = Path(source_file).parts
    if len(parts) < 3:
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


#: Most covering test files to run for one mutant. The coverage map is exact but
#: unbounded: a line in a widely-imported module can be executed by 60 test files,
#: which makes one mutant cost a full suite run. Capping trades a little rigour for
#: a campaign that finishes. Ordering puts the mirror file and same-package files
#: first, because a killing test is far likelier to be near the code than far from
#: it, and `-x` stops at the first failure — so a *killed* verdict under the cap is
#: exactly as sound as it would be uncapped. Only a *survived* verdict is weakened,
#: and only for the mutants that exceed the cap; those are reported distinctly.
#: ``GCPSIG_MAX_COVERING_TESTS=0`` lifts the cap entirely. Cluster runs do this:
#: with enough cores the cap is unnecessary, and lifting it is what upgrades a
#: capped ``survived`` into an unqualified one.
MAX_COVERING_TESTS = int(os.environ.get("GCPSIG_MAX_COVERING_TESTS", "8"))

#: ``GCPSIG_FULL_SUITE=1`` ignores selection entirely and runs the whole ``tests/``
#: tree against every mutant. Prohibitively slow on one machine — roughly 2.5 h per
#: mutant — but it is the only way to turn "survived its covering tests" into
#: "survived every test in the project", which is also what settles equivalent-mutant
#: adjudication instead of leaving it to judgement.
FULL_SUITE = os.environ.get("GCPSIG_FULL_SUITE", "") not in ("", "0", "false")


def _cap(tests: list[str], mutant: Mutant) -> list[str]:
    """Order covering tests by proximity to the mutated module, then cap."""
    mirrors = set(mirror_candidates(mutant["file"]))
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

    A coverage map, when supplied, is exact and every entry runs. The mirror
    fallback is a heuristic: it resolves to the *narrowest* candidate that
    actually exists, so the broad directory sweep fires only when no specific
    mirror file is present. Because a mirror can miss a killing test in another
    file, ``survived`` under mirror selection is an *upper bound* on weakness and
    is re-checked against the coverage map before anything is reported.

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

    Adding the mirror can only turn ``survived`` into ``killed`` — it never removes
    a test — so it cannot flatter a verdict, only correct one.

    Under :data:`FULL_SUITE` no selection happens at all — the entire suite runs,
    so a ``survived`` verdict carries no selection caveat whatsoever.
    """
    if FULL_SUITE:
        return ["tests"]

    mirror: list[str] = []
    candidates = mirror_candidates(mutant["file"])
    if repo is None:
        mirror = candidates[:1]
    else:
        for cand in candidates:
            if (repo / cand).exists():
                mirror = [cand]
                break

    key = f"{mutant['file']}:{mutant['line']}"
    mapped = covmap.get(key) or covmap.get(mutant["file"])
    if mapped is not None:
        selected = _cap(mapped, mutant)
        return selected + [m for m in mirror if m not in selected]
    return mirror


def _subprocess_env(repo: Path) -> dict[str, str]:
    """Environment forcing imports to resolve inside the working copy.

    BLAS threading is pinned to one thread per worker. numpy/scipy otherwise
    spawn a thread pool per process, so N mutation workers become N x cores
    runnable threads: five workers drove load average past 50 on a 12-core box
    and every run slowed down together. One thread each keeps the campaign
    throughput-bound on worker count, which is the thing we actually control.
    """
    return dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=str(repo / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        VECLIB_MAXIMUM_THREADS="1",
    )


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
    try:
        proc = subprocess.run(
            cmd,
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_subprocess_env(repo),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", f"exceeded {timeout}s"

    # Capture BOTH streams. Recording only stdout hid a compute-node failure in
    # which pytest exited 1 in 0.09s having printed nothing at all: `detail` came
    # back empty, so 1,121 mutants were logged `killed` with no evidence that a
    # single test had run. A verdict with no diagnostic attached is not a verdict,
    # and `killed` is the direction that flatters the suite.
    out = proc.stdout or ""
    err = proc.stderr or ""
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
            return "error", f"exit 1 with empty stdout (nothing ran){tail}"
        infra = _infrastructure_failure(out, err)
        if infra is not None:
            return "error", f"environment failure, not a kill: {infra}\n{tail[-600:]}"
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
)


def _infrastructure_failure(out: str, err: str) -> str | None:
    """Name the environment fault in a failing run, or ``None`` if it looks genuine.

    This exists because of a measured, headline-sized error. The Atlas ``fullsuite``
    array first ran as job 979356, which exhausted the compute nodes' ``/var/tmp``;
    pytest then failed to create its ``tmp_path`` roots and exited 1 with a full
    traceback. Every one of those runs was recorded ``killed``. 393 of those verdicts
    were preserved into the merge as "legitimate", and they carried **310 kills at a
    78.9% rate** — against **35 kills at 2.4%** in the clean re-run of the same
    population. The contaminated set alone moved the campaign headline from 75.3% to
    79.5%.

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


def selfcheck(repo: Path, covmap: dict[str, list[str]], timeout: int) -> int:
    """Verify the harness reports ``killed`` for a real break and ``survived`` for a no-op.

    Without this, a harness that silently fails to apply mutations reports a
    flawless suite — the exact false reassurance this review exists to avoid.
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

    broken = src.replace("def linear_mmd_squared", "def linear_mmd_squared_DISABLED", 1)
    if broken != src:
        (repo / target).write_text(broken, encoding="utf-8")
        try:
            status, _ = run_tests(repo, tests, timeout)
        finally:
            (repo / target).write_text(src, encoding="utf-8")
        print(f"  removed symbol -> {status}  (want: killed or error)")
        ok &= status in {"killed", "error"}
    else:
        print("  removed symbol -> SKIPPED (symbol not found)")

    print(f"=== self-check {'PASSED' if ok else 'FAILED'} ===")
    return 0 if ok else 1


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
    if args.covmap and Path(args.covmap).exists():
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
        return selfcheck(repo, covmap, args.timeout)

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
                record = {**_slim(mutant), "status": status, "detail": detail, "tests": tests}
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
                    (repo / mutant["file"]).write_text(original, encoding="utf-8")

            status = record["status"]
            record["seconds"] = round(time.time() - started, 2)
            out.write(json.dumps(record) + "\n")
            out.flush()
            if (i + 1) % 25 == 0:
                print(f"  [{args.start + i + 1}] {status}  {mutant['mid']}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
