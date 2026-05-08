"""Test A — truncated signature MMD (primary supervised test).

Implements ``docs/pre_registration.md`` §6.1: the headline
two-sample test on truncated signatures with permutation
calibration.

Pipeline (per pre-registration §6.1):

1. For each event path ``X_i`` and each baseline path ``Y_j``,
   compute the φ-weighted truncated signature
   ``S^{≤L}_φ(X) = (c^n · S^{(n)}(X))_{n = 1}^{L}`` via
   :func:`gcpsig.paths.signature.phi_scaled_signature`.
2. Stack the per-path feature vectors into matrices
   ``X ∈ R^{n × D}`` and ``Y ∈ R^{m × D}`` where
   ``D = Σ_{n=1}^{L} d^n`` is the total flat-signature length
   (``d`` is the path's channel count).
3. Compute the unbiased MMD² estimator with the chosen kernel:
   linear (the headline) or RBF (the robustness check, σ via
   median heuristic on the pooled sample).
4. Calibrate the null via :func:`gcpsig.mmd.permutation_test`
   at ``B`` permutations; the empirical p-value follows
   ``(1 + #ge) / (B + 1)``.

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
from gcpsig.paths.signature import LOCKED_DEPTHS, phi_scaled_signature

#: Window sizes locked in ``docs/pre_registration.md`` §5.3 /
#: Appendix A. Run-time constraint enforced by :func:`run_test_a`;
#: Test D's perturbation analysis (next chunk) bypasses this set
#: deliberately and uses its own validation.
LOCKED_WINDOW_SIZES_SECONDS: Final[frozenset[int]] = frozenset({60, 300, 900, 3600})

#: Headline kernel literal type; ``rbf`` is the robustness check.
KernelName = Literal["linear", "rbf"]


@dataclass(frozen=True)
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
        Window duration. One of ``LOCKED_WINDOW_SIZES_SECONDS``.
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
) -> TestAResult:
    """Run Test A on a pair of event / baseline path samples.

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
        φ-scaling parameter selected on the tuning set per §9.1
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

    Internal entry point for :func:`gcpsig.supervised.test_d.run_test_d`,
    which intentionally runs Test A on perturbed window durations
    (e.g. ``T = 0.5 × T*``) that lie outside
    ``LOCKED_WINDOW_SIZES_SECONDS``. Outside Test D, callers must use
    :func:`run_test_a`, which enforces the locked window-size set per
    ``docs/pre_registration.md`` §5.3.

    All other validation (locked depth, kernel name, sample
    non-emptiness) is shared with :func:`run_test_a`.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    if kernel not in ("linear", "rbf"):
        raise ValueError(f"kernel must be 'linear' or 'rbf'; got {kernel!r}")
    if not event_paths:
        raise ValueError("event_paths must contain at least one path")
    if not baseline_paths:
        raise ValueError("baseline_paths must contain at least one path")

    X = _stack_phi_signatures(event_paths, depth=depth, c_phi=c_phi)
    Y = _stack_phi_signatures(baseline_paths, depth=depth, c_phi=c_phi)
    if X.shape[1] != Y.shape[1]:
        raise ValueError(
            f"event and baseline signatures must share feature dimension; "
            f"got X.shape={X.shape}, Y.shape={Y.shape} (paths likely have different "
            "channel counts)"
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
        n_event_paths=len(event_paths),
        n_baseline_paths=len(baseline_paths),
    )
