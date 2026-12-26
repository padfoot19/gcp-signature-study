"""Structural quarantine test for ``gcpsig.controls.anchor``.

Per ``docs/pre_registration.md`` §7.8-D3 — the GCP-literature-derived
effect-size anchors (``GCP_ANCHOR_Z0``, ``GCP_ANCHOR_XI0``,
``rho_window_equivalent``, ``bracket_grid``) parameterise *calibration
only*: they size synthetic injections and power gates, and they may
influence the real-data analysis only through the calibration outputs
frozen in ``configs/registered.yaml`` at lock-in. No inference-path
module may consume them directly. This file enforces the structural
half of that claim with the method of the §3.2 blinding boundary
(``tests/anomaly/test_blinding_boundary.py``), a walk of the static import
graph. Its structure differs: that test denies one package's modules a stop
node's labels, while this one allows only the calibration code to reach the
anchor, from roots found across the project, with no stop node, and reads job
files and notebooks by pattern. *(This said "mirroring" until 2026-11-05: the
``controls/`` round, chunk 1, lens 8, L3a.)*

The assertions:

1. ``test_inference_path_modules_do_not_reach_anchor`` — for every code
   file in the project outside the calibration code, the tests and
   ``scripts/`` (assertion 4's): every ``.py`` under ``src/gcpsig/``
   *outside* ``src/gcpsig/controls/``, the modules inside it that run
   on the main set (:data:`_MAIN_SET_MODULES_IN_CONTROLS`; three since 2026-11-28, when the §6.6
   run's chunked driver joined, and the code it reuses was moved off the anchor; four since
   2026-12-05, when §8's Phase-4 arms joined; six since 2026-12-06, when §7.8-D2's era check and
   its freeze joined, and the check's verdict was moved
   out of ``era_uniformity``, which reaches the anchor through §9.4's harness; nine since
   2026-12-26, when the two that call Phase 4's steps on many processes joined, and the one that
   leaves out §4.1's two days), ``notebooks/``,
   and any directory added later (:func:`_quarantined_roots`), walk the transitive
   import graph and assert ``gcpsig.controls.anchor`` is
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
   code file under ``scripts/`` (``.py``, job file or notebook) is walked the same way, and only the
   calibration and measurement scripts in :data:`_CALIBRATION_SCRIPTS`
   may reach the anchor. A script not on the list is quarantined, so a
   real-data driver is by default; the list is exact, each entry
   existing and reaching the anchor. The second study's scripts are walked
   by a private test file with their own list since 2026-12-06 (the
   repository split, step 1), and left out here by :data:`_STUDY2_SCRIPT`.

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
``study1_phase4_combined_design.py``.)* Job files (``.pbs``, ``.sh``) are walked by
their inline Python, and every import form a script uses to reach another
is resolved: a plain name against any directory under ``scripts/``, and
``from scripts import x`` *(lens 3, I1, the same day: four calibration
jobs reached the anchor that way, unread)*. A job that runs a script as a
program imports nothing and is not followed. The roots are found by walking
the project, not named: a file anywhere outside the tests, the data and
results trees and hidden directories is one, and a script import is
followed from every root. *(Until 2026-10-30, lens 4, S1, the roots were
``src/gcpsig/`` and ``scripts/``, and a script import was followed only
from a file under ``scripts/``, so the 20 notebooks under ``notebooks/``,
eight of which import a script by name, were never walked.)*

**Scope of this guard**, as the blinding boundary's: it inspects
the **static** ``import`` graph, so it catches an ordinary
accidental leak — a stray import that reaches the anchor constants. A
``.py`` file is parsed; a job file or notebook is read by two patterns, which
over-read (a name in a comment is followed, and an imported name is taken as a
candidate module) but take every static import form, ``*`` and an unspaced
``import(`` among them *(lens 8, L1)*.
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
Relative imports are not resolved here: ruff's TID252 refuses one under
``src/`` and ``scripts/`` (``pyproject.toml``). *(Until 2026-10-30, lens 5,
R2, the premise was this sentence, "``src/gcpsig`` uses absolute imports
exclusively", which nothing enforced; Study 2's boundary resolves them.)*
"""

from __future__ import annotations

import ast
import os
import re
from collections import deque
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _PROJECT_ROOT / "src"
_GCPSIG_DIR = _SRC_DIR / "gcpsig"
_CONTROLS_DIR = _GCPSIG_DIR / "controls"

_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"

#: The top-level directories the walk does not root at: the tests, and the data and results trees,
#: which hold no code (CLAUDE.md). Hidden directories (``.venv``, ``.git``, caches) are pruned too.
_NOT_WALKED = frozenset({"tests", "data", "results"})

_ANCHOR_MODULE = "gcpsig.controls.anchor"
_GCPSIG_PREFIX = "gcpsig."

#: The modules inside ``controls/`` that run on the main set, quarantined as every module outside
#: the subtree is (§7.8-D3 as amended 2026-10-30).
_MAIN_SET_MODULES_IN_CONTROLS = (
    _CONTROLS_DIR / "runners" / "phase4_anomaly_scan.py",  # Phase 4's main-set run
    _CONTROLS_DIR / "phase4_run.py",  # its chunked driver and the verdict's post-lock reading
    _CONTROLS_DIR / "phase4_arms.py",  # §8's out-of-bound and error-list arms of that run
    _CONTROLS_DIR / "many_core_archive.py",  # the archives it reads, built on many processes
    _CONTROLS_DIR / "many_core_scan.py",  # its fit and scan, on many processes
    _CONTROLS_DIR / "days_left_out.py",  # §4.1's two days, left out of the archives' building
    _CONTROLS_DIR / "genuineness.py",  # §6.8.6's gate, read on the main-set rejection
    # §7.8-D2's era check on the main set: its verdict, and its freeze and replicates (2026-12-06)
    _CONTROLS_DIR / "runners" / "era_check.py",
    _CONTROLS_DIR / "era_freeze.py",
)

#: The second study's scripts, by their path under ``scripts/``: walked, and listed, by a private
#: test file since 2026-12-06 (the repository split, step 1), with the rule the split's manifest
#: uses for them. The public repository holds none.
_STUDY2_SCRIPT = re.compile(r"(?i)study2|gdelt")

#: The calibration and measurement scripts allowed to reach the anchor (§7.8-D3 as amended
#: 2026-10-30), by path under ``scripts/``. Adding one is a reviewed edit here; a script that stops
#: reaching the anchor comes off. Study 1's and the shared ones; see :data:`_STUDY2_SCRIPT`.
_CALIBRATION_SCRIPTS = frozenset(
    {
        "study1_battery_calibration.py",  # through the engine's level permutation test (§9.4)
        # §9.4's lock-in battery: through both calibration harnesses it runs; it reads no archive
        # file (amendment 2026-11-30, second entry; 2026-12-04).
        "study1_battery_lockin.py",
        # The n ≥ 8 floor's re-measurement under the constant tie correction (2026-12-09): §9's
        # null windows at ρ = 0 through event_set_calibration, and its wilson_ci; it reads no
        # anchor value and no archive file.
        "study1_bootstrap_floor.py",
        "study1_burst_power.py",
        # §10's Test B trigger: §7.6's directional cells at lock-in, the verification's pushes,
        # whose GCP-scale sizes are multiples of Z0; it reads no archive file.
        "study1_directional_cells_trigger.py",
        # §9.5's sizing reach probe, the one step of §9.5's driver kept after its retirement
        # (amendment 2026-12-08, seventh entry): through study1_battery_lockin and
        # study1_battery_calibration, for §9.4's thinning draw and its lock-in seed; on synthetic
        # archives, it reads no archive file.
        "study1_e_calibration.py",
        # The era check's two engine changes, before against after (2026-12-06; docs/
        # optimization_ledger.md rows 25 and 26): through e_calibration's synthetic archives; it
        # reads no archive file. Its part C (2026-12-07, §9.5's sizing on the sum engine, Q12)
        # also imports study1_e_calibration, so reaches the anchor through §9.4's thinning seed as
        # that driver does; it reads the driver's plan (the registry snapshot's event times and the
        # egg-host snapshot) and §9.5's synthetic archives, and no archive file.
        "study1_era_engine_bench.py",
        "study1_era_uniformity_validation.py",
        "study1_event_set_calibration.py",
        # §9.2's period floors at lock (amendment 2026-11-30): the spread is a multiple of
        # rho_w(N, S_e) and the push of Z0, on synthetic sets; it reads no archive file.
        "study1_period_floors.py",
        "study1_gate_share.py",  # through study1_tree_stress and study1_tree_power, at rho_w(N)
        "study1_gate_third_arms.py",  # through study1_genuineness_sliver and study1_tree_power
        "study1_generator_battery.py",
        "study1_generator_routing.py",  # lock-in reminder 17: synthetic generators at rho_w
        "study1_genuineness_sliver.py",
        "study1_genuineness_validation.py",
        # §6.8.6's period arm at lock (amendment 2026-11-30, third entry): its uniform half is
        # generator (ii) at 2 rho_w(N, S_e), on synthetic sets; it reads no archive file.
        "study1_genuineness_validation_period.py",
        "study1_lag_structure_verification.py",
        # §6.9.9's validation (amendment 2026-12-03): generator (v) at multiples of rho_w(N, 900),
        # on synthetic sets at the battery geometry; it reads no archive file.
        "study1_mask_family_validation.py",
        # The §7.6 / §7.8-C2 follow-up measurement (design notes 2026-12-05, second entry): through
        # the directional verification's pushes, multiples of Z0, on synthetic windows and tiles;
        # it reads no archive file.
        "study1_level_locus_followup.py",
        "study1_level_locus_parity.py",
        "study1_level_locus_persistence_verification.py",
        "study1_level_locus_verification.py",
        "study1_level_share_directional.py",
        # The K step: through registered_writer and the gate, which read the calibration's own
        # verdicts and their anchor grid; it reads no archive file (s1-registered-values).
        "study1_lock_k.py",
        "study1_parity_rule.py",  # Z0, and stage 1's cells: its pushes are multiples of Z0
        "study1_parity_tree.py",  # Z0, and stage 2's cells: its pushes are multiples of Z0
        "study1_period_battery_calibration.py",  # through study1_battery_calibration and phase4_scan_run; reads no anchor value
        # §6.8.7's period reading at lock (amendment 2026-11-30, third entry): generator (ii) at
        # xi_0, rho* and rho_w(N), on synthetic sets; it reads no archive file.
        "study1_period_reading.py",
        "study1_period_rule.py",  # rho_window_equivalent and xi_0: its injections are multiples of them
        "study1_period_tree.py",  # rho_window_equivalent: stage 2 injects its multiples, as stage 1 does
        "study1_period_tree_pointers.py",  # Z0 and rho_window_equivalent: its windows are drawn at them
        # Amendment 2026-12-10 ([G-2])'s check: the in-memory harnesses' replicates in both forms
        # of the §5.1 feature, through the drivers listed here, at bracket_grid's points and the
        # drivers' anchor-derived magnitudes; synthetic draws only, it reads no archive file.
        "study1_polynomial_feature_check.py",
        "study1_phase4_build_conformance.py",
        # Phase 5's period reading against period-wide generator (v), a design measurement
        # (2026-12-04): its magnitudes are multiples of rho_w(N, S_e); it reads no archive file.
        "study1_phase5_period_v.py",
        "study1_phase4_combined_design.py",
        "study1_phase4_combined_power.py",  # through study1_phase4_combined_design (lens 2, C1)
        "study1_phase4_control_run.py",
        "study1_phase4_control_sizing.py",
        "study1_phase4_maxt.py",
        "study1_phase4_partial_windows.py",  # wilson_ci from event_set_calibration; reads no anchor value
        "study1_phase4_recall_magnitude.py",
        "study1_phase4_scan_run.py",
        "study1_phase4_stream_reuse.py",
        "study1_phase4_weekday_profiles.py",
        "study1_phase4_weekday_visibility.py",
        "study1_phase4_weekly_alignment.py",
        "study1_phase5_instrument_comparison.py",
        "study1_null_streams_size.py",  # through phase4_scan_run; a synthetic null, reads no anchor value
        # The joint Outcome-1 run's sizing probe (2026-12-07, docs/drafts/
        # outcome1_joint_reach_design.md): its plants are multiples of rho_w(N, 900) and
        # rho_w(N, S_e), on a synthetic archive and the pinned calendar; it reads no archive file.
        "study1_outcome1_joint_probe.py",
        # The joint Outcome-1 run itself (2026-12-07): the probe's plants and the parity tree's
        # set, on a synthetic archive and the pinned calendar; it reads no archive file.
        "study1_outcome1_joint.py",
        # The diagnosis of that run's null-cell period excess, tier B (2026-12-11,
        # docs/drafts/outcome1_null_period_diagnosis.md): `_c_weights` and `wilson_ci` from
        # event_set_calibration, on the joint run's synthetic archives and fresh ones from the
        # same generator; it reads no anchor value and no archive file.
        "study1_outcome1_null_diag.py",
        # Its tier A, the signature-free simulation (the same note): `wilson_ci` only, on a
        # Gaussian model of null tile features; it reads no anchor value and no archive file.
        "study1_outcome1_null_sim.py",
        # GCP's netvar on the joint run's archives (2026-12-12): through the joint run's plants,
        # multiples of rho_w; synthetic, it reads no archive file.
        "study1_outcome1_template.py",
        # Outcome 1 at xi0 on the joint run's archives, read-once in the period reading
        # (2026-12-12, the joint design note's Part 10): the joint run's field plant, xi0 at every
        # registered second, and GCP_ANCHOR_XI0 for its X2 check; synthetic, it reads no archive
        # file.
        "study1_outcome1_xi0.py",
        "study1_shuffled_event_study.py",  # through phase4_scan_run; a synthetic null, reads no anchor value
        "study1_population_power_diagnosis.py",  # through phase4_scan_run; synthetic, reads no anchor value
        "study1_shuffled_event_mechanism.py",  # through phase4_scan_run; synthetic, reads no anchor value
        "study1_phase5_coverage.py",  # rho_window_equivalent: its effect cells are multiples of rho_w
        "study1_protocol_null_rate.py",
        "study1_replication_power.py",  # rho_window_equivalent: its injections are multiples of rho_w
        "study1_robustness_grid.py",  # through study1_tree_power, whose cells it draws
        "study1_shadow_weeks.py",  # through phase4_control_run's calendar loader; reads no anchor value
        "study1_share_tolerance.py",  # through event_set_calibration; a synthetic null, reads no anchor value
        "study1_splice_visibility.py",
        "study1_subpath_origin_defect.py",
        "study1_subpath_signature_exploration.py",
        "study1_test_b_fwer.py",  # rho_window_equivalent: its synthetic generators sit at rho_w
        "study1_test_c_interval.py",  # through event_set_calibration; reads no anchor value
        "study1_test_d_band_reading.py",
        "study1_test_d_rule.py",  # rho_window_equivalent, and study1_tree_power's cells at rho_w
        "study1_test_d_small.py",  # through study1_test_d_rule and study1_tree_power, at rho_w
        "study1_tree_power.py",  # rho_window_equivalent: its injections are multiples of rho_w
        "study1_tree_stress.py",  # through study1_test_d_rule and study1_tree_power, at rho_w(N)
        "study1_xor_ablation_subpath_reverification.py",
        "study1_xor_edge.py",
        "study1_xor_verdict.py",
        # Job files, by their inline Python (lens 3, I1):
        # Study 1's compute cut, before against after (2026-12-10; docs/optimization_ledger.md rows
        # 28-30): its per-call timing reads period_floors' tile features on synthetic trials, and
        # it runs §6.8.6's period arm and §9.4's period battery, both listed above, on synthetic
        # draws; it reads no anchor value and no archive file.
        "hpc/bench/study1_compute_cut_ab_vanda.pbs",
        "hpc/calibration/study1_lag_structure_verification.pbs",
        "hpc/calibration/study1_level_locus_persistence_verification.pbs",
        "hpc/calibration/study1_level_locus_verification.pbs",
        "hpc/calibration/study1_phase4_maxt_m2.pbs",  # imports study1_phase4_combined_design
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


#: Job files whose inline Python (``python -c "…"``, heredocs) is walked too:
#: Atlas runs are launched as PBS jobs (§7.8-D3 as amended 2026-10-30; lens 3, I1).
_JOB_SUFFIXES = (".pbs", ".sh")
#: Files read by pattern rather than parsed: job files, and Jupyter notebooks, whose code cells are
#: strings in JSON (lens 4, S1). No ``.ipynb`` is in the tree today (the notebooks are ``.py``), so
#: the notebook branch is shown working only on the scratch fixture of
#: ``test_the_roots_are_every_code_file_outside_the_tests_and_data`` (testing_instructions §2.8).
_TEXT_SUFFIXES = (*_JOB_SUFFIXES, ".ipynb")
_CODE_SUFFIXES = (".py", *_TEXT_SUFFIXES)
#: ``import *`` and ``import(…)`` with no space are static imports too; until 2026-11-05 neither
#: matched, and the module was dropped with the names (the ``controls/`` round, chunk 1, lens 8, L1).
_FROM_IMPORT = re.compile(r"\bfrom\s+([A-Za-z_][\w.]*)\s+import\s*(\([^)]*\)|\*|(?<=\s)[\w ,]+)")
_PLAIN_IMPORT = re.compile(r"(?<![\w.])import\s+([A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*)")


@cache
def _imported_names(path: Path) -> frozenset[str]:
    """Every dotted name ``path`` imports, a ``from`` import adding ``module.name`` too.

    A ``.py`` file is parsed; a job file or a notebook is read with two patterns, since its Python
    is not a module an AST can parse (``python -c "…== $N…"``, or a JSON string). The patterns
    over-approximate: a name in a comment is followed too.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    found: set[str] = set()
    if path.suffix in _TEXT_SUFFIXES:
        for module, names in _FROM_IMPORT.findall(text):
            found.add(module)
            for alias in names.strip("()").split(","):
                if alias.split():
                    found.add(f"{module}.{alias.split()[0]}")
        for group in _PLAIN_IMPORT.findall(text):
            found.update(name.strip() for name in group.split(","))
        return frozenset(found)
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
            # ``from foo import bar`` may pull in submodule ``foo.bar``. Both candidates are
            # added, and resolution filters out the ones that are names rather than files.
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return frozenset(found)


def _gcpsig_imports_of(path: Path) -> frozenset[str]:
    """Return every ``gcpsig.*`` dotted name imported by ``path``.

    Handles ``import gcpsig.x.y``, ``from gcpsig.x import y``
    (recording both ``gcpsig.x`` and the candidate submodule
    ``gcpsig.x.y``), and ``from gcpsig.x.y import Z`` (recording
    ``gcpsig.x.y`` and the candidate submodule ``gcpsig.x.y.Z``).
    Cached (through :func:`_imported_names`) because the quarantine walk
    re-visits shared modules from hundreds of BFS roots. ``src.gcpsig.…`` imports the same
    modules from the project root and is read as ``gcpsig.…`` *(lens 8, L2)*.
    """
    names = (name.removeprefix("src.") for name in _imported_names(path))
    return frozenset(name for name in names if name == "gcpsig" or name.startswith(_GCPSIG_PREFIX))


@cache
def _scripts_by_stem() -> dict[str, tuple[Path, ...]]:
    """Every ``.py`` under ``scripts/``, by module name."""
    stems: dict[str, list[Path]] = {}
    for path in sorted(_SCRIPTS_DIR.rglob("*.py")):
        stems.setdefault(path.stem, []).append(path)
    return {stem: tuple(paths) for stem, paths in stems.items()}


def _code_files() -> list[Path]:
    """Every ``.py``, job file and notebook in the project, outside :data:`_NOT_WALKED` and hidden
    directories: the walk's roots, found rather than named, so a directory added later is walked.
    """
    found: list[Path] = []
    for directory, subdirectories, names in os.walk(_PROJECT_ROOT):
        here = Path(directory)
        subdirectories[:] = [
            d
            for d in subdirectories
            if not d.startswith(".")
            and d != "__pycache__"
            and not (here == _PROJECT_ROOT and d in _NOT_WALKED)
        ]
        found.extend(here / name for name in names if Path(name).suffix in _CODE_SUFFIXES)
    return sorted(found)


def _quarantined_roots() -> list[Path]:
    """The roots that may not reach the anchor at all: every code file but the calibration code
    and ``scripts/`` (whose listed scripts may), and the main-set modules inside ``controls/``.
    """
    return [
        p
        for p in _code_files()
        if not p.is_relative_to(_CONTROLS_DIR) and not p.is_relative_to(_SCRIPTS_DIR)
    ] + list(_MAIN_SET_MODULES_IN_CONTROLS)


@cache
def _local_imports_of(path: Path) -> frozenset[Path]:
    """The scripts, and other repository files, that ``path`` imports by module name.

    A script imports another by module name after putting a directory under ``scripts/`` on
    ``sys.path`` (``import study1_phase4_combined_design as cd``), and a notebook does the same,
    so a plain name is followed to its sibling file of that name, or, if it has none, to every
    file of that name anywhere under ``scripts/``, whichever directory the importer put on the
    path; a dotted name whose head is a top-level directory of the project, ``scripts.<…>``
    (including ``from scripts import x``), ``tests.<…>`` or ``notebooks.<…>``, to its file. Over-
    approximate by design: a name that is also a library's is followed too. *(Until 2026-10-30,
    lens 3, I1, only the sibling and ``import scripts.<…>`` were followed, and until lens 4, S1,
    the same day, only from a file under ``scripts/``. Until 2026-11-05, lens 8, L2, only
    ``scripts.<…>`` of the dotted names: a root importing a test helper that imports the anchor,
    as one of the second study's scripts imports a test ``conftest``, was not followed.)*
    """
    found: set[Path] = set()
    for name in _imported_names(path):
        if "." not in name:
            sibling = path.parent / f"{name}.py"
            candidates: tuple[Path, ...] = (
                (sibling,) if sibling.is_file() else _scripts_by_stem().get(name, ())
            )
        elif name.split(".")[0] != "src" and (_PROJECT_ROOT / name.split(".")[0]).is_dir():
            base = _PROJECT_ROOT.joinpath(*name.split("."))
            candidates = (base.with_suffix(".py"), base / "__init__.py")
        else:
            continue
        found.update(c for c in candidates if c.is_file() and c != path)
    return frozenset(found)


def _reaches_anchor(start: Path) -> tuple[bool, list[str]]:
    """BFS the transitive import graph from ``start``: ``gcpsig.*`` names, and imported project files.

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
        for script in _local_imports_of(path):
            if script not in visited:
                visited.add(script)
                queue.append((script, [*trail, script.name]))
    return False, []


@pytest.fixture
def scratch_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A scratch project root that the walk's functions read in place of the repository."""
    monkeypatch.setattr(f"{__name__}._PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(f"{__name__}._SCRIPTS_DIR", tmp_path / "scripts")
    caches = (_imported_names, _scripts_by_stem, _local_imports_of)
    for cached in caches:
        cached.cache_clear()
    yield tmp_path
    for cached in caches:
        cached.cache_clear()


@pytest.mark.quarantine
class TestAnchorQuarantine:
    """Structural enforcement of pre-reg §7.8-D3 — see module docstring."""

    def test_inference_path_modules_do_not_reach_anchor(self) -> None:
        assert all(p.is_file() for p in _MAIN_SET_MODULES_IN_CONTROLS)
        candidates = _quarantined_roots()
        assert any(p.is_relative_to(_GCPSIG_DIR) for p in candidates), (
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
        scripts = [
            p
            for p in _code_files()
            if p.is_relative_to(_SCRIPTS_DIR)
            and not _STUDY2_SCRIPT.search(p.relative_to(_SCRIPTS_DIR).as_posix())
        ]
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

    def test_the_walk_resolves_every_import_form_a_script_uses(self, scratch_root: Path) -> None:
        """Each way a file under ``scripts/`` reaches another, on a scratch tree (lens 3, I1).

        ``cal.py`` imports the anchor. A sibling, ``from scripts import cal``, a plain name from
        a subdirectory whose script put ``scripts/`` on ``sys.path``, a PBS job's ``python -c``,
        a shell heredoc and a parenthesised ``from scripts import (…)`` in one each reach it
        through the walk's own functions; a job importing only the standard library does not.
        So do a job's ``import *`` and unspaced ``import(…)`` of the anchor (lens 8, L1), a test
        helper that imports the anchor, and ``src.gcpsig.…`` (lens 8, L2).
        """
        scripts = scratch_root / "scripts"
        (scripts / "hpc").mkdir(parents=True)
        files = {
            "cal.py": "from gcpsig.controls.anchor import bracket_grid\n",
            "sibling.py": "import cal\n",
            "from_package.py": "from scripts import cal\n",
            "hpc/subdir.py": "import sys\nsys.path.insert(0, 'scripts')\nimport cal\n",
            "hpc/job.pbs": '"$PY" -c "import gcpsig; from gcpsig.controls.anchor import GCP_ANCHOR_Z0"\n',
            "hpc/heredoc.sh": "python - <<EOF\nimport sys\nimport cal\nEOF\n",
            "hpc/parenthesised.sh": "python - <<EOF\nfrom scripts import (\n    cal,\n)\nEOF\n",
            "hpc/clean.pbs": '# no import here\n"$PY" -c "import json, sys"\n',
            "hpc/star.sh": "python - <<EOF\nfrom gcpsig.controls.anchor import *\nEOF\n",
            "hpc/unspaced.pbs": '"$PY" -c "from gcpsig.controls.anchor import(GCP_ANCHOR_Z0)"\n',
            "via_tests.py": "from tests.helpers.cal_helper import make_grid\n",
            "via_src.py": "from src.gcpsig.controls.anchor import GCP_ANCHOR_Z0\n",
        }
        (scratch_root / "tests" / "helpers").mkdir(parents=True)
        (scratch_root / "tests" / "helpers" / "cal_helper.py").write_text(
            "from gcpsig.controls.anchor import bracket_grid as make_grid\n"
        )
        for name, text in files.items():
            (scripts / name).write_text(text)
        reached = {name: _reaches_anchor(scripts / name)[0] for name in files}
        assert reached == {name: name != "hpc/clean.pbs" for name in files}

    def test_the_roots_are_every_code_file_outside_the_tests_and_data(
        self, scratch_root: Path
    ) -> None:
        """The roots are found, and a script import is followed from any of them (lens 4, S1).

        A notebook that puts ``scripts/`` on ``sys.path`` and imports a calibration script, the
        same in a Jupyter notebook's JSON, and a file in a directory nobody named each reach the
        anchor through ``cal.py``. Files under the top-level ``tests/``, ``data/`` and
        ``results/`` and under a hidden directory are not roots; a nested ``data/`` is walked.
        """
        cell = '{"cells": [{"source": ["import sys\\n", "sys.path.insert(0, \'scripts\')\\n", "import cal\\n"]}]}'
        roots = {
            "scripts/cal.py": "from gcpsig.controls.anchor import bracket_grid\n",
            "notebooks/nb.py": "import sys\nsys.path.insert(0, 'scripts')\nimport cal\n",
            "notebooks/nb.ipynb": cell,
            "analysis/new.py": "from scripts import cal\n",
            "notebooks/data/helper.py": "import cal\n",  # pruned at the top level only
        }
        not_roots = ("tests/t.py", "data/d.py", "results/r.py", ".venv/v.py", "scripts/.wip/w.py")
        for name in (*roots, *not_roots):
            (scratch_root / name).parent.mkdir(parents=True, exist_ok=True)
            (scratch_root / name).write_text(roots.get(name, "import cal\n"))
        assert _code_files() == sorted(scratch_root / name for name in roots)
        assert all(_reaches_anchor(scratch_root / name)[0] for name in roots)
        quarantined = set(_quarantined_roots())
        assert {scratch_root / name for name in roots if not name.startswith("scripts/")} | set(
            _MAIN_SET_MODULES_IN_CONTROLS
        ) == quarantined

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
