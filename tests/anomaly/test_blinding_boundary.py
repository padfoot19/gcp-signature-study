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
   assert that **exactly one** module directly imports the registry,
   and that its file name matches the hard-coded
   ``_UNBLINDING_MODULE = "enrichment"`` sentinel below. (This said
   "at most one, today zero" until 2026-10-08; ``enrichment.py`` has
   imported the registry since chunk 5a, and the test below has
   enforced exactly one since then.)

3. ``test_the_score_field_is_built_without_events`` — inside the one
   module allowed to import the registry, the half that turns scores
   into the aggregate's score field must read no event: §3.2's
   "anomaly scores are computed ... before event labels are merged".
   Added 2026-10-08 (the §3.2 reconciliation); until then nothing
   pinned it, because the import walk above stops at the module
   boundary.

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

from gcpsig.anomaly.enrichment import build_aggregate_score_field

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


#: Names through which event labels reach code in the unblinding module.
_EVENT_NAMES = frozenset(
    {
        "EventWindow",
        "EventRegistry",
        "from_event_registry",
        "check_include_status_consistency",
        "_group_event_windows",
        "aggregate_event_arms",
        "aggregate_enrichment",
        "events",
        "event",
    }
)


def _label_free_closure(tree: ast.Module, root: str) -> dict[str, ast.AST]:
    """The module-level definitions ``root`` reaches by name, itself included."""
    defs: dict[str, ast.AST] = {
        node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    seen: dict[str, ast.AST] = {}
    queue = deque([root])
    while queue:
        name = queue.popleft()
        if name in seen or name not in defs:
            continue
        seen[name] = defs[name]
        for node in ast.walk(defs[name]):
            if isinstance(node, ast.Name) and node.id in defs:
                queue.append(node.id)
    return seen


@pytest.mark.blinding
def test_the_score_field_is_built_without_events() -> None:
    """§3.2: scores become the aggregate's score field before any event is read.

    The import walk above cannot see inside ``enrichment.py``, which is allowed to import the
    registry, so this follows ``build_aggregate_score_field`` through every module-level
    definition it reaches and asserts none of them names an event or registry object or takes
    an ``events`` argument. Like the rest of this file it is an accident guard.
    """
    tree = ast.parse((_ANOMALY_DIR / f"{_UNBLINDING_MODULE}.py").read_text(encoding="utf-8"))
    closure = _label_free_closure(tree, build_aggregate_score_field.__name__)
    # Positive control: the walk reaches the de-seasonalising helpers, so it is not vacuous.
    assert {"build_aggregate_score_field", "AggregateScoreField", "_deseasonalise"} <= set(closure)
    offenders = sorted(
        f"{name} -> {node.id if isinstance(node, ast.Name) else node.arg}"
        for name, definition in closure.items()
        for node in ast.walk(definition)
        if (isinstance(node, ast.Name) and node.id in _EVENT_NAMES)
        or (isinstance(node, ast.arg) and node.arg in _EVENT_NAMES)
    )
    assert not offenders, f"the label-free score field reads event names: {offenders}"
