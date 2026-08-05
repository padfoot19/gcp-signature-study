"""Test D — window-robustness perturbation analysis.

Implements ``docs/pre_registration.md`` §6.4: Test A is re-run under
12 systematic boundary perturbations of the registered event windows
(8 start-time shifts and 4 duration scales), and the result is
classified as **window-robust** if every perturbation lands in the
same §7.1 decision zone as the unperturbed run.

Pipeline (per pre-registration §6.4):

1. Build the **unperturbed** Test A result on the registered
   event windows and matched baselines from
   ``baseline_windows_factory``.
2. For each of the 12 pre-registered perturbations:

   - Apply :meth:`gcpsig.paths.window.Window.with_start_offset` or
     :meth:`gcpsig.paths.window.Window.with_duration_scale` to each
     event window.
   - Call ``baseline_windows_factory(perturbed_event)`` to obtain
     **freshly matched** baselines for the perturbed window. The
     pre-reg's §4.5 matching criteria (time-of-day, day-of-week,
     active-egg count, season) are tied to *the actual window's*
     time, so re-matching is required at every perturbation.
   - Run Test A on the resulting paths via the locked depth and
     ``c_phi``, with kernel = ``"linear"`` per §6.4.

3. Classify each result into a §7.1 decision zone (clean rejection /
   marginal / indeterminate / clean null) using the p-value alone.
   Effect-size-based zone refinement (§7.1's "p < 0.005 AND ES >
   threshold" condition) requires the §9.2 tuning-set calibration
   and is not yet wired in; this is the same simplification Test A
   makes today.
4. Mark each perturbation as **consistent** if its zone equals the
   unperturbed zone; the run is **robust** if all 12 are consistent.

Pre-registration perturbation count
-----------------------------------
Pre-reg §6.4 requires robustness under all **12** perturbations —
``±1, ±5, ±15, ±30 min`` start shifts (8) plus ``±25%, ±50%``
duration changes (4). (An earlier §6.4 prose "all 9 perturbations"
was a counting error, corrected to 12 by amendment 2026-06-15; the
implementation always enumerated the listed set literally. See
``docs/phase3_diagnostics.md``.)

References
----------
- ``docs/pre_registration.md`` §6.4 (Test D specification),
  §7.1 (decision zones).
- ``docs/phase3_diagnostics.md`` (perturbation count, decision-zone
  effect-size deferral).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, stack_window_features
from gcpsig.paths.window import Window
from gcpsig.supervised.test_a import (
    KernelName,
    TestAResult,
    _run_test_a_unchecked_window_size,
    run_test_a_on_features,
)

#: Decision-zone labels from ``docs/pre_registration.md`` §7.1.
#:
#: Effect-size-based qualification of "clean rejection" (the §7.1
#: rule "p < 0.005 AND effect size > threshold") is deferred until
#: the §9.2 effect-size threshold has been calibrated on the tuning
#: set. Until then, classification is by p-value only — the same
#: simplification Test A makes.
DecisionZone = Literal[
    "clean_rejection",
    "marginal",
    "indeterminate",
    "clean_null",
]


def _decision_zone(p_value: float) -> DecisionZone:
    """Map a permutation p-value to the §7.1 decision zone label.

    Boundaries are taken literally from the pre-registration. ``p``
    falling exactly on a boundary takes the **upper** zone, matching
    the pre-reg's half-open interval convention (e.g. "0.005 ≤ p <
    0.05" puts p = 0.005 in *marginal*, not *clean rejection*).
    """
    if p_value < 0.005:
        return "clean_rejection"
    if p_value < 0.05:
        return "marginal"
    if p_value < 0.20:
        return "indeterminate"
    return "clean_null"


#: Twelve pre-registered perturbations from ``docs/pre_registration.md``
#: §6.4. Keys are stable identifiers usable as dictionary keys; values
#: are ``("start_offset" | "duration_scale", magnitude)``.
#:
#: Iteration order is deterministic (Python 3.7+ dict ordering): start
#: shifts in ascending magnitude (negative then positive), then
#: duration scales in ascending order.
_PERTURBATIONS: Final[dict[str, tuple[Literal["start_offset", "duration_scale"], float]]] = {
    "start-1800s": ("start_offset", -1800.0),
    "start-900s": ("start_offset", -900.0),
    "start-300s": ("start_offset", -300.0),
    "start-60s": ("start_offset", -60.0),
    "start+60s": ("start_offset", 60.0),
    "start+300s": ("start_offset", 300.0),
    "start+900s": ("start_offset", 900.0),
    "start+1800s": ("start_offset", 1800.0),
    "duration*0.5": ("duration_scale", 0.5),
    "duration*0.75": ("duration_scale", 0.75),
    "duration*1.25": ("duration_scale", 1.25),
    "duration*1.5": ("duration_scale", 1.5),
}

#: Public list of perturbation labels in the order they are evaluated.
#: Provided so callers can iterate or assert membership without poking
#: at the private dict.
PERTURBATION_LABELS: Final[tuple[str, ...]] = tuple(_PERTURBATIONS.keys())


@dataclass(frozen=True)
class TestDResult:
    """Result bundle from :func:`run_test_d`.

    Marked ``__test__ = False`` so pytest does not try to collect it.

    Attributes
    ----------
    unperturbed_result
        Test A result on the registered event windows and the
        baselines returned by ``baseline_windows_factory(event)``
        for each registered event.
    perturbation_results
        ``{label: TestAResult}`` for each of the 12 perturbations
        in :data:`PERTURBATION_LABELS`. Each result records the
        actual window duration used (which differs from the
        unperturbed ``T_seconds`` for ``duration_scale``
        perturbations).
    decision_zone_unperturbed
        §7.1 zone label for the unperturbed result.
    decision_zone_consistency
        ``{label: bool}`` — ``True`` iff that perturbation's zone
        equals ``decision_zone_unperturbed``.
    is_robust
        ``True`` iff every entry in :attr:`decision_zone_consistency`
        is ``True``. The pre-reg's §6.4 robustness criterion.
    depth
        Truncation depth ``L``.
    c_phi
        φ-scaling parameter.
    B
        Permutation count used at every perturbation.
    n_event_windows
        Number of registered event windows consumed.
    """

    unperturbed_result: TestAResult
    perturbation_results: dict[str, TestAResult]
    decision_zone_unperturbed: DecisionZone
    decision_zone_consistency: dict[str, bool]
    is_robust: bool
    depth: int
    c_phi: float
    B: int
    n_event_windows: int

    __test__ = False


def _apply_perturbation(
    event_windows: Sequence[Window],
    kind: Literal["start_offset", "duration_scale"],
    magnitude: float,
) -> list[Window]:
    """Apply one perturbation to every event window."""
    if kind == "start_offset":
        return [w.with_start_offset(int(magnitude)) for w in event_windows]
    return [w.with_duration_scale(float(magnitude)) for w in event_windows]


def _run_one_test_a(
    event_windows: Sequence[Window],
    baseline_windows_factory: Callable[[Window], Sequence[Window]],
    *,
    depth: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None,
    sub_window_tau: int | None,
    exploratory_reason: str | None = None,
) -> TestAResult:
    """Build paths from windows + factory and run Test A.

    Per pre-reg §4.5, baselines are matched per-event. For each
    event window, ``baseline_windows_factory(event)`` returns the
    matched baselines for that event, and the union over events is
    the baseline pool for the MMD test. (Concatenating baseline
    pools across events is the standard interpretation of the
    pre-reg's "for each event, N_baseline = 10 matched baseline
    windows are drawn" — the entire collection is the comparison
    sample.)

    All event windows must share a common ``duration_seconds``;
    Test D's perturbations preserve this invariant since the
    perturbation is applied identically to every window.
    """
    if not event_windows:
        raise ValueError("event_windows must contain at least one window")
    durations = {w.duration_seconds for w in event_windows}
    if len(durations) != 1:
        raise ValueError(
            f"all event windows must share a duration; got durations={sorted(durations)}"
        )
    T_seconds = next(iter(durations))

    baseline_windows: list[Window] = []
    for event_window in event_windows:
        matched = list(baseline_windows_factory(event_window))
        if not matched:
            raise ValueError(
                f"baseline_windows_factory returned no baselines for event window "
                f"starting at {event_window.t_start.isoformat()}"
            )
        baseline_windows.extend(matched)

    if sub_window_tau is None:
        # Whole-window (m = 1) construction — the §5.1 descriptive echo.
        return _run_test_a_unchecked_window_size(
            [w.network_path() for w in event_windows],
            [w.network_path() for w in baseline_windows],
            depth=depth,
            T_seconds=T_seconds,
            c_phi=c_phi,
            kernel=kernel,
            B=B,
            seed=seed,
        )

    # §5.1 sub-path expected-signature construction (amendment 2026-07-11):
    # each perturbed window's feature is rebuilt at τ_s from its re-sliced
    # network z-series, so window-fragility is probed on the confirmatory
    # feature itself.
    return run_test_a_on_features(
        stack_window_features(event_windows, tau=sub_window_tau, depth=depth),
        stack_window_features(baseline_windows, tau=sub_window_tau, depth=depth),
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        kernel=kernel,
        B=B,
        seed=seed,
        # run_test_d has already applied the floor to this same B; passing the caller's
        # reason through stops the inner entry point re-raising on a legitimately
        # sub-floor Test D run. Not a second opt-out: it is the same decision, once.
        exploratory_reason=exploratory_reason,
    )


def run_test_d(
    event_windows: Sequence[Window],
    baseline_windows_factory: Callable[[Window], Sequence[Window]],
    *,
    depth: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
) -> TestDResult:
    """Run Test D (window-robustness perturbation analysis).

    Parameters
    ----------
    event_windows
        Sequence of registered event ``Window`` objects. All must
        share a common duration and must have ``parquet_dir``
        populated (i.e. built via :func:`gcpsig.paths.window.build_window`,
        which Test D depends on for re-slicing under perturbations).
    baseline_windows_factory
        Callable taking one ``Window`` (an event window, possibly
        perturbed) and returning a sequence of matched baseline
        ``Window`` objects per the §4.5 matching criteria. Called
        once per event per perturbation, so the factory is
        expected to be cheap or memoised by the caller.
    depth
        Truncation depth ``L``. Must lie in
        ``LOCKED_DEPTHS = {4, 5, 6}``. Pre-reg §6.4 specifies
        ``L = 5`` for the headline run, but Test D supports any
        locked depth so unit tests can use ``L = 4`` for speed.
    c_phi
        φ-scaling parameter (the same value Test A used to produce
        the unperturbed headline result).
    B
        Permutation count, identical at every perturbation.
        Production runs use ``gcpsig.mmd.B_PREREG = 10_000``.
    seed
        Optional integer seed. If provided, child seeds for the 13
        Test A invocations are derived deterministically from it
        (one per perturbation plus one for the unperturbed run);
        ``None`` defers seeding to the harness default per
        :func:`gcpsig.mmd.permutation_test`.
    sub_window_tau
        §5.1 sub-path scale τ_s (amendment 2026-07-11). Default
        ``SUBPATH_TAU_HEADLINE = 3`` — the confirmatory construction,
        each perturbed window's feature rebuilt from its re-sliced
        network z-series. ``None`` selects the retired whole-window
        (m = 1) construction (the descriptive echo).

    Returns
    -------
    TestDResult

    Notes
    -----
    Test D uses the **linear** kernel only, per pre-registration
    §6.4 ("at the same depth L = 5 and kernel (linear)"). RBF
    is reported as a Test A robustness check at the unperturbed
    window only; window-fragility is a separate concern from
    kernel-choice fragility.
    """
    require_prereg_permutations(
        B, context="Test D — window-robustness verdict", exploratory_reason=exploratory_reason
    )
    if not event_windows:
        raise ValueError("event_windows must contain at least one window")

    kernel: KernelName = "linear"

    # Per-perturbation seed derivation: child seeds spawned from a
    # SeedSequence keyed on the user's seed (or RNG_SEED via the
    # harness default). Building them up-front keeps the loop
    # deterministic.
    perturbation_seeds: dict[str, int | None]
    unperturbed_seed: int | None
    if seed is None:
        unperturbed_seed = None
        perturbation_seeds = dict.fromkeys(_PERTURBATIONS)
    else:
        # 1 (unperturbed) + 12 (perturbations) = 13 child streams.
        import numpy as np

        ss = np.random.SeedSequence(seed)
        children = ss.spawn(1 + len(_PERTURBATIONS))
        unperturbed_seed = int(children[0].generate_state(1, dtype=np.uint32)[0])
        perturbation_seeds = {
            label: int(child.generate_state(1, dtype=np.uint32)[0])
            for label, child in zip(_PERTURBATIONS.keys(), children[1:], strict=True)
        }

    unperturbed_result = _run_one_test_a(
        event_windows,
        baseline_windows_factory,
        depth=depth,
        c_phi=c_phi,
        kernel=kernel,
        B=B,
        seed=unperturbed_seed,
        sub_window_tau=sub_window_tau,
        exploratory_reason=exploratory_reason,
    )

    perturbation_results: dict[str, TestAResult] = {}
    for label, (kind, magnitude) in _PERTURBATIONS.items():
        perturbed_windows = _apply_perturbation(event_windows, kind, magnitude)
        perturbation_results[label] = _run_one_test_a(
            perturbed_windows,
            baseline_windows_factory,
            depth=depth,
            c_phi=c_phi,
            kernel=kernel,
            B=B,
            seed=perturbation_seeds[label],
            sub_window_tau=sub_window_tau,
            exploratory_reason=exploratory_reason,
        )

    zone_unperturbed = _decision_zone(unperturbed_result.p_value)
    consistency: dict[str, bool] = {
        label: _decision_zone(res.p_value) == zone_unperturbed
        for label, res in perturbation_results.items()
    }
    is_robust = all(consistency.values())

    return TestDResult(
        unperturbed_result=unperturbed_result,
        perturbation_results=perturbation_results,
        decision_zone_unperturbed=zone_unperturbed,
        decision_zone_consistency=consistency,
        is_robust=is_robust,
        depth=depth,
        c_phi=c_phi,
        B=B,
        n_event_windows=len(event_windows),
    )
