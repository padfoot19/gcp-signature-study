"""The scripts gate: every script imports, guards its work, and type-checks no worse than recorded.

``scripts/`` holds the project's measurement harnesses and drivers: about 27,600 lines, of which
none had a test and none was in CI's ``mypy src tests`` (``docs/scripts_triage_2026-10-21.md``).
The commonest way such a script goes wrong is silent: the ``src/`` function or record field it
calls is renamed, and the script breaks without anything failing until someone re-runs it. When
this gate was built, five design measurements read ``AggregateEnrichment`` fields that no longer
exist, and one script ran its whole measurement on import.

Three checks, each over every Python file under ``scripts/`` outside the mutation harness, which
has its own tests, and the two benchmark drivers in ``scripts/hpc/bench/``: tier C in the triage,
dormant since 2026-09-23, and ``bench_phase4.py`` runs its benchmark at import, so importing it
would run it. (This said "every Python file under ``scripts/``" without the second exception; the
``scripts/`` round, lens 8, L6.)

- :func:`import_failures`: each script imports, in its own process. Importing runs only
  module-level code, which is where a renamed import breaks.
- :func:`unguarded`: each script runs its work under ``if __name__ == "__main__":``, so importing
  it, as the first check does, cannot start a computation. :func:`works_at_import` checks the
  other half: the guard line existing did not stop module-level work beside it from running (the
  ``scripts/`` round, lens 7, V7). A script may run, at module level, only imports, definitions,
  assignments, its docstring, the guard, and the two set-up calls the scripts use
  (``os.environ.setdefault`` for thread pins and ``sys.path.insert``). An assignment that calls
  something still passes, so a costly constant is not caught.
- :func:`ratchet_failures`: mypy's error count per script may only fall. The baseline,
  ``tests/audit/scripts_mypy_baseline.json`` and any ``scripts_mypy_baseline_*.json`` beside it
  (:func:`load_baseline`), holds today's counts, most of them stub gaps in ``pyarrow.compute``. A
  script whose count rises fails. So does one whose count fell without the baseline being
  lowered, so the record stays exact.

References
----------
- ``docs/review_process.md``, the ``scripts/`` round: the owner's step 2 of 2026-10-20.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final

_REPO: Final[Path] = Path(__file__).resolve().parents[3]

#: Where the scripts are; the mutation harness, its drivers and its campaign records have their own
#: tests and are left out, and so are the benchmark drivers (``scripts/hpc/bench/``, tier C).
_SCRIPT_GLOBS: Final[tuple[str, ...]] = (
    "scripts/*.py",
    "scripts/diagnostics/*.py",
    "scripts/hpc/calibration/*.py",
)

#: The committed per-file mypy error counts; :func:`load_baseline` also reads the files beside it
#: named ``scripts_mypy_baseline_*.json``.
BASELINE: Final[Path] = _REPO / "tests" / "audit" / "scripts_mypy_baseline.json"

_GUARD = re.compile(r"(?m)^if __name__ == [\"']__main__[\"']:")
_MYPY_ERROR = re.compile(r"^(?P<path>scripts/[^:]+\.py):\d+: error:", re.MULTILINE)

_IMPORT_ONE = """
import importlib.util, pathlib, sys
path = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(path.parent))
spec = importlib.util.spec_from_file_location("_scripts_gate_module", path)
module = importlib.util.module_from_spec(spec)
sys.modules["_scripts_gate_module"] = module
spec.loader.exec_module(module)
"""


def script_files(root: Path = _REPO) -> list[Path]:
    """Return every script the gate covers, relative to ``root``, sorted."""
    return sorted(p.relative_to(root) for g in _SCRIPT_GLOBS for p in root.glob(g))


def unguarded(root: Path = _REPO) -> list[str]:
    """Return the scripts with no ``if __name__ == "__main__":`` guard."""
    return [str(p) for p in script_files(root) if not _GUARD.search((root / p).read_text())]


#: The calls a script may make at module level: thread pins, and its own directory on the path.
_SETUP_CALLS: Final[frozenset[str]] = frozenset({"os.environ.setdefault", "sys.path.insert"})


def _allowed_at_module_level(index: int, node: ast.stmt) -> bool:
    if isinstance(
        node,
        (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
    ):
        return True
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and index == 0:
        return True  # the docstring
    if isinstance(node, ast.If) and _GUARD.match(ast.unparse(node).splitlines()[0]):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        return ast.unparse(node.value.func) in _SETUP_CALLS
    return False


def works_at_import(root: Path = _REPO) -> list[str]:
    """Return ``path:line`` for each module-level statement that would run work on import."""
    found = []
    for path in script_files(root):
        tree = ast.parse((root / path).read_text())
        for index, node in enumerate(tree.body):
            if not _allowed_at_module_level(index, node):
                found.append(f"{path}:{node.lineno}")
    return found


def _import_one(path: Path, root: Path) -> str | None:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1")
    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_ONE, str(root / path)],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=root,
        env=env,
    )
    if result.returncode == 0:
        return None
    last = (result.stderr.strip().splitlines() or ["exit status " + str(result.returncode)])[-1]
    return f"{path}: {last}"


def import_failures(root: Path = _REPO) -> list[str]:
    """Import each script in its own process; return one line per script that fails."""
    workers = max(1, (os.cpu_count() or 2) // 2)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(lambda p: _import_one(p, root), script_files(root))
    return [r for r in results if r is not None]


def mypy_error_counts(root: Path = _REPO) -> dict[str, int]:
    """Run mypy over ``src``, ``tests`` and the scripts together; count each script's errors.

    ``src`` and ``tests`` are in the same run so that ``gcpsig`` resolves from source: run on the
    scripts alone, mypy reads the editable install, which carries no ``py.typed``, and reports every
    import of it. The run has a cache of its own, used by this invocation only. Sharing
    ``.mypy_cache`` let an earlier scripts-only run's view of ``gcpsig`` as untyped leak in, and the
    count read 127 errors in 40 scripts where a cold run reads 118 in 31.
    """
    cache = root / ".mypy_cache" / "scripts_gate"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--cache-dir",
            str(cache),
            "src",
            "tests",
            *map(str, script_files(root)),
        ],
        capture_output=True,
        text=True,
        cwd=root,
    )
    if result.returncode not in (0, 1):  # 0 clean, 1 errors found; 2 means mypy did not check
        raise RuntimeError(f"mypy did not run: exit {result.returncode}\n{result.stderr[-2000:]}")
    return dict(Counter(m.group("path") for m in _MYPY_ERROR.finditer(result.stdout)))


def ratchet_failures(baseline: dict[str, int], current: dict[str, int]) -> list[str]:
    """Return the scripts whose error count differs from the baseline, in either direction."""
    failures = []
    for path in sorted(set(baseline) | set(current)):
        was, now = baseline.get(path, 0), current.get(path, 0)
        if now > was:
            failures.append(f"{path}: {now} mypy errors, the baseline allows {was}")
        elif now < was:
            failures.append(f"{path}: {now} mypy errors, below the baseline's {was}; lower it")
    return failures


def load_baseline(path: Path = BASELINE) -> dict[str, int]:
    """Return the committed per-file error counts: ``path``'s, and each ``<stem>_*.json``'s beside it.

    The sibling files since 2026-12-06 (the repository split, step 1): Study 2's scripts' rows sit
    in a sibling file of their own, which the public Study 1 repository leaves out with the
    scripts, so its baseline names none of them; here the two are read as one. A script with a
    row in two files raises ``ValueError``: which count is the baseline would otherwise turn on
    the order the files are read in.
    """
    counts: dict[str, int] = {}
    for part in (path, *sorted(path.parent.glob(f"{path.stem}_*.json"))):
        data: dict[str, int] = json.loads(part.read_text(encoding="utf-8"))["errors"]
        twice = sorted(set(counts) & set(data))
        if twice:
            raise ValueError(f"{part.name} repeats rows another baseline file holds: {twice}")
        counts.update(data)
    return counts
