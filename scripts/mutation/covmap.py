r"""Build an exact ``source line -> test files`` coverage map.

Why this exists
---------------
``run_slice.py`` falls back to a *mirror* heuristic when no map is supplied:
``src/gcpsig/a/b.py`` is tested by ``tests/a/test_b.py``. That is what CLAUDE.md
promises, and it is usually true, but it is not a guarantee. When a mutant is
killed only by a test in some *other* file, mirror selection records it as
``survived`` — a fabricated test gap.

Both provenance auditors caught real instances of this independently
(``paths/signature.py`` mutants killed by ``test_phi_c_grid.py``;
``supervised/test_a.py`` mutants killed by ``test_features_entries.py``), which
is enough evidence that the heuristic cannot back a published number.

This module removes the guess. Each test file is run once under
``coverage.py``, in its own process and every ``multiprocessing`` child, and the lines it
executes in ``src/gcpsig`` and in ``scripts/`` (:data:`MEASURED`) are recorded with
a digest of each file measured. The merge keys every line of each executed
statement, not just the one coverage names, and refuses a tree whose sources differ
from the ones measured. The resulting map is exact to the statement: if no test file
executes a line's statement, nothing can kill a mutant there, and if several do, all
of them run.

``scripts/`` since 2026-12-08, when the owner's reduced review roster retired the
test-vacuity lens and gave its drivers to the campaign (``docs/review_process.md``,
"The roster since 2026-12-08"). Round 11's lens had hand-mutated 102 driver mutants;
until then this map read ``src/gcpsig`` only, so a driver mutant selected no test and
read ``no_tests``. A driver's tests load it by path (``importlib`` on
``<root>/scripts/<name>.py``), in process, so coverage sees it there exactly as it sees
a package module. What coverage does not see, for either tree, is a test that runs the
code in a ``subprocess`` of its own, such as a driver run as a program from a scratch
copy; ``run_slice.mirror_candidates`` supplies those tests for a driver. The keys for
``src/gcpsig`` are unchanged by the second tree: measuring it adds keys and moves none.

Statement, not line, because coverage reports a multi-line statement under its
first line only. A mutant sits on its node's line, so the ``8`` in
``date(1998, 8, 5)`` — line 86 of a ``frozenset`` literal that starts on line 84
— found no key. Until 2026-09-23 the map kept coverage's lines as they came, and
the audited campaign's zero-coverage pass recorded 1,017 mutants on executed
statements as "no test executes this line" (invariants lens I2; 973 as first
counted, before decorator lines — seams lens S2), and 38 more in pool workers
coverage did not follow (seams lens S3).

Cost is one full pass of the suite spread over independent per-file
subprocesses, so it parallelises cleanly and is resumable — an existing
``<stem>.json`` shard is skipped.

Usage
-----
    python scripts/mutation/covmap.py --repo . --out ~/gcpsig-review/cov \\
        --shard 0 --of 5
    python scripts/mutation/covmap.py --repo . --out ~/gcpsig-review/cov --merge
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def test_files(repo: Path) -> list[str]:
    """Every test file pytest would collect, relative to the repo."""
    return sorted(
        str(p.relative_to(repo))
        for p in (repo / "tests").rglob("test_*.py")
        if "__pycache__" not in p.parts
    )


def _env(repo: Path) -> dict[str, str]:
    return dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=str(repo / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )


#: The trees a coverage run measures, relative to the repository root. A mutant's ``file`` is keyed
#: in the map only if it lies in one of them.
MEASURED: tuple[str, ...] = ("src/gcpsig", "scripts")


#: The run configuration, written per test file. It replaces the project's own coverage
#: settings on purpose, for two measured reasons (seams lens S3, 2026-09-23):
#:
#: - ``concurrency = multiprocessing`` with ``parallel``: code that runs in pool workers —
#:   ``reduce_staged``'s forkserver workers — was invisible, keyed only on its ``def``
#:   line. The audited zero-coverage pass then called 38 mutants there "unreached",
#:   though the mirror pass had run them under the test file that executes the workers.
#: - an empty ``exclude_lines``: coverage drops excluded lines from its statements, so an
#:   executed ``# pragma: no cover`` line was never keyed either.
#: - ``thread`` beside ``multiprocessing``: naming a concurrency replaces coverage's default,
#:   which is ``thread``, and the first version of this file named only ``multiprocessing`` —
#:   so every line a thread runs went unkeyed, and 48 real mutants lost five covering test
#:   files (linear lens L2, 2026-09-24).
#:
#: ``source`` names both trees of :data:`MEASURED`. Coverage measures a file by where it is, so a
#: driver loaded from a copy outside the repository (a test's scratch tree) is not measured, and
#: the merge's digest check covers every file it did measure, in either tree.
_RCFILE = """\
[run]
source = {source}
branch = True
concurrency = multiprocessing,thread
parallel = True
data_file = {data_file}

[report]
exclude_lines =
"""


class MeasureError(RuntimeError):
    """A test file could not be measured; its coverage is unknown, not empty."""


def measure(repo: Path, test_file: str, out_dir: Path, timeout: int) -> dict[str, list[int]]:
    """Run one test file under coverage and return the lines it executes in :data:`MEASURED`.

    Raises
    ------
    MeasureError
        If pytest did not run the file to completion (an interrupted, internal or usage exit).
    subprocess.TimeoutExpired
        If the run exceeds ``timeout``. Both mean "unknown": the caller must not record the
        file as covering nothing (linear lens L5, 2026-09-24).
    """
    stem = test_file.replace("/", "__").removesuffix(".py")
    data_file = out_dir / f".coverage.{stem}"
    json_out = out_dir / f"{stem}.cov.json"
    rcfile = out_dir / f".coveragerc.{stem}"

    for stale in (data_file, json_out, *out_dir.glob(f"{data_file.name}.*")):
        stale.unlink(missing_ok=True)
    rcfile.write_text(
        _RCFILE.format(source=", ".join(MEASURED), data_file=data_file), encoding="utf-8"
    )

    def coverage(command: str, *args: str) -> subprocess.CompletedProcess[str]:
        # The rcfile goes before `args`: after `run -m pytest …` it is pytest's argument, and
        # pytest exits 4 on it, having measured nothing.
        return subprocess.run(
            [sys.executable, "-m", "coverage", command, f"--rcfile={rcfile}", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_env(repo),
            check=False,
        )

    ran = coverage(
        "run", "-m", "pytest", test_file, "-q", "--no-header", "-p", "no:cacheprovider",
        "-m", "not network",
    )  # fmt: skip
    # `coverage run` returns pytest's exit code. 0/1 ran the tests (failures still execute
    # lines); 5 collected nothing. Anything else stopped short of the file's tests.
    if ran.returncode not in (0, 1, 5):
        rcfile.unlink(missing_ok=True)
        raise MeasureError(f"{test_file}: pytest exit {ran.returncode}")
    coverage("combine", "--quiet")
    if not data_file.exists():
        rcfile.unlink(missing_ok=True)
        return {}
    coverage("json", "-o", str(json_out), "--quiet")
    if not json_out.exists():
        rcfile.unlink(missing_ok=True)
        return {}

    with open(json_out, encoding="utf-8") as fh:
        payload = json.load(fh)

    out: dict[str, list[int]] = {}
    for fname, info in payload.get("files", {}).items():
        executed = info.get("executed_lines") or []
        if executed:
            out[fname.replace("\\", "/")] = executed

    for done in (data_file, json_out, rcfile):
        done.unlink(missing_ok=True)
    return out


def source_digest(path: Path) -> str | None:
    """sha256 of a source file as it is now, or ``None`` if it cannot be read."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def statement_lines(path: Path) -> dict[int, range]:
    """Map each line coverage can name a statement by to every line that statement spans.

    A simple statement spans ``lineno .. end_lineno``; a compound one only its header,
    up to the line before its body, because the body's statements are keyed on their
    own. A decorated definition is named by its first decorator or by its ``def``
    line, so both map to the whole header, decorators included. A file that cannot be
    read or parsed maps nothing, and its lines are kept exactly as coverage gave them.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError):
        return {}
    spans: dict[int, range] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        first = node.lineno
        decorators = getattr(node, "decorator_list", None) or []
        if decorators:
            first = min(first, *(d.lineno for d in decorators))
        body = getattr(node, "body", None)
        if isinstance(body, list) and body:
            last = max(node.lineno, body[0].lineno - 1)
        else:
            last = node.end_lineno or node.lineno
        span = range(first, last + 1)
        spans[first] = span
        spans[node.lineno] = span
    return spans


def main() -> int:
    """Measure a shard of test files, or merge finished shards into one map."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--of", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.merge:
        line_map: dict[str, set[str]] = defaultdict(set)
        file_map: dict[str, set[str]] = defaultdict(set)
        spans: dict[str, dict[int, range]] = {}
        shards = sorted(out_dir.glob("*.lines.json"))
        # Lines are expanded against `--repo`'s source, which is only right if it is the
        # source coverage measured. Shards recorded no tree: the audited shards re-keyed
        # 1,017 of the 1,323 "unreached" mutants against the audited tag and 405 against
        # HEAD, silently (seams lens S2, 2026-09-23). Each shard now records a sha256 per
        # measured file, and the merge refuses a file that differs or was never recorded.
        # A shard written before this rule has no sidecar, so its files have no recorded
        # digest, and they are refused with the rest.
        recorded: dict[str, set[str | None]] = defaultdict(set)
        for shard in shards:
            side = shard.with_name(shard.name.replace(".lines.json", ".sources.json"))
            if not side.exists():
                continue
            with open(side, encoding="utf-8") as fh:
                for src, digest in json.load(fh).items():
                    recorded[src].add(digest)
        for shard in shards:
            with open(shard, encoding="utf-8") as fh:
                for test_file, per_src in json.load(fh).items():
                    for src, lines in per_src.items():
                        file_map[src].add(test_file)
                        if src not in spans:
                            spans[src] = statement_lines(repo / src)
                        for line in lines:
                            for covered in spans[src].get(line, (line,)):
                                line_map[f"{src}:{covered}"].add(test_file)
        drifted = sorted(
            src for src in file_map if recorded.get(src) != {source_digest(repo / src)}
        )
        if drifted:
            shown = ", ".join(drifted[:6]) + (" ..." if len(drifted) > 6 else "")
            print(
                f"REFUSING to merge against {repo}: {len(drifted)} source file(s) differ from "
                f"what was measured, or no shard recorded them ({shown})",
                file=sys.stderr,
            )
            return 2
        merged = {k: sorted(v) for k, v in line_map.items()}
        merged.update({k: sorted(v) for k, v in file_map.items()})
        dest = out_dir / "covmap.json"
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(merged, fh)
        print(f"merged {len(shards)} shards -> {dest}")
        print(f"  line keys : {len(line_map)}")
        print(f"  file keys : {len(file_map)}")
        return 0

    # `python -m coverage` exits 1 when coverage cannot be imported, and 1 is also pytest's
    # "tests failed", which `measure` accepts: every file was then stored as covering nothing,
    # and the shard exited 0. Atlas's campaign of 2026-12-11 ran an environment without coverage
    # (the login profile swapped it in) and met exactly this. So the measuring command is run once,
    # as `measure` runs it, first.
    probe = subprocess.run(
        [sys.executable, "-m", "coverage", "--version"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_env(repo),
        check=False,
    )
    if probe.returncode != 0:
        print(
            f"REFUSING to measure: `{sys.executable} -m coverage` does not run here "
            f"(exit {probe.returncode}): {probe.stderr.strip()[-300:]}",
            file=sys.stderr,
        )
        return 2

    files = test_files(repo)
    mine = [f for i, f in enumerate(files) if i % args.of == args.shard]
    dest = out_dir / f"shard{args.shard}.lines.json"
    done: dict[str, dict[str, list[int]]] = {}
    if dest.exists():
        with open(dest, encoding="utf-8") as fh:
            done = json.load(fh)
    # What each measured source file WAS, so the merge can refuse a tree it is not.
    sources_dest = out_dir / f"shard{args.shard}.sources.json"
    sources: dict[str, str | None] = {}
    if sources_dest.exists():
        with open(sources_dest, encoding="utf-8") as fh:
            sources = json.load(fh)

    failed: list[str] = []
    for i, test_file in enumerate(mine, 1):
        if test_file in done:
            continue
        try:
            done[test_file] = measure(repo, test_file, out_dir, args.timeout)
        except (subprocess.TimeoutExpired, MeasureError) as exc:
            # Not recorded: a file stored as `{}` is indistinguishable from one covering nothing,
            # and a resume skips it. Left out, it is measured again next time.
            failed.append(test_file)
            print(f"  NOT MEASURED {test_file}: {type(exc).__name__}", flush=True)
            continue
        for src in done[test_file]:
            sources.setdefault(src, source_digest(repo / src))
        with open(sources_dest, "w", encoding="utf-8") as fh:
            json.dump(sources, fh)
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(done, fh)
        n_src = len(done[test_file])
        print(f"  [{args.shard}:{i}/{len(mine)}] {test_file} -> {n_src} src files", flush=True)

    if failed:
        print(f"shard {args.shard} INCOMPLETE: {len(failed)} test file(s) not measured — rerun it")
        return 1
    print(f"shard {args.shard} complete: {len(done)} test files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
