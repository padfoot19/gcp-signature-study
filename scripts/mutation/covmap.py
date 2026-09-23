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
``coverage.py``; the lines it executes in ``src/gcpsig`` are recorded, and the
merge keys every line of each executed statement, not just the one coverage
names. The resulting map is exact to the statement: if no test file executes a
line's statement, nothing can kill a mutant there, and if several do, all of
them run.

Statement, not line, because coverage reports a multi-line statement under its
first line only. A mutant sits on its node's line, so the ``8`` in
``date(1998, 8, 5)`` — line 86 of a ``frozenset`` literal that starts on line 84
— found no key. Until 2026-09-23 the map kept coverage's lines as they came, and
the audited campaign's zero-coverage pass recorded 973 mutants on executed
statements as "no test executes this line" (invariants lens I2).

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


def measure(repo: Path, test_file: str, out_dir: Path, timeout: int) -> dict[str, list[int]]:
    """Run one test file under coverage and return the src lines it executes."""
    stem = test_file.replace("/", "__").removesuffix(".py")
    data_file = out_dir / f".coverage.{stem}"
    json_out = out_dir / f"{stem}.cov.json"

    for stale in (data_file, json_out):
        if stale.exists():
            stale.unlink()

    subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            f"--data-file={data_file}",
            "--source=src/gcpsig",
            "--branch",
            "-m",
            "pytest",
            test_file,
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
            "-m",
            "not network",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_env(repo),
        check=False,
    )
    if not data_file.exists():
        return {}

    subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "json",
            f"--data-file={data_file}",
            "-o",
            str(json_out),
            "--quiet",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=600,
        env=_env(repo),
        check=False,
    )
    if not json_out.exists():
        return {}

    with open(json_out, encoding="utf-8") as fh:
        payload = json.load(fh)

    out: dict[str, list[int]] = {}
    for fname, info in payload.get("files", {}).items():
        executed = info.get("executed_lines") or []
        if executed:
            out[fname.replace("\\", "/")] = executed

    data_file.unlink(missing_ok=True)
    json_out.unlink(missing_ok=True)
    return out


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
        merged = {k: sorted(v) for k, v in line_map.items()}
        merged.update({k: sorted(v) for k, v in file_map.items()})
        dest = out_dir / "covmap.json"
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(merged, fh)
        print(f"merged {len(shards)} shards -> {dest}")
        print(f"  line keys : {len(line_map)}")
        print(f"  file keys : {len(file_map)}")
        return 0

    files = test_files(repo)
    mine = [f for i, f in enumerate(files) if i % args.of == args.shard]
    dest = out_dir / f"shard{args.shard}.lines.json"
    done: dict[str, dict[str, list[int]]] = {}
    if dest.exists():
        with open(dest, encoding="utf-8") as fh:
            done = json.load(fh)

    for i, test_file in enumerate(mine, 1):
        if test_file in done:
            continue
        try:
            done[test_file] = measure(repo, test_file, out_dir, args.timeout)
        except subprocess.TimeoutExpired:
            done[test_file] = {}
            print(f"  TIMEOUT {test_file}", flush=True)
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(done, fh)
        n_src = len(done[test_file])
        print(f"  [{args.shard}:{i}/{len(mine)}] {test_file} -> {n_src} src files", flush=True)

    print(f"shard {args.shard} complete: {len(done)} test files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
