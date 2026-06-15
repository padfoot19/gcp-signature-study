"""§9.1 + §9.2 + §6.8.3 joint power-sweep calibration runner.

Composes three pre-registration steps that all consume the same
synthetic-injection simulation grid into a single end-to-end runner. The
injected effect is **generator (ii)** (inter-egg correlation) by default —
the calibration target per the 2026-06-01 amendment item 4 (generator (i)
mean-shift is kept as a runnable reference arm via ``injection``). Each
magnitude is pushed through both the Phase-3 network-aggregate Test A and
the Phase-5 C⁽¹⁾ primary; φ-scaling applies only to Phase 3.

* **§9.1 — φ-scaling parameter ``c`` selection.** For each candidate
  ``c`` in ``c_grid``, run a pseudorandom-null Type-I sweep and a
  synthetic-injection power sweep across ``magnitude_grid`` (Phase-3
  Test A). Select the ``c`` that maximises power at
  ``selection_magnitude`` **subject to the constraint that Type-I error
  under the null is ≤ ``alpha_type_i``**. The Type-I check is evaluated
  at every candidate ``c`` upfront so the selection is a single
  constrained argmax, not a cascading "max power then check Type-I".
  Ties (within 2 standard errors) resolve to the smallest ``c``.

* **§9.2 — effect-size threshold for the "clean rejection" zone.** At
  the selected ``c``, find the smallest empirical MMD² value at which
  power crosses ``target_power`` (default ``0.80``) by linear
  interpolation between adjacent magnitude grid points. If the power
  curve never reaches ``target_power``, the threshold is recorded as
  ``None`` and ``effect_size_threshold_passed`` is ``False`` — *not*
  silently extrapolated beyond the grid.

* **§6.8.3 — synthetic-injection control.** At the selected ``c``,
  verify the power curve is monotonic non-decreasing in magnitude
  (within ``monotonic_tolerance``) and power at ``target_magnitude``
  exceeds ``target_power`` — checked on **both** the Phase-3 network
  path (``synthetic_injection_passed``, gating outcomes {1, 4, 6}) and
  the Phase-5 C⁽¹⁾ primary (``phase5_injection_passed``, gating {1, 6}).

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

At the locked production budget (``len(c_grid) = 4``,
``len(magnitude_grid) = 5``, ``n_simulations_per_cell = 200``,
``B = 10_000``, default sample sizes, ``T = 900``, ``depth = 5``):

* ~24 cells × 200 sims = ~4,800 Test A calls.
* At ~1–2 s per Test A call (signature + B = 10,000 permutations on
  ~40 paths of feature dim ~1,364), the full sweep is ~1.5–3 hours
  on a single laptop CPU.

Unit tests use ``n_simulations_per_cell = 20`` and ``B = 500`` on a
small grid; the end-to-end test additionally reduces ``T_seconds``
and ``depth`` to keep wall-clock under a minute.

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

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
)
from gcpsig.network.phase5 import run_phase5
from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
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
Injection = Literal["inter_egg_correlation", "mean_shift"]

#: Verdict identifier for the joint §9.1 / §9.2 / §6.8.3 runner.
CONTROL_ID: Final[str] = "§9.1+§9.2+§6.8.3"

#: Default injection generator — generator (ii) per amendment item 4.
DEFAULT_INJECTION: Final[Injection] = "inter_egg_correlation"

#: φ-scaling grid per ``docs/pre_registration.md`` §9.1.
DEFAULT_C_GRID: Final[tuple[float, ...]] = (1.0, 1.5, 2.0, 3.0)

#: Synthetic-injection magnitude grid per ``docs/pre_registration.md``
#: §6.8.3. Under the default injection these are inter-egg correlation
#: ρ values (all in (0, 1)); under the ``"mean_shift"`` reference they
#: are mean-shift δ in σ units.
DEFAULT_MAGNITUDE_GRID: Final[tuple[float, ...]] = (0.05, 0.1, 0.2, 0.35, 0.5)

#: Type-I budget for §9.1's pseudorandom-null constraint.
DEFAULT_ALPHA_TYPE_I: Final[float] = 0.05

#: Test A rejection threshold used for empirical power and Type-I.
DEFAULT_ALPHA_REJECTION: Final[float] = 0.05

#: Magnitude at which §9.1 maximises power (ρ under the default
#: injection). Locked at lock-in via ``configs/registered.yaml``.
DEFAULT_SELECTION_MAGNITUDE: Final[float] = 0.1

#: Power target for §9.2 threshold crossing and §6.8.3 power-at-target.
DEFAULT_TARGET_POWER: Final[float] = 0.80

#: Magnitude at which §6.8.3 requires the power criterion.
DEFAULT_TARGET_MAGNITUDE: Final[float] = 0.5

#: GCP-scale realistic inter-egg correlation: ρ ≈ 0.067 reproduces a
#: ≈1/3-σ network-variance effect at N=6 (``docs/phase5_diagnostics.md``).
#: Power here is *recorded*, not gated — the §6.8.3 analogue of the
#: Phase-5 realistic-ρ note: at GCP scale per-window margins are sub-σ
#: and detection rests on aggregation across the event set.
DEFAULT_REALISTIC_RHO: Final[float] = 0.067

#: Tolerance for §6.8.3 monotonicity (matches
#: :meth:`gcpsig.controls.calibration_utils.PowerCurveResult.is_monotonic_increasing`).
DEFAULT_MONOTONIC_TOLERANCE: Final[float] = 0.05

#: Default eggs per synthetic window. Real GCP windows vary;
#: this default matches :class:`PseudoArchiveEmitter`.
DEFAULT_N_EGGS_PER_WINDOW: Final[int] = 5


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
        ``δ = 0`` for both event and baseline samples). Drives §9.1's
        Type-I constraint.
    selected_c
        The c locked into ``configs/registered.yaml`` per §9.1.
        ``None`` iff :attr:`selection_failed`.
    selection_failed
        ``True`` iff no c in ``c_grid`` satisfies the §9.1
        Type-I ≤ ``alpha_type_i`` constraint.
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
        ``target_magnitude`` ≥ ``target_power``. Gates the Phase-3
        positive-detection outcomes {1, 4, 6}.
    synthetic_injection_failure_reason
        Human-readable reason; ``None`` on success.
    phase5_simulation_grid
        Mapping ``magnitude → empirical Phase-5 rejection rate`` for the
        C⁽¹⁾ primary joint test (no c dimension — §6.7 / amendment item 4
        fix Phase 5 to the unscaled kernel, so φ-scaling does not apply).
        The positive-detection counterpart of :attr:`simulation_grid`
        for the cross-egg path.
    phase5_injection_passed
        ``True`` iff the Phase-5 C⁽¹⁾ power curve is monotonic in
        magnitude (within ``monotonic_tolerance``) and power at
        ``target_magnitude`` ≥ ``target_power``. Gates the Phase-5
        positive-detection outcomes {1, 6} — **not** outcome 8, whose
        structured/nonlinear-coupling-invisible-to-the-aggregate content
        no §6.8 generator injects (recorded as a gap in the aggregator).
    phase5_injection_failure_reason
        Human-readable reason; ``None`` on success.
    power_at_realistic_rho, phase5_power_at_realistic_rho
        Phase-3 and Phase-5 power at ``realistic_rho`` (GCP-scale
        ρ ≈ 0.067). Recorded, never gated — the §6.8.3 analogue of the
        Phase-5 realistic-ρ note.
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
    """Run the joint §9.1 / §9.2 / §6.8.3 power sweep.

    See the module docstring for the full computational-budget and
    seeding-scheme notes. All keyword arguments are validated at
    entry; the function makes no implicit choices on the operator's
    behalf.

    Parameters
    ----------
    depth, T_seconds
        Test A truncation depth and window duration. Must lie in
        :data:`gcpsig.paths.signature.LOCKED_DEPTHS` and
        :data:`gcpsig.supervised.test_a.LOCKED_WINDOW_SIZES_SECONDS`.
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
        runs use ``B = 10_000``; unit tests use ``B = 500``.
    n_event_paths, n_baseline_paths
        Sample sizes per Test A invocation. Default 20/20 matches the
        median real-event baseline-matching budget per §4.5.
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
        On any out-of-grid or out-of-range parameter; on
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
    if not d_tuple:
        raise ValueError("magnitude_grid is empty")
    if n_simulations_per_cell < 1:
        raise ValueError(f"n_simulations_per_cell must be >= 1; got {n_simulations_per_cell}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError(
            "n_event_paths and n_baseline_paths must each be >= 2 "
            f"(unbiased MMD² requirement); got {n_event_paths}, {n_baseline_paths}"
        )
    if n_eggs_per_window < 1:
        raise ValueError(f"n_eggs_per_window must be >= 1; got {n_eggs_per_window}")
    if not 0.0 < alpha_rejection < 1.0 or not 0.0 < alpha_type_i < 1.0:
        raise ValueError("alpha_rejection and alpha_type_i must lie in (0, 1)")
    if not 0.0 < target_power <= 1.0:
        raise ValueError(f"target_power must lie in (0, 1]; got {target_power}")
    if monotonic_tolerance < 0.0:
        raise ValueError(f"monotonic_tolerance must be non-negative; got {monotonic_tolerance}")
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

    # ----- Phase-5 arm: generator (ii) through the C⁽¹⁾ primary --------------
    # The cross-egg positive-detection control. φ-scaling does not apply to
    # Phase 5 (amendment item 4 / §6.7), so there is no c dimension: one power
    # curve over the injection magnitude. Gates outcomes {1, 6}; outcome 8's
    # structured/nonlinear-invisible-to-the-aggregate content is *not* exercised
    # by generator (ii) (uniform linear coupling the aggregate also catches), so
    # 8 gets no positive-detection gate here — recorded as a gap in the
    # aggregator rather than papered over.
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
        )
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
    )

    config_echo: dict[str, Any] = {
        "injection": str(injection),
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        "c_grid": list(c_tuple),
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
        "name": "§9.1+§9.2+§6.8.3 joint power sweep",
        "injection": str(injection),
        "rules": {
            "§9.1": (
                "argmax_{c in c_grid} power(c, mag=selection_magnitude) "
                "subject to Type-I(c) <= alpha_type_i; ties (within 2 SE) "
                "broken by smallest c (Phase-3 network path)"
            ),
            "§9.2": (
                "smallest empirical MMD² at which power crosses "
                "target_power, linearly interpolated between magnitude "
                "grid points; never extrapolated beyond the grid"
            ),
            "§6.8.3": (
                "power curve monotonic non-decreasing in magnitude "
                "(tolerance = monotonic_tolerance) AND "
                "power(mag=target_magnitude) >= target_power; checked on "
                "both the Phase-3 network path and the Phase-5 C⁽¹⁾ primary"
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
                "GCP-scale rho ~ 0.067; per-window margins are sub-sigma so this is "
                "recorded, not gated: detection rests on aggregation across "
                "the event set (the §6.8.3 analogue of the Phase-5 realistic-rho note)"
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
) -> float:
    """Phase-5 C⁽¹⁾-primary rejection rate for one injection-magnitude cell.

    Each simulation builds a fresh set of ``n_event_paths`` event windows
    (the ``injection`` generator at ``magnitude``) and ``n_baseline_paths``
    null baseline windows, runs :func:`gcpsig.network.phase5.run_phase5`,
    and counts a rejection when the joint C⁽¹⁾ headline ``p < alpha_rejection``.
    No c dimension: Phase 5 takes the unscaled kernel (amendment item 4).
    """
    n_reject = 0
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
        )
        if result.joint_headline.p_value < alpha_rejection:
            n_reject += 1
    return n_reject / n_simulations


def _seed_for_cell_sim(
    *,
    master_seed: int,
    c: float,
    magnitude: float,
    sim_index: int,
) -> np.random.SeedSequence:
    """Per-cell-per-simulation SeedSequence per the module docstring."""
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

    Generator (ii) (inter-egg correlation) couples eggs *within* a window,
    so each path must be drawn independently — a single flat
    ``(T, n_paths * n_eggs)`` draw would induce correlation across the whole
    block, not within each window. Null and mean-shift eggs are mutually
    independent, so they keep the flat draw + reshape, which also leaves the
    null-cell seeding byte-identical to the pre-retarget runner (so the
    §6.8.1/§6.8.2 uniformity controls that reuse it are unperturbed).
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
    corr_gen = InterEggCorrelationGenerator(rho=magnitude)
    path_seeds = seed_seq.spawn(n_paths)
    blocks = [
        corr_gen.generate(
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
    """Network-aggregate lead-lag paths for Test A (Phase 3).

    Per ``docs/pre_registration.md`` §5.1: z-score → network-average
    (``valid_mask = True`` everywhere since synthetic data has no NaN) →
    cumulative sum → time-augment → lead-lag, one path per window.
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
    """Per-egg :class:`Window` objects for the Phase-5 C⁽¹⁾ primary.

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
    egg_ids = tuple(range(1, n_eggs_per_window + 1))
    mask = np.ones((T_seconds, n_eggs_per_window), dtype=bool)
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
    (§5.1: z-score → network-average → cumulative-sum →
    time-augment → lead-lag).
    """
    z = z_score(trial_sums)
    mask = np.ones_like(z, dtype=bool)
    net = network_average(z, mask)
    cumsum = cumulative_sum(net)
    augmented = time_augment(cumsum, T=T)
    return lead_lag(augmented)


# ---------------------------------------------------------------------------
# Internal: §9.1 selection
# ---------------------------------------------------------------------------


def _select_c_with_tie_break(
    *,
    c_grid: tuple[float, ...],
    type_i_by_c: Mapping[float, float],
    power_at_selection_delta: Mapping[float, float],
    n_simulations_per_cell: int,
    alpha_type_i: float,
) -> tuple[float | None, str | None, tuple[float, ...]]:
    """§9.1 constrained argmax with 2-SE tie-break.

    Returns
    -------
    (selected_c, failure_reason, tie_set)
        ``selected_c`` is ``None`` and ``failure_reason`` is set iff
        no c in ``c_grid`` satisfies ``type_i <= alpha_type_i``.
        ``tie_set`` is the sorted tuple of c values within 2 SE of
        the argmax, or empty when selection fails.
    """
    candidates = [c for c in c_grid if type_i_by_c[c] <= alpha_type_i]
    if not candidates:
        worst = max(type_i_by_c.values())
        return (
            None,
            (
                f"no c satisfies Type-I <= {alpha_type_i:.3f}; "
                f"observed Type-I rates: "
                + ", ".join(f"c={c}: {type_i_by_c[c]:.3f}" for c in c_grid)
                + f" (worst {worst:.3f})"
            ),
            (),
        )
    powers = {c: power_at_selection_delta[c] for c in candidates}
    p_max = max(powers.values())
    tied: list[float] = []
    for c, p in powers.items():
        se_diff = _se_of_difference(p, p_max, n_simulations_per_cell)
        if abs(p - p_max) <= 2.0 * se_diff:
            tied.append(c)
    tied_sorted = tuple(sorted(tied))
    return tied_sorted[0], None, tied_sorted


def _se_of_difference(p1: float, p2: float, n: int) -> float:
    """Compute SE of the difference of two independent binomial proportions.

    Uses the plug-in form ``sqrt(p̂(1−p̂)/n + p̂*(1−p̂*)/n)``. At the
    boundary where ``p̂ ∈ {0, 1}`` the binomial SE is zero; to avoid
    a degenerate "no tie possible" verdict (any two p̂ = 1 estimates
    look infinitely different), we floor the per-estimate SE at the
    smallest SE the harness could resolve, namely ``sqrt(1/n²)``
    (one rejection difference at sample size ``n``).
    """
    floor = math.sqrt(1.0 / (n * n))
    se1 = max(math.sqrt(p1 * (1.0 - p1) / n), floor)
    se2 = max(math.sqrt(p2 * (1.0 - p2) / n), floor)
    return math.sqrt(se1 * se1 + se2 * se2)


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
    target_delta_sigma: float,
    target_power: float,
) -> tuple[bool, str | None, bool, float | None]:
    """§6.8.3: monotonic non-decreasing power + power(target_δ) ≥ target_power.

    Returns ``(passed, failure_reason, monotonic, power_at_target_delta)``.
    """
    monotonic = True
    for prev, nxt in itertools.pairwise(powers_at_c):
        if nxt < prev - monotonic_tolerance:
            monotonic = False
            break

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
    """Raise if ``value`` is not present in ``grid`` (tolerance ``1e-12``)."""
    for g in grid:
        if abs(g - value) <= 1e-12:
            return
    raise ValueError(f"{name}={value} must be one of magnitude_grid={list(grid)}")
