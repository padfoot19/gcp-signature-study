"""Test A — truncated signature MMD (primary supervised test).

Implements ``docs/pre_registration.md`` §6.1: the headline
two-sample test on truncated signatures with permutation
calibration.

Pipeline (per pre-registration §6.1):

1. For each event and baseline window, take its §5.1 feature: the
   sub-path expected signature at depth ``L`` (the mean truncated
   signature over the window's τ_s* = 3 s sub-paths; amendment
   2026-07-11), e.g. from :func:`gcpsig.paths.features.stack_window_features`.
2. Weight level ``n`` by ``c^n`` (:func:`gcpsig.paths.features.phi_weight`)
   and stack into ``X ∈ R^{n × D}`` and ``Y ∈ R^{m × D}``, with
   ``D = Σ_{n=1}^{L} 4^n``. :func:`run_test_a_on_features` is this entry.
3. Compute the unbiased MMD² estimator with the chosen kernel:
   linear (the headline) or RBF (the robustness check, σ via
   median heuristic on the pooled sample).
4. Calibrate the null via :func:`gcpsig.mmd.permutation_test`
   at ``B`` permutations; the empirical p-value follows
   ``(1 + #ge) / (B + 1)``.

The path-based :func:`run_test_a` builds each window's **whole-window** φ-weighted signature
(``m = 1``) instead. Since the 2026-07-11 amendment that is §5.1's descriptive echo with no
confirmatory role, and nothing confirmatory calls it; this docstring described it as Test A's
pipeline until the §6.1 reconciliation (2026-10-07).

This module is the consumer of the ``gcpsig.mmd`` harness; it
is signature- and pre-registration-aware. The harness itself
is statistic-agnostic.

References
----------
- ``docs/pre_registration.md`` §6.1 (locked depths, kernel
  choices, B = 10,000); Appendix A (headline values
  ``L* = 5``, ``T* = 900``).
- Chevyrev & Oberhauser (2022), "Signature Moments to
  Characterize Laws of Stochastic Processes", JMLR 23, §7.1
  (truncated-MMD framework).
- Alden, Horvath, Issa (2025), "Signature Maximum Mean
  Discrepancy Two-Sample Statistical Tests", arXiv:2506.01718
  (φ-MMD construction).
- ``docs/phase3_diagnostics.md`` (φ-feature-level vs Alden's
  level-additive φ-MMD; we follow the literal pre-reg).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.mmd import (
    PermutationResult,
    linear_mmd_squared,
    median_heuristic_sigma,
    permutation_test,
    rbf_mmd_squared,
)
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import N_CHANNELS, phi_weight
from gcpsig.paths.signature import LOCKED_DEPTHS, phi_scaled_signature

#: Window sizes locked in ``docs/pre_registration.md`` §5.3 /
#: Appendix A. Enforced only by the path entries, :func:`run_test_a` here and Test B's
#: ``run_test_b``, which build the whole-window echo. The confirmatory feature entries check no T:
#: their features are precomputed, and Test D's perturbations need off-grid durations. Holding the
#: headline to this set is the Phase-3 run's (``s1-test-a-reporting-grid``). This said
#: :func:`run_test_a` enforced it and Test D "uses its own validation"; Test D validates no
#: duration (review, ``supervised/`` chunk 1, C3).
LOCKED_WINDOW_SIZES_SECONDS: Final[frozenset[int]] = frozenset({60, 300, 900, 3600})

#: Headline kernel literal type; ``rbf`` is the robustness check.
KernelName = Literal["linear", "rbf"]


@dataclass(frozen=True, eq=False)
class TestAResult:
    """Result bundle from :func:`run_test_a`.

    Marked ``__test__ = False`` so pytest does not try to collect this
    dataclass as a test class — its name shadows the ``Test*`` pytest
    discovery pattern by intent (matching pre-registration §6.1's
    "Test A" name).

    Attributes
    ----------
    mmd_squared
        Unbiased MMD² between the φ-weighted truncated-signature
        feature vectors of the event and baseline samples, with
        the chosen kernel.
    p_value
        Permutation right-tail p-value
        ``(1 + #{T_perm ≥ T_obs}) / (B + 1)``.
    permutation_distribution
        Length-``B`` array of MMD² values from permuted partitions,
        in draw order.
    B
        Permutation count used.
    depth
        Truncation depth ``L``. One of ``LOCKED_DEPTHS``.
    T_seconds
        Window duration: one of ``LOCKED_WINDOW_SIZES_SECONDS`` from :func:`run_test_a`; from
        :func:`run_test_a_on_features`, the caller's, unchecked (Test D records its perturbed
        durations, 450 s at ×0.5 of 900 s).
    c_phi
        φ-scaling parameter ``c`` (level-``n`` block multiplied by
        ``c^n``).
    kernel
        ``"linear"`` (headline) or ``"rbf"`` (robustness).
    n_event_paths
        Number of event paths consumed.
    n_baseline_paths
        Number of baseline paths consumed.
    """

    mmd_squared: float
    p_value: float
    permutation_distribution: npt.NDArray[np.float64]
    B: int
    depth: int
    T_seconds: int
    c_phi: float
    kernel: KernelName
    n_event_paths: int
    n_baseline_paths: int

    __test__ = False


def _stack_phi_signatures(
    paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    c_phi: float,
) -> npt.NDArray[np.float64]:
    """Stack per-path φ-weighted truncated signatures into a matrix.

    Each row is one path's flat signature; all paths must produce
    the same flat length, which means they must share the channel
    dimension ``d``. Path lengths can differ.
    """
    if not paths:
        raise ValueError("paths must contain at least one path")
    feats = [phi_scaled_signature(p, depth, c_phi) for p in paths]
    lengths = {f.shape[0] for f in feats}
    if len(lengths) != 1:
        raise ValueError(
            f"all paths must share channel dimension; got signature lengths {sorted(lengths)} "
            "(usually means inconsistent path channel counts)"
        )
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


def run_test_a(
    event_paths: Sequence[npt.NDArray[np.floating]],
    baseline_paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> TestAResult:
    """Run Test A on whole-window paths: §5.1's descriptive ``m = 1`` echo, not the headline.

    Each window's feature is its whole-window φ-weighted signature. §6.1's Test A reads the
    sub-path expected signature (amendment 2026-07-11), which :func:`run_test_a_on_features`
    takes; no confirmatory caller uses this entry. The echo reads only windows with every second
    reported, and a path cannot show a second's flag, so its paths come from
    :func:`gcpsig.paths.features.whole_window_echo`, which also counts the windows it leaves out
    (amendment 2026-11-13, fourth entry).

    Parameters
    ----------
    event_paths
        Sequence of event-window paths, each a 2-D ``(n_samples,
        n_channels)`` array as produced by
        ``Window.network_path()``.
    baseline_paths
        Sequence of matched-baseline-window paths, same shape
        contract.
    depth
        Truncation depth ``L``. Must lie in
        ``LOCKED_DEPTHS = {4, 5, 6}`` per pre-registration §6.1.
    T_seconds
        Window duration in seconds. Must lie in
        ``LOCKED_WINDOW_SIZES_SECONDS = {60, 300, 900, 3600}``
        per pre-registration §5.3.
    c_phi
        φ-scaling parameter selected at calibration per §9.1, on synthetic data
        (no run-time constraint to the grid; tests probe a wider
        range).
    kernel
        ``"linear"`` (headline, k(x, y) = ⟨x, y⟩) or ``"rbf"``
        (robustness, σ via median heuristic on pooled sample).
    B
        Permutation count. Production tests use ``B = 10_000``
        (``gcpsig.mmd.B_PREREG``).
    seed
        Optional integer seed for the permutation harness; see
        :func:`gcpsig.mmd.permutation_test` for the default
        behaviour.

    Returns
    -------
    TestAResult

    Raises
    ------
    ValueError
        If the locked-depth or locked-window-size constraints
        fail, the kernel name is unrecognised, ``B < 1``, or
        either path sample is empty.
    """
    require_prereg_permutations(
        B,
        context="Test A — truncated sig-MMD primary verdict",
        exploratory_reason=exploratory_reason,
    )
    if T_seconds not in LOCKED_WINDOW_SIZES_SECONDS:
        raise ValueError(
            f"T_seconds must be one of {sorted(LOCKED_WINDOW_SIZES_SECONDS)} per "
            f"docs/pre_registration.md §5.3; got T_seconds={T_seconds}"
        )
    return _run_test_a_unchecked_window_size(
        event_paths,
        baseline_paths,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        kernel=kernel,
        B=B,
        seed=seed,
    )


def _require_valid_c(c_phi: float) -> None:
    """Refuse a φ-scaling c that is not finite and positive, at entry, before any arithmetic.

    Tests A and B both read it (§6.1, §9.1's grid ``{0.25, …, 3.0}``). A non-finite c makes every
    level's statistic non-finite and every p-value the floor 1/(B + 1) (review,
    controls/runners/ chunk 3, I1); the statistic guards downstream would catch it too, on the
    observed statistic and before any permutation, but only after the observed levels are
    computed, and an infinite c first trips NumPy warnings there (``supervised/`` chunk 1, C6).
    A zero c is the mirror image: every level's statistic is 0 and every p the ceiling 1.0, the
    cleanest null, whatever the data, and a negative c is its absolute value's run in disguise
    (``supervised/`` chunk 1, I4). The calibration runners already refuse both.

    Raises
    ------
    ValueError
        If ``c_phi`` is not finite, or is zero or negative.
    """
    if not np.isfinite(c_phi) or c_phi <= 0.0:
        raise ValueError(f"c_phi must be positive and finite; got {c_phi}")


def _run_test_a_unchecked_window_size(
    event_paths: Sequence[npt.NDArray[np.floating]],
    baseline_paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None = None,
) -> TestAResult:
    """Test A core without the locked-window-size constraint.

    Internal entry point for :func:`gcpsig.supervised.test_d.run_test_d`'s whole-window
    (``m = 1``) branch, which runs Test A on perturbed window durations (e.g. ``T = 0.5 × T*``)
    that lie outside ``LOCKED_WINDOW_SIZES_SECONDS``; Test D's confirmatory branch goes through
    :func:`run_test_a_on_features`, which checks no T either. :func:`run_test_a`, which enforces
    §5.3's set, builds the whole-window echo and has no caller. (This said confirmatory callers
    outside Test D "must use :func:`run_test_a`"; review, ``supervised/`` chunk 1, C3.) Its other
    caller is the calibration control
    ``controls.runners.power_sweep``, whose tests run at short windows. (This named Test D as the
    only caller; seams lens S6, 2026-09-24. ``uniformity`` left it for ``run_test_a_on_features``
    on 2026-09-26; controls/runners chunk 3, K1 and seams S5.)

    The locked depth, kernel name and sample non-emptiness are validated as in
    :func:`run_test_a`. **The B ≥ 10,000 floor is not**: only ``B >= 1`` is checked, by the
    permutation test. This said "All other validation … is shared" (seams lens S6).
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    _require_valid_c(c_phi)
    if not event_paths:
        raise ValueError("event_paths must contain at least one path")
    if not baseline_paths:
        raise ValueError("baseline_paths must contain at least one path")

    X = _stack_phi_signatures(event_paths, depth=depth, c_phi=c_phi)
    Y = _stack_phi_signatures(baseline_paths, depth=depth, c_phi=c_phi)
    return _test_a_from_scaled_features(
        X, Y, depth=depth, T_seconds=T_seconds, c_phi=c_phi, kernel=kernel, B=B, seed=seed
    )


def run_test_a_on_features(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    n_channels: int = N_CHANNELS,
) -> TestAResult:
    """Run Test A on precomputed **raw** (c = 1) §5.1 feature matrices.

    The features entry for the §5.1 sub-path expected-signature
    construction (amendment 2026-07-11), whose per-window feature is a
    *mean* of sub-path signatures and so cannot be produced through the
    path-based :func:`run_test_a`. ``event_features`` / ``baseline_features``
    are ``(n, D)`` stacks of unscaled feature vectors
    (``D = Σ_{n=1}^{depth} n_channels**n``), e.g. from
    :func:`gcpsig.paths.features.stack_window_features`; the φ level
    weighting (``c^n``) is applied here, so this and :func:`run_test_a`
    on the corresponding whole-window signatures produce identical
    results (asserted in the test suite). ``T_seconds`` is metadata for
    the result bundle and is **not** validated against the locked set
    (the features are precomputed; Test D consumes off-grid durations).
    """
    require_prereg_permutations(
        B,
        context="Test A — truncated sig-MMD primary verdict (feature path)",
        exploratory_reason=exploratory_reason,
    )
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    _require_valid_c(c_phi)
    X = phi_weight(event_features, c=c_phi, n_channels=n_channels, depth=depth)
    Y = phi_weight(baseline_features, c=c_phi, n_channels=n_channels, depth=depth)
    return _test_a_from_scaled_features(
        X, Y, depth=depth, T_seconds=T_seconds, c_phi=c_phi, kernel=kernel, B=B, seed=seed
    )


def _test_a_from_scaled_features(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None,
) -> TestAResult:
    """Test A core: φ-scaled feature matrices → permutation → result.

    Shared by :func:`_run_test_a_unchecked_window_size` (path-based
    whole-window echo) and :func:`run_test_a_on_features` (the §5.1
    sub-path confirmatory entry), so the two build identical statistics
    from identical features.
    """
    if kernel not in ("linear", "rbf"):
        raise ValueError(f"kernel must be 'linear' or 'rbf'; got {kernel!r}")
    if X.shape[1] != Y.shape[1]:
        raise ValueError(
            f"event and baseline features must share dimension; "
            f"got X.shape={X.shape}, Y.shape={Y.shape}"
        )

    res: PermutationResult
    if kernel == "linear":
        res = permutation_test(X, Y, linear_mmd_squared, B=B, seed=seed)
    else:
        # Pre-compute σ once on the pooled sample. The pooled
        # sample is invariant under the permutation procedure, so
        # σ is invariant too — fixing it here both saves work and
        # makes the contract explicit.
        sigma = median_heuristic_sigma(X, Y)

        def _rbf(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
            return rbf_mmd_squared(x, y, sigma=sigma)

        res = permutation_test(X, Y, _rbf, B=B, seed=seed)

    return TestAResult(
        mmd_squared=res.observed,
        p_value=res.p_value,
        permutation_distribution=res.permutation_distribution,
        B=B,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        kernel=kernel,
        n_event_paths=X.shape[0],
        n_baseline_paths=Y.shape[0],
    )
