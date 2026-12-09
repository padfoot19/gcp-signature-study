r"""``configs/registered.yaml``: the values §9 calibrates and the calibration commit K locks.

K adds two files after the registration commit R: this one and the calibration lock record
(``docs/pre_registration.md``, the Lock-in clause, amendment 2026-11-13, third entry). This module
is the file's schema, its text, its writer and its loader. The values are composed from the
lock-in verdicts by :mod:`gcpsig.controls.runners.registered_writer`, which the lock-in gate also
uses to check a written file against the verdicts, and the K step runs both
(``scripts/study1_lock_k.py``). The analysis reads the file: Phase 3 through
:meth:`gcpsig.supervised.phase3.run.Phase3Config.from_registered`.

**Pre-lock the file is absent, by design** (CLAUDE.md). Until K the drivers' values come from the
pre-registration's provisional figures, written by hand into a file of this form under a scratch
path, which this loader reads like any other.

**Why two modules.** The calibration anchors (``gcpsig.controls.anchor``) may reach the
real-data analysis only through this file (§7.8-D3), and the Phase-3 driver reads it, so the
loader imports nothing that reaches the anchor (``tests/controls/test_anchor_quarantine.py``).
The domain checks that need the anchor's grid are the writer's: the event-set verdict's grid is
the registered one, which the lock-in gate checks before K.

The table: every value §9 calibrates and K locks
-------------------------------------------------
Derived from §9 (every subsection), §10, Appendix A and the Lock-in clause. :data:`REGISTERED_KEYS`
holds the same table, and ``tests/test_registered.py`` finds each row's clause in the real
pre-registration. "The event-set verdict" is the lock-in verdict of control
``§6.8.7+§9.1+§9.2 (event-set)``. "Not built" names the registry entry that owns an absent
producer; the writer refuses while any is missing. Each entry reads: clause; type and domain;
producer; reader.

**§9.1 and §9.2, from the event-set verdict**

- ``c_phi`` — §9.1. A float in {0.25, 0.5, 1.0, 1.5, 2.0, 3.0} (``LOCKED_PHI_C_GRID``).
  ``selection.selected_c``. ``Phase3Config.c_phi``: Tests A–D and the §6.8.6 gate.
- ``effect_threshold`` — §9.2 (c). Finite, > 0. ``threshold.median_mmd``.
  ``Phase3Config.effect_threshold``: §7.1's zones for Tests A and B, §6.8.6's ES floor.
- ``rho_star`` — §9.2 (b). Finite, > 0, inside the power curve's ρ range. ``rho_star_final``.
  Nothing at run time: the floors are measured there.
- ``deliverables.power_curve`` — §9.2 (a). The 11 points of the §6.8.7 grid, ρ ascending, each
  with Test A's power, its Wilson 95% CI holding it, and n ≥ 1. ``final_curve.points``. Reported.
- ``deliverables.power_at_xi0``, ``deliverables.power_at_rho_w`` — §9.2 (d). Each one of the
  curve's points, ξ₀'s below ρ_w's. The final curve's points at ξ₀ and ρ_w. Reported; §6.8.3's
  gate reads the verdict.
- ``deliverables.level_mmds_per_replicate`` — §9.2 (e). At least one row of L* = 5 finite
  floats, each a threshold replicate's per-level MMD² at c = 1, from which both share
  distributions follow (level n scaled by c²ⁿ, c = 1 and c = 0.5).
  ``threshold.level_mmds_per_replicate``. §7.6's lock check reads the verdict.

**The other floors**

- ``floors.test_c_auc`` — §6.3. In [0, 1]. ``testc_floor.median_auc``.
  ``Phase3Config.auc_floor``.
- ``floors.phase5_joint_rbf`` — §6.7. Finite and > 0, or null where ρ*_P5 is undefined (the
  gate's "undefined is not missing"). ``phase5_floor``'s one point's
  ``median_phase5_joint_mmd``. ``Phase5Config.effect_floor`` (s1-fold-2015, unmerged).
- ``floors.period_keep``, ``floors.period_flip``, ``floors.period_test_c_auc``,
  ``floors.period_phase5`` — §9.2's period floors (amendment 2026-11-25). Finite and > 0; the
  Test C one in [0, 1]. The period-floors verdict's ``floors`` (amendment 2026-11-30, first entry),
  at the event-set verdict's selected c and N_cal. ``Phase3Config.period_floor_keep``,
  ``.period_floor_flip``, ``.period_auc_floor``; ``Phase5Config.period_floor``.

**§10's Test B control**

- ``test_b_family_wise`` — §10's Test B row (amendment 2026-11-14, third entry). ``"max_statistic"``
  or ``"bonferroni"``. ``test_b_fallback.fallback_control`` on two readings: the event-set final
  curve at its first point reaching the target, and each of §7.6's directional cells, from their
  lock-in verdict (``§7.6 directional cells (§10 Test B trigger)``, s1-test-b-trigger-cells-lock-in).
  ``Phase3Config.test_b_family_wise``.

**§9.4's battery** (its lock-in verdict, ``scripts/study1_battery_lockin.py``, 2026-12-05)

- ``battery.fallback_adopted`` — §9.4. A bool. **s1-battery-joint-fp-fallback.** No reader built.
- ``battery.joint_false_positive_rate`` — §9.4. In [0, 1], and at most 0.10 unless the fallback
  is adopted. **s1-battery-joint-fp-fallback.** Reported with any attribution.
- ``battery.surviving_tests`` — §9.4's per-test power, §10. Distinct primary tests of §6.9.1–
  §6.9.4 and §6.9.9, in section order. **s1-battery-power-calibration** (§6.9.3's κ:
  s1-battery-event-category). ``alternatives.attribution``'s demoted coordinates, not wired.
- ``battery.minimums`` — §9.4's provisional constants. Five ints, each at least its provisional
  value. **s1-battery-power-calibration.** The battery's module constants, not wired.

**Fixed values, echoed** (from the code, which the loader holds them to)

- ``fixed.B`` — §6.1. 10,000 (``B_PREREG``). ``Phase3Config.B``, ``Phase5Config.B``.
- ``fixed.bootstrap_resamples`` — Appendix A. 10,000 (``BOOTSTRAP_RESAMPLES``). Both configs.
- ``fixed.phase5_null_draws`` — §6.7. 1,000 (``NULL_DRAWS``). ``Phase5Config.null_draws``.
- ``fixed.seed`` — §11. ``RNG_SEED``. Both configs' ``root_seed``, and Test C's seed.
- ``fixed.c_grid`` — §9.1. ``LOCKED_PHI_C_GRID``. ``c_phi``'s domain.

**The day-of-year diagnostic's unit**

- ``day_of_year.fixed_date_unit`` — §6.6's day-of-year diagnostic (amendment 2026-10-21, second
  entry), reported "in the units of the design measurements' fixed-date model". Finite, > 0. The
  code: ``gcpsig.controls.phase4_fields.A_W``, 0.334·√(2/900) per second, the design
  measurements' unit (``scripts/study1_phase4_targeted_power.py``), fixed at 0.334 and not
  §6.8.7's Z₀ (Appendix A, §6.8.5 structured-model sizes; amendment 2026-10-22, second entry).
  Anchor-derived, so it reaches the real-data path only through this file (§7.8-D3;
  ``docs/preregistration_design_notes.md`` 2026-12-05, item 7).
  ``gcpsig.acquisition.phase1_run.day_of_year_diagnostic``, Phase 1's day-of-year step, into
  ``gcpsig.acquisition.day_of_year.new_year_departure``'s ``fixed_date_unit`` (2026-12-06); the
  main-set outcome composer checks the record's unit against this file's.

**§7.8-D2's era check**

- ``era_check.epoch_count`` — §7.8-D2 (amendment 2026-12-08, seventh entry; first added by
  amendment 2026-12-05, second entry, under §9.5). E, the number of roster epochs the main set's
  header rosters are cut into before the merge rule. An int in 1 .. 10, and 10 at K: "E is ten,
  fixed by rule", :data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNT`, a constant of the code and not a
  verdict, as ``day_of_year.fixed_date_unit`` is. §9.5 is retired by that entry. OWED with
  ``s1-era-epoch-count-calibration`` (absent): K's writer still reads §9.5's verdict
  (``scripts/study1_e_calibration.py``'s ``compose``, ``result.selection.selected`` of a real run
  tied to R, through :func:`gcpsig.controls.runners.e_calibration.selected_epoch_count`, refusing
  one that selects no E as undecided), and the build moves it to the constant.
  ``scripts/study1_era_check.py``'s ``cut`` step, through
  :func:`gcpsig.controls.era_freeze.cut_main_set`.

**The calibration's geometry, and R**

- ``geometry.n_cal``, ``geometry.m_events`` — §6.8.7. Ints ≥ 1. The event-set verdict's
  ``config_echo.n_eggs`` and ``.m_events``. §9.2's and §6.1's "if §9 locks another N" clauses;
  ``s1-calibration-exact-m-rerun``.
- ``registration_commit`` — the Lock-in clause. 40 lowercase hexadecimal characters. The K step's
  R. The lock-in gate ties it to the header's R and to the lock record's.

Values the protocol fixes, echoed
---------------------------------
``fixed`` echoes five values Appendix A fixes without calibration, and the loader refuses any
other value. They are the ones a driver's config takes as a field (B, the event bootstrap's
resamples, Phase 5's null draws, the seed), so each config field reads this file and nothing
else, and the c grid, which is ``c_phi``'s domain. ``geometry`` records the egg count and event
count the calibration ran at, read from the event-set verdict. §9.2's period floors are measured
at lock whatever c §9 locks (amendment 2026-12-08, thirty-second entry). §6.1's rates stand at
M = 450, the event count they were drawn at, unless §9 locks another c or an amendment changes
N_cal (amendment 2026-11-29, ninth entry: "another N" is N_cal, which §9 does not select), when
they are measured again at §9.2's geometry as it then stands; a change of M alone does not
(amendment draft [E-1], the owner's decision of 2026-12-10). Until then this read that the floors
and the rates were both re-measured on another c or N_cal. The other fixed values (the
depths, the windows, τ_s) are read by every consumer from the code, fixed at R, and are not echoed:
a copy here would have no reader.

What K does not hold
--------------------
:data:`NOT_REGISTERED` accounts for every Appendix A row tied to §9 that K holds no value for (a
rule the calibration applies, a fixed cut that reads a registered value, a reported figure), so a
row added later must be placed in one table or the other (``tests/test_registered.py``).

The file's form
---------------
::

    schema_version: 1
    registration_commit: '<R>'
    c_phi: 0.5
    effect_threshold: 0.0002587
    rho_star: 0.000411
    floors: {test_c_auc, phase5_joint_rbf, period_keep, period_flip, period_test_c_auc,
             period_phase5}
    test_b_family_wise: 'max_statistic'
    deliverables: {power_curve: [{rho, power, ci, n_replicates}, ...], power_at_xi0: {...},
                   power_at_rho_w: {...}, level_mmds_per_replicate: [[5 floats], ...]}
    battery: {fallback_adopted, joint_false_positive_rate, surviving_tests, minimums: {...}}
    fixed: {B, bootstrap_resamples, phase5_null_draws, seed, c_grid}
    geometry: {n_cal, m_events}
    day_of_year: {fixed_date_unit}
    era_check: {epoch_count}

**YAML hazards.** PyYAML reads an unquoted ``yes``, ``on`` or ``no`` as a bool, ``1e-4`` (no
point) as a string, ``0755`` as an octal integer, and keeps the last of two equal keys. The writer
quotes every string value and writes each float so it reads back as the same float; the loader
refuses a duplicate key, a bool where a number belongs, a string where a number belongs, and any
key it does not know or any key it misses (``paths/signature.py``'s note on ``phi_c: yes``).

References
----------
- ``docs/pre_registration.md`` §9 (every subsection), §10, Appendix A, the Lock-in clause.
- ``docs/amendments.md`` 2026-11-13 (third entry: R and K), 2026-11-14 (third entry: Test B's
  family-wise control at K), 2026-11-25 (the period floors).
- The registry entry ``s1-registered-values``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, cast

import yaml

from gcpsig.alternatives import device_family, population_density, stratified
from gcpsig.alternatives.attribution import MASK_SECTION, SECTIONS
from gcpsig.audit.post_lock_freeze import REGISTERED_REL
from gcpsig.config import RNG_SEED
from gcpsig.eventset.epochs import ERA_EPOCH_COUNT, ERA_EPOCH_COUNTS
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import NULL_DRAWS
from gcpsig.paths.signature import HEADLINE_DEPTH, LOCKED_PHI_C_GRID, require_prereg_c
from gcpsig.supervised.phase3.run import BOOTSTRAP_RESAMPLES
from gcpsig.supervised.test_b import FAMILY_WISE_CONTROLS, FamilyWiseControl

#: The file's schema version; a file declaring another is refused.
REGISTERED_SCHEMA_VERSION: Final[int] = 1

#: Where K puts the file, in this repository.
DEFAULT_REGISTERED_PATH: Final[Path] = Path(__file__).resolve().parents[2] / REGISTERED_REL

#: The §6.8.7 bracket grid's size: nine log-spaced points plus ξ₀ and ρ_w (Appendix A, "§6.8.7
#: bracket grid"). Typed here because the grid itself is the anchor's (§7.8-D3), which the loader
#: may not import; ``tests/test_registered.py`` pins it to ``bracket_grid``'s length.
BRACKET_GRID_POINTS: Final[int] = 11

#: §9.4's joint false-positive target (Appendix A, "Joint false-positive target": "≤ 0.10"). Above
#: it the §7.7 fallback is adopted, so a file recording no fallback above it contradicts §9.4.
JOINT_FP_TARGET: Final[float] = 0.10

#: §9.4's primary battery tests, in section order: §7.7's four and §6.9.9.
PRIMARY_BATTERY_TESTS: Final[tuple[str, ...]] = (*SECTIONS.values(), MASK_SECTION)

#: §9.4's provisional minimums (Appendix A), each the battery's own constant: K may raise one, never
#: lower it ("Any minimum found inadequate is raised").
PROVISIONAL_MINIMUMS: Final[dict[str, int]] = {
    "eggs_per_family_per_event": device_family.MIN_FAMILY_EGGS,
    "events_per_family": stratified.MIN_EVENTS,
    "events_per_egg": population_density.MIN_EVENTS,
    "contributing_eggs": population_density.MIN_EGGS,
    "events_per_category": stratified.MIN_EVENTS,
}

_COMMIT = re.compile(r"[0-9a-f]{40}")


# ---------------------------------------------------------------------------
# The schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PowerPoint:
    """One point of §9.2's set-level power curve: ρ, Test A's power, its 95% Wilson CI, n."""

    rho: float
    power: float
    ci: tuple[float, float]
    n_replicates: int


@dataclass(frozen=True)
class Floors:
    """The §9 effect-size floors other than §9.2's threshold."""

    #: §6.3's Test C AUC floor.
    test_c_auc: float
    #: §6.7's Phase-5 joint-RBF floor; ``None`` where ρ*_P5 is undefined, which the lock-in gate
    #: reads as undefined rather than missing (Outcomes 1 and 4 then demote; 8 did too until
    #: amendment 2026-12-08, seventeenth entry, since a period-carried Phase 5 reads its own floor).
    phase5_joint_rbf: float | None
    #: §9.2's floors for §5.3's period readings (amendment 2026-11-25).
    period_keep: float
    period_flip: float
    period_test_c_auc: float
    period_phase5: float


@dataclass(frozen=True)
class Deliverables:
    """§9.2's deliverables (a), (d) and (e), which it locks here beside (b) ρ* and (c)."""

    #: (a) the final curve, at the selected c, on the §6.8.7 grid.
    power_curve: tuple[PowerPoint, ...]
    #: (d) the curve's points at the bracket's anchors.
    power_at_xi0: PowerPoint
    power_at_rho_w: PowerPoint
    #: (e) each threshold replicate's per-level MMD² at c = 1; the c-scaled share distributions
    #: (c = 1 and c = 0.5) follow from it, level n scaled by c²ⁿ.
    level_mmds_per_replicate: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class BatteryMinimums:
    """§9.4's battery minimums as locked: each provisional value, or the value §9.4 raised it to."""

    eggs_per_family_per_event: int
    events_per_family: int
    events_per_egg: int
    contributing_eggs: int
    events_per_category: int


@dataclass(frozen=True)
class Battery:
    """§9.4's locked outcome: "the adopted scheme, the surviving tests and their calibrated joint FP"."""

    #: Whether the §7.7 Bonferroni fallback (α/4 = 0.0125 a primary test) is adopted.
    fallback_adopted: bool
    joint_false_positive_rate: float
    #: The primary tests not demoted, in section order.
    surviving_tests: tuple[str, ...]
    minimums: BatteryMinimums


@dataclass(frozen=True)
class Fixed:
    """Values Appendix A fixes without calibration, echoed so each config field reads this file."""

    B: int
    bootstrap_resamples: int
    phase5_null_draws: int
    seed: int
    c_grid: tuple[float, ...]


@dataclass(frozen=True)
class Geometry:
    """The calibration's egg count N_cal and event count M, as the event-set verdict ran them."""

    n_cal: int
    m_events: int


@dataclass(frozen=True)
class DayOfYear:
    """The day-of-year diagnostic's unit: A_W, the design measurements' fixed-date unit (§6.6)."""

    fixed_date_unit: float


@dataclass(frozen=True)
class EraCheck:
    """§7.8-D2's era check: E, the roster epochs before the merge rule (ten by rule, 2026-12-08)."""

    epoch_count: int


@dataclass(frozen=True)
class RegisteredValues:
    """``configs/registered.yaml``, loaded and validated."""

    #: The registration commit R the file is tied to.
    registration_commit: str
    c_phi: float
    effect_threshold: float
    rho_star: float
    floors: Floors
    test_b_family_wise: FamilyWiseControl
    deliverables: Deliverables
    battery: Battery
    fixed: Fixed
    geometry: Geometry
    day_of_year: DayOfYear
    era_check: EraCheck


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegisteredKey:
    """One row of the table in this module's docstring."""

    #: The key's dotted path in the file.
    key: str
    #: The section of ``docs/pre_registration.md`` that sets it: ``"§9.1"``, ``"Appendix A"`` or
    #: ``"Lock-in clause"``.
    clause: str
    #: Words of that section, quoted (backticks, asterisks and backslashes dropped, whitespace
    #: collapsed), which the test finds there.
    phrase: str
    #: Its type and allowed values, in words.
    domain: str
    #: The verdict and field it is taken from, or "not built: <registry id>".
    producer: str
    #: The code that reads it.
    reader: str
    #: The Appendix A rows that register it, if any do.
    appendix_a: tuple[str, ...]


_EVENT_SET: Final[str] = "the event-set verdict"
_P3: Final[str] = "gcpsig.supervised.phase3.run.Phase3Config"
_P5: Final[str] = "gcpsig.network.phase5_run.Phase5Config (s1-fold-2015, unmerged)"

#: The table, in the file's order.
REGISTERED_KEYS: Final[tuple[RegisteredKey, ...]] = (
    RegisteredKey(
        "c_phi",
        "§9.1",
        "Select the c that maximises pass-2 power",
        "float in the §9.1 grid",
        f"{_EVENT_SET}: selection.selected_c",
        f"{_P3}.c_phi",
        ("φ-scaling parameter",),
    ),
    RegisteredKey(
        "effect_threshold",
        "§9.2",
        "(c) the threshold — the value consumed by the §7.1 zones",
        "float, finite, > 0",
        f"{_EVENT_SET}: threshold.median_mmd",
        f"{_P3}.effect_threshold (§7.1's zones; §6.8.6's gate floor)",
        ("Effect-size threshold",),
    ),
    RegisteredKey(
        "rho_star",
        "§9.2",
        "Deliverables, locked in configs/registered.yaml at calibration",
        "float, finite, > 0, inside the power curve's rho range",
        f"{_EVENT_SET}: rho_star_final",
        "none at run time",
        (),
    ),
    RegisteredKey(
        "floors.test_c_auc",
        "§6.3",
        "AUC effect floor equal to the AUC achieved at the §9.2 80%-power injection",
        "float in [0, 1]",
        f"{_EVENT_SET}: testc_floor.median_auc",
        f"{_P3}.auc_floor",
        ("Test C zoning p / floor",),
    ),
    RegisteredKey(
        "floors.phase5_joint_rbf",
        "§6.7",
        "the joint-RBF test carries an effect-size floor",
        "float, finite, > 0, or null where rho*_P5 is undefined",
        f"{_EVENT_SET}: phase5_floor.points[0].median_phase5_joint_mmd",
        f"{_P5}.effect_floor",
        ("Phase-5 joint-RBF ES floor",),
    ),
    RegisteredKey(
        "floors.period_keep",
        "§9.2",
        "The sign-keeping half's is read on the claimed per-event total",
        "float, finite, > 0",
        "the period-floors verdict's floors, at the selected c and N_cal",
        f"{_P3}.period_floor_keep",
        ("Period readings' floors",),
    ),
    RegisteredKey(
        "floors.period_flip",
        "§9.2",
        "the sign-flipping half's on a consistent mean shift",
        "float, finite, > 0",
        "the period-floors verdict's floors, at the selected c and N_cal",
        f"{_P3}.period_floor_flip",
        ("Period readings' floors",),
    ),
    RegisteredKey(
        "floors.period_test_c_auc",
        "§9.2",
        "Test C's and Phase 5's period floors at the first point",
        "float in [0, 1]",
        "the period-floors verdict's floors, at the selected c and N_cal",
        f"{_P3}.period_auc_floor",
        ("Period readings' floors",),
    ),
    RegisteredKey(
        "floors.period_phase5",
        "§9.2",
        "Test C's and Phase 5's period floors at the first point",
        "float, finite, > 0",
        "the period-floors verdict's floors, at the selected c and N_cal",
        f"{_P5}.period_floor",
        ("Period readings' floors",),
    ),
    RegisteredKey(
        "test_b_family_wise",
        "§10",
        "If any injection fires, K registers Bonferroni as Test B's family-wise control",
        "'max_statistic' or 'bonferroni'",
        f"gcpsig.controls.runners.test_b_fallback.fallback_control on {_EVENT_SET}'s final curve "
        "and the §7.6 directional cells verdict's cells (§7.6 directional cells (§10 Test B "
        "trigger))",
        f"{_P3}.test_b_family_wise",
        (),
    ),
    RegisteredKey(
        "deliverables.power_curve",
        "§9.2",
        "the set-level power curve over the §6.8.7 log-spaced",
        "11 points, rho ascending, power and its Wilson CI in [0, 1], n >= 1",
        f"{_EVENT_SET}: final_curve.points",
        "none (reported)",
        (),
    ),
    RegisteredKey(
        "deliverables.power_at_xi0",
        "§9.2",
        "with 95% Wilson score CIs",
        "one of the power curve's points",
        f"{_EVENT_SET}: final_curve's point at xi0",
        "none (reported)",
        ("§9.2(d) power CIs",),
    ),
    RegisteredKey(
        "deliverables.power_at_rho_w",
        "§9.2",
        "with 95% Wilson score CIs",
        "one of the power curve's points, after the point at xi0",
        f"{_EVENT_SET}: final_curve's point at rho_w",
        "none (§6.8.3's gate reads the verdict)",
        ("§9.2(d) power CIs",),
    ),
    RegisteredKey(
        "deliverables.level_mmds_per_replicate",
        "§9.2",
        "the §7.6 level-share distributions under the generator-(ii) (correlation) injection",
        "at least one row of L* = 5 finite floats",
        f"{_EVENT_SET}: threshold.level_mmds_per_replicate",
        "none (§7.6's lock check reads the verdict)",
        (),
    ),
    RegisteredKey(
        "battery.fallback_adopted",
        "§9.4",
        "the adopted scheme, the surviving tests and their calibrated joint FP are locked",
        "bool",
        "§9.4 battery (lock-in) result.fallback_adopted",
        "none built",
        ("Bonferroni fallback (battery)",),
    ),
    RegisteredKey(
        "battery.joint_false_positive_rate",
        "§9.4",
        "target ≤ 0.10",
        "float in [0, 1], at most 0.10 unless the fallback is adopted",
        "§9.4 battery (lock-in) result.joint_false_positive_rate",
        "reported with any attribution (§9.4)",
        ("Joint false-positive target",),
    ),
    RegisteredKey(
        "battery.surviving_tests",
        "§9.4",
        "A primary test below 80% power on its injection is demoted to exploratory",
        "distinct primary tests, in section order",
        "§9.4 battery (lock-in) result.surviving_tests",
        "gcpsig.alternatives.attribution (not wired)",
        ("Battery power target",),
    ),
    RegisteredKey(
        "battery.minimums",
        "§9.4",
        "Any minimum found inadequate is raised until the power target is met",
        "five ints, each at least its provisional value",
        "§9.4 battery (lock-in) result.minimums",
        "the battery's module constants (not wired)",
        (
            "Min eggs per family per event",
            "Min events per family",
            "Min events per egg (§6.9.2)",
            "Min eggs for powered verdict",
            "Min events per category",
        ),
    ),
    RegisteredKey(
        "fixed.B",
        "§6.1",
        "Calibrate the null distribution by B = 10,000 permutations",
        "== 10,000",
        "the code: gcpsig.mmd.permutation.B_PREREG",
        f"{_P3}.B, {_P5}.B",
        ("Permutation count",),
    ),
    RegisteredKey(
        "fixed.bootstrap_resamples",
        "Appendix A",
        "10,000 resamples of the event rows against fixed baselines",
        "== 10,000",
        "the code: gcpsig.supervised.phase3.run.BOOTSTRAP_RESAMPLES",
        f"{_P3}.bootstrap_resamples, {_P5}.bootstrap_resamples",
        ("Tests A and B's, and Phase 5's joint-RBF, MMD² event bootstrap",),
    ),
    RegisteredKey(
        "fixed.phase5_null_draws",
        "§6.7",
        "over 1,000 draws of independent N(0, 1) trials",
        "== 1,000",
        "the code: gcpsig.network.phase5.NULL_DRAWS",
        f"{_P5}.null_draws",
        ("Phase-5 summaries' null standardisation",),
    ),
    RegisteredKey(
        "fixed.seed",
        "§11",
        "The reproducibility seed gcpsig.config.RNG_SEED is fixed and committed",
        "== RNG_SEED",
        "the code: gcpsig.config.RNG_SEED",
        f"{_P3}.root_seed and test_c_seed, {_P5}.root_seed",
        ("Reproducibility seed",),
    ),
    RegisteredKey(
        "fixed.c_grid",
        "§9.1",
        "across c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}",
        "== the §9.1 grid",
        "the code: gcpsig.paths.signature.LOCKED_PHI_C_GRID",
        "c_phi's domain",
        ("φ-scaling selection grid",),
    ),
    RegisteredKey(
        "geometry.n_cal",
        "§6.8.7",
        "N_cal active eggs per window",
        "int >= 1",
        f"{_EVENT_SET}: config_echo.n_eggs",
        "§9.2's and §6.1's re-measurement clauses",
        ("Calibration egg count / event count",),
    ),
    RegisteredKey(
        "geometry.m_events",
        "§6.8.7",
        "The synthetic calibration is a main-set replication: M events at the §5.3 window rule",
        "int >= 1",
        f"{_EVENT_SET}: config_echo.m_events",
        "the same; s1-calibration-exact-m-rerun",
        ("Calibration egg count / event count",),
    ),
    RegisteredKey(
        "day_of_year.fixed_date_unit",
        "§6.6",
        "in the units of the design measurements' fixed-date model",
        "float, finite and > 0",
        "the code: gcpsig.controls.phase4_fields.A_W (0.334·√(2/900), not §6.8.7's Z0)",
        "gcpsig.acquisition.phase1_run.day_of_year_diagnostic, into "
        "gcpsig.acquisition.day_of_year.new_year_departure's fixed_date_unit",
        (),
    ),
    RegisteredKey(
        "era_check.epoch_count",
        "§7.8",
        "It is written to configs/registered.yaml at K",
        f"int in {ERA_EPOCH_COUNTS[0]} .. {ERA_EPOCH_COUNTS[-1]}; "
        f"{ERA_EPOCH_COUNT} at K (§7.8-D2's rule)",
        "the code: gcpsig.eventset.epochs.ERA_EPOCH_COUNT (§7.8-D2's rule, not a verdict); OWED: "
        "K's writer still reads §9.5's retired verdict until s1-era-epoch-count-calibration's "
        "build moves it to the constant",
        "scripts/study1_era_check.py's cut step (gcpsig.controls.era_freeze.cut_main_set)",
        ("Era-check epoch count",),
    ),
    RegisteredKey(
        "registration_commit",
        "Lock-in clause",
        "R, the registration commit",
        "40 lowercase hexadecimal characters",
        "the K step: R",
        "the lock-in gate",
        (),
    ),
)

#: The Appendix A rows tied to §9 for which K holds no value, and why. With
#: :attr:`RegisteredKey.appendix_a` they account for every such row.
NOT_REGISTERED: Final[dict[str, str]] = {
    "φ-scaling Type-I gate": "a rule of §9.1's selection; the lock-in gate re-derives it",
    "Derived replicate floors": "rules the lock-in gate audits on each verdict",
    "Genuineness-gate attenuation cut": (
        "fixed at 1/3 (2026-11-19); its ES_full bar is the §9.2 threshold, effect_threshold"
    ),
    "Inter-rater κ floor": (
        "fixed at 0.6; the κ itself is reported, and a §6.9.3 below it after one recode leaves "
        "battery.surviving_tests"
    ),
    "Battery injection sizing": (
        "QUESTION: the sizing rule; whether the sized magnitudes are among §9.4's 'selected values' "
        "is open, and they are not held"
    ),
    "Battery calibration geometry": "the calibration's input, not an output",
    "Battery minimums ladder": (
        "a rule §9.4's calibration applies (amendment 2026-11-30, second entry); what it locks is "
        "battery.minimums, and a test it demotes leaves battery.surviving_tests"
    ),
    "Phase-5 reading in the outcomes": (
        "a reading rule (amendment 2026-12-08, seventeenth entry); the floors it reads are "
        "floors.phase5_joint_rbf and floors.period_phase5"
    ),
}


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------


class _Quoted(str):
    """A string value the writer quotes, whatever it spells."""


class _Flow(list[Any]):
    """A short list of scalars the writer puts on one line."""


class _Dumper(yaml.SafeDumper):  # type: ignore[misc]  # PyYAML ships no stubs here
    """SafeDumper with every string value quoted and short scalar lists on one line."""


def _represent_quoted(dumper: yaml.SafeDumper, data: _Quoted) -> yaml.Node:
    return dumper.represent_scalar("tag:yaml.org,2002:str", str(data), style="'")


def _represent_flow(dumper: yaml.SafeDumper, data: _Flow) -> yaml.Node:
    return dumper.represent_sequence("tag:yaml.org,2002:seq", list(data), flow_style=True)


_Dumper.add_representer(_Quoted, _represent_quoted)
_Dumper.add_representer(_Flow, _represent_flow)


def _point_document(point: PowerPoint) -> dict[str, Any]:
    return {
        "rho": point.rho,
        "power": point.power,
        "ci": [point.ci[0], point.ci[1]],
        "n_replicates": point.n_replicates,
    }


def registered_document(values: RegisteredValues) -> dict[str, Any]:
    """Return the file's content as plain YAML-ready data, keys in the documented order."""
    deliverables = values.deliverables
    battery = values.battery
    return {
        "schema_version": REGISTERED_SCHEMA_VERSION,
        "registration_commit": values.registration_commit,
        "c_phi": values.c_phi,
        "effect_threshold": values.effect_threshold,
        "rho_star": values.rho_star,
        "floors": {
            "test_c_auc": values.floors.test_c_auc,
            "phase5_joint_rbf": values.floors.phase5_joint_rbf,
            "period_keep": values.floors.period_keep,
            "period_flip": values.floors.period_flip,
            "period_test_c_auc": values.floors.period_test_c_auc,
            "period_phase5": values.floors.period_phase5,
        },
        "test_b_family_wise": values.test_b_family_wise,
        "deliverables": {
            "power_curve": [_point_document(p) for p in deliverables.power_curve],
            "power_at_xi0": _point_document(deliverables.power_at_xi0),
            "power_at_rho_w": _point_document(deliverables.power_at_rho_w),
            "level_mmds_per_replicate": [
                list(row) for row in deliverables.level_mmds_per_replicate
            ],
        },
        "battery": {
            "fallback_adopted": battery.fallback_adopted,
            "joint_false_positive_rate": battery.joint_false_positive_rate,
            "surviving_tests": list(battery.surviving_tests),
            "minimums": {name: getattr(battery.minimums, name) for name in PROVISIONAL_MINIMUMS},
        },
        "fixed": {
            "B": values.fixed.B,
            "bootstrap_resamples": values.fixed.bootstrap_resamples,
            "phase5_null_draws": values.fixed.phase5_null_draws,
            "seed": values.fixed.seed,
            "c_grid": list(values.fixed.c_grid),
        },
        "geometry": {"n_cal": values.geometry.n_cal, "m_events": values.geometry.m_events},
        "day_of_year": {"fixed_date_unit": values.day_of_year.fixed_date_unit},
        "era_check": {"epoch_count": values.era_check.epoch_count},
    }


def _styled(value: Any) -> Any:
    """Mark every string value for quoting and every list of scalars for one line."""
    if isinstance(value, str):
        return _Quoted(value)
    if isinstance(value, dict):
        return {key: _styled(item) for key, item in value.items()}
    if isinstance(value, list):
        items = [_styled(item) for item in value]
        if all(not isinstance(item, dict | list) for item in items):
            return _Flow(items)
        return items
    return value


_HEADER: Final[str] = (
    "# configs/registered.yaml: the values the calibration commit K locks (docs/pre_registration.md\n"
    "# §9 and the Lock-in clause), composed from the lock-in verdicts by\n"
    "# gcpsig.controls.runners.registered_writer. A change after K needs an amendment that names it.\n"
)


def registered_text(values: RegisteredValues) -> str:
    """Return the file's text: a header comment, then the keys in the documented order."""
    body = yaml.dump(
        _styled(registered_document(values)),
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )
    return _HEADER + str(body)


def write_registered(values: RegisteredValues, path: Path) -> None:
    """Write ``values`` to ``path``, refusing a file that already exists.

    K adds the file once; after K a change needs an amendment, not a rewrite.

    Raises
    ------
    FileExistsError
        If ``path`` exists.
    """
    with Path(path).open("x", encoding="utf-8") as handle:
        handle.write(registered_text(values))


# ---------------------------------------------------------------------------
# Loading and validation
# ---------------------------------------------------------------------------


class RegisteredValuesError(ValueError):
    """A registered.yaml document that is not one: every problem, by the key it belongs to."""

    def __init__(self, source: str, problems: Sequence[tuple[str, str]]) -> None:
        self.source = source
        #: ``(key, reason)`` pairs; the key is a table key or a structural one
        #: (``"schema_version"``, ``"<document>"``).
        self.problems: tuple[tuple[str, str], ...] = tuple(problems)
        listed = "; ".join(f"{key}: {reason}" for key, reason in self.problems)
        super().__init__(f"{source} is not a valid registered.yaml: {listed}")

    @property
    def keys(self) -> frozenset[str]:
        """The keys that carry a problem."""
        return frozenset(key for key, _ in self.problems)


class _UniqueKeyLoader(yaml.SafeLoader):  # type: ignore[misc]  # PyYAML ships no stubs here
    """SafeLoader that refuses a mapping holding one key twice; PyYAML keeps the last silently."""


def _construct_unique_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"the key {key!r} appears twice", key_node.start_mark
            )
        seen.add(key)
    return cast(dict[Any, Any], loader.construct_mapping(node, deep=True))


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


class _Problems:
    """Collects ``(key, reason)`` problems while a document is read."""

    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []

    def add(self, key: str, reason: str) -> None:
        self.items.append((key, reason))


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _number_problem(
    value: Any, *, low: float | None, high: float | None, positive: bool
) -> str | None:
    if not _is_number(value):
        return f"{value!r} is not a number"
    number = float(value)
    if not math.isfinite(number):
        return f"{value!r} is not finite"
    if positive and not number > 0.0:
        return f"{value!r} is not positive"
    if low is not None and number < low:
        return f"{value!r} is below {low}"
    if high is not None and number > high:
        return f"{value!r} is above {high}"
    return None


def _int_problem(value: Any, *, minimum: int) -> str | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return f"{value!r} is not an integer"
    if value < minimum:
        return f"{value!r} is below {minimum}"
    return None


def _point_problems(value: Any) -> list[str]:
    if not isinstance(value, dict) or set(value) != {"rho", "power", "ci", "n_replicates"}:
        return [f"{value!r} is not a point with exactly rho, power, ci and n_replicates"]
    problems = []
    for name, problem in (
        ("rho", _number_problem(value["rho"], low=None, high=None, positive=True)),
        ("power", _number_problem(value["power"], low=0.0, high=1.0, positive=False)),
        ("n_replicates", _int_problem(value["n_replicates"], minimum=1)),
    ):
        if problem is not None:
            problems.append(f"{name} {problem}")
    ci = value["ci"]
    if not isinstance(ci, list) or len(ci) != 2:
        problems.append(f"ci {ci!r} is not a pair")
    else:
        for bound in ci:
            problem = _number_problem(bound, low=0.0, high=1.0, positive=False)
            if problem is not None:
                problems.append(f"ci bound {problem}")
        if not problems and not float(ci[0]) <= float(value["power"]) <= float(ci[1]):
            problems.append(f"ci {ci!r} does not hold the power {value['power']!r}")
    return problems


def _c_phi_problems(value: Any) -> list[str]:
    # ``require_prereg_c`` takes ``float(c)``, so the quoted string '0.5' would pass it.
    if not _is_number(value):
        return [f"{value!r} is not a number"]
    try:
        require_prereg_c(value, context="registered c_phi")
    except (TypeError, ValueError) as refused:
        return [str(refused)]
    return []


def _one(problem: str | None) -> list[str]:
    return [] if problem is None else [problem]


def _curve_problems(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) != BRACKET_GRID_POINTS:
        return [f"is not a list of the bracket grid's {BRACKET_GRID_POINTS} points"]
    problems = [f"point {i}: {p}" for i, point in enumerate(value) for p in _point_problems(point)]
    if not problems:
        rhos = [float(point["rho"]) for point in value]
        if any(b <= a for a, b in pairwise(rhos)):
            problems.append("its rhos are not strictly ascending")
    return problems


def _rows_problems(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        return ["is not a non-empty list of rows"]
    for i, row in enumerate(value):
        if not isinstance(row, list) or len(row) != HEADLINE_DEPTH:
            return [f"row {i} is not a list of {HEADLINE_DEPTH} levels"]
        for level in row:
            problem = _number_problem(level, low=None, high=None, positive=False)
            if problem is not None:
                return [f"row {i}: {problem}"]
    return []


def _surviving_problems(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
        return [f"{value!r} is not a list of test sections"]
    unknown = sorted(set(value) - set(PRIMARY_BATTERY_TESTS))
    if unknown:
        return [f"{unknown} are not primary battery tests {list(PRIMARY_BATTERY_TESTS)}"]
    ordered = [t for t in PRIMARY_BATTERY_TESTS if t in value]
    if value != ordered:
        return [f"{value!r} is not distinct and in section order {ordered!r}"]
    return []


def _minimums_problems(value: Any) -> list[str]:
    if not isinstance(value, dict) or set(value) != set(PROVISIONAL_MINIMUMS):
        return [f"is not a mapping of exactly {sorted(PROVISIONAL_MINIMUMS)}"]
    return [
        f"{name} {problem}"
        for name, provisional in PROVISIONAL_MINIMUMS.items()
        if (problem := _int_problem(value[name], minimum=provisional)) is not None
    ]


def _equals(expected: Any) -> Callable[[Any], list[str]]:
    def check(value: Any) -> list[str]:
        same = not isinstance(value, bool) and type(value) is type(expected) and value == expected
        return [] if same else [f"{value!r} is not the protocol's {expected!r}"]

    return check


def _c_grid_problems(value: Any) -> list[str]:
    expected = [float(c) for c in LOCKED_PHI_C_GRID]
    if (
        not isinstance(value, list)
        or not all(_is_number(c) for c in value)
        or [float(c) for c in value] != expected
    ):
        return [f"{value!r} is not the §9.1 grid {expected!r}"]
    return []


def _commit_problems(value: Any) -> list[str]:
    if not isinstance(value, str) or not _COMMIT.fullmatch(value):
        return [f"{value!r} is not a full 40-character lowercase commit hash"]
    return []


def _family_wise_problems(value: Any) -> list[str]:
    if not isinstance(value, str) or value not in FAMILY_WISE_CONTROLS:
        return [f"{value!r} is not one of {list(FAMILY_WISE_CONTROLS)}"]
    return []


def _bool_problems(value: Any) -> list[str]:
    return [] if isinstance(value, bool) else [f"{value!r} is not true or false"]


def _phase5_floor_problems(value: Any) -> list[str]:
    if value is None:
        return []
    return _one(_number_problem(value, low=None, high=None, positive=True))


def _positive(value: Any) -> list[str]:
    return _one(_number_problem(value, low=None, high=None, positive=True))


def _auc(value: Any) -> list[str]:
    return _one(_number_problem(value, low=0.0, high=1.0, positive=False))


def _rate(value: Any) -> list[str]:
    return _one(_number_problem(value, low=0.0, high=1.0, positive=False))


def _count(value: Any) -> list[str]:
    return _one(_int_problem(value, minimum=1))


def _epoch_count(value: Any) -> list[str]:
    problem = _int_problem(value, minimum=ERA_EPOCH_COUNTS[0])
    if problem is None and value not in ERA_EPOCH_COUNTS:
        # One line, the § before the subscripts: tests/audit/test_mutation_spans.py reads this
        # module's mutants on a non-ASCII line, after the §, where byte and character columns differ.
        problem = f"{value!r} is not on the era check's grid (§7.8-D2) {ERA_EPOCH_COUNTS[0]} .. {ERA_EPOCH_COUNTS[-1]}"
    return _one(problem)


#: Each key's own check, applied to its value as it stands in the file.
LEAF_CHECKS: Final[dict[str, Callable[[Any], list[str]]]] = {
    "c_phi": _c_phi_problems,
    "effect_threshold": _positive,
    "rho_star": _positive,
    "floors.test_c_auc": _auc,
    "floors.phase5_joint_rbf": _phase5_floor_problems,
    "floors.period_keep": _positive,
    "floors.period_flip": _positive,
    "floors.period_test_c_auc": _auc,
    "floors.period_phase5": _positive,
    "test_b_family_wise": _family_wise_problems,
    "deliverables.power_curve": _curve_problems,
    "deliverables.power_at_xi0": _point_problems,
    "deliverables.power_at_rho_w": _point_problems,
    "deliverables.level_mmds_per_replicate": _rows_problems,
    "battery.fallback_adopted": _bool_problems,
    "battery.joint_false_positive_rate": _rate,
    "battery.surviving_tests": _surviving_problems,
    "battery.minimums": _minimums_problems,
    "fixed.B": _equals(int(B_PREREG)),
    "fixed.bootstrap_resamples": _equals(int(BOOTSTRAP_RESAMPLES)),
    "fixed.phase5_null_draws": _equals(int(NULL_DRAWS)),
    "fixed.seed": _equals(int(RNG_SEED)),
    "fixed.c_grid": _c_grid_problems,
    "geometry.n_cal": _count,
    "geometry.m_events": _count,
    "day_of_year.fixed_date_unit": _positive,
    "era_check.epoch_count": _epoch_count,
    "registration_commit": _commit_problems,
}

#: The groups the file nests keys under, and each group's keys.
_GROUPS: Final[dict[str, tuple[str, ...]]] = {
    group: tuple(k.key.split(".", 1)[1] for k in REGISTERED_KEYS if k.key.startswith(f"{group}."))
    for group in (
        "floors",
        "deliverables",
        "battery",
        "fixed",
        "geometry",
        "day_of_year",
        "era_check",
    )
}

#: The file's top-level keys, in order.
TOP_LEVEL_KEYS: Final[tuple[str, ...]] = (
    "schema_version",
    *dict.fromkeys(k.key.split(".", 1)[0] for k in REGISTERED_KEYS),
)


def value_at(document: Mapping[str, Any], key: str) -> Any:
    """Return the value at a table key's dotted path in a document.

    Raises
    ------
    KeyError
        If the path is not in the document.
    """
    head, _, rest = key.partition(".")
    value = document[head]
    return value_at(value, rest) if rest else value


def leaf_problems(key: str, value: Any) -> list[str]:
    """Return what is wrong with ``value`` as the file's value at ``key``; ``[]`` if nothing."""
    return LEAF_CHECKS[key](value)


def _cross_problems(document: Mapping[str, Any], problems: _Problems) -> None:
    """Add the problems that read two keys: ρ* in the curve's range, (d) among (a), §9.4's target."""
    curve = value_at(document, "deliverables.power_curve")
    rhos = [float(point["rho"]) for point in curve]
    rho_star = float(document["rho_star"])
    if not rhos[0] <= rho_star <= rhos[-1]:
        problems.add("rho_star", f"{rho_star!r} lies outside the curve's [{rhos[0]}, {rhos[-1]}]")
    found: dict[str, int] = {}
    for name in ("power_at_xi0", "power_at_rho_w"):
        point = value_at(document, f"deliverables.{name}")
        index = next((i for i, p in enumerate(curve) if p == point), None)
        if index is None:
            problems.add(f"deliverables.{name}", "is not one of the power curve's points")
        else:
            found[name] = index
    if len(found) == 2 and not found["power_at_xi0"] < found["power_at_rho_w"]:
        problems.add("deliverables.power_at_rho_w", "does not lie above the point at xi0")
    battery = document["battery"]
    if (
        battery["fallback_adopted"] is False
        and float(battery["joint_false_positive_rate"]) > JOINT_FP_TARGET
    ):
        problems.add(
            "battery.joint_false_positive_rate",
            f"{battery['joint_false_positive_rate']!r} exceeds §9.4's {JOINT_FP_TARGET} with no "
            "fallback adopted",
        )


def _point(value: Mapping[str, Any]) -> PowerPoint:
    return PowerPoint(
        rho=float(value["rho"]),
        power=float(value["power"]),
        ci=(float(value["ci"][0]), float(value["ci"][1])),
        n_replicates=int(value["n_replicates"]),
    )


def _build(document: Mapping[str, Any]) -> RegisteredValues:
    floors = document["floors"]
    deliverables = document["deliverables"]
    battery = document["battery"]
    fixed = document["fixed"]
    phase5 = floors["phase5_joint_rbf"]
    return RegisteredValues(
        registration_commit=str(document["registration_commit"]),
        c_phi=float(document["c_phi"]),
        effect_threshold=float(document["effect_threshold"]),
        rho_star=float(document["rho_star"]),
        floors=Floors(
            test_c_auc=float(floors["test_c_auc"]),
            phase5_joint_rbf=None if phase5 is None else float(phase5),
            period_keep=float(floors["period_keep"]),
            period_flip=float(floors["period_flip"]),
            period_test_c_auc=float(floors["period_test_c_auc"]),
            period_phase5=float(floors["period_phase5"]),
        ),
        test_b_family_wise=cast(FamilyWiseControl, document["test_b_family_wise"]),
        deliverables=Deliverables(
            power_curve=tuple(_point(p) for p in deliverables["power_curve"]),
            power_at_xi0=_point(deliverables["power_at_xi0"]),
            power_at_rho_w=_point(deliverables["power_at_rho_w"]),
            level_mmds_per_replicate=tuple(
                tuple(float(v) for v in row) for row in deliverables["level_mmds_per_replicate"]
            ),
        ),
        battery=Battery(
            fallback_adopted=bool(battery["fallback_adopted"]),
            joint_false_positive_rate=float(battery["joint_false_positive_rate"]),
            surviving_tests=tuple(battery["surviving_tests"]),
            minimums=BatteryMinimums(**{k: int(v) for k, v in battery["minimums"].items()}),
        ),
        fixed=Fixed(
            B=int(fixed["B"]),
            bootstrap_resamples=int(fixed["bootstrap_resamples"]),
            phase5_null_draws=int(fixed["phase5_null_draws"]),
            seed=int(fixed["seed"]),
            c_grid=tuple(float(c) for c in fixed["c_grid"]),
        ),
        geometry=Geometry(
            n_cal=int(document["geometry"]["n_cal"]),
            m_events=int(document["geometry"]["m_events"]),
        ),
        day_of_year=DayOfYear(
            fixed_date_unit=float(document["day_of_year"]["fixed_date_unit"]),
        ),
        era_check=EraCheck(epoch_count=int(document["era_check"]["epoch_count"])),
    )


def parse_registered(document: Any, *, source: str = "registered.yaml") -> RegisteredValues:
    """Validate a registered.yaml document's schema and every value's domain, and build it.

    Every problem is collected before refusing: an unknown or missing key at any level, a schema
    version other than :data:`REGISTERED_SCHEMA_VERSION`, each key's own check
    (:data:`LEAF_CHECKS`), and the checks that read two keys (ρ* inside the curve's range, (d)'s
    points among (a)'s, no fallback above §9.4's target).

    Raises
    ------
    RegisteredValuesError
        With every problem, keyed.
    """
    problems = _Problems()
    if not isinstance(document, dict):
        raise RegisteredValuesError(source, [("<document>", "the file is not a mapping")])
    _key_set_problems(document, TOP_LEVEL_KEYS, "<document>", problems)
    version = document.get("schema_version")
    if isinstance(version, bool) or version != REGISTERED_SCHEMA_VERSION:
        problems.add("schema_version", f"{version!r} is not {REGISTERED_SCHEMA_VERSION}")
    for group, names in _GROUPS.items():
        if isinstance(document.get(group), dict):
            _key_set_problems(document[group], names, group, problems)
        elif group in document:
            problems.add(group, "is not a mapping")
    for entry in REGISTERED_KEYS:
        try:
            value = value_at(document, entry.key)
        except (KeyError, TypeError):
            continue  # reported as a missing key above
        for reason in leaf_problems(entry.key, value):
            problems.add(entry.key, reason)
    if not problems.items:
        _cross_problems(document, problems)
    if problems.items:
        raise RegisteredValuesError(source, problems.items)
    return _build(document)


def _key_set_problems(
    mapping: Mapping[str, Any], expected: Sequence[str], where: str, problems: _Problems
) -> None:
    for key in sorted(set(mapping) - set(expected), key=str):
        problems.add(where, f"unknown key {key!r}")
    for key in expected:
        if key not in mapping:
            full = key if where == "<document>" else f"{where}.{key}"
            problems.add(full, "missing")


def load_registered(path: Path) -> RegisteredValues:
    """Read ``configs/registered.yaml`` (or a file of its form) and validate it.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist; pre-lock the repository's own file is absent by design.
    RegisteredValuesError
        If the text is not YAML, a mapping holds one key twice, or the document fails
        :func:`parse_registered`.
    """
    source = Path(path)
    text = source.read_text(encoding="utf-8")
    try:
        document = yaml.load(text, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as unreadable:
        raise RegisteredValuesError(str(source), [("<document>", str(unreadable))]) from None
    return parse_registered(document, source=str(source))
