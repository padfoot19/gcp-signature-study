"""§9.1 + §9.2 + §6.8.3 joint power-sweep calibration runner.

Composes three pre-registration steps that all consume the same
synthetic-injection simulation grid into a single end-to-end runner:

* **§9.1 — φ-scaling parameter ``c`` selection.** For each candidate
  ``c`` in ``c_grid``, run a pseudorandom-null Type-I sweep and a
  synthetic-injection power sweep across ``delta_grid``. Select the
  ``c`` that maximises power at ``selection_delta_sigma`` (the
  proposal's reported per-event effect size, default ``δ = 0.1``)
  **subject to the constraint that Type-I error under the null is
  ≤ ``alpha_type_i``**. The Type-I check is evaluated at every
  candidate ``c`` upfront so the selection is a single constrained
  argmax, not a cascading "max power then check Type-I". Ties (within
  2 standard errors) resolve to the smallest ``c``.

* **§9.2 — effect-size threshold for the "clean rejection" zone.** At
  the selected ``c``, find the smallest empirical MMD² value at which
  power crosses ``target_power`` (default ``0.80``) by linear
  interpolation between adjacent ``δ`` grid points. If the power
  curve never reaches ``target_power``, the threshold is recorded as
  ``None`` and ``effect_size_threshold_passed`` is ``False`` — *not*
  silently extrapolated beyond the grid.

* **§6.8.3 — synthetic-injection control.** At the selected ``c``,
  verify (i) the power curve is monotonic non-decreasing in ``δ``
  within ``monotonic_tolerance``, and (ii) power at ``δ = 0.5``
  exceeds ``target_power``.

Each verdict is recorded independently on the result; §10's
contingency logic (control failure demotes the affected phase) reads
the three booleans ``phi_scaling_passed``,
``effect_size_threshold_passed``, ``synthetic_injection_passed``
independently.

Computational budget
--------------------
The grid is ``len(c_grid) × (len(delta_grid) + 1)`` cells (the ``+ 1``
is the per-``c`` Type-I cell at ``δ = 0``). Each cell runs
``n_simulations_per_cell`` independent Test A invocations, each with
``B`` permutation null draws.

At the locked production budget (``len(c_grid) = 4``,
``len(delta_grid) = 5``, ``n_simulations_per_cell = 200``,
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
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.synthetic import BinomialNullGenerator, MeanShiftGenerator
from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
    z_score,
)
from gcpsig.supervised.test_a import _run_test_a_unchecked_window_size

#: Verdict identifier for the joint §9.1 / §9.2 / §6.8.3 runner.
CONTROL_ID: Final[str] = "§9.1+§9.2+§6.8.3"

#: φ-scaling grid per ``docs/pre_registration.md`` §9.1.
DEFAULT_C_GRID: Final[tuple[float, ...]] = (1.0, 1.5, 2.0, 3.0)

#: Synthetic-injection δ grid per ``docs/pre_registration.md`` §6.8.3.
DEFAULT_DELTA_GRID: Final[tuple[float, ...]] = (0.01, 0.05, 0.1, 0.3, 0.5)

#: Type-I budget for §9.1's pseudorandom-null constraint.
DEFAULT_ALPHA_TYPE_I: Final[float] = 0.05

#: Test A rejection threshold used for empirical power and Type-I.
DEFAULT_ALPHA_REJECTION: Final[float] = 0.05

#: Proposal's reported per-event effect size — the δ at which §9.1
#: maximises power. Locked at lock-in via ``configs/registered.yaml``.
DEFAULT_SELECTION_DELTA_SIGMA: Final[float] = 0.1

#: Power target for §9.2 threshold crossing and §6.8.3 power-at-δ=0.5.
DEFAULT_TARGET_POWER: Final[float] = 0.80

#: δ at which §6.8.3 requires the power criterion.
DEFAULT_TARGET_DELTA_SIGMA: Final[float] = 0.5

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
        Mapping ``(c, δ) → empirical rejection rate``. ``δ`` ranges
        over ``delta_grid``; ``δ = 0`` is recorded separately in
        :attr:`type_i_by_c`.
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
        ``True`` iff §6.8.3 passes at the selected c: monotonic power
        curve in δ (within ``monotonic_tolerance``) and power at
        ``target_delta_sigma`` ≥ ``target_power``.
    synthetic_injection_failure_reason
        Human-readable reason; ``None`` on success.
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
    criterion: Mapping[str, Any]
    n_simulations_per_cell: int
    B: int
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_power_sweep(
    *,
    depth: int = 5,
    T_seconds: int = 900,
    c_grid: Sequence[float] = DEFAULT_C_GRID,
    delta_grid: Sequence[float] = DEFAULT_DELTA_GRID,
    n_simulations_per_cell: int = 200,
    B: int = 10_000,
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha_rejection: float = DEFAULT_ALPHA_REJECTION,
    alpha_type_i: float = DEFAULT_ALPHA_TYPE_I,
    selection_delta_sigma: float = DEFAULT_SELECTION_DELTA_SIGMA,
    target_power: float = DEFAULT_TARGET_POWER,
    target_delta_sigma: float = DEFAULT_TARGET_DELTA_SIGMA,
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
    c_grid
        Candidate φ-scaling parameters for §9.1 selection.
    delta_grid
        Synthetic-injection magnitudes for §6.8.3. Must contain
        ``selection_delta_sigma`` and ``target_delta_sigma`` for
        §9.1 selection and §6.8.3 power-at-δ check to be meaningful.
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
    selection_delta_sigma
        δ at which §9.1 maximises power. Must be in ``delta_grid``.
    target_power
        Power floor for §9.2 threshold crossing and §6.8.3 at
        ``target_delta_sigma``.
    target_delta_sigma
        δ at which §6.8.3 evaluates the power criterion. Must be in
        ``delta_grid``.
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
        ``selection_delta_sigma`` / ``target_delta_sigma`` not in
        ``delta_grid``; on negative sample sizes or counts.
    """
    master_seed = int(RNG_SEED if seed is None else seed)
    c_tuple = tuple(float(c) for c in c_grid)
    d_tuple = tuple(float(d) for d in delta_grid)
    if not c_tuple:
        raise ValueError("c_grid is empty")
    if not d_tuple:
        raise ValueError("delta_grid is empty")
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
    _require_in_grid(selection_delta_sigma, d_tuple, name="selection_delta_sigma")
    _require_in_grid(target_delta_sigma, d_tuple, name="target_delta_sigma")

    sorted_deltas = sorted(d_tuple)

    simulation_grid: dict[tuple[float, float], float] = {}
    mean_mmd_grid: dict[tuple[float, float], float] = {}
    type_i_by_c: dict[float, float] = {}

    for c in c_tuple:
        type_i_outcome = _run_cell(
            c=c,
            delta_event_sigma=0.0,
            delta_baseline_sigma=0.0,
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
                c=c,
                delta_event_sigma=delta,
                delta_baseline_sigma=0.0,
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
        power_at_selection_delta={c: simulation_grid[(c, selection_delta_sigma)] for c in c_tuple},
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
            target_delta_sigma=target_delta_sigma,
            target_power=target_power,
        )
    else:
        threshold = None
        threshold_reason = "no c selected (§9.1 failure)"
        effect_size_threshold_passed = False
        syn_passed = False
        syn_reason = "no c selected (§9.1 failure)"
        monotonic = False
        power_at_target = None

    config_echo: dict[str, Any] = {
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        "c_grid": list(c_tuple),
        "delta_grid": sorted_deltas,
        "n_simulations_per_cell": int(n_simulations_per_cell),
        "B": int(B),
        "n_event_paths": int(n_event_paths),
        "n_baseline_paths": int(n_baseline_paths),
        "n_eggs_per_window": int(n_eggs_per_window),
        "alpha_rejection": float(alpha_rejection),
        "alpha_type_i": float(alpha_type_i),
        "selection_delta_sigma": float(selection_delta_sigma),
        "target_power": float(target_power),
        "target_delta_sigma": float(target_delta_sigma),
        "monotonic_tolerance": float(monotonic_tolerance),
        "seed": master_seed,
    }
    criterion: dict[str, Any] = {
        "name": "§9.1+§9.2+§6.8.3 joint power sweep",
        "rules": {
            "§9.1": (
                "argmax_{c in c_grid} power(c, δ=selection_delta_sigma) "
                "subject to Type-I(c) <= alpha_type_i; ties (within 2 SE) "
                "broken by smallest c"
            ),
            "§9.2": (
                "smallest empirical MMD² at which power crosses "
                "target_power, linearly interpolated between δ grid "
                "points; never extrapolated beyond the grid"
            ),
            "§6.8.3": (
                "power curve monotonic non-decreasing in δ (tolerance "
                "= monotonic_tolerance) AND power(δ=target_delta_sigma) "
                ">= target_power"
            ),
        },
        "config": config_echo,
        "simulation_grid": {f"c={c},delta={d}": rate for (c, d), rate in simulation_grid.items()},
        "mean_mmd_grid": {f"c={c},delta={d}": value for (c, d), value in mean_mmd_grid.items()},
        "type_i_by_c": {f"c={c}": rate for c, rate in type_i_by_c.items()},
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
            "power_at_target_delta": power_at_target,
            "failure_reason": syn_reason,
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
    c: float,
    delta_event_sigma: float,
    delta_baseline_sigma: float,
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
    """Run ``n_simulations`` Test A invocations for one (c, δ) cell.

    For each sim, derives the cell-sim ``SeedSequence`` per the
    module docstring's seeding scheme, generates fresh event /
    baseline path samples from the appropriate generator, and calls
    Test A. Rejection is ``p < alpha_rejection``.
    """
    n_reject = 0
    mmd_sum = 0.0
    # The seeding-scheme entropy includes only the *event* δ — the
    # baseline always uses the null (δ = 0). That keeps the cell key
    # one-dimensional in δ and avoids a redundant axis in the entropy
    # vector; the baseline_seq spawned from cell_sim_seq covers the
    # null generator's randomness.
    for sim_index in range(n_simulations):
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=c,
            delta_sigma=delta_event_sigma,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)
        event_paths = _generate_paths(
            delta_sigma=delta_event_sigma,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_paths = _generate_paths(
            delta_sigma=delta_baseline_sigma,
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


def _seed_for_cell_sim(
    *,
    master_seed: int,
    c: float,
    delta_sigma: float,
    sim_index: int,
) -> np.random.SeedSequence:
    """Per-cell-per-simulation SeedSequence per the module docstring."""
    c_int = round(c * 1_000_000)
    delta_int = round(delta_sigma * 1_000_000)
    return np.random.SeedSequence([int(master_seed), c_int, delta_int, int(sim_index)])


# ---------------------------------------------------------------------------
# Internal: path generation
# ---------------------------------------------------------------------------


def _generate_paths(
    *,
    delta_sigma: float,
    n_paths: int,
    T_seconds: int,
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
) -> list[npt.NDArray[np.float64]]:
    """Draw ``n_paths`` independent synthetic network paths.

    Per ``docs/pre_registration.md`` §5.1: z-score → network-average
    (with ``valid_mask = True`` everywhere since synthetic data has
    no NaN) → cumulative sum → time-augment → lead-lag. Each path is
    one window of ``T_seconds`` seconds with ``n_eggs_per_window``
    independent egg streams.

    The path generator is a *flat* draw of shape
    ``(T, n_paths * n_eggs)``, reshaped into ``(T, n_paths, n_eggs)``
    so each path receives its own egg block. This is reproducible
    given ``seed_seq`` and faster than ``n_paths`` independent
    generator calls.
    """
    if delta_sigma == 0.0:
        gen: BinomialNullGenerator | MeanShiftGenerator = BinomialNullGenerator()
    else:
        gen = MeanShiftGenerator(delta_sigma=delta_sigma)
    flat_eggs = n_paths * n_eggs_per_window
    flat_seed = int(seed_seq.generate_state(1, dtype=np.uint32)[0])
    trial_sums = gen.generate(n_seconds=T_seconds, n_eggs=flat_eggs, seed=flat_seed)
    reshaped = trial_sums.reshape(T_seconds, n_paths, n_eggs_per_window)
    return [_synthetic_network_path(reshaped[:, i, :], T=float(T_seconds)) for i in range(n_paths)]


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
    raise ValueError(f"{name}={value} must be one of delta_grid={list(grid)}")
