"""The legacy per-small-set power sweep: the pre-2026-07-10 forms of §9.1, §9.2 and §6.8.3.

**This is not the implementation of §9.1, §9.2 or §6.8.3 as amended.** Since the 2026-07-10
amendment those are set-level: c is selected at ρ*₍c₌₁₎ on the §6.8.7 main-set replication,
the §9.2 threshold is the median set-level MMD² at ρ*, and the §6.8.3 gate is set-level power
at ρ_w. They are implemented in :mod:`gcpsig.controls.runners.event_set_calibration`, which
produced every provisional §9 value (``scripts/study1_event_set_calibration.py``). This module
keeps the earlier per-small-set construction: 20 event against 20 baseline whole-window paths
at N = 5, selection at the fixed ρ = 0.1. Its selection rule, its path generators and its
harness predicate are shared with the event-set engine; its Phase-5 cells are not (this said
they were; linear lens L8, 2026-09-25). The lock-in aggregator ignores this module's verdict,
with a WARNING saying so, and reads the §9.1/§9.2/§6.8.3 gates from the event-set verdict (since
2026-09-25, chunk 2 of the ``controls/runners/`` review, findings K2/K6; it read this module's
verdict until then, ``docs/controls_runners_review_2026-09-24.md``). Relabelled 2026-09-24, claims
lens C2: this docstring called the module "the §9.1 + §9.2 + §6.8.3 joint calibration runner".

Composes three pre-registration steps that all consume the same
synthetic-injection simulation grid into a single end-to-end runner. The
injected effect is **generator (ii)** (inter-egg correlation) by default —
the calibration target per the 2026-06-01 amendment item 4 (generator (i)
mean-shift is kept as a runnable reference arm via ``injection``). Each
magnitude is pushed through both the Phase-3 network-aggregate Test A and
the Phase-5 M_b primary; φ-scaling applies only to Phase 3.

* **§9.1 (legacy form) — φ-scaling parameter ``c`` selection.** For each candidate
  ``c`` in ``c_grid``, run a Type-I sweep on the seeded synthetic null
  (``BinomialNullGenerator``, at this sweep's 20/20 geometry) and a
  synthetic-injection power sweep across ``magnitude_grid`` (Phase-3
  Test A). Select the ``c`` that maximises power at
  ``selection_magnitude`` **subject to the constraint that Type-I error
  under the null is not shown above ``alpha_type_i``** (a one-sided exact binomial test at
  0.05, :func:`type_i_admissible`; amendment 2026-11-28, second entry). The Type-I check is evaluated
  at every candidate ``c`` upfront so the selection is a single
  constrained argmax, not a cascading "max power then check Type-I".
  Ties (within 2 standard errors) resolve to the smallest ``c``.

* **§9.2 (legacy form) — effect-size threshold for the "clean rejection" zone.** At
  the selected ``c``, find the smallest empirical MMD² value at which
  power crosses ``target_power`` (default ``0.80``) by linear
  interpolation between adjacent magnitude grid points. If the power
  curve never reaches ``target_power``, the threshold is recorded as
  ``None`` and ``effect_size_threshold_passed`` is ``False`` — *not*
  silently extrapolated beyond the grid.

* **§6.8.3 (legacy form) — synthetic-injection control.** At the selected ``c``,
  verify the power curve is monotonic non-decreasing in magnitude
  (within ``monotonic_tolerance``) and power at ``target_magnitude``
  exceeds ``target_power`` — checked on **both** the Phase-3 network
  path (``synthetic_injection_passed``, gating outcomes {1, 4, 6}) and
  the Phase-5 M_b primary (``phase5_injection_passed``, gating {1, 6}).

Each verdict is recorded independently on the result; §10's
contingency logic (control failure demotes the affected phase) reads the
booleans ``phi_scaling_passed``, ``effect_size_threshold_passed``,
``synthetic_injection_passed`` and ``phase5_injection_passed``
independently.

Computational budget
--------------------
The grid is ``len(c_grid) × (len(magnitude_grid) + 1)`` cells (the ``+ 1``
is the per-``c`` Type-I cell at ``δ = 0``). Each cell runs
``n_simulations_per_cell`` independent Test A invocations, each with
``B`` permutation null draws.

At the default grids (6 values of ``c``, 5 magnitudes), with ``n_simulations_per_cell = 200``,
``B = 10_000``, default sample sizes, ``T = 900`` and ``depth = 5``, the counts are these,
measured 2026-09-24 by stubbing both statistics:

* 37 Test-A cells (the formula above plus the realistic-ρ cell), so 7,400 Test A calls, at
  a measured ~1.7 s each (signature + B = 10,000 permutations on 40 paths of feature
  dimension 1,364);
* 6 Phase-5 cells, so 1,200 Phase-5 calls, at a measured ~9.6 s each;
* in all, **about 6.7 hours** on a single CPU core. This said "~24 cells … ~1.5–3 hours",
  computed at the pre-2026-07-11 four-value c grid without the Phase-5 arm (claims lens C7).

The unit tests run much smaller cells: ``n_simulations_per_cell`` and ``B`` of 12/400, 10/200
and 1/10 on small grids. The end-to-end test also reduces ``T_seconds`` and ``depth``, to keep
wall-clock under a minute.

Seeding scheme
--------------
Per-cell-per-simulation seeds are derived as

.. code-block:: python

    SeedSequence([master_seed, c_int, delta_int, sim_index])

where ``c_int = round(c * 1e6)`` and ``delta_int = round(delta * 1e6)``.
That ``SeedSequence`` is then spawned into three children: one for the
event-path generator, one for the baseline-path generator, and one
for the Test A permutation harness. Same ``(c, δ, sim_index)`` triple
⇒ byte-identical simulation; adding a cell or simulation index to the
grid does not perturb seeds of pre-existing cells.

References
----------
- ``docs/pre_registration.md`` §6.8.3, §9.1, §9.2, §10 (contingencies),
  §7.1 (decision zones consuming the threshold).
- ``docs/phase6_diagnostics.md``.
- Chevyrev & Oberhauser (2022) — truncated MMD framework.
- Alden, Horvath, Issa (2025) — φ-scaling construction.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    lattice_counts,
    monotone_within,
    require_monotone_tolerance,
)
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    BurstInterEggCorrelationGenerator,
    FluctuatingInterEggCorrelationGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
    SharedVolatilityGenerator,
    SignBalancedInterEggGenerator,
    TrialSumGenerator,
    VarianceInflationGenerator,
)
from gcpsig.network.phase5 import run_phase5
from gcpsig.paths.transforms import (
    lift_to_path,
    network_average,
    z_score,
)
from gcpsig.paths.window import Window
from gcpsig.supervised.test_a import _run_test_a_unchecked_window_size

#: Injection kind for the §6.8.3 sweep. ``"inter_egg_correlation"`` is
#: the calibration target (amendment 2026-06-01 item 4 — generator (ii),
#: the level-2 inter-egg correlation the GCP reports); ``"mean_shift"``
#: is generator (i), the XOR-cancelled level-1 reference arm, retained so
#: the (ii)-vs-(i) contrast (the φ-kernel down-weights level 1) stays
#: runnable but no longer drives calibration.
Injection = Literal[
    "inter_egg_correlation",  # (ii) — the φ-selection calibration target
    "mean_shift",  # (i) — the XOR-cancelled level-1 reference arm
    "sign_balanced",  # (v) — the Outcome-8 positive-detection control
    "variance_inflation",  # (iii) — the non-relational arm (Outcome-6 territory)
    "shared_volatility",  # (iv) — zero linear correlation, co-moving variances
    "burst_600",  # the burst measurement's arm L (§6.8.7's disclosure)
    "burst_60",  # its arm M
    "burst_3",  # its arm S
    "fluctuation",  # its arm F, Test 3's lag-1 figure
]

#: The burst measurement's arms L, M and S: each injection's run, in seconds. Arm U is generator
#: (ii) itself (``docs/preregistration_design_notes.md`` 2026-10-30).
BURST_SECONDS: Final[dict[str, int]] = {"burst_600": 600, "burst_60": 60, "burst_3": 3}
#: Arm F: Bancel 2015's Test 3 figure, E[ξ_ij(t)ξ_ij(t+1)] = 2.1×10⁻⁵, as φσ² at the φ that costs
#: least event-Z variance, φ = √2 − 1 (σ = 7.12×10⁻³; the design note's item 2).
TEST_3_LAG_1: Final[float] = 2.1e-5
FLUCTUATION_PHI: Final[float] = math.sqrt(2.0) - 1.0
FLUCTUATION_SIGMA: Final[float] = math.sqrt(TEST_3_LAG_1 / FLUCTUATION_PHI)

#: Verdict identifier for the joint §9.1 / §9.2 / §6.8.3 runner.
CONTROL_ID: Final[str] = "§9.1+§9.2+§6.8.3"

#: Default injection generator — generator (ii) per amendment item 4.
DEFAULT_INJECTION: Final[Injection] = "inter_egg_correlation"

#: φ-scaling grid per ``docs/pre_registration.md`` §9.1 (extended below 1
#: by the 2026-07-11 §5.1 amendment: under the sub-path construction the
#: informative coordinates sit at levels 2/4 and mild down-weighting of
#: the top levels measurably recovers pooled power).
DEFAULT_C_GRID: Final[tuple[float, ...]] = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)

#: The legacy sweep's magnitude grid, chosen when the injection was retargeted to generator
#: (ii) (``bbf4b70``, 2026-06-15). **Not pre-registered:** §6.8.3's power curve is the §6.8.7
#: set-level bracket, measured by the event-set engine. This said "per
#: ``docs/pre_registration.md`` §6.8.3", which named a δ grid until that retarget and has named
#: no ρ grid since (claims lens C6, 2026-09-24). Under the default injection these are inter-egg
#: correlation ρ values (all in (0, 1)); under the ``"mean_shift"`` reference they are
#: mean-shift δ in σ units.
DEFAULT_MAGNITUDE_GRID: Final[tuple[float, ...]] = (0.05, 0.1, 0.2, 0.35, 0.5)

#: Type-I budget for this sweep's legacy §9.1 constraint, on the seeded synthetic null
#: (``BinomialNullGenerator``) at its 20/20 geometry. It said "pseudorandom-null", the name
#: §9.1's null source had before the 2026-07-10 amendment (claims lens C2, 2026-09-24).
DEFAULT_ALPHA_TYPE_I: Final[float] = 0.05

#: Test A rejection threshold used for empirical power and Type-I.
DEFAULT_ALPHA_REJECTION: Final[float] = 0.05

#: Magnitude at which this runner's §9.1 arm maximises power (ρ under the
#: default injection). **Retired as the production §9.1 selection point**
#: (amendment 2026-07-10 / §6.8.7): production selection happens at ρ\*
#: on the §6.8.7 bracket via the event-set engine
#: (``gcpsig.controls.runners.event_set_calibration``) — ρ = 0.1 sits
#: ≈ 184× above ρ_w(30, 900 s), where set-level power saturates and the
#: c-grid cannot separate. Kept for the legacy per-small-set sweep.
DEFAULT_SELECTION_MAGNITUDE: Final[float] = 0.1

#: Power target for §9.2 threshold crossing and §6.8.3 power-at-target.
DEFAULT_TARGET_POWER: Final[float] = 0.80

#: Magnitude at which this runner evaluates its power criterion. It is **not "GCP scale"**
#: (amendment 2026-07-10 / §6.8.7): the §6.8.3 production criterion is set-level power ≥ 0.80
#: at ρ_w on the §6.8.7 bracket, measured by the event-set engine. It was described as "a
#: pipeline-functionality gate … this healthy magnitude checks the pipeline detects at all".
#: **It does not:** this runner's Test A is §5.1's whole-window m = 1 echo (see
#: :func:`_generate_paths`), and at T = 900, L = 5, 20/20 and N = 5 its power at ρ = 0.5 is near
#: α at every c. Measured 2026-09-24: 0.03–0.10 over the c grid (n = 40–60, two seeds), and
#: 0.025 and 0.175 at c = 0.5 and 1.0 on a third (claims lens C1). So a run at the defaults
#: reports its own criterion failed. It gates nothing: the lock-in gate has not read this runner's
#: verdict since 2026-09-25 (K2), and §6.8.7 registers no separate pipeline-functionality gate,
#: since §6.8.3's own gate fails a pipeline that does not detect (amendment 2026-10-07, second
#: entry; §6.8.7 had called this constant that gate).
DEFAULT_TARGET_MAGNITUDE: Final[float] = 0.5

#: GCP-scale anchor at which power is *recorded* (never gated) by this
#: runner: ρ_w(N_cal = 30, T\* = 900 s) ≈ 5.4×10⁻⁴, the upper
#: (window-equivalent) edge of the §6.8.7 bracket [ξ₀, ρ_w]. The retired
#: value 0.067 (kept as ``gcpsig.controls.anchor.RETIRED_REALISTIC_RHO``)
#: mis-read the per-*event* Z₀ ≈ 1/3 σ as a per-*second* correlation at
#: N = 6, omitting the √(T₀/2) time-aggregation (amendment 2026-07-10).
#: At this honest scale per-window margins are ≈ 0 by construction —
#: detection is event-set-level, the event-set engine's job; power at
#: *both* bracket edges with CIs is that engine's §9.2 deliverable (d).
DEFAULT_REALISTIC_RHO: Final[float] = rho_window_equivalent(30, 900.0)

#: Tolerance for §6.8.3 monotonicity: the registered
#: :data:`gcpsig.controls.calibration_utils.MONOTONE_TOLERANCE`, imported, not re-typed. It was a
#: second literal 0.05, while the set-level gate read a third (reuse lens R1, 2026-09-25).
DEFAULT_MONOTONIC_TOLERANCE: Final[float] = MONOTONE_TOLERANCE

#: Default eggs per synthetic window. Real GCP windows vary;
#: this default matches :class:`PseudoArchiveEmitter`.
DEFAULT_N_EGGS_PER_WINDOW: Final[int] = 5


# ---------------------------------------------------------------------------
# Outcome-8 positive-detection control constants (generator (v), 2026-06-24)
# ---------------------------------------------------------------------------

#: Verdict identifier for the per-window generator-(v) Outcome-8 control (amendment 2026-06-24).
#: Since the 2026-09-25 second amendment it is a construction check: §6.8(v)(c)'s lock-in evidence
#: is the set-level control (``event_set_calibration.OUTCOME8_VERDICT_CONTROL_ID``), and the
#: aggregator ignores this verdict with a WARNING saying so (review findings F1, K6; claims lens C5
#: corrected this, which said the aggregator consumes it to close Outcome 8's detection gap).
OUTCOME8_CONTROL_ID: Final[str] = "§6.8(v)"

#: ρ grid for generator (v)'s Phase-5 detection-power curve *and* the Test-A
#: aggregate-invisibility curve. Spans small ρ (where the curves move) to 0.5.
DEFAULT_OUTCOME8_RHO_GRID: Final[tuple[float, ...]] = (0.05, 0.1, 0.2, 0.35, 0.5)

#: Per-egg variance scale for generator (iii) in the {1, 6, 8} discrimination —
#: the non-relational arm Test A sees (network variance up) but Phase 5 reads
#: as null (M_b is a correlation matrix, so per-egg magnitude divides out). Routes to
#: Outcome 6.
DEFAULT_OUTCOME8_VARIANCE_SCALE: Final[float] = 2.0

#: ρ at which the {1, 6, 8} discrimination compares (ii) and (v): inside (v)'s
#: detection window — large enough for Phase 5 to detect, small enough for the
#: (1−ρ) deflation to leave Test A blind on (v). Must lie in the ρ grid (the
#: discrimination reuses the grid cells at this ρ).
DEFAULT_OUTCOME8_DISCRIMINATION_RHO: Final[float] = 0.1

#: Network-aggregate variance-ratio thresholds (vs the null aggregate) for the
#: {1, 6, 8} discrimination's *visibility* axis — a Monte Carlo model of whether a
#: generator inflates the scalar network variance, used **in place of** Test A's
#: rejection. A ratio ``>= visible`` is aggregate-visible (Outcomes 1/6);
#: ``<= invisible`` is aggregate-invisible (Outcome 8 — (v)'s balanced factor
#: cancels, leaving 1−ρ). **Not registered, and not §6.8(v)(c)'s lock-in evidence**:
#: the 2026-06-25 amendment names Test A for this axis, and at the recorded geometry
#: this control's whole-window Test A cannot separate the generators (0.09 / 0.04 /
#: 0.08 on (ii) / (iii) / (v)). The owner took §6.8(v)(c) from the set-level twin,
#: ``event_set_calibration.run_outcome8_verdict_discrimination``, which reads the live
#: Test-A pole (conformance lens F1, amendment 2026-09-25, second entry).
DEFAULT_OUTCOME8_AGGREGATE_VISIBLE_RATIO: Final[float] = 1.5
DEFAULT_OUTCOME8_AGGREGATE_INVISIBLE_RATIO: Final[float] = 1.05

#: Spectral-radius **effect** (event−baseline mean) floor marking "structure
#: present" in M_b: (ii) and (v) clear it (≈ (N−1)ρ), (iii) variance inflation
#: does not (M_b ≈ identity). The discrimination check (amendment 2026-06-25)
#: tests the *measured structure* — spectral identity (ii)≈(v)≫(iii) and the
#: off-diagonal sign (+ for (ii), − for (v)) — not a (retired) "offdiag weak".
DEFAULT_OUTCOME8_SPECTRAL_STRUCTURE_MIN: Final[float] = 0.3

#: Relative tolerance for the spectral *identity* (v)≈(ii): the two spectral
#: effects must agree to within this fraction of the larger (both are (N−1)ρ).
DEFAULT_OUTCOME8_SPECTRAL_IDENTITY_REL_TOL: Final[float] = 0.35

#: Test-A rejection-rate level above which the aggregate is "no longer
#: invisible": the (1−ρ) deflation has become detectable. The upper bound of
#: the Outcome-8 detection window is the ρ where the Test-A curve crosses this.
DEFAULT_OUTCOME8_DEFLATION_VISIBILITY: Final[float] = 0.10

#: The Outcome-8 control's own egg count, the geometry its recorded pass used
#: (``docs/phase5_diagnostics.md`` 2026-06-25, N = 16). It had inherited this module's N = 5.
#: There the (ii) aggregate variance ratio, 1 + (N−1)ρ, is 1.40 at the default ρ = 0.1, below the
#: 1.5 visibility cut, so the control failed at its own defaults and the aggregator reported the
#: geometry as an Outcome-8 finding (invariants lens I1, 2026-09-24). The cuts are unchanged.
DEFAULT_OUTCOME8_N_EGGS: Final[int] = 16


# ---------------------------------------------------------------------------
# Result bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PowerSweepResult:
    """Joint output of :func:`run_power_sweep`.

    Attributes
    ----------
    simulation_grid
        Mapping ``(c, magnitude) → empirical rejection rate``. The
        magnitude ranges over ``magnitude_grid``; magnitude ``0`` is
        recorded separately in :attr:`type_i_by_c`.
    mean_mmd_grid
        Mapping ``(c, δ) → empirical mean MMD²`` over the
        ``n_simulations_per_cell`` cell simulations. Needed by §9.2
        to interpolate the effect-size threshold.
    type_i_by_c
        Mapping ``c → empirical Type-I rate`` (rejection rate at
        ``δ = 0`` for both event and baseline samples). Drives this
        sweep's legacy §9.1 Type-I constraint.
    selected_c
        This sweep's selection, at the fixed legacy ρ = 0.1. **Not** the §9.1 locked value,
        which ``event_set_calibration.run_c_selection`` produces and nothing here writes to
        ``configs/registered.yaml``. This said "The c locked into ``configs/registered.yaml``
        per §9.1" (claims lens C2, 2026-09-24).
        ``None`` iff :attr:`selection_failed`.
    selection_failed
        ``True`` iff the §9.1 selection failed: no c in ``c_grid`` passes the Type-I gate
        (:func:`type_i_admissible`, amendment 2026-11-28, second entry), or no admissible c's power
        exceeds ``alpha_type_i`` (the uninformative selection, amendment 2026-09-24).
    selection_failure_reason
        Human-readable reason; ``None`` when the selection succeeded.
    tie_set
        Sorted tuple of c values that tied with the argmax (within
        2 SE). The smallest of these is the :attr:`selected_c`. Empty
        when :attr:`selection_failed`.
    phi_scaling_passed
        Convenience boolean; ``True`` iff selection succeeded.
    effect_size_threshold_for_clean_rejection
        The MMD² value at which §9.2 power threshold is reached at
        the selected c. ``None`` iff :attr:`effect_size_threshold_passed`
        is ``False`` (power never crossed ``target_power``, or no c
        was selected).
    effect_size_threshold_passed
        ``True`` iff the §9.2 threshold was found inside the δ grid
        (no extrapolation).
    effect_size_failure_reason
        Human-readable reason; ``None`` on success.
    synthetic_injection_passed
        ``True`` iff §6.8.3 passes at the selected c (Phase 3, the
        network-aggregate Test A): monotonic power curve in magnitude
        (within ``monotonic_tolerance``) and power at
        ``target_magnitude`` ≥ ``target_power``. It gated the Phase-3
        positive-detection outcomes until 2026-09-25 and gates nothing now: the
        lock-in gate reads §6.8.3 from the event-set verdict (module docstring).
    synthetic_injection_failure_reason
        Human-readable reason; ``None`` on success.
    phase5_simulation_grid
        Mapping ``magnitude → empirical Phase-5 rejection rate`` for the
        M_b primary joint test (no c dimension — §6.7 / amendment item 4
        fix Phase 5 to the unscaled kernel, so φ-scaling does not apply).
        The positive-detection counterpart of :attr:`simulation_grid`
        for the cross-egg path.
    phase5_injection_passed
        ``True`` iff the Phase-5 M_b power curve is monotonic in
        magnitude (within ``monotonic_tolerance``) and power at
        ``target_magnitude`` ≥ ``target_power``. Like
        :attr:`synthetic_injection_passed` it gates nothing since 2026-09-25; it
        spoke for the Phase-5 positive-detection outcomes {1, 6} — **not** outcome 8, whose
        structured-correlation-invisible-to-the-aggregate content is
        validated by the §6.8(v) Outcome-8 control
        (:func:`run_outcome8_control`; the aggregator records that gap as closed). This said
        "no §6.8 generator injects", which has been false since generator (v) was added.
    phase5_injection_failure_reason
        Human-readable reason; ``None`` on success.
    power_at_realistic_rho, phase5_power_at_realistic_rho
        Phase-3 and Phase-5 power at ``realistic_rho`` (the §6.8.7
        bracket's window-equivalent edge ρ_w(30, 900 s) ≈ 5.4×10⁻⁴;
        amendment 2026-07-10). Recorded, never gated — per-window power
        at honest GCP scale is ≈ 0 by construction.
    injection
        Which generator was injected (``"inter_egg_correlation"`` is the
        calibration target; ``"mean_shift"`` the reference arm).
    criterion
        Structured audit dict written verbatim into the verdict JSON.
        Contains the rules, config echo, simulation outputs in
        string-keyed form, and per-step verdict records.
    n_simulations_per_cell, B
        Echo of the headline runtime parameters.
    config_echo
        Full echo of every keyword argument the runner consumed.
    """

    simulation_grid: Mapping[tuple[float, float], float]
    mean_mmd_grid: Mapping[tuple[float, float], float]
    type_i_by_c: Mapping[float, float]
    selected_c: float | None
    selection_failed: bool
    selection_failure_reason: str | None
    tie_set: tuple[float, ...]
    phi_scaling_passed: bool
    effect_size_threshold_for_clean_rejection: float | None
    effect_size_threshold_passed: bool
    effect_size_failure_reason: str | None
    synthetic_injection_passed: bool
    synthetic_injection_failure_reason: str | None
    phase5_simulation_grid: Mapping[float, float]
    phase5_injection_passed: bool
    phase5_injection_failure_reason: str | None
    power_at_realistic_rho: float | None
    phase5_power_at_realistic_rho: float
    injection: str
    criterion: Mapping[str, Any]
    n_simulations_per_cell: int
    B: int
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_power_sweep(
    *,
    injection: Injection = DEFAULT_INJECTION,
    depth: int = 5,
    T_seconds: int = 900,
    c_grid: Sequence[float] = DEFAULT_C_GRID,
    magnitude_grid: Sequence[float] = DEFAULT_MAGNITUDE_GRID,
    n_simulations_per_cell: int = 200,
    B: int = 10_000,
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha_rejection: float = DEFAULT_ALPHA_REJECTION,
    alpha_type_i: float = DEFAULT_ALPHA_TYPE_I,
    selection_magnitude: float = DEFAULT_SELECTION_MAGNITUDE,
    target_power: float = DEFAULT_TARGET_POWER,
    target_magnitude: float = DEFAULT_TARGET_MAGNITUDE,
    realistic_rho: float = DEFAULT_REALISTIC_RHO,
    monotonic_tolerance: float = DEFAULT_MONOTONIC_TOLERANCE,
    seed: int | None = None,
) -> PowerSweepResult:
    """Run the legacy per-small-set §9.1 / §9.2 / §6.8.3 power sweep (see the module docstring).

    See the module docstring for the full computational-budget and
    seeding-scheme notes. The grids, magnitudes and sample sizes are validated at entry.
    ``depth`` is validated by Test A when the first cell runs, ``B`` only as ``B >= 1`` (the
    permutation test's check, not the pre-registered B ≥ 10,000 floor; seams lens S6), and
    ``T_seconds`` not at all: this runner calls Test A's deliberately unchecked window-size entry,
    so the tests can run at short windows. This said "All keyword arguments are validated at
    entry" and that ``T_seconds`` "Must lie in" the locked sizes (claims lens C5, 2026-09-24).
    The function makes no implicit choices on the operator's behalf.

    Parameters
    ----------
    depth, T_seconds
        Test A truncation depth and window duration. Production uses a value in
        :data:`gcpsig.paths.signature.LOCKED_DEPTHS` and in
        :data:`gcpsig.supervised.test_a.LOCKED_WINDOW_SIZES_SECONDS`. ``depth`` is refused
        outside its set, at the first cell; ``T_seconds`` is accepted at any value.
    injection
        Generator to inject. ``"inter_egg_correlation"`` (default,
        generator (ii)) is the calibration target per amendment item 4;
        ``"mean_shift"`` (generator (i)) is the XOR-cancelled level-1
        reference arm, kept runnable for the (ii)-vs-(i) contrast.
    c_grid
        Candidate φ-scaling parameters for §9.1 selection (Phase 3 only;
        Phase 5 takes no φ-scaling per amendment item 4 / §6.7).
    magnitude_grid
        Synthetic-injection magnitudes for §6.8.3 (inter-egg ρ under the
        default injection). Must contain ``selection_magnitude`` and
        ``target_magnitude`` for §9.1 selection and the §6.8.3
        power-at-target check to be meaningful.
    n_simulations_per_cell
        Number of independent Test A invocations per (c, δ) cell and
        per (c, Type-I) cell.
    B
        Permutation count per Test A invocation. Production lock-in
        runs use ``B = 10_000``; unit tests use far fewer.
    n_event_paths, n_baseline_paths
        Sample sizes per Test A invocation. 20/20 is this legacy sweep's per-small-set
        geometry. §4.5's is ten matched baselines per event, used by the event-set engine. This
        said 20/20 "matches the median real-event baseline-matching budget per §4.5", and §4.5
        states no such budget (claims lens C8, 2026-09-24).
    n_eggs_per_window
        Synthetic window egg count. Real GCP windows vary; the
        synthetic stand-in fixes it for reproducibility.
    alpha_rejection
        Test A rejection threshold (per simulation, ``p < α``).
    alpha_type_i
        Maximum permitted empirical Type-I for a c to qualify in §9.1.
    selection_magnitude
        Magnitude at which §9.1 maximises power. Must be in
        ``magnitude_grid``.
    target_power
        Power floor for §9.2 threshold crossing and §6.8.3 at
        ``target_magnitude``.
    target_magnitude
        Magnitude at which §6.8.3 evaluates the power criterion (both
        the Phase-3 and Phase-5 arms). Must be in ``magnitude_grid``.
    realistic_rho
        GCP-scale inter-egg ρ at which power is *recorded* (not gated)
        for both arms. Need not lie in ``magnitude_grid``.
    monotonic_tolerance
        Tolerance for the §6.8.3 monotonic-non-decreasing rule.
    seed
        Master integer seed routed through ``SeedSequence`` to derive
        every cell-and-simulation seed. Defaults to
        :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    PowerSweepResult

    Raises
    ------
    ValueError
        On an out-of-grid or out-of-range grid, magnitude or sample size (``depth`` at the
        first cell, ``B`` only below 1, ``T_seconds`` never); on
        ``selection_magnitude`` / ``target_magnitude`` not in
        ``magnitude_grid``; on inter-egg ρ outside [0, 1); on negative
        sample sizes or counts.
    """
    master_seed = int(RNG_SEED if seed is None else seed)
    if injection not in ("inter_egg_correlation", "mean_shift"):
        raise ValueError(
            f"injection must be 'inter_egg_correlation' or 'mean_shift'; got {injection!r}"
        )
    c_tuple = tuple(float(c) for c in c_grid)
    d_tuple = tuple(float(d) for d in magnitude_grid)
    if not c_tuple:
        raise ValueError("c_grid is empty")
    if any(not (c > 0.0 and math.isfinite(c)) for c in c_tuple):
        # c = 0 zeroes every level weight, so p = 1 on every draw, and 0.0 was admitted and won
        # ties; a NaN c failed only at the first cell (invariants lens I4, 2026-09-24). +inf passed
        # the message's "finite" (reuse lens cut list, 2026-09-25).
        raise ValueError(f"every c must be a positive finite number; got c_grid={list(c_tuple)}")
    if not d_tuple:
        raise ValueError("magnitude_grid is empty")
    if n_simulations_per_cell < 1:
        raise ValueError(f"n_simulations_per_cell must be >= 1; got {n_simulations_per_cell}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError(
            "n_event_paths and n_baseline_paths must each be >= 2 "
            f"(unbiased MMD² requirement); got {n_event_paths}, {n_baseline_paths}"
        )
    if n_eggs_per_window < 2:
        # The Phase-5 arm this sweep always runs needs two eggs per window (network/phase5.py).
        # At 1 it failed only after every Phase-3 cell had run, ~3.5 h at the defaults (seams
        # lens S7, 2026-09-24); the mean-shift arm alone would run at 1, but the sweep is not that.
        raise ValueError(f"n_eggs_per_window must be >= 2; got {n_eggs_per_window}")
    if not 0.0 < alpha_rejection < 1.0 or not 0.0 < alpha_type_i < 1.0:
        raise ValueError("alpha_rejection and alpha_type_i must lie in (0, 1)")
    if not 0.0 < target_power <= 1.0:
        raise ValueError(f"target_power must lie in (0, 1]; got {target_power}")
    # Finite too: NaN and inf passed `< 0.0` (linear lens L7).
    require_monotone_tolerance(monotonic_tolerance, name="monotonic_tolerance")
    if injection == "inter_egg_correlation":
        for mag in (*d_tuple, realistic_rho):
            if not 0.0 <= mag < 1.0:
                raise ValueError(
                    "inter-egg correlation magnitudes (and realistic_rho) must lie in "
                    f"[0, 1); got {mag}"
                )
    _require_in_grid(selection_magnitude, d_tuple, name="selection_magnitude")
    _require_in_grid(target_magnitude, d_tuple, name="target_magnitude")

    sorted_deltas = sorted(d_tuple)

    simulation_grid: dict[tuple[float, float], float] = {}
    mean_mmd_grid: dict[tuple[float, float], float] = {}
    type_i_by_c: dict[float, float] = {}

    for c in c_tuple:
        type_i_outcome = _run_cell(
            injection=injection,
            c=c,
            magnitude_event=0.0,
            magnitude_baseline=0.0,
            depth=depth,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            alpha_rejection=alpha_rejection,
            master_seed=master_seed,
        )
        type_i_by_c[c] = type_i_outcome.rejection_rate

        for delta in sorted_deltas:
            cell = _run_cell(
                injection=injection,
                c=c,
                magnitude_event=delta,
                magnitude_baseline=0.0,
                depth=depth,
                T_seconds=T_seconds,
                B=B,
                n_event_paths=n_event_paths,
                n_baseline_paths=n_baseline_paths,
                n_eggs_per_window=n_eggs_per_window,
                n_simulations=n_simulations_per_cell,
                alpha_rejection=alpha_rejection,
                master_seed=master_seed,
            )
            simulation_grid[(c, delta)] = cell.rejection_rate
            mean_mmd_grid[(c, delta)] = cell.mean_mmd_squared

    selected_c, selection_failure, tie_set = _select_c_with_tie_break(
        c_grid=c_tuple,
        type_i_by_c=type_i_by_c,
        power_at_selection_delta={c: simulation_grid[(c, selection_magnitude)] for c in c_tuple},
        n_simulations_per_cell=n_simulations_per_cell,
        alpha_type_i=alpha_type_i,
    )
    selection_failed = selected_c is None
    phi_scaling_passed = not selection_failed

    if selected_c is not None:
        powers_at_c = [simulation_grid[(selected_c, d)] for d in sorted_deltas]
        mmds_at_c = [mean_mmd_grid[(selected_c, d)] for d in sorted_deltas]
        threshold, threshold_reason = _compute_effect_size_threshold(
            sorted_deltas=sorted_deltas,
            powers_at_c=powers_at_c,
            mean_mmds_at_c=mmds_at_c,
            target_power=target_power,
        )
        effect_size_threshold_passed = threshold is not None
        syn_passed, syn_reason, monotonic, power_at_target = _check_synthetic_injection(
            sorted_deltas=sorted_deltas,
            powers_at_c=powers_at_c,
            monotonic_tolerance=monotonic_tolerance,
            n_simulations=n_simulations_per_cell,
            target_delta_sigma=target_magnitude,
            target_power=target_power,
        )
        power_at_realistic_rho: float | None = _run_cell(
            injection=injection,
            c=selected_c,
            magnitude_event=realistic_rho,
            magnitude_baseline=0.0,
            depth=depth,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            alpha_rejection=alpha_rejection,
            master_seed=master_seed,
        ).rejection_rate
    else:
        threshold = None
        threshold_reason = "no c selected (§9.1 failure)"
        effect_size_threshold_passed = False
        syn_passed = False
        syn_reason = "no c selected (§9.1 failure)"
        monotonic = False
        power_at_target = None
        power_at_realistic_rho = None

    # ----- Phase-5 arm: generator (ii) through the M_b primary --------------
    # The cross-egg positive-detection control. φ-scaling does not apply to
    # Phase 5 (amendment item 4 / §6.7), so there is no c dimension: one power
    # curve over the injection magnitude. It spoke for outcomes {1, 6} until the lock-in gate
    # stopped reading this runner (2026-09-25), and gates nothing now; outcome 8's
    # structured/nonlinear-invisible-to-the-aggregate content is *not* exercised
    # by generator (ii) (uniform linear coupling the aggregate also catches), so
    # 8 gets no positive-detection gate *here*; its control is the dedicated
    # generator-(v) arm in :func:`run_outcome8_control` (amendment 2026-06-24).
    phase5_simulation_grid: dict[float, float] = {}
    for delta in sorted_deltas:
        phase5_simulation_grid[delta] = _run_phase5_cell(
            injection=injection,
            magnitude=delta,
            depth=depth,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            alpha_rejection=alpha_rejection,
            master_seed=master_seed,
        )["joint"]
    phase5_powers = [phase5_simulation_grid[d] for d in sorted_deltas]
    (
        phase5_injection_passed,
        phase5_injection_reason,
        phase5_monotonic,
        phase5_power_at_target,
    ) = _check_synthetic_injection(
        sorted_deltas=sorted_deltas,
        powers_at_c=phase5_powers,
        monotonic_tolerance=monotonic_tolerance,
        n_simulations=n_simulations_per_cell,
        target_delta_sigma=target_magnitude,
        target_power=target_power,
    )
    phase5_power_at_realistic_rho = _run_phase5_cell(
        injection=injection,
        magnitude=realistic_rho,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations_per_cell,
        alpha_rejection=alpha_rejection,
        master_seed=master_seed,
    )["joint"]

    config_echo: dict[str, Any] = {
        "injection": str(injection),
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        # Sorted: the selection does not depend on the grid's order (tied maxima pair with every
        # maximiser since 2026-09-24). The aggregator's audit compared the list in order, so a
        # reversed grid was refused as a changed configuration (seams lens S8); it no longer audits
        # this verdict (2026-09-25), but the event-set echo it does audit carries the same hazard.
        "c_grid": sorted(c_tuple),
        "magnitude_grid": sorted_deltas,
        "n_simulations_per_cell": int(n_simulations_per_cell),
        "B": int(B),
        "n_event_paths": int(n_event_paths),
        "n_baseline_paths": int(n_baseline_paths),
        "n_eggs_per_window": int(n_eggs_per_window),
        "alpha_rejection": float(alpha_rejection),
        "alpha_type_i": float(alpha_type_i),
        "selection_magnitude": float(selection_magnitude),
        "target_power": float(target_power),
        "target_magnitude": float(target_magnitude),
        "realistic_rho": float(realistic_rho),
        "monotonic_tolerance": float(monotonic_tolerance),
        "seed": master_seed,
    }
    criterion: dict[str, Any] = {
        # The legacy per-small-set forms, not §9.1/§9.2/§6.8.3 as amended 2026-07-10 (see the
        # module docstring). The keys keep their section labels, and each rule says it is the
        # legacy form, because the verdict stated retired rules under the labels (claims lens C2,
        # 2026-09-24).
        "name": "legacy per-small-set power sweep (pre-2026-07-10 §9.1/§9.2/§6.8.3 forms)",
        "injection": str(injection),
        "rules": {
            "§9.1": (
                "LEGACY FORM, not §9.1 as amended: argmax_{c in c_grid} power(c, mag=selection_magnitude) "
                "subject to Type-I(c) not shown above alpha_type_i (one-sided exact binomial at "
                "0.05, amendment 2026-11-28); ties (within 2 SE of any maximiser) "
                "broken by smallest c; fails if no admissible c's power exceeds alpha_type_i "
                "(Phase-3 network path)"
            ),
            "§9.2": (
                "LEGACY FORM, not §9.2 as amended: smallest empirical MMD² at which power crosses "
                "target_power, linearly interpolated between magnitude "
                "grid points; never extrapolated beyond the grid"
            ),
            "§6.8.3": (
                "LEGACY FORM, not §6.8.3 as amended: power curve monotonic non-decreasing in magnitude "
                "(tolerance = monotonic_tolerance) AND "
                "power(mag=target_magnitude) >= target_power; checked on "
                "both the Phase-3 network path and the Phase-5 M_b primary"
            ),
        },
        "config": config_echo,
        "simulation_grid": {f"c={c},mag={d}": rate for (c, d), rate in simulation_grid.items()},
        "mean_mmd_grid": {f"c={c},mag={d}": value for (c, d), value in mean_mmd_grid.items()},
        "type_i_by_c": {f"c={c}": rate for c, rate in type_i_by_c.items()},
        "phase5_simulation_grid": {f"mag={d}": rate for d, rate in phase5_simulation_grid.items()},
        "phi_scaling": {
            "passed": phi_scaling_passed,
            "selected_c": selected_c,
            "tie_set": list(tie_set),
            "failure_reason": selection_failure,
        },
        "effect_size_threshold": {
            "passed": effect_size_threshold_passed,
            "value": threshold,
            "failure_reason": threshold_reason,
        },
        "synthetic_injection": {
            "passed": syn_passed,
            "monotonic": monotonic,
            "power_at_target_magnitude": power_at_target,
            "failure_reason": syn_reason,
        },
        "phase5_injection": {
            "passed": phase5_injection_passed,
            "monotonic": phase5_monotonic,
            "power_at_target_magnitude": phase5_power_at_target,
            "failure_reason": phase5_injection_reason,
        },
        "realistic_rho_power": {
            "rho": float(realistic_rho),
            "phase3": power_at_realistic_rho,
            "phase5": phase5_power_at_realistic_rho,
            "note": (
                "GCP scale = the §6.8.7 bracket [xi0, rho_w]; this records power at "
                "rho_w(30, 900 s) ~ 5.4e-4 (amendment 2026-07-10 — the retired 0.067 "
                "mis-read the per-event Z0 as a per-second correlation). Per-window "
                "margins here are ~0 by construction; recorded, not gated: detection "
                "is event-set-level (gcpsig.controls.runners.event_set_calibration)"
            ),
        },
    }

    return PowerSweepResult(
        simulation_grid=simulation_grid,
        mean_mmd_grid=mean_mmd_grid,
        type_i_by_c=type_i_by_c,
        selected_c=selected_c,
        selection_failed=selection_failed,
        selection_failure_reason=selection_failure,
        tie_set=tie_set,
        phi_scaling_passed=phi_scaling_passed,
        effect_size_threshold_for_clean_rejection=threshold,
        effect_size_threshold_passed=effect_size_threshold_passed,
        effect_size_failure_reason=threshold_reason,
        synthetic_injection_passed=syn_passed,
        synthetic_injection_failure_reason=syn_reason,
        phase5_simulation_grid=phase5_simulation_grid,
        phase5_injection_passed=phase5_injection_passed,
        phase5_injection_failure_reason=phase5_injection_reason,
        power_at_realistic_rho=power_at_realistic_rho,
        phase5_power_at_realistic_rho=phase5_power_at_realistic_rho,
        injection=str(injection),
        criterion=criterion,
        n_simulations_per_cell=int(n_simulations_per_cell),
        B=int(B),
        config_echo=config_echo,
    )


# ---------------------------------------------------------------------------
# Verdict writer
# ---------------------------------------------------------------------------


def write_power_sweep_verdict(
    result: PowerSweepResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a :class:`PowerSweepResult` to a verdict JSON file.

    Thin convenience wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` that fills
    in :data:`CONTROL_ID` and forwards everything else. The keyword
    overrides (``git_commit``, ``timestamp``, ``repo_root``) exist for
    deterministic tests; production runs leave them at default.
    """
    return write_verdict(
        result,
        path,
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


# ---------------------------------------------------------------------------
# Outcome-8 positive-detection control (generator (v))
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome8ControlResult:
    """Output of :func:`run_outcome8_control` — the generator-(v) control.

    Validates the Outcome-8 conjunction on synthetic null data and the
    {1, 6, 8} structural-discrimination triad. Per ``docs/amendments.md``
    2026-06-24, a detectability shortfall (empty window) is a **reported
    finding**, not a calibration failure — :attr:`passed` records the
    demonstration. The aggregator ignores this per-window verdict since 2026-09-25 (a construction
    check); the set-level control's shortfall is the reported finding it surfaces.

    Attributes
    ----------
    phase5_power_grid
        ``ρ → joint M_b rejection rate`` for generator (v) — the detection
        pole's power curve.
    per_summary_power_grid
        ``ρ → {offdiagonal_mean, spectral_radius, participation_ratio, joint}
        rejection rate}`` — the per-summary contribution breakdown.
    phase5_monotonic
        Whether the joint power curve is non-decreasing in ρ (within
        ``monotonic_tolerance``).
    detection_threshold_rho
        Lower bound of the detection window: the ρ at which joint power first
        reaches ``target_power`` (linear-interpolated). ``None`` if never
        reached in the grid (a reported finding).
    detection_threshold_reason
        Human-readable reason when :attr:`detection_threshold_rho` is ``None``.
    confirming_rho
        The smallest grid ρ at which joint power ≥ ``target_power`` — where the
        per-summary breakdown and invisibility are evaluated. ``None`` iff the
        threshold was never reached.
    per_summary_at_confirming
        The per-summary rejection rates at :attr:`confirming_rho` — on M_b all
        three detect (v) (redundant detection).
    per_summary_effects
        ``generator → {summary → mean effect (event−baseline)}`` at the
        discrimination ρ (and variance scale for (iii)) — the *signed* effect
        sizes the rejection rate cannot supply. The measured discrimination
        structure (amendment 2026-06-25).
    spectral_identity_passed
        ``True`` iff the spectral-radius effect is **present and equal** for
        (ii) and (v) (both ≥ ``spectral_structure_min``, agreeing to
        ``spectral_identity_rel_tol``) and **absent** for (iii) — so the spectral
        coordinate registers *structure* but forecloses the 1-vs-8 split.
    offdiag_sign_passed
        ``True`` iff the off-diagonal-mean effect is **positive for (ii)** and
        **negative for (v)** — the signed linear discriminator.
    aggregate_typeI_grid
        ``ρ → Test-A (network-path) rejection rate`` for generator (v) — the
        invisibility pole. ≈ α at small ρ; rises once the (1−ρ) deflation
        becomes visible.
    deflation_upper_rho
        Upper bound of the detection window: the ρ at which the Test-A curve
        first exceeds ``deflation_visibility`` (deflation no longer invisible).
        ``None`` iff the aggregate stays invisible across the whole grid.
    aggregate_invisible_passed
        ``True`` iff Test A is invisible (rejection ≤ ``deflation_visibility``)
        at :attr:`confirming_rho`.
    detection_window
        ``(lower, upper)`` = ``(detection_threshold_rho, deflation_upper_rho)``.
    window_nonempty
        ``True`` iff a clean Outcome-8 regime exists: the threshold is reached
        and lies strictly below where the deflation trips Test A. A zero-width window,
        both bounds at one ρ, is empty (see :func:`_interp_threshold_crossing`).
    harness_informative
        ``True`` iff some grid point's Phase-5 rate on (v) is significantly above
        ``alpha_rejection`` (a one-sided exact binomial, Bonferroni over the points; amendment
        2026-09-28). When not, the harness measured nothing, and a failed control is a harness defect — a B too
        small to reach α, samples below ``run_phase5``'s floor — not the reported Outcome-8
        finding. The aggregator labelled every failure as that finding (seams lens S2,
        2026-09-24; its reading of this field is chunk 2's).
    detection_at_grid_floor, deflation_at_grid_floor
        ``True`` iff that curve is already past its target at the first ρ of the grid, so its
        crossing is only bounded above by ``rho_grid[0]``, not measured. A failed window is
        **unresolved below the grid** when the *detection* bound is at the floor, which is not the
        same finding as an absent window (invariants lens I8, 2026-09-24). With only the deflation
        bound at the floor the window is absent: detection is measured above a point where Test A
        already exceeds the bar. This said "both at the floor", and the code used "either"
        (linear lens L2, 2026-09-25).
    discrimination
        ``generator → {aggregate_variance_ratio, spectral_effect, offdiag_effect}``
        at the discrimination ρ / variance scale, for ``inter_egg`` (ii),
        ``variance_inflation`` (iii) and ``sign_balanced`` (v) — the (visibility,
        structure) signature each routes on.
    discrimination_routes
        ``generator → routed outcome`` (1 / 6 / 8, or ``None`` if neither a clean
        visible-with/without-structure nor invisible-with-structure signature).
    discrimination_passed
        ``True`` iff (ii)→1, (iii)→6 and (v)→8.
    conjunction_passed
        ``True`` iff the detection pole, the spectral-summaries breakdown, the
        invisibility pole and a non-empty window all hold.
    passed
        ``conjunction_passed and discrimination_passed``.
    failure_reason
        Human-readable description of any shortfall; ``None`` on full pass.
    criterion
        Structured audit dict written verbatim into the verdict JSON (rules,
        thresholds, and the measured summary).
    n_simulations_per_cell, B
        Echo of the headline runtime parameters.
    config_echo
        Full echo of every keyword argument the runner consumed.
    """

    phase5_power_grid: Mapping[float, float]
    per_summary_power_grid: Mapping[float, Mapping[str, float]]
    phase5_monotonic: bool
    detection_threshold_rho: float | None
    detection_threshold_reason: str | None
    confirming_rho: float | None
    per_summary_at_confirming: Mapping[str, float]
    per_summary_effects: Mapping[str, Mapping[str, float]]
    spectral_identity_passed: bool
    offdiag_sign_passed: bool
    aggregate_typeI_grid: Mapping[float, float]
    deflation_upper_rho: float | None
    aggregate_invisible_passed: bool
    detection_window: tuple[float | None, float | None]
    window_nonempty: bool
    harness_informative: bool
    detection_at_grid_floor: bool
    deflation_at_grid_floor: bool
    discrimination: Mapping[str, Mapping[str, float]]
    discrimination_routes: Mapping[str, int | None]
    discrimination_passed: bool
    conjunction_passed: bool
    passed: bool
    failure_reason: str | None
    criterion: Mapping[str, Any]
    n_simulations_per_cell: int
    B: int
    config_echo: Mapping[str, Any]


#: φ-scaling held at the unscaled kernel for every Outcome-8 control cell: the
#: aggregate-invisibility of generator (v) is kernel-independent (the aggregate
#: path carries no factor signal), and Phase 5 takes no φ-scaling (§6.7).
#:
#: **Shared draws, disclosed (reuse lens R5, 2026-09-25).** c = 1.0 is on
#: ``DEFAULT_C_GRID`` and the default ρ grid equals ``DEFAULT_MAGNITUDE_GRID``, and cell seeds
#: omit the injection (:func:`_seed_for_cell_sim`). So this control's (v) Test-A and Phase-5
#: cells run on the same random streams as the legacy sweep's (ii) cells at the same ρ, and its
#: (ii) and (v) effects and variance-ratio cells share streams within one run. No marginal rate
#: is affected. The two verdicts' Monte Carlo errors are correlated (the review measured +0.48 per
#: replicate on the spectral effect at the defaults, ``docs/controls_runners_review_2026-09-24.md``
#: round 5), and within a run the (v)≡(ii) spectral comparison uses common random numbers,
#: identical baselines included.
_OUTCOME8_C: Final[float] = 1.0


def run_outcome8_control(
    *,
    depth: int = 5,
    T_seconds: int = 900,
    rho_grid: Sequence[float] = DEFAULT_OUTCOME8_RHO_GRID,
    variance_scale: float = DEFAULT_OUTCOME8_VARIANCE_SCALE,
    discrimination_rho: float = DEFAULT_OUTCOME8_DISCRIMINATION_RHO,
    n_simulations_per_cell: int = 200,
    B: int = 10_000,
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_OUTCOME8_N_EGGS,
    alpha_rejection: float = DEFAULT_ALPHA_REJECTION,
    target_power: float = DEFAULT_TARGET_POWER,
    monotonic_tolerance: float = DEFAULT_MONOTONIC_TOLERANCE,
    aggregate_visible_ratio: float = DEFAULT_OUTCOME8_AGGREGATE_VISIBLE_RATIO,
    aggregate_invisible_ratio: float = DEFAULT_OUTCOME8_AGGREGATE_INVISIBLE_RATIO,
    spectral_structure_min: float = DEFAULT_OUTCOME8_SPECTRAL_STRUCTURE_MIN,
    spectral_identity_rel_tol: float = DEFAULT_OUTCOME8_SPECTRAL_IDENTITY_REL_TOL,
    deflation_visibility: float = DEFAULT_OUTCOME8_DEFLATION_VISIBILITY,
    seed: int | None = None,
) -> Outcome8ControlResult:
    """Run the generator-(v) Outcome-8 positive-detection control (§6.8 (v)).

    Implements the §6.8 amendment (2026-06-24): validates the Outcome-8
    *conjunction* on synthetic null data ("tuning-set null data" until amendment
    2026-11-21) and the {1, 6, 8} discrimination.

    1. **Detection pole.** Phase 5's 3-vector MMD power curve on generator (v)
       over ``rho_grid``; the threshold ρ where it reaches ``target_power`` is
       the window's lower bound. All three M_b summaries detect (v)
       (amendment 2026-06-25); the per-summary breakdown records the
       N-amplified spectral radius (identical for (v) and the all-positive
       (ii)) and the opposite-signed off-diagonal mean (−ρ/(N−1) for (v)
       vs +ρ for (ii)).
    2. **Invisibility pole.** The network-path Test A rejection curve on
       generator (v); it stays ≈ α while ρ is small (aggregate-invisible), then
       rises as the (1−ρ) deflation becomes detectable. The ρ where it crosses
       ``deflation_visibility`` is the window's upper bound — *measured*, not
       assumed.
    3. **Discrimination.** At ``discrimination_rho`` (and ``variance_scale``
       for (iii)), the M_b spectral structure and the aggregate variance-ratio
       **proxy** route (ii)→1, (iii)→6, (v)→8. This said the "(Test-A, Phase-5)
       rejection signature" routes; Test A's rejection is not used. The check
       therefore validates how the generators build the aggregate, not the
       Test-A pole, and it is **not** §6.8(v)(c)'s lock-in evidence, which the
       set-level twin supplies (owner, conformance lens F1, amendment 2026-09-25,
       second entry).

    A detectability shortfall (empty window, or threshold never reached) is a
    **reported finding** per §7.4, *not* a calibration failure: it sets
    :attr:`Outcome8ControlResult.passed` to ``False`` with a reason. The aggregator ignores this
    per-window verdict since 2026-09-25; the set-level control's shortfall is the one it reports.

    Parameters
    ----------
    depth, T_seconds
        Phase-5 / Test-A truncation depth and synthetic window duration.
    rho_grid
        ρ values for the detection and invisibility curves. Each in ``[0, 1)``.
    variance_scale
        Per-egg variance scale for generator (iii) in the discrimination
        (``> 0``; routes to Outcome 6).
    discrimination_rho
        ρ for (ii) and (v) in the discrimination; **must lie in** ``rho_grid``
        (the (v) cells are reused from the grid).
    n_simulations_per_cell, B, n_event_paths, n_baseline_paths, n_eggs_per_window
        Per-cell Monte-Carlo budget; ``B`` is the permutation count.
    alpha_rejection, target_power, monotonic_tolerance
        Per-simulation rejection α, power floor for the threshold crossing, and
        the monotonicity tolerance.
    aggregate_visible_ratio, aggregate_invisible_ratio
        Network-aggregate variance-ratio thresholds for the discrimination's
        visibility axis (≥ visible → Outcomes 1/6; ≤ invisible → Outcome 8).
    spectral_structure_min, spectral_identity_rel_tol
        Spectral-effect floor for "structure present" and the relative tolerance
        for the (ii)≈(v) spectral identity — the discrimination-structure check.
    deflation_visibility
        Test-A rejection-rate level marking the aggregate "no longer invisible".
    seed
        Master seed; defaults to :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    Outcome8ControlResult
    """
    master_seed = int(RNG_SEED if seed is None else seed)
    rho_tuple = tuple(float(r) for r in rho_grid)
    if not rho_tuple:
        raise ValueError("rho_grid is empty")
    for r in rho_tuple:
        if not 0.0 <= r < 1.0:
            raise ValueError(f"rho_grid values must lie in [0, 1); got {r}")
    if variance_scale <= 0.0:
        raise ValueError(f"variance_scale must be positive; got {variance_scale}")
    if discrimination_rho not in rho_tuple:
        raise ValueError(
            f"discrimination_rho={discrimination_rho} must lie in rho_grid {sorted(rho_tuple)}"
        )
    if n_simulations_per_cell < 1:
        raise ValueError(f"n_simulations_per_cell must be >= 1; got {n_simulations_per_cell}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError("n_event_paths and n_baseline_paths must each be >= 2")
    require_monotone_tolerance(monotonic_tolerance, name="monotonic_tolerance")  # L7
    if n_eggs_per_window < 2 or n_eggs_per_window % 2:
        # §6.8(v): "half the eggs load +√ρ, half −√ρ", so N is even. At odd N the generator leaves
        # one egg unloaded, and λ_max = 1 + (N−2)ρ, the off-diagonal mean −ρ/N and the variance
        # ratio 1 − (N−1)ρ/N replace the identities this control checks; at N = 3 it failed by
        # construction and read as an Outcome-8 finding (conformance lens F2, 2026-09-25).
        raise ValueError(
            f"n_eggs_per_window must be even and >= 2 for generator (v); got {n_eggs_per_window}"
        )
    if not 0.0 < alpha_rejection < 1.0 or not 0.0 < target_power <= 1.0:
        raise ValueError("alpha_rejection in (0,1) and target_power in (0,1] required")

    sorted_rhos = sorted(rho_tuple)

    def _phase5(injection: Injection, magnitude: float) -> dict[str, float]:
        return _run_phase5_cell(
            injection=injection,
            magnitude=magnitude,
            depth=depth,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            alpha_rejection=alpha_rejection,
            master_seed=master_seed,
        )

    def _test_a(injection: Injection, magnitude: float) -> float:
        return _run_cell(
            injection=injection,
            c=_OUTCOME8_C,
            magnitude_event=magnitude,
            magnitude_baseline=0.0,
            depth=depth,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            alpha_rejection=alpha_rejection,
            master_seed=master_seed,
        ).rejection_rate

    def _effects(injection: Injection, magnitude: float) -> dict[str, float]:
        return _run_phase5_effects(
            injection=injection,
            magnitude=magnitude,
            T_seconds=T_seconds,
            B=B,
            n_event_paths=n_event_paths,
            n_baseline_paths=n_baseline_paths,
            n_eggs_per_window=n_eggs_per_window,
            n_simulations=n_simulations_per_cell,
            master_seed=master_seed,
        )

    # ----- Detection pole: Phase 5 on generator (v) over the ρ grid ----------
    per_summary_power_grid: dict[float, Mapping[str, float]] = {}
    phase5_power_grid: dict[float, float] = {}
    for rho in sorted_rhos:
        per_summary = _phase5("sign_balanced", rho)
        per_summary_power_grid[rho] = per_summary
        phase5_power_grid[rho] = per_summary["joint"]

    joint_powers = [phase5_power_grid[r] for r in sorted_rhos]
    phase5_monotonic = monotone_within(
        joint_powers, tolerance=monotonic_tolerance, n=n_simulations_per_cell
    )
    detection_threshold_rho = _interp_threshold_crossing(sorted_rhos, joint_powers, target_power)
    detection_threshold_reason = (
        None
        if detection_threshold_rho is not None
        else (
            f"Phase-5 power never reaches target_power={target_power:.2f} within the rho grid "
            f"(max observed = {max(joint_powers):.3f})"
        )
    )

    confirming_candidates = [r for r in sorted_rhos if phase5_power_grid[r] >= target_power]
    confirming_rho = confirming_candidates[0] if confirming_candidates else None
    per_summary_at_confirming: Mapping[str, float] = (
        per_summary_power_grid[confirming_rho] if confirming_rho is not None else {}
    )

    # ----- Invisibility pole: Test A on generator (v) over the ρ grid --------
    aggregate_typeI_grid: dict[float, float] = {
        rho: _test_a("sign_balanced", rho) for rho in sorted_rhos
    }
    deflation_upper_rho = _interp_threshold_crossing(
        sorted_rhos,
        [aggregate_typeI_grid[r] for r in sorted_rhos],
        deflation_visibility,
        strict=True,
    )
    aggregate_invisible_passed = (
        confirming_rho is not None and aggregate_typeI_grid[confirming_rho] <= deflation_visibility
    )

    # ----- The detection window ----------------------------------------------
    window_nonempty = detection_threshold_rho is not None and (
        deflation_upper_rho is None or detection_threshold_rho < deflation_upper_rho
    )
    detection_window: tuple[float | None, float | None] = (
        detection_threshold_rho,
        deflation_upper_rho,
    )
    harness_informative = _harness_informative(
        joint_powers, alpha_rejection, n_simulations_per_cell
    )
    detection_at_grid_floor = _at_grid_floor(joint_powers, target_power)
    deflation_at_grid_floor = _at_grid_floor(
        [aggregate_typeI_grid[r] for r in sorted_rhos], deflation_visibility, strict=True
    )

    # ----- The discrimination *structure*: per-summary effect sizes -----------
    # M_b spectral effect (relational structure present?) and off-diagonal sign
    # (+ for (ii), − for (v)) — the measured structure (amendment 2026-06-25).
    # Effect sizes (event−baseline means) carry the sign and the identity that
    # rejection rates cannot. (v) reuses discrimination_rho; (iii) uses variance_scale.
    eff_ii = _effects("inter_egg_correlation", discrimination_rho)
    eff_v = _effects("sign_balanced", discrimination_rho)
    eff_iii = _effects("variance_inflation", variance_scale)
    per_summary_effects: dict[str, Mapping[str, float]] = {
        "inter_egg_correlation": eff_ii,
        "sign_balanced": eff_v,
        "variance_inflation": eff_iii,
    }
    spectral_identity_passed = bool(
        eff_v["spectral_radius"] >= spectral_structure_min
        and eff_ii["spectral_radius"] >= spectral_structure_min
        and eff_iii["spectral_radius"] < spectral_structure_min
        and abs(eff_v["spectral_radius"] - eff_ii["spectral_radius"])
        <= spectral_identity_rel_tol * max(eff_v["spectral_radius"], eff_ii["spectral_radius"])
    )
    offdiag_sign_passed = bool(eff_ii["offdiagonal_mean"] > 0.0 and eff_v["offdiagonal_mean"] < 0.0)

    # ----- The {1, 6, 8} discrimination: (structure, aggregate-visibility) ----
    # Routes on the M_b spectral structure (relational?) and the Monte Carlo
    # aggregate variance-ratio *proxy* (visible to the network variance?) — not on
    # Test A's rejection, which the 2026-06-25 amendment names. This control's Test A
    # is the whole-window echo (C1) and rejects ≤ 0.1 even for a 4× aggregate-variance
    # change, so it cannot route. The triad here checks the generators' aggregate
    # construction; §6.8(v)(c)'s lock-in evidence is the set-level twin's live Test-A
    # pole (owner, conformance lens F1, amendment 2026-09-25, second entry).
    # (v) reuses discrimination_rho; (iii) uses variance_scale.
    disc_specs: dict[Injection, tuple[float, Mapping[str, float]]] = {
        "inter_egg_correlation": (discrimination_rho, eff_ii),
        "variance_inflation": (variance_scale, eff_iii),
        "sign_balanced": (discrimination_rho, eff_v),
    }
    discrimination: dict[str, Mapping[str, float]] = {}
    discrimination_routes: dict[str, int | None] = {}
    for gen, (mag, eff) in disc_specs.items():
        ratio = _aggregate_variance_ratio(
            injection=gen,
            magnitude=mag,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            master_seed=master_seed,
        )
        discrimination[gen] = {
            "aggregate_variance_ratio": ratio,
            "spectral_effect": eff["spectral_radius"],
            "offdiag_effect": eff["offdiagonal_mean"],
        }
        discrimination_routes[gen] = _route_outcome(
            aggregate_visible=ratio >= aggregate_visible_ratio,
            aggregate_invisible=ratio <= aggregate_invisible_ratio,
            has_structure=eff["spectral_radius"] >= spectral_structure_min,
        )
    expected_routes = {
        "inter_egg_correlation": 1,
        "variance_inflation": 6,
        "sign_balanced": 8,
    }
    discrimination_passed = discrimination_routes == expected_routes

    # ----- Overall verdict ----------------------------------------------------
    conjunction_passed = bool(
        phase5_monotonic
        and detection_threshold_rho is not None
        and window_nonempty
        and spectral_identity_passed
        and offdiag_sign_passed
        and aggregate_invisible_passed
    )
    passed = conjunction_passed and discrimination_passed
    reasons: list[str] = []
    if not harness_informative:
        reasons.append(
            "uninformative harness: no grid point's Phase-5 rate on (v) is significantly above "
            f"alpha_rejection = {alpha_rejection} (max {max(joint_powers):.3f}); a harness "
            "defect, not the reported Outcome-8 finding"
        )
    if not phase5_monotonic:
        reasons.append("Phase-5 (v) power curve not monotonic")
    if detection_threshold_rho is None:
        reasons.append(detection_threshold_reason or "no detection threshold")
    if not spectral_identity_passed:
        reasons.append(
            "spectral effect not present-and-identical for (ii)/(v) (or present for (iii))"
        )
    if not offdiag_sign_passed:
        reasons.append("off-diagonal effect not +for (ii) / -for (v)")
    if confirming_rho is None:
        # L5 (linear lens, 2026-09-25): this said "Test A not invisible at the confirming rho"
        # when there was no confirming rho, including for a harness where Test A never rejected.
        reasons.append("Test-A invisibility not assessed: no confirming rho")
    elif not aggregate_invisible_passed:
        reasons.append("Test A not invisible at the confirming rho (deflation or signal leak)")
    if not window_nonempty and harness_informative:
        # L2 (linear lens, 2026-09-25): unresolved only when the DETECTION bound is at the floor,
        # since only then may the crossing lie below the grid. With only the deflation bound there,
        # Test A is past the bar at the first rho and detection is measured above it, so extending
        # the grid downward cannot open a window: that is the absent-window finding. L5: a harness
        # that never rejected is not that finding, so the clause is not added for one.
        if detection_at_grid_floor:
            reasons.append(
                "Outcome-8 detection window unresolved below the rho grid: the detection bound is "
                f"at rho_grid[0] = {sorted_rhos[0]} (deflation at floor: "
                f"{deflation_at_grid_floor}); extend the grid downward"
            )
        else:
            reasons.append("no clean Outcome-8 detection window (reported finding, not a failure)")
    if not discrimination_passed:
        # I1: name the geometry when it, not the data, puts (ii) under the visibility cut. The
        # (ii) ratio's model is 1 + (N−1)ρ (pinned in test_outcome8_control); below the cut, no
        # draw routes (ii) to Outcome 1 except by noise.
        model_ratio_ii = 1.0 + (n_eggs_per_window - 1) * discrimination_rho
        if model_ratio_ii < aggregate_visible_ratio:
            reasons.append(
                f"geometry cannot route (ii) to Outcome 1: its model aggregate variance ratio "
                f"1 + (N-1)rho = {model_ratio_ii:.3f} at N = {n_eggs_per_window}, "
                f"rho = {discrimination_rho} is below aggregate_visible_ratio = "
                f"{aggregate_visible_ratio}"
            )
        reasons.append(f"discrimination misrouted: {discrimination_routes} != {expected_routes}")
    failure_reason = "; ".join(reasons) if reasons else None

    config_echo: dict[str, Any] = {
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        "rho_grid": [float(r) for r in sorted_rhos],
        "variance_scale": float(variance_scale),
        "discrimination_rho": float(discrimination_rho),
        "n_simulations_per_cell": int(n_simulations_per_cell),
        "B": int(B),
        "n_event_paths": int(n_event_paths),
        "n_baseline_paths": int(n_baseline_paths),
        "n_eggs_per_window": int(n_eggs_per_window),
        "alpha_rejection": float(alpha_rejection),
        "target_power": float(target_power),
        "monotonic_tolerance": float(monotonic_tolerance),
        "aggregate_visible_ratio": float(aggregate_visible_ratio),
        "aggregate_invisible_ratio": float(aggregate_invisible_ratio),
        "spectral_structure_min": float(spectral_structure_min),
        "spectral_identity_rel_tol": float(spectral_identity_rel_tol),
        "deflation_visibility": float(deflation_visibility),
        "seed": master_seed,
    }
    criterion: dict[str, Any] = {
        "control": "§6.8(v) — Outcome-8 positive-detection control",
        "rules": {
            "detection_pole": "Phase-5 joint power reaches target_power (all three M_b summaries detect (v))",
            "discrimination_structure": (
                "spectral identity (ii)~(v)>>(iii) and off-diagonal sign +for(ii)/-for(v) "
                "(amendment 2026-06-25)"
            ),
            "invisibility_pole": "Test-A rejection <= deflation_visibility at the confirming rho (measured)",
            "window": "lower = detection threshold rho; upper = deflation-visibility rho; non-empty required",
            "discrimination": (
                "route on (aggregate variance-ratio PROXY, M_b spectral structure): (ii)->1, (iii)->6, "
                "(v)->8; checks the generators' aggregate construction, not the Test-A pole; not "
                "§6.8(v)(c)'s lock-in evidence (amendment 2026-09-25, second entry)"
            ),
            "shortfall_policy": "empty window / no threshold is a reported finding, not a §10 contingency",
        },
        "measured": {
            "detection_threshold_rho": detection_threshold_rho,
            "deflation_upper_rho": deflation_upper_rho,
            "window_nonempty": window_nonempty,
            "harness_informative": harness_informative,
            "detection_at_grid_floor": detection_at_grid_floor,
            "deflation_at_grid_floor": deflation_at_grid_floor,
            "spectral_identity_passed": spectral_identity_passed,
            "offdiag_sign_passed": offdiag_sign_passed,
            "per_summary_effects": {g: dict(e) for g, e in per_summary_effects.items()},
            "per_summary_at_confirming": dict(per_summary_at_confirming),
            "discrimination_routes": discrimination_routes,
        },
    }

    return Outcome8ControlResult(
        phase5_power_grid=phase5_power_grid,
        per_summary_power_grid=per_summary_power_grid,
        phase5_monotonic=phase5_monotonic,
        detection_threshold_rho=detection_threshold_rho,
        detection_threshold_reason=detection_threshold_reason,
        confirming_rho=confirming_rho,
        per_summary_at_confirming=per_summary_at_confirming,
        per_summary_effects=per_summary_effects,
        spectral_identity_passed=spectral_identity_passed,
        offdiag_sign_passed=offdiag_sign_passed,
        aggregate_typeI_grid=aggregate_typeI_grid,
        deflation_upper_rho=deflation_upper_rho,
        aggregate_invisible_passed=aggregate_invisible_passed,
        detection_window=detection_window,
        window_nonempty=window_nonempty,
        harness_informative=harness_informative,
        detection_at_grid_floor=detection_at_grid_floor,
        deflation_at_grid_floor=deflation_at_grid_floor,
        discrimination=discrimination,
        discrimination_routes=discrimination_routes,
        discrimination_passed=discrimination_passed,
        conjunction_passed=conjunction_passed,
        passed=passed,
        failure_reason=failure_reason,
        criterion=criterion,
        n_simulations_per_cell=int(n_simulations_per_cell),
        B=int(B),
        config_echo=config_echo,
    )


def write_outcome8_control_verdict(
    result: Outcome8ControlResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist an :class:`Outcome8ControlResult` to a verdict JSON file.

    Thin wrapper around :func:`gcpsig.controls.runners._verdict.write_verdict`
    that fills in :data:`OUTCOME8_CONTROL_ID`. The keyword overrides exist for
    deterministic tests; production runs leave them at default.
    """
    return write_verdict(
        result,
        path,
        control_id=OUTCOME8_CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


def _route_outcome(
    *,
    aggregate_visible: bool,
    aggregate_invisible: bool,
    has_structure: bool,
) -> int | None:
    """Map an (aggregate-visibility, M_b-structure) signature to its named outcome.

    ``(visible, structure) → 1`` (aggregate-visible inter-egg correlation),
    ``(visible, no-structure) → 6`` (aggregate deviation without coordination),
    ``(invisible, structure) → 8`` (structured correlation invisible to the
    aggregate). Anything else (dead-band visibility, or invisible-without-
    structure) returns ``None``. Visibility is the aggregate variance-ratio
    *proxy*, a seeded Monte Carlo estimate; structure is the M_b spectral effect —
    neither a power-limited rejection rate.
    """
    if aggregate_visible and has_structure:
        return 1
    if aggregate_visible and not has_structure:
        return 6
    if aggregate_invisible and has_structure:
        return 8
    return None


def _aggregate_variance_ratio(
    *,
    injection: Injection,
    magnitude: float,
    T_seconds: int,
    n_eggs_per_window: int,
    master_seed: int,
) -> float:
    """Variance of the network-aggregate z-increment under ``injection`` vs null.

    A seeded Monte Carlo estimate of "aggregate visibility", not a deterministic one: ``> 1`` means
    the generator inflates the scalar network variance (aggregate-visible — Outcomes 1/6), ``≤ 1``
    means it does not ((v)'s balanced factor cancels in the sum, leaving ≈ (1−ρ) — Outcome 8).
    Computed from the per-second network average (z-score → network mean over a long draw), and
    divided by a *separate* Monte Carlo null although ``z_score``'s theoretical standardisation
    and the network average's 1/√N make the null variance exactly 1, so the null draw only adds
    noise (about 1.5% relative at ``T_seconds × 20`` = 18,000 s). (This said "exactly 1/N";
    measured 0.990 at N = 4 and 0.977 at N = 30, 2026-09-27.) It is a model of the aggregate, **not Test A**: §6.8(v)(c)'s
    lock-in evidence reads the set-level twin's live Test-A pole instead (owner, conformance lens
    F1, 2026-09-25). The seed slot is out of band with the cell seeds.
    """
    long_t = T_seconds * 20
    seq = np.random.SeedSequence([int(master_seed), 808, round(magnitude * 1_000_000)])
    inj_seq, null_seq = seq.spawn(2)
    inj_gen: TrialSumGenerator
    if injection == "inter_egg_correlation":
        inj_gen = InterEggCorrelationGenerator(rho=magnitude)
    elif injection == "sign_balanced":
        inj_gen = SignBalancedInterEggGenerator(rho=magnitude)
    elif injection == "variance_inflation":
        inj_gen = VarianceInflationGenerator(variance_scale=magnitude)
    else:  # pragma: no cover - the discrimination only routes (ii)/(iii)/(v)
        raise ValueError(f"unsupported injection for the variance ratio: {injection!r}")
    inj_sums = inj_gen.generate(
        long_t, n_eggs_per_window, seed=int(inj_seq.generate_state(1, dtype=np.uint32)[0])
    )
    null_sums = BinomialNullGenerator().generate(
        long_t, n_eggs_per_window, seed=int(null_seq.generate_state(1, dtype=np.uint32)[0])
    )
    mask = np.ones((long_t, n_eggs_per_window), dtype=bool)
    inj_net = network_average(z_score(inj_sums), mask)
    null_net = network_average(z_score(null_sums), mask)
    return float(inj_net.var() / null_net.var())


def _interp_threshold_crossing(
    xs: list[float], ys: list[float], target: float, *, strict: bool = False
) -> float | None:
    """Lowest ``x`` where the curve ``y(x)`` first reaches ``target``, linearly interpolated.

    Returns ``None`` if ``y`` never reaches ``target`` over the grid. Assumes
    ``xs`` ascending; the curve is treated as roughly monotone (the caller
    checks monotonicity separately). ``strict`` asks for ``y > target`` instead of
    ``y >= target``: the Outcome-8 deflation bound needs it. §6.8(v)(b) calls a Test-A rate
    *at* the 0.10 bar null, and on the k/n lattice a rate of exactly 0.10 is ordinary. On a
    plateau at the bar, ``>=`` put the bound at the plateau's start (invariants lens I6,
    2026-09-24). Where the rate is at the bar at one grid point and then rises, both forms
    interpolate to that point (fraction 0), so the bound is a ρ where Test A is still null; a
    detection threshold landing on it gives a zero-width window, which ``window_nonempty``
    counts as empty, since a window lies *between* its bounds. I6 had claimed more (linear lens
    L3, 2026-09-25). A curve already past ``target`` at ``xs[0]`` returns ``xs[0]``, where the
    crossing may lie below the grid; see :func:`_at_grid_floor`.
    """
    for i, y in enumerate(ys):
        if (y > target) if strict else (y >= target):
            if i == 0:
                return xs[0]
            y_prev, x_prev = ys[i - 1], xs[i - 1]
            if y == y_prev:
                return x_prev
            fraction = (target - y_prev) / (y - y_prev)
            return x_prev + fraction * (xs[i] - x_prev)
    return None


#: The dead-harness test's size (amendment 2026-09-28): a harness is live only if some grid point's
#: rejection count is significant against Binomial(n, α), one-sided exact, Bonferroni over the
#: grid's points. The owner's decision on review finding K3 (controls/runners chunk 4).
HARNESS_SIGNIFICANCE: Final[float] = 0.05


def _harness_informative(powers: Sequence[float], alpha: float, n: int | None) -> bool:
    """Return ``True`` iff some point's rate is significantly above ``alpha``: the harness rejected.

    Each point's rejection count is tested one-sided against Binomial(``n``, ``alpha``) by the
    exact binomial test, and the harness is live if any point's p-value is below
    :data:`HARNESS_SIGNIFICANCE` over the number of points (Bonferroni over the grid). It read
    "the highest power exceeds alpha", which a harness at exactly its null rate satisfies with
    probability 0.9989 at 900 replicates on 11 points: a dead harness was almost always read live
    (review, controls/runners chunk 4, K3; amendment 2026-09-28, the owner's decision). Without a
    replicate count the counts cannot be tested, and the harness is not shown live.

    The one predicate both §6.8(v) controls use: this module's per-window
    :func:`run_outcome8_control` and the set-level ``event_set_calibration``
    ``run_outcome8_verdict_discrimination``. Round 4 (S2) added it to the first only; the set-level
    twin, the one §7.4 records as binding, still read a harness that never rejected as an absent
    window (reuse lens R2, 2026-09-25).

    The bound is the per-test ``alpha``, not a Type-I bound. §9.1's uninformative-selection rule in
    :func:`_select_c_with_tie_break` is bounded by ``alpha_type_i``, "the admitted false-positive
    level", and follows that bound if it is amended (the owner's decision on reuse lens R4,
    2026-09-25). §6.8(v) admits no Type-I rate, so its only null rate is the test's own level.

    Raises
    ------
    ValueError
        If a power is not a count over ``n``.

    References
    ----------
    - The one-sided exact binomial test (``scipy.stats.binomtest``), registered in Appendix A's
      dead-harness row (amendment 2026-09-28).
    - Dunn, O. J. (1961). Multiple comparisons among means. *JASA* 56, 52–64 (the Bonferroni
      level α/m over the grid's points).
    """
    if not powers or n is None or n < 1:
        return False
    level = HARNESS_SIGNIFICANCE / len(powers)
    # Read at 1e-6 until 2026-10-30, the tolerance ``lattice_counts`` had replaced three days
    # before this rule landed, so one curve's powers were counts here and off-lattice to the
    # monotone rule (the ``controls/`` round, chunk 1, lens 5, R3).
    counts = lattice_counts(list(powers), n)
    if counts is None:
        raise ValueError(f"powers {list(powers)!r} are not counts over n = {n}")
    return any(stats.binomtest(k, n, alpha, alternative="greater").pvalue < level for k in counts)


def _at_grid_floor(ys: list[float], target: float, *, strict: bool = False) -> bool:
    """Report whether the curve is already past ``target`` at the first grid point.

    Then :func:`_interp_threshold_crossing` returns ``xs[0]``, and the crossing is only bounded
    above by it. The set-level sibling ``event_set_calibration.interpolate_crossing`` reports the
    same case as ``at_grid_floor`` (invariants lens I8, 2026-09-24).
    """
    return bool(ys) and ((ys[0] > target) if strict else (ys[0] >= target))


# ---------------------------------------------------------------------------
# Internal: one cell (n_simulations Test A invocations)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _CellOutcome:
    rejection_rate: float
    mean_mmd_squared: float
    n_simulations: int


def _run_cell(
    *,
    injection: Injection,
    c: float,
    magnitude_event: float,
    magnitude_baseline: float,
    depth: int,
    T_seconds: int,
    B: int,
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    alpha_rejection: float,
    master_seed: int,
) -> _CellOutcome:
    """Run ``n_simulations`` Test A invocations for one (c, magnitude) cell.

    For each sim, derives the cell-sim ``SeedSequence`` per the
    module docstring's seeding scheme, generates fresh event /
    baseline path samples from the ``injection`` generator, and calls
    Test A on the network-aggregate path. Rejection is ``p < alpha_rejection``.
    """
    n_reject = 0
    mmd_sum = 0.0
    # The seeding-scheme entropy includes only the *event* magnitude — the
    # baseline always uses the null (magnitude = 0). That keeps the cell key
    # one-dimensional and avoids a redundant axis in the entropy vector; the
    # baseline_seq spawned from cell_sim_seq covers the null generator's
    # randomness.
    for sim_index in range(n_simulations):
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=c,
            magnitude=magnitude_event,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)
        event_paths = _generate_paths(
            injection=injection,
            magnitude=magnitude_event,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_paths = _generate_paths(
            injection=injection,
            magnitude=magnitude_baseline,
            n_paths=n_baseline_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=baseline_seq,
        )
        test_a_seed = int(test_a_seq.generate_state(1, dtype=np.uint32)[0])
        result = _run_test_a_unchecked_window_size(
            event_paths,
            baseline_paths,
            depth=depth,
            T_seconds=T_seconds,
            c_phi=c,
            kernel="linear",
            B=B,
            seed=test_a_seed,
        )
        if result.p_value < alpha_rejection:
            n_reject += 1
        mmd_sum += float(result.mmd_squared)

    return _CellOutcome(
        rejection_rate=n_reject / n_simulations,
        mean_mmd_squared=mmd_sum / n_simulations,
        n_simulations=n_simulations,
    )


#: SeedSequence c-slot used by the Phase-5 arm so its cells never collide
#: with a Phase-3 cell. An out-of-band marker: φ-scaling c is ~1–3, so no
#: realistic ``c_grid`` reaches ``1e9`` (and ``SeedSequence`` requires the
#: slot be a non-negative integer, ruling out a negative sentinel).
_PHASE5_SEED_SLOT: Final[float] = 1_000_000_001.0

#: Distinct slot for the Phase-5 *effect-size* arm (the discrimination-structure
#: check), so its cells never collide with the rejection-rate Phase-5 cells.
_PHASE5_EFFECTS_SEED_SLOT: Final[float] = 1_000_000_002.0


def _run_phase5_cell(
    *,
    injection: Injection,
    magnitude: float,
    depth: int,
    T_seconds: int,
    B: int,
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    alpha_rejection: float,
    master_seed: int,
) -> dict[str, float]:
    """Phase-5 M_b rejection rates (per-summary + joint) for one cell.

    Each simulation builds a fresh set of ``n_event_paths`` event windows
    (the ``injection`` generator at ``magnitude``) and ``n_baseline_paths``
    null baseline windows, runs :func:`gcpsig.network.phase5.run_phase5`,
    and counts a rejection (``p < alpha_rejection``) for each of the four
    reported p-values. The returned mapping has keys ``offdiagonal_mean``,
    ``spectral_radius``, ``participation_ratio`` and ``joint`` — the
    ``joint`` entry is the headline power; the three per-summary entries are
    the contribution breakdown the Outcome-8 control needs (all three M_b
    summaries reject under (v); the discrimination is the spectral identity
    (v)≈(ii) and the opposite-signed off-diagonal mean — amendment 2026-06-25).
    No c dimension: Phase 5 takes the unscaled kernel (amendment item 4).
    """
    counts = {"offdiagonal_mean": 0, "spectral_radius": 0, "participation_ratio": 0, "joint": 0}
    for sim_index in range(n_simulations):
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=_PHASE5_SEED_SLOT,
            magnitude=magnitude,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, phase5_seq = cell_sim_seq.spawn(3)
        event_windows = _generate_windows(
            injection=injection,
            magnitude=magnitude,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_windows = _generate_windows(
            injection=injection,
            magnitude=0.0,
            n_paths=n_baseline_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=baseline_seq,
        )
        phase5_seed = int(phase5_seq.generate_state(1, dtype=np.uint32)[0])
        result = run_phase5(
            event_windows,
            baseline_windows,
            depth=depth,
            B=B,
            seed=phase5_seed,
            exploratory_reason="§9/§6.8 power-sweep calibration replicate — a rejection-rate cell, "
            "not a reported Phase-5 verdict",
            # One egg count, every second valid: the registered triple is §6.7's standardised
            # one's limit there (amendment 2026-11-27).
            null_draws=None,
        )
        p_values = result.primary_p_values
        for key in counts:
            if p_values[key] < alpha_rejection:
                counts[key] += 1
    return {key: counts[key] / n_simulations for key in counts}


def _run_phase5_effects(
    *,
    injection: Injection,
    magnitude: float,
    T_seconds: int,
    B: int,
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    master_seed: int,
) -> dict[str, float]:
    """Mean per-summary **effect** (event−baseline mean) over ``n_simulations`` runs.

    Returns ``{summary → mean effect}`` for the three M_b summaries. The signed
    effect sizes — which the rejection rate cannot supply — drive the Outcome-8
    discrimination-structure check (spectral identity + off-diagonal sign;
    amendment 2026-06-25): on M_b the spectral effect is N-amplified and
    identical for (ii)/(v), while the off-diagonal effect is +ρ for (ii) and
    −ρ/(N−1) for (v). Uses a distinct seed slot from the rejection-rate cells.
    """
    keys = ("offdiagonal_mean", "spectral_radius", "participation_ratio")
    sums = dict.fromkeys(keys, 0.0)
    for sim_index in range(n_simulations):
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=_PHASE5_EFFECTS_SEED_SLOT,
            magnitude=magnitude,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, phase5_seq = cell_sim_seq.spawn(3)
        event_windows = _generate_windows(
            injection=injection,
            magnitude=magnitude,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_windows = _generate_windows(
            injection=injection,
            magnitude=0.0,
            n_paths=n_baseline_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=baseline_seq,
        )
        phase5_seed = int(phase5_seq.generate_state(1, dtype=np.uint32)[0])
        result = run_phase5(
            event_windows,
            baseline_windows,
            B=B,
            seed=phase5_seed,
            exploratory_reason="§6.8(v) power-sweep calibration replicate — an effect-size cell, "
            "not a reported Phase-5 verdict",
            # One egg count, every second valid: the registered triple is §6.7's standardised
            # one's limit there, and these cells read its summaries' raw means (amendment
            # 2026-11-27).
            null_draws=None,
        )
        summaries = {
            "offdiagonal_mean": result.offdiagonal_mean,
            "spectral_radius": result.spectral_radius,
            "participation_ratio": result.participation_ratio,
        }
        for key, summary in summaries.items():
            sums[key] += summary.event_mean - summary.baseline_mean
    return {key: sums[key] / n_simulations for key in keys}


def _seed_for_cell_sim(
    *,
    master_seed: int,
    c: float,
    magnitude: float,
    sim_index: int,
) -> np.random.SeedSequence:
    """Per-cell-per-simulation SeedSequence per the module docstring.

    The key is (seed, c, magnitude, sim) and **not the injection**: two generators at the same
    (c, magnitude) draw from the same streams. That is disclosed at :data:`_OUTCOME8_C`, where it
    matters, and pinned by a test (reuse lens R5, 2026-09-25).
    """
    c_int = round(c * 1_000_000)
    delta_int = round(magnitude * 1_000_000)
    return np.random.SeedSequence([int(master_seed), c_int, delta_int, int(sim_index)])


# ---------------------------------------------------------------------------
# Internal: path generation
# ---------------------------------------------------------------------------


#: Fixed epoch for synthetic Phase-5 windows. The §6.7 statistic is
#: time-translation invariant, so the absolute value is immaterial; it is
#: pinned only so windows compare equal across runs.
_PHASE5_WINDOW_START: Final[datetime] = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _generate_window_trial_sums(
    *,
    injection: Injection,
    magnitude: float,
    n_paths: int,
    T_seconds: int,
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_paths, n_eggs)`` trial sums for ``n_paths`` windows.

    The relational generators — (ii) inter-egg correlation, (v) sign-balanced
    inter-egg correlation — couple eggs *within* a window, so each path must be
    drawn independently: a single flat ``(T, n_paths * n_eggs)`` draw would
    induce correlation across the whole block, not within each window.
    Null and mean-shift eggs are mutually independent, so they keep the flat
    draw + reshape, which also leaves the null-cell seeding byte-identical to
    the pre-retarget runner (so the §6.8.1/§6.8.2 uniformity controls that reuse
    it are unperturbed). Generator (iii) variance inflation has independent eggs
    too, but takes the per-path path for a uniform injection interface (the draw
    is distributionally identical to a flat one). Generator (iv) shared volatility
    must take it: its σ(t) is shared by a window's eggs, and a flat draw would share
    it across windows as well (the K4 set-level build, 2026-09-27).

    Under ``"variance_inflation"`` the ``magnitude`` is the per-egg variance
    *scale* (``> 0``, e.g. ``1.5``), not a correlation ``ρ``. Under
    ``"shared_volatility"`` it is the log-volatility's standard deviation ω.
    """
    if magnitude == 0.0 or injection == "mean_shift":
        gen: BinomialNullGenerator | MeanShiftGenerator = (
            BinomialNullGenerator()
            if magnitude == 0.0
            else MeanShiftGenerator(delta_sigma=magnitude)
        )
        flat_eggs = n_paths * n_eggs_per_window
        flat_seed = int(seed_seq.generate_state(1, dtype=np.uint32)[0])
        trial_sums = gen.generate(n_seconds=T_seconds, n_eggs=flat_eggs, seed=flat_seed)
        return trial_sums.reshape(T_seconds, n_paths, n_eggs_per_window)
    per_path_gen: TrialSumGenerator
    if injection == "inter_egg_correlation":
        per_path_gen = InterEggCorrelationGenerator(rho=magnitude)
    elif injection == "sign_balanced":
        per_path_gen = SignBalancedInterEggGenerator(rho=magnitude)
    elif injection == "variance_inflation":
        per_path_gen = VarianceInflationGenerator(variance_scale=magnitude)
    elif injection == "shared_volatility":
        per_path_gen = SharedVolatilityGenerator(sigma_log_sd=magnitude)
    elif injection in BURST_SECONDS:
        per_path_gen = BurstInterEggCorrelationGenerator(
            rho=magnitude, burst_seconds=BURST_SECONDS[injection]
        )
    elif injection == "fluctuation":
        per_path_gen = FluctuatingInterEggCorrelationGenerator(
            rho=magnitude, sigma=FLUCTUATION_SIGMA, phi=FLUCTUATION_PHI
        )
    else:  # pragma: no cover - mean_shift / null are handled above
        raise ValueError(f"unsupported injection for a per-path draw: {injection!r}")
    path_seeds = seed_seq.spawn(n_paths)
    blocks = [
        per_path_gen.generate(
            n_seconds=T_seconds,
            n_eggs=n_eggs_per_window,
            seed=int(s.generate_state(1, dtype=np.uint32)[0]),
        )
        for s in path_seeds
    ]
    return np.stack(blocks, axis=1)


def _generate_paths(
    *,
    injection: Injection,
    magnitude: float,
    n_paths: int,
    T_seconds: int,
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
) -> list[npt.NDArray[np.float64]]:
    """Whole-window network-aggregate lead-lag paths: §5.1's **m = 1 echo**, not its Test A feature.

    z-score → network-average (``valid_mask = True`` everywhere since synthetic data has no NaN)
    → origin-restarted cumulative sum → time-augment → lead-lag, one path per whole window. Since
    the 2026-08-19 amendment, §5.1's Test A feature is the sub-path expected signature at
    τ_s* = 3 s. The whole-window (m = 1) signature is "a descriptive supplementary echo with no
    confirmatory role". Measured 2026-09-24: the features this runner feeds Test A equal the m = 1
    echo byte for byte, and differ from the τ_s* = 3 s feature by up to ~6×10⁶ in a coordinate.
    This docstring said "Per §5.1" without the distinction (claims lens C1). ``uniformity`` reused
    these paths for §6.8.1/§6.8.2 until 2026-09-26, when it moved to §5.1's feature through
    :func:`_generate_window_trial_sums` (controls/runners chunk 3, K1 and seams S5).
    """
    reshaped = _generate_window_trial_sums(
        injection=injection,
        magnitude=magnitude,
        n_paths=n_paths,
        T_seconds=T_seconds,
        n_eggs_per_window=n_eggs_per_window,
        seed_seq=seed_seq,
    )
    return [_synthetic_network_path(reshaped[:, i, :], T=float(T_seconds)) for i in range(n_paths)]


def _generate_windows(
    *,
    injection: Injection,
    magnitude: float,
    n_paths: int,
    T_seconds: int,
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
) -> list[Window]:
    """Per-egg :class:`Window` objects for the Phase-5 M_b primary.

    Same trial sums as :func:`_generate_paths` would network-average, but
    handed to Phase 5 per-egg (it consumes the egg paths, not the aggregate).
    """
    reshaped = _generate_window_trial_sums(
        injection=injection,
        magnitude=magnitude,
        n_paths=n_paths,
        T_seconds=T_seconds,
        n_eggs_per_window=n_eggs_per_window,
        seed_seq=seed_seq,
    )
    return _windows_from_trial_sums(reshaped)


def _windows_from_trial_sums(reshaped: npt.NDArray[np.floating]) -> list[Window]:
    """Wrap a ``(T, n_paths, N)`` synthetic trial-sum draw as ``n_paths`` all-valid Windows.

    The one synthetic-``Window`` constructor, so every synthetic control reaches §5.1's feature
    through :func:`gcpsig.paths.features.stack_window_features` — the path the primary reads —
    rather than a copy of its steps (``controls/runners`` review, chunk 3, reuse R1: two copies
    of ``network_z_series`` → sub-path feature fed §6.8.1/§6.8.2 and §6.8.4, pinned by nothing).
    """
    T_seconds, n_paths, n_eggs = reshaped.shape
    egg_ids = tuple(range(1, n_eggs + 1))
    mask = np.ones((T_seconds, n_eggs), dtype=bool)
    return [
        Window(
            t_start=_PHASE5_WINDOW_START,
            duration_seconds=T_seconds,
            egg_ids=egg_ids,
            trial_sums=reshaped[:, i, :],
            valid_mask=mask,
        )
        for i in range(n_paths)
    ]


def _synthetic_network_path(
    trial_sums: npt.NDArray[np.float32],
    *,
    T: float,
) -> npt.NDArray[np.float64]:
    """Synthetic counterpart to :meth:`gcpsig.paths.window.Window.network_path`.

    Synthetic data has no NaN, so ``valid_mask`` is all True and the
    network-average normalisation count is ``n_eggs`` everywhere.
    Otherwise the pipeline is bit-identical to ``Window.network_path``
    (§5.1: z-score → network-average → origin-restarted cumulative-sum →
    time-augment → lead-lag) — the last three steps being the shared
    :func:`gcpsig.paths.transforms.lift_to_path`, so the two cannot
    silently diverge again. They had: this function kept its own copy of
    the lift and so missed the 2026-08-19 origin restart along with both
    ``Window`` constructors (amendment 2026-08-24). The bit-identity claim
    is now pinned by ``tests/controls/runners/test_power_sweep.py``.
    """
    z = z_score(trial_sums)
    mask = np.ones_like(z, dtype=bool)
    net = network_average(z, mask)
    return lift_to_path(net, T=T)


# ---------------------------------------------------------------------------
# Internal: §9.1 selection
# ---------------------------------------------------------------------------


#: The level of §9.1's Type-I gate's binomial test (amendment 2026-11-28, second entry), as
#: Appendix A's null-control conjunct reads a Type-I rate.
TYPE_I_GATE_SIGNIFICANCE: Final[float] = 0.05


def type_i_admissible(type_i_rate: float, n: int, alpha_type_i: float) -> bool:
    """Return whether §9.1's Type-I gate admits a c whose null arm rejected at ``type_i_rate``.

    The one-sided exact binomial test of the ``k = type_i_rate · n`` null rejections against
    Binomial(n, ``alpha_type_i``), at :data:`TYPE_I_GATE_SIGNIFICANCE`; the c is excluded when it
    rejects (amendment 2026-11-28, second entry).

    Raises
    ------
    ValueError
        If ``n`` is below 1, or ``type_i_rate`` is not a count over ``n`` replicates.
    """
    if n < 1:
        raise ValueError(f"n must be at least 1; got {n}")
    k = round(type_i_rate * n)
    if not 0 <= k <= n or not math.isclose(k / n, type_i_rate, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError(f"a Type-I rate of {type_i_rate} is not a count over {n} replicates")
    p = stats.binomtest(k, n, alpha_type_i, alternative="greater").pvalue
    return bool(p >= TYPE_I_GATE_SIGNIFICANCE)


def _select_c_with_tie_break(
    *,
    c_grid: tuple[float, ...],
    type_i_by_c: Mapping[float, float],
    power_at_selection_delta: Mapping[float, float],
    n_simulations_per_cell: int,
    alpha_type_i: float,
    rejections_by_c: Mapping[float, Sequence[bool]] | None = None,
) -> tuple[float | None, str | None, tuple[float, ...]]:
    """§9.1 constrained argmax with 2-SE tie-break.

    The Type-I constraint (amendment 2026-11-28, second entry) admits a c unless the one-sided
    exact binomial test of its null rejections against Binomial(n, ``alpha_type_i``) rejects at
    :data:`TYPE_I_GATE_SIGNIFICANCE`: the reading Appendix A gives a null control's Type-I rate.
    At §9.1's floor of 1,900 replicates a c is excluded at 112 rejections or more. Until then it
    admitted ``type_i <= alpha_type_i``, which a super-uniform permutation test straddles by
    construction, excluding an exactly calibrated c in about half of runs
    (``docs/phase6_diagnostics.md`` 2026-08-24). Both arms of every caller draw
    ``n_simulations_per_cell`` replicates, so a rate is read as ``k / n_simulations_per_cell``.

    ``rejections_by_c`` gives each replicate's reject / no-reject decision at every c, in
    replicate order, when every c was scored on the **same** draws — as
    ``event_set_calibration.run_c_selection`` does. The tie band is then the **paired** standard
    error of the difference, which §9.1 names since the 2026-09-24 amendment (owner's decision on
    review finding K5). Without it the per-c estimates are taken as independent — correct only for
    a caller whose c cells use independent draws, as the legacy per-small-set sweep's per-cell
    seeds do.

    Returns
    -------
    (selected_c, failure_reason, tie_set)
        ``selected_c`` is ``None`` and ``failure_reason`` is set iff no c in ``c_grid``
        passes the Type-I gate, or no such c's power exceeds ``alpha_type_i`` (an uninformative
        selection; amendment 2026-09-24, its bound unchanged by amendment 2026-11-28).
        ``tie_set`` is the sorted tuple of c values within 2 SE of
        the argmax, or empty when selection fails.

    Raises
    ------
    ValueError
        If ``rejections_by_c`` disagrees with ``power_at_selection_delta`` or with
        ``n_simulations_per_cell`` for any c: the two are one quantity from one producer, and a
        tie band computed from outcomes that are not the powers' would be silently wrong. Also if
        a Type-I rate is not a count over ``n_simulations_per_cell`` replicates.

    References
    ----------
    Agresti, A. (2013). *Categorical Data Analysis*, 3rd ed., Wiley — the variance of a
    difference of dependent (matched-pairs) proportions, the McNemar setting.
    """
    if rejections_by_c is not None:
        for c in c_grid:
            if c not in rejections_by_c:
                # Was a bare KeyError, not the documented ValueError (claims lens, 2026-09-24).
                raise ValueError(f"rejections_by_c has no per-replicate decisions for c = {c}")
            flags = rejections_by_c[c]
            if len(flags) != n_simulations_per_cell or not math.isclose(
                sum(flags) / n_simulations_per_cell,
                power_at_selection_delta[c],
                rel_tol=0.0,
                abs_tol=1e-12,
            ):
                raise ValueError(
                    f"rejections_by_c[{c}] ({sum(flags)} of {len(flags)}) does not match "
                    f"power {power_at_selection_delta[c]} over {n_simulations_per_cell} replicates"
                )
    candidates = [
        c for c in c_grid if type_i_admissible(type_i_by_c[c], n_simulations_per_cell, alpha_type_i)
    ]
    if not candidates:
        worst = max(type_i_by_c.values())
        return (
            None,
            (
                f"no c passes the Type-I gate (one-sided exact binomial against "
                f"Binomial(n, {alpha_type_i:.3f}) at {TYPE_I_GATE_SIGNIFICANCE}); "
                f"observed Type-I rates: "
                + ", ".join(f"c={c}: {type_i_by_c[c]:.3f}" for c in c_grid)
                + f" (worst {worst:.3f})"
            ),
            (),
        )
    powers = {c: power_at_selection_delta[c] for c in candidates}
    p_max = max(powers.values())
    # I4 (owner's decision, amendment 2026-09-24): a selection in which no admissible c detects the
    # injection above the admitted false-positive level carries no information, and fails. Before,
    # a harness that could not reject at all (every power and Type-I 0.0) "selected" the smallest c.
    # The bound is the Type-I bound, not the per-test alpha, and moves with it if §9.1's Type-I gate
    # is amended; an amendment to that gate must list this rule (owner, reuse lens R4, 2026-09-25).
    if p_max <= alpha_type_i:
        return (
            None,
            (
                f"uninformative selection: the highest power among admissible c is {p_max:.3f}, "
                f"not above alpha_type_i = {alpha_type_i:.3f}; no c detects the injection above "
                "the admitted false-positive level"
            ),
            (),
        )
    # I2 (owner's decision, amendment 2026-09-24): every c at the top power is "the maximum", and
    # a c is tied if it is within 2 SE of ANY of them. Pairing against one chosen maximiser made
    # the tie set depend on the grid's order.
    maximisers = [c for c, p in powers.items() if p == p_max]
    tied: list[float] = []
    for c, p in powers.items():
        if rejections_by_c is None:
            is_tied = _independent_tied(p, p_max, n_simulations_per_cell)
        else:
            is_tied = any(_paired_tied(rejections_by_c[c], rejections_by_c[m]) for m in maximisers)
        if is_tied:
            tied.append(c)
    tied_sorted = tuple(sorted(tied))
    return tied_sorted[0], None, tied_sorted


# Each 2-SE band has ONE variance expression, read by both the tie predicate that decides and the SE
# that is reported. Before 2026-09-25 each band existed twice: the predicate (which decides) and the
# SE function (which carried the docstring and the closed-form tests). A floor removed from the
# predicate, or the paired form's −e² term dropped, passed every test (reuse lens R3, M2/M4), while
# the same edit to the SE function reached no decision.


def _indep_var_num(k: float, n: int) -> float:
    """``n³ ×`` one proportion's floored variance: ``max(k(n − k), n)`` for ``k = p̂·n`` rejections.

    ``k(n − k)/n³ = p̂(1 − p̂)/n`` is the binomial variance, and the floor ``n/n³ = 1/n²`` is one
    rejection's worth at sample size ``n``. It is this code's convention, not a cited method. It
    binds only at ``k ∈ {0, 1, n − 1, n}``, and it changes a tie in exactly two cells, at n = 200
    and at n = 2,000: a saturated estimate against one four rejections away, (0, 4) and
    (n − 4, n), which it ties. Two saturated estimates at the same value tie without it, and at
    opposite values separate with it (enumerated; conformance lens, 2026-09-25). This docstring
    had said the floor stops two saturated estimates looking "infinitely distinguishable".
    """
    return max(k * (n - k), n)


def _discordant(a: Sequence[bool], b: Sequence[bool]) -> tuple[int, int, int]:
    """``(n, e, d)`` for two decision vectors on the same draws: ``e = n10 − n01``, ``d = n10 + n01``."""
    if len(a) != len(b) or not a:
        raise ValueError(
            f"paired outcomes must be the same non-zero length; got {len(a)}, {len(b)}"
        )
    n10 = sum(1 for x, y in zip(a, b, strict=True) if x and not y)
    n01 = sum(1 for x, y in zip(a, b, strict=True) if y and not x)
    return len(a), n10 - n01, n10 + n01


def _paired_var_num(n: int, e: int, d: int) -> int:
    """``n³ ×`` the paired variance of ``p̂_a − p̂_b``: ``d·n − e²``.

    That is ``[d/n − (e/n)²]/n`` times ``n³``; see :func:`_paired_se_of_difference`.
    """
    return d * n - e * e


def _paired_tied(a: Sequence[bool], b: Sequence[bool]) -> bool:
    """``|p̂_a − p̂_b| <= 2 × paired SE``, decided in exact integer arithmetic.

    The gap is ``|e|/n`` and the variance ``_paired_var_num/n³``, so the condition is
    ``e²·n <= 4·_paired_var_num``. In floating point, a gap of exactly 2 SE was judged by rounding:
    18 of 75 such configurations at n = 100 came out "not tied", depending on a count the rule
    never references (invariants lens I5, 2026-09-24).

    **Relation to McNemar's test.** Written out, the condition is ``e² <= 4d·n/(n + 4)``. McNemar's
    asymptotic test at the same 2-SE level uses the null variance ``d/n²`` and ties iff
    ``e² <= 4d``. The two differ only where ``e²`` lies in ``(4dn/(n + 4), 4d]``: 22 of the cells
    with ``d <= 400`` at the production n = 2,000, twenty with ``e² = 4d`` exactly (a 4–0 split is
    one) and two with ``e² = 4d − 3``, where this band separates and McNemar's ties. The mid-p McNemar test agrees with the
    asymptotic one on every such cell; the exact conditional test ties many more (382), which is
    its known conservatism, not a defect of this band (Fagerland, Lydersen & Laake 2013, *BMC Med.
    Res. Methodol.* 13:91). The recorded selection is at least 201 discordant pairs from any tie.
    Checked and disclosed, not changed: §9.1 names "the paired standard error of the difference",
    and this is it (conformance lens F3, 2026-09-25).
    """
    n, e, d = _discordant(a, b)
    return e * e * n <= 4 * _paired_var_num(n, e, d)


def _independent_tied(p1: float, p2: float, n: int) -> bool:
    """``|p1 − p2| <= 2 × _se_of_difference(p1, p2, n)``, in integers when the p are counts over n.

    The condition is ``(a − b)²·n <= 4(_indep_var_num(a, n) + _indep_var_num(b, n))`` for counts
    ``a = p1·n`` and ``b = p2·n``. Powers that are not ``k/n`` (hand-built inputs) fall back to the
    floating-point form (invariants lens I5, 2026-09-24).
    """
    counts = lattice_counts([p1, p2], n)
    if counts is None:
        return abs(p1 - p2) <= 2.0 * _se_of_difference(p1, p2, n)
    a, b = counts
    return (a - b) ** 2 * n <= 4 * (_indep_var_num(a, n) + _indep_var_num(b, n))


def _paired_se_of_difference(a: Sequence[bool], b: Sequence[bool]) -> float:
    """SE of ``p̂_a − p̂_b`` when both proportions are estimated on the **same** ``n`` draws.

    With ``n10`` draws where only ``a`` rejects and ``n01`` where only ``b`` does, the plug-in
    variance of the difference is ``[(n10 + n01)/n − ((n10 − n01)/n)²] / n``. Only the discordant
    draws carry information about the difference, so the band is tighter than the independent
    form whenever the two decisions are positively correlated. Identical outcomes give 0, and a
    difference of exactly 0 is then tied, as it should be. Reported, not decided on:
    :func:`_paired_tied` applies the same :func:`_paired_var_num`.

    References
    ----------
    Agresti, A. (2013). *Categorical Data Analysis*, 3rd ed., Wiley — the variance of a
    difference of dependent (matched-pairs) proportions, the McNemar setting.
    """
    n, e, d = _discordant(a, b)
    return math.sqrt(max(_paired_var_num(n, e, d), 0) / n**3)


def _se_of_difference(p1: float, p2: float, n: int) -> float:
    """Compute SE of the difference of two independent binomial proportions.

    Uses the plug-in form ``sqrt(p̂(1−p̂)/n + p̂*(1−p̂*)/n)``, each per-estimate variance floored at
    one rejection's worth, ``1/n²`` (:func:`_indep_var_num`, which says what the floor changes).
    It decides only off the ``k/n`` lattice; on it, :func:`_independent_tied` applies the same
    variance to the counts.
    """
    return math.sqrt((_indep_var_num(p1 * n, n) + _indep_var_num(p2 * n, n)) / n**3)


# ---------------------------------------------------------------------------
# Internal: §9.2 effect-size threshold
# ---------------------------------------------------------------------------


def _compute_effect_size_threshold(
    *,
    sorted_deltas: list[float],
    powers_at_c: list[float],
    mean_mmds_at_c: list[float],
    target_power: float,
) -> tuple[float | None, str | None]:
    """§9.2 threshold by linear interpolation between adjacent δ points.

    Returns ``(threshold, failure_reason)``. ``threshold`` is ``None``
    and ``failure_reason`` is set iff the power curve never reaches
    ``target_power`` within the δ grid (extrapolation guard).
    """
    if all(p < target_power for p in powers_at_c):
        return None, (
            f"power never reaches target_power={target_power:.2f} within delta grid "
            f"(max observed = {max(powers_at_c):.3f})"
        )
    for i, p in enumerate(powers_at_c):
        if p >= target_power:
            if i == 0:
                return mean_mmds_at_c[0], None
            p_prev = powers_at_c[i - 1]
            p_curr = p
            if p_curr == p_prev:
                fraction = 0.5
            else:
                fraction = (target_power - p_prev) / (p_curr - p_prev)
            m_prev = mean_mmds_at_c[i - 1]
            m_curr = mean_mmds_at_c[i]
            return m_prev + fraction * (m_curr - m_prev), None
    # Unreachable: the all-below-target guard above covers this.
    return None, "no crossing detected (logic error)"


# ---------------------------------------------------------------------------
# Internal: §6.8.3 synthetic injection
# ---------------------------------------------------------------------------


def _check_synthetic_injection(
    *,
    sorted_deltas: list[float],
    powers_at_c: list[float],
    monotonic_tolerance: float,
    n_simulations: int,
    target_delta_sigma: float,
    target_power: float,
) -> tuple[bool, str | None, bool, float | None]:
    """§6.8.3: monotonic non-decreasing power + power(target_δ) ≥ target_power.

    Monotonicity is :func:`~gcpsig.controls.calibration_utils.monotone_within`, exact on the
    counts over ``n_simulations`` (reuse lens R1, 2026-09-25).

    Returns ``(passed, failure_reason, monotonic, power_at_target_delta)``.
    """
    monotonic = monotone_within(powers_at_c, tolerance=monotonic_tolerance, n=n_simulations)

    if target_delta_sigma not in sorted_deltas:
        return (
            False,
            f"target_delta_sigma={target_delta_sigma} not in delta_grid {sorted_deltas}",
            monotonic,
            None,
        )
    idx = sorted_deltas.index(target_delta_sigma)
    p_at_target = powers_at_c[idx]
    power_passes = p_at_target >= target_power

    if monotonic and power_passes:
        return True, None, True, p_at_target
    reasons: list[str] = []
    if not monotonic:
        reasons.append(f"power curve not monotonic (tolerance {monotonic_tolerance})")
    if not power_passes:
        reasons.append(
            f"power at δ={target_delta_sigma} = {p_at_target:.3f} < target_power={target_power}"
        )
    return False, "; ".join(reasons), monotonic, p_at_target


# ---------------------------------------------------------------------------
# Misc helpers
# ---------------------------------------------------------------------------


def _require_in_grid(value: float, grid: tuple[float, ...], *, name: str) -> None:
    """Raise if ``value`` is not **exactly** an element of ``grid``.

    Exact because every later use is an exact lookup (``simulation_grid[(c, value)]``,
    ``value in sorted_deltas``). A 1e-12 tolerance let ``0.3 * 3`` pass for ``0.9`` and then either
    fail the §6.8.3 gate silently, or raise ``KeyError`` after the whole Phase-3 grid had run
    (invariants lens I3, 2026-09-24).
    """
    if value not in grid:
        raise ValueError(f"{name}={value} must be one of magnitude_grid={list(grid)}")
