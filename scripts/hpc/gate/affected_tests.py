#!/usr/bin/env python3
"""Select the tests a change can reach, for an agent's gate run (the owner's rule of 2026-12-09).

The owner's rule ("fewer full runs", adopted 2026-12-09, ``docs/review_process.md``): an agent
does not run the full suite on its own branch. It runs

1. every test file under ``tests/audit/``, the cross-cutting audits that single-file runs missed in
   November;
2. every test file it changed;
3. every test file that imports, directly or through other modules, anything it changed under
   ``src/`` or ``scripts/``, including through a ``conftest.py`` on the test's path and through
   helper modules under ``tests/``;
4. every test file that names a changed file outside ``src/``: a script, a job file, a document or
   a config, by its file name; and a changed module by its dotted name or its path, which catches
   ``runpy``, ``importlib`` and subprocess launches.

The full suite runs at the junctures the rule lists. This script says so when the change itself
is one: a change to shared test setup (any ``conftest.py``, ``tests/__init__.py``,
``tests/_system_path.py``, ``tests/audit/``, ``uv.lock`` or ``pyproject.toml``) exits 3 and
prints ``FULL``.

USAGE
    affected_tests.py [--repo DIR] [--base REF] [--args]

    REPO defaults to the current directory, and BASE to the merge base of HEAD and
    ``s1-integrate-split``. The change is BASE against REPO's working tree, untracked files
    included. Prints one test path per line, relative to REPO (``--args``: one line,
    space-separated, for ``vanda_gate.sh --worktree -- -m "not network" $(...)``). The reasons go to
    stderr. Exits 0 with a selection, 3 for FULL, 2 on a usage error.

The import graph is static and resolves by name: ``import a.b``, ``from a import b`` (b a module
or a name), relative imports, and any string literal that is exactly a known module's dotted
name. An import hidden behind computed strings is missed; the name match in rule 4 is the backstop,
and the full suite at the next integration run is the net under both.
"""

from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

#: A change to any of these means the full suite (the rule's "shared test setup").
FULL_TRIGGERS_EXACT = frozenset(
    {"uv.lock", "pyproject.toml", "tests/__init__.py", "tests/_system_path.py"}
)
FULL_TRIGGER_PREFIXES = ("tests/audit/",)
#: A changed script's stem is matched as a name only when it is this long, so `run` does not match.
MIN_STEM = 8


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout


def changed_files(repo: Path, base: str) -> list[str]:
    """Return every path changed from ``base`` to the working tree, untracked files included."""
    tracked = _git(repo, "diff", "--name-only", base).split()
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard").split()
    return sorted(set(tracked) | set(untracked))


def module_name(rel: str) -> str | None:
    """Return the dotted module name a repo-relative ``.py`` path is imported under, or None."""
    if not rel.endswith(".py"):
        return None
    parts = rel[:-3].split("/")
    if parts[0] == "src":
        parts = parts[1:]
    elif parts[0] == "scripts" and len(parts) == 2:
        parts = parts[1:]  # scripts are put on sys.path and imported by their stem
    elif parts[0] != "tests":
        return None
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else None


def _imports(path: Path, own: str, known: set[str]) -> set[str]:
    """Return the module names ``path`` imports that are in ``known`` (or prefixes of them)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return set()
    package = own if path.name == "__init__.py" else own.rpartition(".")[0]
    found: set[str] = set()

    def add(name: str) -> None:
        # `import a.b.c` imports a, a.b and a.b.c: every package's __init__ runs.
        parts = name.split(".")
        for i in range(1, len(parts) + 1):
            prefix = ".".join(parts[:i])
            if prefix in known:
                found.add(prefix)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                base_parts = base_parts[: len(base_parts) - (node.level - 1)]
                base = ".".join(base_parts + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            if base:
                add(base)
            for alias in node.names:
                add(f"{base}.{alias.name}" if base else alias.name)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in known:
                found.add(node.value)
    found.discard(own)
    return found


def select(repo: Path, changed: list[str]) -> tuple[list[str] | None, list[str]]:
    """Return ``(tests, reasons)``; ``tests`` is None when the change needs the full suite."""
    reasons: list[str] = []
    triggers = [
        c
        for c in changed
        if c in FULL_TRIGGERS_EXACT
        or c.startswith(FULL_TRIGGER_PREFIXES)
        or Path(c).name == "conftest.py"
    ]
    if triggers:
        return None, [f"shared test setup changed: {', '.join(triggers)}"]

    files = [
        p.relative_to(repo).as_posix()
        for root in ("src", "scripts", "tests")
        if (repo / root).is_dir()
        for p in (repo / root).rglob("*.py")
    ]
    names = {rel: module_name(rel) for rel in files}
    known = {n for n in names.values() if n}
    changed_modules = {module_name(c) for c in changed} - {None}
    known |= {n for n in changed_modules if n}  # a deleted module is still imported by name

    importers: dict[str, set[str]] = defaultdict(set)  # module -> files importing it
    for rel, own in names.items():
        if own is None:
            continue
        for dep in _imports(repo / rel, own, known):
            importers[dep].add(rel)

    # Every file that reaches a changed module, through any chain of imports.
    reached: set[str] = set()
    frontier = [m for m in changed_modules if m]
    seen_modules = set(frontier)
    while frontier:
        mod = frontier.pop()
        for rel in importers.get(mod, ()):
            if rel in reached:
                continue
            reached.add(rel)
            own = names.get(rel)
            if own and own not in seen_modules:
                seen_modules.add(own)
                frontier.append(own)

    tests = {
        rel
        for rel in files
        if rel.startswith("tests/") and Path(rel).name.startswith("test_") and rel.endswith(".py")
    }
    selected: set[str] = set()

    audit = {t for t in tests if t.startswith("tests/audit/")}
    selected |= audit
    reasons.append(f"{len(audit)} audit file(s) (always)")

    own_tests = {c for c in changed if c in tests}
    selected |= own_tests
    reasons.append(f"{len(own_tests)} changed test file(s)")

    # A conftest.py that reaches a change reaches every test below its directory.
    conftest_dirs = [str(Path(r).parent) for r in reached if Path(r).name == "conftest.py"]
    by_import = {t for t in tests if t in reached}
    by_import |= {t for t in tests for d in conftest_dirs if t.startswith(d + "/")}
    selected |= by_import
    reasons.append(f"{len(by_import)} test file(s) importing a changed module")

    needles: set[str] = set()
    for c in changed:
        if c.startswith("tests/"):
            continue
        p = Path(c)
        needles.add(p.name)
        cmod = module_name(c)
        if cmod:
            needles.add(cmod)
            needles.add(c.removeprefix("src/"))
        if c.startswith("scripts/") and p.suffix == ".py" and len(p.stem) >= MIN_STEM:
            needles.add(p.stem)
    by_name = set()
    for t in tests - selected:
        text = (repo / t).read_text(encoding="utf-8", errors="replace")
        if any(n in text for n in needles):
            by_name.add(t)
    selected |= by_name
    reasons.append(f"{len(by_name)} more test file(s) naming a changed file or module")
    return sorted(selected), reasons


def main(argv: list[str] | None = None) -> int:
    """Print the selection for REPO's change since BASE; exit 0, 3 for the full suite, 2 on error."""
    ap = argparse.ArgumentParser(description="Select the tests a change can reach.")
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--base", default=None)
    ap.add_argument("--args", action="store_true", help="print one space-separated line")
    a = ap.parse_args(argv)
    repo = a.repo.resolve()
    try:
        base = a.base or _git(repo, "merge-base", "HEAD", "s1-integrate-split").strip()
        changed = changed_files(repo, base)
    except subprocess.CalledProcessError as err:
        print(f"affected_tests: git failed: {err.stderr.strip()}", file=sys.stderr)
        return 2
    tests, reasons = select(repo, changed)
    print(f"affected_tests: {len(changed)} changed file(s) since {base[:12]}", file=sys.stderr)
    for r in reasons:
        print(f"  {r}", file=sys.stderr)
    if tests is None:
        print("FULL")
        return 3
    print(" ".join(tests) if a.args else "\n".join(tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
