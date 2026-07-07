"""Structural blinding test for ``src/gcpsig/anomaly/``.

Per ``docs/pre_registration.md`` §3.2 — "Modules under
``src/gcpsig/anomaly/`` have no import path that reaches the event
registry. A pytest test enforces this at every CI run." This file is
that test.

Two assertions:

1. ``test_label_free_modules_do_not_reach_registry`` — for every
   ``.py`` under ``src/gcpsig/anomaly/`` *except* the named
   unblinding module ``enrichment.py``, walk the transitive
   ``gcpsig.*`` import graph and assert
   ``gcpsig.acquisition.registry`` is unreachable. The transitive
   walk is the load-bearing part: it catches indirect leaks via, e.g.,
   importing something from ``gcpsig.supervised`` that itself uses
   the registry.

2. ``test_enrichment_is_the_only_unblinder`` — glob the package and
   assert that **at most one** module directly imports the registry,
   and if exactly one, its file name matches the hard-coded
   ``_UNBLINDING_MODULE = "enrichment"`` sentinel below. Today the
   count is zero (no enrichment module yet); the test passes by the
   upper-bound clause. When ``enrichment.py`` lands, the same test
   enforces the exactly-one invariant without modification.

Pattern: ``tests/supervised/test_test_c.py::TestMmdIndependence``.

The ``_UNBLINDING_MODULE`` sentinel intentionally lives in this test
file, not in the package: renaming the file at the source must
require a deliberate, code-reviewed edit to the test, not a silent
follow-through.

**Scope of this guard.** These are *accident* guards, not an adversarial
sandbox: they inspect the **static** ``import``/attribute graph (AST), so
they catch an ordinary accidental leak (a stray import that reaches the
registry). They do **not** stop a determined bypass — a dynamic
``getattr``/``importlib`` import, or reading the registry's CSV/parquet
file directly as data — which no static import-graph walk can see.
Structural blinding here means "hard to breach by accident," not
"impossible to circumvent."
"""

from __future__ import annotations

import ast
from collections import deque
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _PROJECT_ROOT / "src"
_ANOMALY_DIR = _SRC_DIR / "gcpsig" / "anomaly"

_REGISTRY_MODULE = "gcpsig.acquisition.registry"
_UNBLINDING_MODULE = "enrichment"
_GCPSIG_PREFIX = "gcpsig."


def _module_to_path(module: str) -> Path | None:
    """Resolve a ``gcpsig.*`` dotted name to its source file, or ``None``.

    Tries the package layout (``__init__.py`` of the named package)
    first, then the module layout (``<name>.py``). Returns ``None``
    for names that resolve to neither — e.g. ``gcpsig.acquisition.registry.Foo``,
    where ``Foo`` is a class re-exported by the registry module.
    """
    parts = module.split(".")
    pkg_init = _SRC_DIR.joinpath(*parts) / "__init__.py"
    if pkg_init.is_file():
        return pkg_init
    if len(parts) >= 1:
        mod_file = _SRC_DIR.joinpath(*parts[:-1]) / f"{parts[-1]}.py"
        if mod_file.is_file():
            return mod_file
    return None


def _gcpsig_imports_of(path: Path) -> set[str]:
    """Return every ``gcpsig.*`` dotted name imported by ``path``.

    Handles ``import gcpsig.x.y``, ``from gcpsig.x import y``
    (recording both ``gcpsig.x`` and the candidate submodule
    ``gcpsig.x.y``), and ``from gcpsig.x.y import Z`` (recording
    ``gcpsig.x.y`` and the candidate submodule ``gcpsig.x.y.Z``).
    Relative imports (``from . import foo``) are ignored — no module
    in ``src/gcpsig/anomaly/`` currently uses them, and they would
    need to be resolved against the source file's package path if
    introduced later.
    """
    tree = ast.parse(path.read_text())
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(_GCPSIG_PREFIX) or alias.name == "gcpsig":
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                continue
            if not (node.module.startswith(_GCPSIG_PREFIX) or node.module == "gcpsig"):
                continue
            found.add(node.module)
            # ``from foo import bar`` may pull in submodule ``foo.bar``.
            # We add both candidates and let ``_module_to_path`` filter
            # out the ones that resolve to names rather than files.
            for alias in node.names:
                found.add(f"{node.module}.{alias.name}")
    return found


def _reaches_registry(start: Path) -> tuple[bool, list[str]]:
    """BFS the transitive ``gcpsig.*`` import graph from ``start``.

    Returns ``(reached, trail)``: whether ``_REGISTRY_MODULE`` is
    reachable from ``start``'s import closure, and a witnessing trail
    of module names if so. Visited files are deduplicated so the walk
    terminates on cycles.

    The unblinding module (``enrichment.py``) is treated as a **stop
    node**: import chains that pass through it are deliberate (the
    package's ``__init__.py`` re-exports the enrichment surface,
    which is the only way library users access the unblinder). The
    walk does not expand into ``enrichment.py``'s own imports, so a
    `gcpsig.anomaly.__init__ → enrichment → registry` chain is
    permitted; a hypothetical `gcpsig.anomaly.scan → registry`
    chain would still be flagged.
    """
    enrichment_file = _ANOMALY_DIR / f"{_UNBLINDING_MODULE}.py"
    visited: set[Path] = {start}
    queue: deque[tuple[Path, list[str]]] = deque([(start, [start.name])])
    while queue:
        path, trail = queue.popleft()
        for name in _gcpsig_imports_of(path):
            if name == _REGISTRY_MODULE:
                return True, [*trail, name]
            target = _module_to_path(name)
            if target is None or target in visited:
                continue
            visited.add(target)
            if target == enrichment_file:
                # The unblinder is the intentional boundary. Re-exports
                # via ``__init__.py`` reach it deliberately; we do not
                # treat that as a violation, and we do not expand into
                # its imports.
                continue
            queue.append((target, [*trail, name]))
    return False, []


@pytest.mark.blinding
class TestBlindingBoundary:
    """Structural enforcement of pre-reg §3.2 — see module docstring."""

    def test_label_free_modules_do_not_reach_registry(self) -> None:
        candidates = sorted(p for p in _ANOMALY_DIR.glob("*.py") if p.stem != _UNBLINDING_MODULE)
        assert candidates, (
            f"sanity: expected at least one .py under {_ANOMALY_DIR}; "
            f"found none — has the anomaly package been deleted?"
        )
        for path in candidates:
            reached, trail = _reaches_registry(path)
            assert not reached, (
                f"{path.relative_to(_PROJECT_ROOT)} reaches "
                f"{_REGISTRY_MODULE} via import chain: "
                f"{' -> '.join(trail)}. This violates the structural "
                f"blinding boundary required by docs/pre_registration.md §3.2."
            )

    def test_enrichment_is_the_only_unblinder(self) -> None:
        importers = [
            path
            for path in sorted(_ANOMALY_DIR.glob("*.py"))
            if _REGISTRY_MODULE in _gcpsig_imports_of(path)
        ]
        # Active enforcement from chunk 5a forward: exactly one
        # importer exists, and it is enrichment.py. (Before chunk 5a
        # the test enforced "at most one" because enrichment.py
        # didn't exist yet; tightening the contract to "exactly one"
        # is the chunk-5a deliverable, see docs/phase4_diagnostics.md
        # "Blinding boundary crossing" paragraph.)
        if not importers:
            raise AssertionError(
                f"no module under {_ANOMALY_DIR} imports {_REGISTRY_MODULE}; "
                f"expected exactly one — the unblinding module "
                f"{_UNBLINDING_MODULE}.py. The blinding boundary should "
                f"have been crossed in chunk 5a (Phase 4 enrichment). "
                f"If chunk 5a has been intentionally reverted, downgrade "
                f"this assertion back to 'at most one' deliberately."
            )
        assert len(importers) == 1, (
            f"multiple modules under {_ANOMALY_DIR} import "
            f"{_REGISTRY_MODULE}: "
            f"{[p.name for p in importers]}. Only {_UNBLINDING_MODULE}.py "
            f"may; everything else must go through the structurally "
            f"blinded fit / score / scan / rank stack."
        )
        (only,) = importers
        assert only.stem == _UNBLINDING_MODULE, (
            f"the unblinding step must live in {_UNBLINDING_MODULE}.py; "
            f"found {only.name}. Update the file name or the "
            f"_UNBLINDING_MODULE sentinel deliberately (it lives in "
            f"this test file, not in the package, to require a "
            f"code-reviewed edit on rename)."
        )

    def test_registry_module_actually_exists_or_is_reserved(self) -> None:
        """Sanity: ``_REGISTRY_MODULE`` must resolve to a real file.

        If the registry module is ever renamed or moved, this test
        catches the stale sentinel before the blinding tests above
        silently pass against a non-existent target.
        """
        target = _module_to_path(_REGISTRY_MODULE)
        assert target is not None and target.is_file(), (
            f"{_REGISTRY_MODULE} does not resolve to a source file under "
            f"{_SRC_DIR}; the blinding tests above are guarding nothing. "
            f"Update _REGISTRY_MODULE in this file to match the registry's "
            f"new location."
        )
