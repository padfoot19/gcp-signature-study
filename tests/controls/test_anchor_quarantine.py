"""Structural quarantine test for ``gcpsig.controls.anchor``.

Per ``docs/pre_registration.md`` §7.8-D3 — the GCP-literature-derived
effect-size anchors (``GCP_ANCHOR_Z0``, ``GCP_ANCHOR_XI0``,
``rho_window_equivalent``, ``bracket_grid``) parameterise *calibration
only*: they size synthetic injections and power gates, and they may
influence the real-data analysis only through the calibration outputs
frozen in ``configs/registered.yaml`` at lock-in. No inference-path
module may consume them directly. This file enforces the structural
half of that claim, mirroring the §3.2 blinding boundary
(``tests/anomaly/test_blinding_boundary.py``).

The assertions:

1. ``test_inference_path_modules_do_not_reach_anchor`` — for every
   ``.py`` under ``src/gcpsig/`` *outside* ``src/gcpsig/controls/``, and
   for the two modules inside it that run on the main set
   (:data:`_MAIN_SET_MODULES_IN_CONTROLS`), walk the transitive
   ``gcpsig.*`` import graph and assert ``gcpsig.controls.anchor`` is
   unreachable. The transitive walk is
   the load-bearing part: it catches indirect leaks via, e.g., a
   shared utility (``gcpsig.controls.runners._verdict`` is imported
   by inference-path modules today) that itself starts consuming the
   anchors.

2. ``test_anchor_is_used_inside_controls`` — positive control: at
   least one module under ``controls/`` imports the anchor module
   directly, so the quarantined target is live, not dead code the
   guard is vacuously protecting.

3. ``test_anchor_module_actually_exists`` — the sentinel resolves to
   a real source file, so a rename/move cannot leave the tests above
   silently guarding nothing.

4. ``test_only_listed_calibration_scripts_reach_anchor`` — every
   ``.py`` under ``scripts/`` is walked the same way, and only the
   calibration and measurement scripts in :data:`_CALIBRATION_SCRIPTS`
   may reach the anchor. A script not on the list is quarantined, so a
   real-data driver is by default; the list is exact, each entry
   existing and reaching the anchor.

*(Assertions 1's named roots and 4 were added 2026-10-30, amendment
2026-10-30, the ``controls/`` round, chunk 1, lens 1, K1. Until then the
walk's roots were the modules outside ``controls/``, so the Phase-4
main-set runner and §6.8.6's gate were exempt, and ``scripts/``, where the
real-data drivers will live, was never walked.)* From a script the walk
also follows its imports of other scripts, which a script makes by module
name after putting its own directory on ``sys.path``: an unlisted script
importing a listed one reaches the anchor through it. *(Until 2026-10-30,
lens 2, C1, it followed ``gcpsig`` imports only, and
``study1_phase4_combined_power.py`` reached the anchor unflagged through
``study1_phase4_combined_design.py``.)*

**Scope of this guard** (same as the blinding boundary): it inspects
the **static** ``import`` graph (AST), so it catches an ordinary
accidental leak — a stray import that reaches the anchor constants.
It does **not** stop a determined bypass — a dynamic
``importlib``/``getattr`` import, or re-typing a literal (hard-coding
``0.334`` in an inference module), which the "hyperparameters live in
``configs/``" convention and review must cover. Ancestor-package
``__init__`` side effects are likewise out of scope: importing any
``gcpsig.controls.*`` submodule at runtime executes
``gcpsig/controls/__init__.py``, whose re-exports resolve lazily (PEP 562)
and load no anchor; were that to change, it would move no anchor *name*
into the importer's namespace — the guarded property is value flow via
named imports. *(This said the runner re-exports "load" the anchor module
until 2026-10-30, three months after they were made lazy: lens 2, C4.)*
``src/gcpsig`` uses absolute imports exclusively, so relative imports
are not resolved here; if one is ever introduced, extend
``_gcpsig_imports_of`` to resolve it against the source file's
package path.
"""

from __future__ import annotations

import ast
from collections import deque
from functools import cache
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _PROJECT_ROOT / "src"
_GCPSIG_DIR = _SRC_DIR / "gcpsig"
_CONTROLS_DIR = _GCPSIG_DIR / "controls"

_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"

_ANCHOR_MODULE = "gcpsig.controls.anchor"
_GCPSIG_PREFIX = "gcpsig."

#: The modules inside ``controls/`` that run on the main set, quarantined as every module outside
#: the subtree is (§7.8-D3 as amended 2026-10-30).
_MAIN_SET_MODULES_IN_CONTROLS = (
    _CONTROLS_DIR / "runners" / "phase4_anomaly_scan.py",  # Phase 4's main-set run
    _CONTROLS_DIR / "genuineness.py",  # §6.8.6's gate, read on the main-set rejection
)

#: The calibration and measurement scripts allowed to reach the anchor (§7.8-D3 as amended
#: 2026-10-30), by path under ``scripts/``. Adding one is a reviewed edit here; a script that stops
#: reaching the anchor comes off.
_CALIBRATION_SCRIPTS = frozenset(
    {
        "study1_era_uniformity_validation.py",
        "study1_event_set_calibration.py",
        "study1_generator_battery.py",
        "study1_lag_structure_verification.py",
        "study1_level_locus_parity.py",
        "study1_level_locus_persistence_verification.py",
        "study1_level_locus_verification.py",
        "study1_level_share_directional.py",
        "study1_phase4_build_conformance.py",
        "study1_phase4_combined_design.py",
        "study1_phase4_combined_power.py",  # through study1_phase4_combined_design (lens 2, C1)
        "study1_phase4_control_run.py",
        "study1_phase4_control_sizing.py",
        "study1_phase4_maxt.py",
        "study1_phase4_recall_magnitude.py",
        "study1_phase4_scan_run.py",
        "study1_phase4_stream_reuse.py",
        "study1_phase4_weekday_profiles.py",
        "study1_phase4_weekday_visibility.py",
        "study1_phase4_weekly_alignment.py",
        "study1_phase5_instrument_comparison.py",
        "study1_protocol_null_rate.py",
        "study1_splice_visibility.py",
        "study1_subpath_origin_defect.py",
        "study1_subpath_signature_exploration.py",
        "study1_test_d_band_reading.py",
        "study1_xor_ablation_subpath_reverification.py",
        "study1_xor_edge.py",
        "study1_xor_verdict.py",
        "study2_sweep_chance_claims.py",  # through event_set_calibration; reads no anchor value
    }
)


def _module_to_path(module: str) -> Path | None:
    """Resolve a ``gcpsig.*`` dotted name to its source file, or ``None``.

    Tries the package layout (``__init__.py`` of the named package)
    first, then the module layout (``<name>.py``). Returns ``None``
    for names that resolve to neither — e.g.
    ``gcpsig.controls.anchor.rho_window_equivalent``, where the leaf
    is a function re-exported by the anchor module.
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


@cache
def _gcpsig_imports_of(path: Path) -> frozenset[str]:
    """Return every ``gcpsig.*`` dotted name imported by ``path``.

    Handles ``import gcpsig.x.y``, ``from gcpsig.x import y``
    (recording both ``gcpsig.x`` and the candidate submodule
    ``gcpsig.x.y``), and ``from gcpsig.x.y import Z`` (recording
    ``gcpsig.x.y`` and the candidate submodule ``gcpsig.x.y.Z``).
    Cached because the quarantine walk re-visits shared modules from
    hundreds of BFS roots.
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
    return frozenset(found)


@cache
def _scripts_imported_by(path: Path) -> frozenset[Path]:
    """The scripts a file under ``scripts/`` imports: a plain name that is a sibling ``.py``.

    A script imports another after putting its own directory on ``sys.path``
    (``import study1_phase4_combined_design as cd``), so a top-level name with a sibling file of
    that name is followed, as is a ``scripts.<…>`` dotted name. Over-approximate by design: a
    name that is also a library's is followed too.
    """
    if not path.is_relative_to(_SCRIPTS_DIR):
        return frozenset()
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    found: set[Path] = set()
    for name in names:
        if "." not in name:
            candidate = path.parent / f"{name}.py"
        elif name.startswith("scripts."):
            candidate = (
                _PROJECT_ROOT.joinpath(*name.split(".")[:-1]) / f"{name.rsplit('.', 1)[1]}.py"
            )
        else:
            continue
        if candidate.is_file() and candidate != path:
            found.add(candidate)
    return frozenset(found)


def _reaches_anchor(start: Path) -> tuple[bool, list[str]]:
    """BFS the transitive import graph from ``start``: ``gcpsig.*`` names, and scripts' scripts.

    Returns ``(reached, trail)``: whether ``_ANCHOR_MODULE`` is
    reachable from ``start``'s import closure, and a witnessing trail
    of module names if so. Visited files are deduplicated so the walk
    terminates on cycles. Unlike the blinding boundary there is no
    stop node: nothing but the calibration code may reach the anchors
    (§7.8-D3 as amended 2026-10-30), so the walk expands even into
    ``controls/`` modules it is led to (e.g. the ``_verdict`` payload
    utility) and flags them if *their* closure touches the anchor module.
    *(This said "nothing outside ``controls/``", the rule before
    2026-10-30, until lens 2's C1 the same day.)*
    """
    visited: set[Path] = {start}
    queue: deque[tuple[Path, list[str]]] = deque([(start, [start.name])])
    while queue:
        path, trail = queue.popleft()
        for name in _gcpsig_imports_of(path):
            if name == _ANCHOR_MODULE:
                return True, [*trail, name]
            target = _module_to_path(name)
            if target is None or target in visited:
                continue
            visited.add(target)
            queue.append((target, [*trail, name]))
        for script in _scripts_imported_by(path):
            if script not in visited:
                visited.add(script)
                queue.append((script, [*trail, script.name]))
    return False, []


@pytest.mark.quarantine
class TestAnchorQuarantine:
    """Structural enforcement of pre-reg §7.8-D3 — see module docstring."""

    def test_inference_path_modules_do_not_reach_anchor(self) -> None:
        assert all(p.is_file() for p in _MAIN_SET_MODULES_IN_CONTROLS)
        candidates = sorted(
            p for p in _GCPSIG_DIR.rglob("*.py") if not p.is_relative_to(_CONTROLS_DIR)
        ) + list(_MAIN_SET_MODULES_IN_CONTROLS)
        assert candidates, (
            f"sanity: expected at least one .py under {_GCPSIG_DIR} outside "
            f"{_CONTROLS_DIR}; found none — has the package layout changed?"
        )
        for path in candidates:
            reached, trail = _reaches_anchor(path)
            assert not reached, (
                f"{path.relative_to(_PROJECT_ROOT)} reaches {_ANCHOR_MODULE} "
                f"via import chain: {' -> '.join(trail)}. The GCP-literature "
                f"anchors parameterise calibration only and may influence the "
                f"analysis solely through configs/registered.yaml — see "
                f"docs/pre_registration.md §7.8-D3."
            )

    def test_only_listed_calibration_scripts_reach_anchor(self) -> None:
        scripts = sorted(_SCRIPTS_DIR.rglob("*.py"))
        assert scripts
        reaching = set()
        for path in scripts:
            reached, trail = _reaches_anchor(path)
            name = path.relative_to(_SCRIPTS_DIR).as_posix()
            if reached:
                reaching.add(name)
            assert not reached or name in _CALIBRATION_SCRIPTS, (
                f"scripts/{name} reaches {_ANCHOR_MODULE} via {' -> '.join(trail)} and is not a "
                f"listed calibration script; §7.8-D3 quarantines it as real-data code."
            )
        assert reaching == _CALIBRATION_SCRIPTS, sorted(_CALIBRATION_SCRIPTS - reaching)

    def test_anchor_is_used_inside_controls(self) -> None:
        importers = [
            path
            for path in sorted(_CONTROLS_DIR.rglob("*.py"))
            if _ANCHOR_MODULE in _gcpsig_imports_of(path)
        ]
        assert importers, (
            f"no module under {_CONTROLS_DIR} imports {_ANCHOR_MODULE}; the "
            f"quarantine above is guarding dead code. If the anchors moved, "
            f"update _ANCHOR_MODULE in this file (deliberately — it is a "
            f"sentinel, kept out of the package so a rename requires a "
            f"code-reviewed edit here)."
        )

    def test_anchor_module_actually_exists(self) -> None:
        target = _module_to_path(_ANCHOR_MODULE)
        assert target is not None and target.is_file(), (
            f"{_ANCHOR_MODULE} does not resolve to a source file under "
            f"{_SRC_DIR}; the quarantine tests above are guarding nothing. "
            f"Update _ANCHOR_MODULE in this file to match the anchors' new "
            f"location."
        )

    def test_the_anchors_are_defined_in_the_quarantined_module(self) -> None:
        """The quarantine guards a module, so the anchors must be defined there, not merely exist.

        Moving ``GCP_ANCHOR_Z0`` to, say, ``gcpsig.config`` would leave the module and its
        positive control in place, and the walk above would keep passing while the constant
        reached the inference path unguarded. Each anchor named in §7.8-D3 is pinned to the module
        that defines it (§7.8 reconciliation, 2026-10-07).
        """
        from gcpsig.controls.anchor import (
            GCP_ANCHOR_XI0,
            GCP_ANCHOR_Z0,
            bracket_grid,
            rho_window_equivalent,
        )

        for function in (bracket_grid, rho_window_equivalent):
            assert function.__module__ == _ANCHOR_MODULE
        tree = ast.parse((_module_to_path(_ANCHOR_MODULE) or Path()).read_text(encoding="utf-8"))
        assigned = {
            node.target.id
            for node in tree.body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        assert {"GCP_ANCHOR_Z0", "GCP_ANCHOR_XI0"} <= assigned
        assert (GCP_ANCHOR_Z0, GCP_ANCHOR_XI0) == (0.334, 4.26e-5)  # §6.8.7's values
