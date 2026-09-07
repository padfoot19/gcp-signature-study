r"""Assemble a review branch: one diff containing exactly the surface to be reviewed.

Most of this repository's code is not a recent change, so `git diff main` shows nothing to
review. A review branch is therefore built *backwards*: base at a commit that predates the
files, bring them to their current state, and the resulting diff is the surface.

**Why this is a script and not a checklist.** The first review branch (2026-08-03) was
assembled by hand and shipped two defects that cost real review budget:

* ``src/gcpsig/audit/commitments.py`` went in without ``docs/commitment_registry.yaml``, so
  the reviewer correctly reported a module that raises ``FileNotFoundError`` — a finding
  that was true on the branch and false on ``main``. **One of five findings wasted.**
* The ledger and the diagnostics it cites were left at their base versions, so a reviewer
  following a citation would have found the evidence missing.

Both are mechanical and are now checked below. The general rule they share: *a review branch
must be a faithful subset of ``main``, not a variant of it*, because a finding against a
variant is a finding about nothing.

Usage::

    python scripts/prepare_review_branch.py \\
        --name review/study1-decision-surface \\
        --base aac943c \\
        --path src/gcpsig/mmd --path src/gcpsig/supervised/combination.py \\
        --import gcpsig.mmd.permutation

Leaves the branch checked out and staged, and does **not** commit: the framing of a review
branch's commit message is the brief given to the reviewer, and that is worth writing by hand.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

#: Referenced-data patterns. A module that reads a file needs that file on the branch, or it
#: fails in ways that look like defects. This is the ``commitment_registry.yaml`` lesson.
_DATA_REF = re.compile(r"""["'`]((?:docs|configs|tests/fixtures)/[\w./-]+\.\w+)["'`]""")

#: Markdown cites its companions in backticks or bare, without quotes. A doc that asserts
#: something about a file not on the branch is how the 2026-08-03 Study 1 review spent a
#: finding: amendments.md claims edits "are in CLAUDE.md and README.md", neither of which was
#: on the surface, so the reviewer correctly reported a claim that is false on the branch and
#: true on main.
_DOC_REF = re.compile(r"`?\b((?:CLAUDE|README)\.md|(?:docs|configs)/[\w./-]+\.\w+)`?")

#: A path on a line matching this is being *read*, not merely cited — the distinction between
#: a module that breaks on the branch and a docstring whose citation dangles.
_READ_CALL = re.compile(r"\b(Path|open|read_text|read_bytes|load|read_table|loadtxt)\s*\(")

#: Anything matching these must not leave the machine. Checked before the branch is handed over.
_SECRET = re.compile(
    r"(password|passwd|secret|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|ssh-rsa|AKIA[0-9A-Z]{16})",
    re.IGNORECASE,
)


def git(*args: str, check: bool = True) -> str:
    """Run git and return stdout."""
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


#: Environment for every probe subprocess. ``PYTHONPATH=src`` is load-bearing, not tidiness.
#:
#: ``gcpsig`` is installed editable and its ``.pth`` hard-codes the ORIGINAL source tree, so a
#: bare ``python -c "import gcpsig.x"`` run against a half-built review branch imports from the
#: developer's main checkout and reports success for a module the branch does not carry. The
#: import and collection closures were therefore resolving against the wrong tree and stopping
#: early: measured 2026-09-07, a branch this script called complete failed on
#: ``gcpsig.paths.features`` the moment PYTHONPATH pointed at its own ``src``.
#:
#: Only the mypy probe was honest, because it takes paths rather than imports — which is why
#: "type-check closure did not converge" was the sole symptom, and why it read as a mypy
#: quirk rather than as the closure genuinely being incomplete. Same hazard, same fix, as
#: ``scripts/mutation/run_slice.py``'s ``assert_import_provenance``.
_PROBE_ENV = {**os.environ, "PYTHONPATH": "src"}


def assert_import_provenance() -> None:
    """Fail loudly if a probe would import from anywhere but this working tree."""
    got = subprocess.run(
        [".venv/bin/python", "-c", "import gcpsig; print(gcpsig.__file__)"],
        capture_output=True,
        text=True,
        env=_PROBE_ENV,
    ).stdout.strip()
    want = str(Path("src/gcpsig/__init__.py").resolve())
    if got != want:
        raise SystemExit(
            f"probe imports resolve to {got or '<nothing>'}, not {want}. The closure would be "
            "resolved against the wrong tree and the branch would not import on its own."
        )


def _restore_named_module(failing: str, source: str) -> str:
    """Restore the module a Python import error names, and return its path."""
    match = re.search(r"from '([\w.]+)'|No module named '([\w.]+)'", failing)
    if not match:
        raise SystemExit(f"cannot parse import failure, resolve by hand:\n  {failing}")
    name = match.group(1) or match.group(2)
    stem = Path("src") / name.replace(".", "/")

    # Ask git what the SOURCE holds, not what happens to be on disk. The working tree here
    # is the half-built review branch, so a package being restored does not exist in it yet
    # — `Path.is_dir()` on `src/gcpsig/mmd` is False and the module resolves to `mmd.py`,
    # which git has never heard of.
    #
    # This went unnoticed until 2026-09-07 because it was always run in a repo where a
    # stale `__pycache__` kept `src/gcpsig/mmd/` present after checkout (git leaves a
    # directory alone when it still holds untracked files), so `is_dir()` answered True for
    # the wrong reason. In a clean worktree the closure died on `gcpsig.mmd`. A script whose
    # whole purpose is a reproducible review branch must not depend on build residue.
    def _in_source(rel: Path) -> bool:
        return (
            subprocess.run(
                ["git", "cat-file", "-e", f"{source}:{rel}"],
                capture_output=True,
            ).returncode
            == 0
        )

    path = stem.with_suffix(".py")
    if not _in_source(path):
        pkg_init = stem / "__init__.py"
        if not _in_source(pkg_init):
            raise SystemExit(
                f"import closure names {name!r}, but {source} carries neither "
                f"{path} nor {pkg_init}; resolve by hand"
            )
        path = pkg_init
    print(f"    closure: restoring {path}")
    git("checkout", source, "--", str(path))
    return str(path)


def resolve_collect_closure(test_paths: list[str], source: str, limit: int = 12) -> list[str]:
    """Close the *test* imports too — a test that cannot be collected looks like a defect.

    Missed on the first run of this script: the source closure was resolved but
    ``tests/mmd/test_prereg_permutations.py`` still imported a Study 2 module that was not on
    the branch, so pytest aborted collection entirely. A reviewer seeing that reasonably
    concludes the branch is broken.
    """
    restored: list[str] = []
    for _ in range(limit):
        probe = subprocess.run(
            [".venv/bin/python", "-m", "pytest", "--collect-only", "-q", *test_paths],
            env=_PROBE_ENV,
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return restored
        # stdout AND stderr: a conftest that fails to import aborts pytest before the
        # normal report, and that message goes to **stderr**. Reading stdout alone made a
        # plain missing module ("No module named 'gcpsig.controls.synthetic'" from
        # tests/supervised/conftest.py) surface as "fails for a non-import reason", sending
        # the operator to debug a closure the resolver could have closed itself.
        output = probe.stdout + probe.stderr
        lines = [
            ln
            for ln in output.splitlines()
            if "ModuleNotFoundError" in ln or "cannot import name" in ln
        ]
        if not lines:
            raise SystemExit(f"pytest collection fails for a non-import reason:\n{output[-1500:]}")
        restored.append(_restore_named_module(lines[0], source))
        if len(restored) >= 6:
            raise SystemExit(
                f"collection closure pulled in {len(restored)} modules and is still going:\n  "
                + "\n  ".join(restored)
                + "\n\nThat is a signal, not an obstacle: a test on this surface reaches far "
                "outside it, so including it would drag an unrelated subsystem into the diff "
                "and blur the review. Drop it with --exclude and review it with the subsystem "
                "it belongs to."
            )
    raise SystemExit("collection closure did not converge; resolve by hand")


def resolve_typecheck_closure(source: str, limit: int = 12) -> list[str]:
    """Close ``TYPE_CHECKING``-only imports, which a runtime probe cannot see.

    ``paths/features.py`` imports ``Window`` under ``if TYPE_CHECKING``: Python never executes
    it, so the runtime closure passes, and then mypy fails on a module that is not there. A
    branch whose type-check is red for a reason that does not exist on ``main`` invites exactly
    the wasted finding this script was written to prevent.
    """
    restored: list[str] = []
    for _ in range(limit):
        probe = subprocess.run(
            [".venv/bin/python", "-m", "mypy", "src", "tests"],
            env=_PROBE_ENV,
            capture_output=True,
            text=True,
            check=False,
        )
        text = probe.stdout + probe.stderr
        missing = re.findall(
            r"(?:Skipping analyzing|Cannot find implementation or library stub for module named)"
            r'\s+"([\w.]+)"',
            text,
        )
        # `from pkg import submodule` against a PEP 562 lazy package reports as a missing
        # ATTRIBUTE, not a missing module — mypy cannot see through `__getattr__`. Since the
        # lazy-init refactor made that import form ubiquitous, this is now the common shape
        # of an unclosed type-check closure: `binning/bin_manifest.py` importing
        # `from ...binning import grid` produced exactly it.
        missing += [
            f"{pkg}.{attr}"
            for pkg, attr in re.findall(r'Module "([\w.]+)" has no attribute "(\w+)"', text)
            if pkg.startswith("gcpsig.")
        ]
        internal = [m for m in missing if m.startswith("gcpsig.")]
        if not internal:
            return restored
        restored.append(_restore_named_module(f"No module named '{internal[0]}'", source))
    raise SystemExit("type-check closure did not converge; resolve by hand")


def resolve_import_closure(modules: list[str], source: str, limit: int = 30) -> list[str]:
    """Restore whatever the surface imports until it imports cleanly.

    A file set chosen by topic is rarely closed under import — the first review branch needed
    two extra modules (``families/surprise.py``, ``l2/load.py``) before ``l2.chunked`` would
    load. Rather than guess, ask Python: import, read the failure, restore the named module,
    repeat. A branch that cannot import produces findings about missing symbols, which are
    findings about the branch rather than the code.
    """
    restored: list[str] = []
    for _ in range(limit):
        failing = None
        for module in modules:
            probe = subprocess.run(
                [".venv/bin/python", "-c", f"import {module}"],
                env=_PROBE_ENV,
                capture_output=True,
                text=True,
                check=False,
            )
            if probe.returncode != 0:
                failing = probe.stderr.strip().splitlines()[-1]
                break
        if failing is None:
            return restored
        restored.append(_restore_named_module(failing, source))
    raise SystemExit("import closure did not converge; resolve by hand")


def restore_pins_unstaged(source: str, base: str) -> list[str]:
    """Put the environment pins back in the working tree *without* staging them.

    A review branch is based at a commit that predates ``uv.lock``, so checking the branch
    out **deletes** it. A plain ``uv run`` then finds no lockfile, silently re-resolves the
    entire dependency graph, and writes a new one over the developer's. That is not
    hypothetical: the 2026-08-04 families branch was gated against numpy 2.5.1 / pyarrow
    25.0.0 instead of the pinned 2.4.4 / 24.0.0 (122 changed lock lines, 161 -> 167
    packages), which produced an ``unused-ignore`` mypy failure that does not exist on
    ``main`` — and it was written into the reviewer's brief as fact before being caught.

    Same failure class as bringing ``pyproject.toml`` forward above, one level down:
    without the config the branch lints under the *base's rules*; without the lock it runs
    under a *different environment*. The difference is that the lock must not be staged —
    ``uv.lock`` is 2,900 lines against an 8,000-line review limit, and no one reviews it.

    Restoring it unstaged also makes the residue loud rather than silent: git refuses to
    switch away while an untracked file would be overwritten, so the branch cannot be left
    behind quietly. Delete it before switching back.
    """
    restored: list[str] = []
    for lock in ("uv.lock", "poetry.lock", "requirements.txt"):
        tracked_now = git("ls-tree", "--name-only", source, "--", lock)
        at_base = git("ls-tree", "--name-only", base, "--", lock)
        if tracked_now and not at_base:
            git("checkout", source, "--", lock)
            git("reset", "-q", base, "--", lock)  # drop from the index; leave the bytes
            restored.append(lock)
    return restored


def reconcile_stale(
    source: str, requested: list[str], excluded: list[str]
) -> tuple[list[str], list[str]]:
    """Make every file on the branch match ``source``, or be absent.

    **The gap this closes, and what it cost.** The faithful-subset check below compares only
    the files in the *diff*. A file that exists at the base and was never brought forward is
    invisible to it — so it ships at its scaffold state while the check reports "OK". On the
    2026-08-03 base that is **13 files**, and it produced both outcomes of the first external
    review of the anomaly surface:

    * The reviewer reported a compute-model contradiction across ``CLAUDE.md``, ``README.md``
      and ``docs/amendments.md``. All three were correct on ``main`` and stale on the branch;
      the finding was true of the branch and false of the codebase. One finding wasted.
    * ``src/gcpsig/acquisition/__init__.py`` shipped **empty** (0 lines against 129 on main).
      That file is the lazy PEP 562 package that re-exports the event registry — the exact
      circumvention route the brief named as the review's first priority. With it empty, the
      blinding guard could not be attacked through a package re-export at all, so the most
      important question on the surface was unfalsifiable rather than answered.

    Staleness is strictly worse than absence: an absent file is an honest subset, a stale one
    is a variant that reads as current. So each divergent file is either brought forward or
    deleted, and both lists are printed — never silently left as-is.

    The split is by consequence, not by taste. **Code and config are forwarded**: a stale
    module breaks imports or, worse, hides a mechanism the review is meant to probe. **Docs
    under ``docs/`` are dropped** unless explicitly requested: they are the ones that invited
    a false finding, they are large (``amendments.md`` alone is 1,294 lines), and a reviewer
    who cannot see a document cannot be misled by an old one.
    """
    divergent = [f for f in git("diff", "--name-only", "--diff-filter=M", source).splitlines() if f]
    forwarded: list[str] = []
    dropped: list[str] = []
    for path in divergent:
        if any(path == r or path.startswith(f"{r.rstrip('/')}/") for r in requested):
            continue  # explicitly asked for; the checkout above already made it current
        if path in excluded:
            continue  # --exclude is the operator's decision and outranks reconciliation
        if path.startswith("docs/") or _is_orphan_package_init(path):
            # Orphan package inits are dropped, not forwarded. A lazy PEP 562 `__init__`
            # names its whole package under `TYPE_CHECKING`, so forwarding one whose modules
            # are absent hands mypy 16 errors about a package the review never touches —
            # measured on the anomaly surface with `controls/` and `supervised/`. Deleting
            # it leaves a namespace package, which imports fine and is an honest absence.
            git("rm", "-qf", "--ignore-unmatch", path)
            dropped.append(path)
        else:
            git("checkout", source, "--", path)
            forwarded.append(path)
    return forwarded, dropped


def _is_orphan_package_init(path: str) -> bool:
    """Report whether a package ``__init__.py`` has no other file of its package here."""
    p = Path(path)
    if p.name != "__init__.py":
        return False
    return not any(q.name != "__init__.py" for q in p.parent.rglob("*.py"))


def check_data_refs(files: list[str], *, source: str) -> tuple[list[str], list[str]]:
    """Split references to absent files into ``(blocking, advisory)``.

    **Blocking** — the code *opens* the file, so the module raises on the branch and the
    reviewer reports a defect that does not exist on ``main``. This is exactly what happened
    with ``commitments.py`` and ``docs/commitment_registry.yaml``: the giveaway is a read-like
    call on the line, ``Path("docs/…")``, not the docstring mentions of the same path.

    Markdown is scanned too, and everything it cites is advisory: a document that asserts
    something about a file absent from the branch reads as false to a reviewer who checks.
    That is how the Study 1 review spent a finding on ``amendments.md`` claiming edits "are in
    ``CLAUDE.md`` and ``README.md``" — true on ``main``, unverifiable on a branch carrying
    neither.

    **Advisory** — a docstring or comment *cites* the file. Nothing breaks, but a reviewer who
    follows the citation to check a claim finds nothing there, which is how the stale-ledger
    problem wasted effort on the first branch. Worth knowing, not worth blocking: pulling in
    every cited diagnostics doc would balloon the diff for context most reviews will not read.
    """
    blocking: list[str] = []
    advisory: list[str] = []
    for name in files:
        path = Path(name)
        if not path.is_file() or path.suffix not in (".py", ".md"):
            continue
        pattern = _DATA_REF if path.suffix == ".py" else _DOC_REF
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for ref in pattern.findall(line):
                if ref in files or Path(ref).exists():
                    continue
                # Absent on the SOURCE too, so the branch reproduces main exactly and a
                # reviewer sees the behaviour they would see there. Blocking on this would
                # be the mirror of the bug this check exists to stop: that one reported a
                # branch as broken when main was fine, this one would demand a file be
                # added that main does not have — making the branch a variant. The live
                # instance is `configs/registered.yaml`, absent pre-lock **by design**
                # (CLAUDE.md); demanding it would mean inventing pre-registered
                # hyperparameters to satisfy a lint.
                if not git("ls-tree", "--name-only", source, "--", ref, check=False):
                    advisory.append(
                        f"{name}:{i} references {ref}, absent here AND on {source} "
                        "— pre-existing, not a branch defect"
                    )
                    continue
                if _READ_CALL.search(line):
                    blocking.append(f"{name}:{i} OPENS {ref}, which is not on the branch")
                else:
                    advisory.append(f"{name}:{i} cites {ref} (not on the branch)")
    return blocking, advisory


def check_secrets(files: list[str]) -> list[str]:
    """Scan the surface for credentials — a review branch leaves the machine."""
    hits: list[str] = []
    for name in files:
        path = Path(name)
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if _SECRET.search(line) and "tokenize" not in line:
                hits.append(f"{name}:{i}: {line.strip()[:80]}")
    return hits


def main() -> int:
    """Assemble the branch, run the pre-flight checks, and report the surface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="branch name to create")
    parser.add_argument("--base", required=True, help="commit to base the branch at")
    parser.add_argument("--path", action="append", default=[], help="file or dir (repeatable)")
    parser.add_argument(
        "--import",
        dest="imports",
        action="append",
        default=[],
        help="module that must import on the branch (repeatable)",
    )
    parser.add_argument("--source", default="main", help="branch to take content from")
    parser.add_argument(
        "--closure-limit",
        type=int,
        default=30,
        help="max modules the import closure may restore before giving up (default 30). The "
        "cap is a runaway guard, not a budget: raise it when the closure size is known and "
        "acceptable, lower it to force an early signal.",
    )
    parser.add_argument(
        "--no-closure",
        action="store_true",
        help="ship a READING surface: skip the import/collection/type closures. Use when the "
        "closure is the whole codebase — gcpsig's package __init__ files re-export eagerly, so "
        "any sweep submodule transitively pulls ~19k lines against an 8k review limit. The "
        "branch will NOT import; say so in the brief or the reviewer reports it as a defect.",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="path to drop from the surface after copying (repeatable)",
    )
    args = parser.parse_args()

    if git("status", "--porcelain", "--untracked-files=no").strip():
        dirty = [
            ln
            for ln in git("status", "--porcelain").splitlines()
            if "scheduled_tasks.lock" not in ln
        ]
        if dirty:
            raise SystemExit("working tree is dirty; commit or stash first:\n" + "\n".join(dirty))

    print(f"[1/6] branching {args.name} at {args.base}")
    git("branch", "-D", args.name, check=False)
    git("checkout", "-q", "-b", args.name, args.base)

    print(f"[2/6] bringing {len(args.path)} path(s) to their {args.source} state")
    # pyproject carries the ruff/mypy rulesets. Without it the branch lints CURRENT source
    # under the BASE's config and invents failures: the first run of this script reported 8
    # RUF002 errors for `x` and `sigma` in docstrings, ignored on main since 2026-05.
    #
    # `stubs/` is the same failure one level down, and the type-check closure below cannot
    # see it: that resolver only restores `gcpsig.*` modules, so a missing STUB package is
    # invisible to it. pyproject sets `mypy_path = "stubs"`, so without the directory every
    # pyarrow call in the surface becomes `no-untyped-call` — 11 errors on the paths branch
    # (2026-08-24), none of which exist on main.
    config = [c for c in ("pyproject.toml", ".ruff.toml", "setup.cfg", "stubs") if Path(c).exists()]
    git("checkout", args.source, "--", *args.path, *config)

    for drop in args.exclude:
        # -f is required: the path was staged by the checkout above, so git refuses to remove
        # "staged content different from HEAD" without it. Without -f this failed SILENTLY
        # (check=False) and the exclusion was a no-op that took a rebuild to notice.
        before = git("diff", "--cached", "--name-only", args.base)
        git("rm", "-rqf", "--ignore-unmatch", drop)
        after = git("diff", "--cached", "--name-only", args.base)
        removed = len(before.splitlines()) - len(after.splitlines())
        # A path present only at the BASE is not in the staged diff, so removing it *adds*
        # a deletion and the count rises rather than falls. Success is "the file is gone
        # from the branch", which covers a staged file and a base-state one alike.
        if removed <= 0 and Path(drop).exists():
            raise SystemExit(f"--exclude {drop} removed nothing; check the path")
        print(f"    excluded {drop} ({removed} file(s))")

    # Before the closure, so it resolves against current code rather than scaffold stubs.
    forwarded, dropped = reconcile_stale(args.source, args.path, args.exclude)
    if forwarded or dropped:
        print(f"[2b/6] reconciling {len(forwarded) + len(dropped)} file(s) stale at the base")
        for f in forwarded:
            print(f"    forwarded (was at base state): {f}")
        for f in dropped:
            why = "orphan package init" if f.endswith("__init__.py") else "stale doc"
            print(f"    dropped ({why}, not requested): {f}")

    if args.no_closure:
        print("[3/6] SKIPPING the closures — reading surface, will not import")
    else:
        print("[3/6] resolving the import + collection closure")
        assert_import_provenance()
        resolve_import_closure(args.imports, args.source, limit=args.closure_limit)
        tests = [p for p in args.path if p.startswith("tests")]
        if tests:
            resolve_collect_closure(tests, args.source)
        resolve_typecheck_closure(args.source)

    # Files the working tree carries that `--source` does not track at all — another agent's
    # uncommitted work, a scratch file, a build artifact the base's .gitignore does not cover.
    # `add -A` would stage them, and then two things go wrong: step [4/6] reports each as
    # "differs from <source>" (true, and about nothing), and — the one that actually cost
    # something — the branch is left staged-but-uncommitted by design, so the obvious cleanup
    # `git reset --hard` DELETES them, since they are in the index and not in HEAD. That
    # destroyed two uncommitted documents and a settings file on 2026-08-27; they were
    # recoverable only because `add -A` had written them to the object store first.
    tracked_by_source = set(git("ls-tree", "-r", "--name-only", args.source).splitlines())
    foreign = [
        f
        for f in git("ls-files", "--others", "--exclude-standard").splitlines()
        if f and f not in tracked_by_source
    ]

    git("add", "-A")
    if foreign:
        # Unstage them again: untracked is where they were and where they must stay.
        git("reset", "-q", "--", *foreign)
        print(f"    left untracked (not in {args.source}): {len(foreign)} file(s)")
        for f in foreign[:8]:
            print(f"      {f}")
        if len(foreign) > 8:
            print(f"      … and {len(foreign) - 8} more")
    files = [f for f in git("diff", "--cached", "--name-only", args.base).splitlines() if f]

    # After `add -A`, or the pins would be staged into the reviewed diff.
    pins = restore_pins_unstaged(args.source, args.base)

    print("[4/6] checking the surface is a faithful subset of", args.source)
    # Only files PRESENT on the branch can diverge from it. A deleted file is an honest
    # subset, and `git diff` reports deletions, so comparing the raw staged list flagged
    # every doc `reconcile_stale` had just dropped.
    present = [f for f in files if Path(f).is_file()]
    drifted = (
        git("diff", "--name-only", args.source, "--", *present).splitlines() if present else []
    )
    problems: list[str] = [f"differs from {args.source}: {f}" for f in drifted if f]
    blocking, advisory = check_data_refs(files, source=args.source)
    problems += blocking

    print("[5/6] scanning for secrets")
    problems += [f"SECRET? {h}" for h in check_secrets(files)]

    if problems:
        print("\n  PROBLEMS — fix before handing this to a reviewer:")
        for p in problems:
            print(f"    {p}")
        return 1

    if advisory:
        print(f"\n  ADVISORY — {len(advisory)} dangling citation(s); a reviewer following one")
        print("  finds nothing. Harmless unless the review turns on checking those claims:")
        for a in advisory[:6]:
            print(f"    {a}")
        if len(advisory) > 6:
            print(f"    ... and {len(advisory) - 6} more")

    print("\n[6/6] surface")
    print(git("diff", "--cached", "--stat", args.base))
    print(f"\n  branch {args.name} is staged at base {args.base}: {len(files)} files.")
    if pins:
        print(f"\n  Restored unstaged (NOT in the diff): {', '.join(pins)}.")
        print("  Run the gates with `uv run --no-sync` so uv cannot re-resolve; a plain")
        print("  `uv run` here rewrites your lockfile and gates the branch against an")
        print("  environment main was never verified under. Delete before switching back.")
    print("  Next: run the gates, then commit with a hand-written brief for the reviewer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
