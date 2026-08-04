"""Test E — experimenter-selection replication.

Implements ``docs/pre_registration.md`` §6.5 and §7.4 Outcome 5: a
Nelson-vs-other partition of the event set, two independent Test A runs
on the partitioned subsets, the effect-size difference
``Δ = MMD²_Nelson − MMD²_other`` with a 95 % bootstrap CI over events,
and a sub-sample power-adequacy guard.

Pipeline
--------
1. Partition events by ``is_nelson_attributed(record)``.
2. Run Test A independently on each subset under the locked depth,
   φ-scaling, window duration, and linear kernel.
3. Bootstrap CI on ``Δ``: precompute φ-signature feature matrices once;
   each bootstrap iteration resamples event indices with replacement
   (Nelson and other independently) and recomputes MMD² on the
   submatrices via :func:`gcpsig.mmd.unbiased_mmd_squared_from_grams`
   from a precomputed Gram. Baselines travel with their parent event
   (cluster bootstrap) so the per-event matching structure of §4.5 is
   preserved under resampling.
4. Power-adequacy guard: estimate the other-subset's power to detect an
   MMD² of magnitude ``MMD²_Nelson`` by resampling ``n_other`` event
   indices with replacement from the *Nelson* subset (cluster-bootstrap
   with their baselines) and computing the fraction that exceeds the
   ``α = 0.05`` right-tail critical value of the other-subset's
   permutation null distribution.
5. Map ``(zone_Nelson, zone_other, Δ-CI, power)`` to one of the four
   pre-registered interpretations (§7.4 Outcome 5 plus the
   ``no_selection_effect``, ``underpowered_null``, and
   ``inconclusive`` branches the user spec called out).

Reference comparison
--------------------
May & Spottiswoode (2011) found ``Stouffer Z = 5.91`` on 234
Nelson-attributed events vs ``Stouffer Z = 1.26`` on 66 other-attributed
events (``Z_diff = 3.29``, ``p = 4.97 × 10⁻⁴``). The hypothesis Test E
investigates is identical to theirs (do Nelson-selected events show
stronger signal?); the test statistic differs (signature MMD² instead of
Stouffer Z) and our CI construction is bootstrap-over-events rather than
the closed-form Stouffer Z-of-difference. Methodological provenance and
the gap inventory live in ``docs/phase3_diagnostics.md``.

References
----------
- ``docs/pre_registration.md`` §6.5 (Test E specification),
  §7.4 Outcome 5 (named outcome).
- May, E. C. & Spottiswoode, S. J. P. (2011),
  "The Global Consciousness Project: Identifying the Source of Psi",
  *Journal of Scientific Exploration* 25(4), 663–682.
- ``docs/phase3_diagnostics.md`` (statistic substitution, attributor
  field deferral, bootstrap-vs-Stouffer choice, power-estimation
  approximation).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRecord
from gcpsig.mmd import (
    linear_gram,
    permutation_test,
    unbiased_mmd_squared_from_grams,
)
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.signature import LOCKED_DEPTHS, phi_scaled_signature
from gcpsig.supervised.test_a import (
    LOCKED_WINDOW_SIZES_SECONDS,
    TestAResult,
)
from gcpsig.supervised.test_d import DecisionZone, _decision_zone

#: Power threshold from ``docs/pre_registration.md`` §6.5: the
#: other-subset must reach this much power to detect an effect of
#: magnitude ``MMD²_Nelson`` for a null result to be reported as
#: ``no_selection_effect``; otherwise it is ``underpowered_null``.
POWER_THRESHOLD: Final[float] = 0.80

#: Significance level used both for Test A's headline decision zone
#: boundary (``p < 0.05`` for "marginal") and for the right-tail
#: critical value in the power calculation. Pre-reg §6.5 specifies
#: ``α = 0.05`` for the power-adequacy guard.
POWER_ALPHA: Final[float] = 0.05


#: Test E interpretation labels per ``docs/pre_registration.md`` §7.4
#: Outcome 5 and §6.5 power-adequacy guard.
TestEInterpretation = Literal[
    "selection_effect_isolated",
    "no_selection_effect",
    "underpowered_null",
    "inconclusive",
]


@dataclass(frozen=True, eq=False)
class TestEEventInput:
    """One event input to Test E.

    Bundles an ``EventRecord`` with its already-built event-window path.
    Test E consumes a sequence of these plus a ``baselines_by_event``
    mapping from ``record.id`` to per-event baseline paths; it does not
    re-fetch or re-build paths.

    Marked ``__test__ = False`` to opt out of pytest class discovery.

    Attributes
    ----------
    record
        Hypothesis-registry record (``gcpsig.acquisition.registry``).
        Test E only uses ``record.id`` for the ``baselines_by_event``
        lookup; attribution is read by the caller-supplied
        ``is_nelson_attributed`` callable, so the record's other fields
        are pass-through.
    path
        Event-window path of shape ``(n_samples, n_channels)`` —
        the same contract as ``Window.network_path()``.
    """

    record: EventRecord
    path: npt.NDArray[np.floating]

    __test__ = False


@dataclass(frozen=True)
class TestEResult:
    """Result bundle from :func:`run_test_e`.

    Marked ``__test__ = False`` to opt out of pytest class discovery.

    Attributes
    ----------
    test_a_nelson
        Test A result on the Nelson-attributed subset.
    test_a_other
        Test A result on the other-attributed subset.
    delta_observed
        ``MMD²_Nelson − MMD²_other``.
    delta_ci
        Bootstrap 95 % percentile CI on ``delta_observed``.
        ``(lower, upper)``.
    delta_significant
        True iff ``delta_ci`` excludes zero on the same side as
        ``delta_observed`` (i.e. both bounds are positive or both
        negative). The pre-registered direction is positive (Nelson >
        other); the implementation does not enforce a sign so callers
        can audit the direction in the result.
    n_nelson
        Number of Nelson-attributed events.
    n_other
        Number of other-attributed events.
    other_subset_power
        Estimated power of the other-subset Test A at
        ``α = POWER_ALPHA`` against an effect of magnitude
        ``delta_observed_nelson`` (i.e. ``test_a_nelson.mmd_squared``).
        Computed by cluster-bootstrap of Nelson events at the
        other-subset's sample size; see module docstring.
    interpretation
        One of :data:`TestEInterpretation`.
    depth, T_seconds, c_phi, B
        Echo of the locked parameters used at every Test A call.
    bootstrap_B
        Number of bootstrap resamples drawn for both the Δ-CI and the
        power calculation.
    """

    test_a_nelson: TestAResult
    test_a_other: TestAResult
    delta_observed: float
    delta_ci: tuple[float, float]
    delta_significant: bool
    n_nelson: int
    n_other: int
    other_subset_power: float
    interpretation: TestEInterpretation
    depth: int
    T_seconds: int
    c_phi: float
    B: int
    bootstrap_B: int

    __test__ = False


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _stack_features(
    paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    c_phi: float,
) -> npt.NDArray[np.float64]:
    """Stack per-path φ-weighted truncated signatures into a feature matrix."""
    if not paths:
        raise ValueError("paths must contain at least one path")
    feats = [phi_scaled_signature(p, depth, c_phi) for p in paths]
    lengths = {f.shape[0] for f in feats}
    if len(lengths) != 1:
        raise ValueError(
            f"all paths must share channel dimension; got signature lengths {sorted(lengths)}"
        )
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


def _run_test_a_on_subset(
    event_paths: Sequence[npt.NDArray[np.floating]],
    baseline_paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    B: int,
    seed: int | None,
) -> tuple[
    TestAResult,
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
]:
    """Run Test A on a Nelson-or-other subset and return the precomputed feature matrices.

    Reusing the feature matrices for the bootstrap means we only build
    each path's signature once, regardless of ``bootstrap_B``.
    """
    X = _stack_features(event_paths, depth=depth, c_phi=c_phi)
    Y = _stack_features(baseline_paths, depth=depth, c_phi=c_phi)
    if X.shape[1] != Y.shape[1]:
        raise ValueError(
            f"event and baseline signatures must share feature dimension; "
            f"got X.shape={X.shape}, Y.shape={Y.shape}"
        )
    perm = permutation_test(X, Y, linear_mmd_squared, B=B, seed=seed)
    result = TestAResult(
        mmd_squared=perm.observed,
        p_value=perm.p_value,
        permutation_distribution=perm.permutation_distribution,
        B=B,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        kernel="linear",
        n_event_paths=len(event_paths),
        n_baseline_paths=len(baseline_paths),
    )
    return result, X, Y


def _cluster_bootstrap_mmd_squared(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    baseline_row_blocks: Sequence[npt.NDArray[np.int64]],
    *,
    sample_size: int,
    rng: np.random.Generator,
    B_bootstrap: int,
    K_ee: npt.NDArray[np.float64],
    K_bb: npt.NDArray[np.float64],
    K_eb: npt.NDArray[np.float64],
) -> npt.NDArray[np.float64]:
    """Cluster-bootstrap distribution of MMD² over events.

    ``event_features`` and ``baseline_features`` are unused at runtime
    once the pooled Grams ``K_ee``, ``K_bb``, ``K_eb`` are precomputed;
    they are kept in the signature so the shapes can be sanity-checked
    by the caller and so the contract is auditable. ``baseline_row_blocks``
    is an event-indexed list whose ``i``-th entry holds the row indices
    of ``baseline_features`` that belong to event ``i``.

    For each bootstrap iteration:

    1. Draw ``sample_size`` event indices with replacement.
    2. Pool the per-event baseline blocks of the sampled events
       (preserving multiplicity if an event was sampled twice).
    3. Extract the corresponding submatrices of the precomputed
       Grams and call :func:`unbiased_mmd_squared_from_grams`.

    Returns the length-``B_bootstrap`` distribution in draw order.
    """
    n_events = event_features.shape[0]
    if K_ee.shape != (n_events, n_events):
        raise AssertionError(f"K_ee shape {K_ee.shape} mismatch with n_events={n_events}")
    if K_bb.shape[0] != K_bb.shape[1] or K_bb.shape[0] != baseline_features.shape[0]:
        raise AssertionError(
            f"K_bb shape {K_bb.shape} mismatch with baseline_features {baseline_features.shape}"
        )
    if K_eb.shape != (n_events, baseline_features.shape[0]):
        raise AssertionError(
            f"K_eb shape {K_eb.shape} mismatch with ({n_events}, {baseline_features.shape[0]})"
        )

    out = np.empty(B_bootstrap, dtype=np.float64)
    for b in range(B_bootstrap):
        e_idx = rng.integers(0, n_events, size=sample_size)
        b_idx = np.concatenate([baseline_row_blocks[i] for i in e_idx])
        K_xx = K_ee[np.ix_(e_idx, e_idx)]
        K_yy = K_bb[np.ix_(b_idx, b_idx)]
        K_xy = K_eb[np.ix_(e_idx, b_idx)]
        out[b] = unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)
    return out


def _estimate_other_subset_power(
    nelson_event_features: npt.NDArray[np.float64],
    nelson_baseline_features: npt.NDArray[np.float64],
    nelson_baseline_row_blocks: Sequence[npt.NDArray[np.int64]],
    other_null_distribution: npt.NDArray[np.float64],
    *,
    n_other_events: int,
    rng: np.random.Generator,
    B_power: int,
    alpha: float = POWER_ALPHA,
) -> float:
    """Estimate the other-subset's power against an MMD²_Nelson-sized effect.

    The alternative-hypothesis sampling distribution is approximated by
    cluster-bootstrap-resampling the Nelson subset at ``n_other_events``,
    which yields draws from "what would MMD² look like if the other
    subset had Nelson-strength effect at sample size ``n_other``?".
    The critical value comes from the other-subset's permutation null
    (the actual null this test would face). Power = fraction of the
    bootstrap-alt distribution exceeding the critical value.

    This is a heuristic substitute for a fully calibrated power curve
    from §9.2 / Phase 6; the diagnostics file documents the choice.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    K_ee = linear_gram(nelson_event_features, nelson_event_features)
    K_bb = linear_gram(nelson_baseline_features, nelson_baseline_features)
    K_eb = linear_gram(nelson_event_features, nelson_baseline_features)
    alt_distribution = _cluster_bootstrap_mmd_squared(
        nelson_event_features,
        nelson_baseline_features,
        nelson_baseline_row_blocks,
        sample_size=n_other_events,
        rng=rng,
        B_bootstrap=B_power,
        K_ee=K_ee,
        K_bb=K_bb,
        K_eb=K_eb,
    )
    critical_value = float(np.quantile(other_null_distribution, 1.0 - alpha))
    return float(np.mean(alt_distribution >= critical_value))


def _classify(
    *,
    zone_nelson: DecisionZone,
    zone_other: DecisionZone,
    delta_observed: float,
    delta_ci: tuple[float, float],
    other_subset_power: float,
) -> tuple[TestEInterpretation, bool]:
    """Map ``(zones, Δ-CI, power)`` to an interpretation label.

    Returns ``(interpretation, delta_significant)`` where
    ``delta_significant`` records whether the CI excludes zero on the
    same side as the observed Δ.
    """
    lower, upper = delta_ci
    if delta_observed >= 0:
        delta_significant = lower > 0.0
    else:
        delta_significant = upper < 0.0

    nelson_rejects = zone_nelson == "clean_rejection"
    other_null = zone_other == "clean_null"
    adequate_power = other_subset_power >= POWER_THRESHOLD

    if nelson_rejects and other_null:
        if not adequate_power:
            return "underpowered_null", delta_significant
        if delta_significant:
            return "selection_effect_isolated", delta_significant
        return "no_selection_effect", delta_significant

    if zone_nelson == zone_other:
        return "no_selection_effect", delta_significant

    if not delta_significant and adequate_power:
        return "no_selection_effect", delta_significant

    return "inconclusive", delta_significant


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_test_e(
    events: Sequence[TestEEventInput],
    baselines_by_event: Mapping[int, Sequence[npt.NDArray[np.floating]]],
    is_nelson_attributed: Callable[[EventRecord], bool],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    bootstrap_B: int = 10_000,
) -> TestEResult:
    """Run Test E (experimenter-selection replication).

    Parameters
    ----------
    events
        Sequence of :class:`TestEEventInput` bundles. Each event's
        ``record.id`` must appear as a key in ``baselines_by_event``.
        At least two events must classify as Nelson-attributed and at
        least two as other-attributed (otherwise the unbiased MMD² is
        undefined on a subset).
    baselines_by_event
        Mapping from ``EventRecord.id`` to the matched baseline paths
        for that event. Per pre-reg §4.5 each event carries its own
        baselines; the union across a subset is the comparison sample
        for that subset's Test A. Every event must have at least one
        baseline (Test A itself requires ``n, m ≥ 2``, so the union
        must have ``≥ 2``; this is enforced after partition).
    is_nelson_attributed
        Callable that returns ``True`` iff the event was attributed to
        Roger Nelson. Production wiring will read this from
        ``EventRecord.attributor`` once that field lands (Phase 1
        deferral, see ``docs/phase3_diagnostics.md``); tests supply
        the classifier directly.
    depth
        Truncation depth ``L``. Must lie in ``LOCKED_DEPTHS = {4, 5, 6}``
        per pre-reg §6.1.
    T_seconds
        Window duration in seconds. Must lie in
        ``LOCKED_WINDOW_SIZES_SECONDS`` per §5.3.
    c_phi
        φ-scaling parameter (the same value Test A uses for the
        headline run).
    B
        Permutation count for each subset's Test A. Production runs
        use ``gcpsig.mmd.B_PREREG = 10_000``.
    seed
        Optional integer seed. ``None`` defers each child operation to
        the harness default; an explicit seed deterministically derives
        four child streams (Nelson Test A, other Test A, bootstrap CI,
        power estimation).
    bootstrap_B
        Number of bootstrap resamples for the Δ-CI and the power
        estimator. Default ``10_000`` per pre-reg §6.5.

    Returns
    -------
    TestEResult

    Raises
    ------
    ValueError
        If the locked-depth or locked-window-size constraints fail;
        if any event is missing from ``baselines_by_event``; if either
        partition contains fewer than two events; if any event has no
        baselines.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    if T_seconds not in LOCKED_WINDOW_SIZES_SECONDS:
        raise ValueError(
            f"T_seconds must be one of {sorted(LOCKED_WINDOW_SIZES_SECONDS)} per "
            f"docs/pre_registration.md §5.3; got T_seconds={T_seconds}"
        )
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got {B}")
    if bootstrap_B < 1:
        raise ValueError(f"bootstrap_B must be ≥ 1; got {bootstrap_B}")
    if not events:
        raise ValueError("events must contain at least one event")

    nelson_events: list[TestEEventInput] = []
    other_events: list[TestEEventInput] = []
    for ev in events:
        if ev.record.id not in baselines_by_event:
            raise ValueError(f"baselines_by_event missing entry for event id {ev.record.id}")
        if not baselines_by_event[ev.record.id]:
            raise ValueError(f"event id {ev.record.id} has no baselines in baselines_by_event")
        (nelson_events if is_nelson_attributed(ev.record) else other_events).append(ev)

    if len(nelson_events) < 2:
        raise ValueError(
            f"Nelson-attributed subset must contain at least 2 events; got {len(nelson_events)}"
        )
    if len(other_events) < 2:
        raise ValueError(
            f"other-attributed subset must contain at least 2 events; got {len(other_events)}"
        )

    # Per-subset path bundles. Within each subset, baselines are
    # concatenated in event order; the bootstrap below tracks which
    # rows belong to which event via ``baseline_row_blocks``.
    def _bundle(
        subset: list[TestEEventInput],
    ) -> tuple[
        list[npt.NDArray[np.floating]],
        list[npt.NDArray[np.floating]],
        list[npt.NDArray[np.int64]],
    ]:
        event_paths: list[npt.NDArray[np.floating]] = [ev.path for ev in subset]
        baseline_paths: list[npt.NDArray[np.floating]] = []
        row_blocks: list[npt.NDArray[np.int64]] = []
        cursor = 0
        for ev in subset:
            block = list(baselines_by_event[ev.record.id])
            baseline_paths.extend(block)
            row_blocks.append(np.arange(cursor, cursor + len(block), dtype=np.int64))
            cursor += len(block)
        return event_paths, baseline_paths, row_blocks

    nelson_event_paths, nelson_baseline_paths, nelson_row_blocks = _bundle(nelson_events)
    other_event_paths, other_baseline_paths, other_row_blocks = _bundle(other_events)

    # Deterministic seed derivation: one child seed per downstream
    # operation. Two calls with the same top-level seed produce
    # identical Nelson Test A, other Test A, bootstrap, and power
    # streams. ``None`` propagates to each child for harness-default
    # behaviour.
    seed_nelson: int | None
    seed_other: int | None
    seed_bootstrap: int | None
    seed_power: int | None
    if seed is None:
        seed_nelson = None
        seed_other = None
        seed_bootstrap = None
        seed_power = None
    else:
        ss = np.random.SeedSequence(seed)
        children = ss.spawn(4)
        seed_nelson = int(children[0].generate_state(1, dtype=np.uint32)[0])
        seed_other = int(children[1].generate_state(1, dtype=np.uint32)[0])
        seed_bootstrap = int(children[2].generate_state(1, dtype=np.uint32)[0])
        seed_power = int(children[3].generate_state(1, dtype=np.uint32)[0])

    test_a_nelson, X_n, Y_n = _run_test_a_on_subset(
        nelson_event_paths,
        nelson_baseline_paths,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        B=B,
        seed=seed_nelson,
    )
    test_a_other, X_o, Y_o = _run_test_a_on_subset(
        other_event_paths,
        other_baseline_paths,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        B=B,
        seed=seed_other,
    )

    delta_observed = test_a_nelson.mmd_squared - test_a_other.mmd_squared

    # Bootstrap CI over events. Sample sizes match the observed subset
    # sizes so each bootstrap distribution is a draw from a sampling
    # distribution of size ``n_nelson`` / ``n_other`` respectively.
    boot_rng = np.random.default_rng(seed_bootstrap)
    K_ee_n = linear_gram(X_n, X_n)
    K_bb_n = linear_gram(Y_n, Y_n)
    K_eb_n = linear_gram(X_n, Y_n)
    K_ee_o = linear_gram(X_o, X_o)
    K_bb_o = linear_gram(Y_o, Y_o)
    K_eb_o = linear_gram(X_o, Y_o)
    nelson_boot = _cluster_bootstrap_mmd_squared(
        X_n,
        Y_n,
        nelson_row_blocks,
        sample_size=len(nelson_events),
        rng=boot_rng,
        B_bootstrap=bootstrap_B,
        K_ee=K_ee_n,
        K_bb=K_bb_n,
        K_eb=K_eb_n,
    )
    other_boot = _cluster_bootstrap_mmd_squared(
        X_o,
        Y_o,
        other_row_blocks,
        sample_size=len(other_events),
        rng=boot_rng,
        B_bootstrap=bootstrap_B,
        K_ee=K_ee_o,
        K_bb=K_bb_o,
        K_eb=K_eb_o,
    )
    delta_boot = nelson_boot - other_boot
    ci_lower = float(np.quantile(delta_boot, 0.025))
    ci_upper = float(np.quantile(delta_boot, 0.975))

    # Power-adequacy guard. ``other_subset_power`` is the estimated
    # probability that the other-subset Test A would reject at
    # ``α = POWER_ALPHA`` against an alternative of magnitude
    # ``test_a_nelson.mmd_squared``.
    power_rng = np.random.default_rng(seed_power)
    other_subset_power = _estimate_other_subset_power(
        X_n,
        Y_n,
        nelson_row_blocks,
        test_a_other.permutation_distribution,
        n_other_events=len(other_events),
        rng=power_rng,
        B_power=bootstrap_B,
    )

    zone_nelson = _decision_zone(test_a_nelson.p_value)
    zone_other = _decision_zone(test_a_other.p_value)
    interpretation, delta_significant = _classify(
        zone_nelson=zone_nelson,
        zone_other=zone_other,
        delta_observed=delta_observed,
        delta_ci=(ci_lower, ci_upper),
        other_subset_power=other_subset_power,
    )

    return TestEResult(
        test_a_nelson=test_a_nelson,
        test_a_other=test_a_other,
        delta_observed=delta_observed,
        delta_ci=(ci_lower, ci_upper),
        delta_significant=delta_significant,
        n_nelson=len(nelson_events),
        n_other=len(other_events),
        other_subset_power=other_subset_power,
        interpretation=interpretation,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        B=B,
        bootstrap_B=bootstrap_B,
    )
