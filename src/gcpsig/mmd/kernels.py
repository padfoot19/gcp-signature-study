"""Kernel Gram matrices and the median-heuristic length scale.

Provides the two kernels used by the pre-registered MMD test
(``docs/pre_registration.md`` §6.1):

- the linear kernel ``k(x, y) = ⟨x, y⟩`` — headline kernel for the
  φ-weighted truncated signature;
- the Gaussian (RBF) kernel ``k(x, y) = exp(−‖x − y‖² / (2σ²))`` —
  robustness kernel, with σ chosen by the median heuristic on the
  pooled sample.

The functions are sample-shape-agnostic: a "sample" is a row of a
2-D ``float64`` array of shape ``(n, d)``. Nothing here knows about
signatures, paths, or events — that decoupling is what lets the
same harness drive Phase 3 (Tests A, B, D), the Phase 6 controls,
and the Phase 5 matrix-level MMD without circular imports.

References
----------
- Chevyrev & Oberhauser (2022), "Signature Moments to Characterize
  Laws of Stochastic Processes", JMLR 23, §7.1 (Eq. 19): population
  MMD² and choice of κ ∈ {linear, RBF, Laplace}.
- Alden, Horvath, Issa (2025), "Signature Maximum Mean Discrepancy
  Two-Sample Statistical Tests", arXiv:2506.01718, §2.2 (Eq. 5):
  unbiased empirical estimator.
- Gretton, Borgwardt, Rasch, Schölkopf, Smola (2012), "A Kernel
  Two-Sample Test", JMLR 13, §2 and Lemma 6: unbiased estimator
  and median heuristic.
- ``docs/pre_registration.md`` §6.1 (linear-kernel headline,
  RBF-kernel robustness with median-heuristic σ).
- ``docs/phase3_diagnostics.md`` (formula provenance and the
  pooled-sample-invariance argument for the median heuristic
  under permutation).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def _validate_sample(name: str, X: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    """Coerce a feature-vector sample to a contiguous ``float64`` ``(n, d)`` array."""
    arr = np.ascontiguousarray(X, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2-D (n_samples, n_features); got ndim={arr.ndim}")
    if arr.shape[0] < 1:
        raise ValueError(f"{name} must contain at least one sample; got shape={arr.shape}")
    if arr.shape[1] < 1:
        raise ValueError(f"{name} must have at least one feature; got shape={arr.shape}")
    return arr


def linear_gram(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
) -> npt.NDArray[np.float64]:
    """Linear-kernel Gram matrix ``K[i, j] = ⟨X_i, Y_j⟩``.

    Parameters
    ----------
    X
        Feature-vector sample of shape ``(n, d)``.
    Y
        Feature-vector sample of shape ``(m, d)``. Must have the
        same feature dimension as ``X``.

    Returns
    -------
    np.ndarray of float64, shape ``(n, m)``
        Inner-product Gram matrix. The output is ``X @ Y.T`` cast
        to ``float64`` regardless of the input dtype.

    Raises
    ------
    ValueError
        If shapes are inconsistent.
    """
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    if Xa.shape[1] != Ya.shape[1]:
        raise ValueError(
            f"X and Y must share feature dimension; got X.shape={Xa.shape}, Y.shape={Ya.shape}"
        )
    out: npt.NDArray[np.float64] = Xa @ Ya.T
    return out


def pairwise_squared_distances(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
) -> npt.NDArray[np.float64]:
    """Pairwise squared Euclidean distances ``D[i, j] = ‖X_i − Y_j‖²``.

    Computed via the polarisation identity
    ``‖x − y‖² = ‖x‖² + ‖y‖² − 2⟨x, y⟩`` and clipped to ``≥ 0`` to
    suppress small negative values that arise from floating-point
    cancellation when ``X = Y``.

    Parameters
    ----------
    X
        Feature-vector sample of shape ``(n, d)``.
    Y
        Feature-vector sample of shape ``(m, d)``.

    Returns
    -------
    np.ndarray of float64, shape ``(n, m)``
    """
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    if Xa.shape[1] != Ya.shape[1]:
        raise ValueError(
            f"X and Y must share feature dimension; got X.shape={Xa.shape}, Y.shape={Ya.shape}"
        )
    xx = np.einsum("ij,ij->i", Xa, Xa)
    yy = np.einsum("ij,ij->i", Ya, Ya)
    cross = Xa @ Ya.T
    sq = xx[:, None] + yy[None, :] - 2.0 * cross
    out: npt.NDArray[np.float64] = np.maximum(sq, 0.0)
    return out


def rbf_gram(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
    sigma: float,
) -> npt.NDArray[np.float64]:
    """RBF (Gaussian) Gram matrix ``K[i, j] = exp(−‖X_i − Y_j‖² / (2σ²))``.

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``.
    sigma
        Length scale ``σ > 0``. Typically obtained from
        ``median_heuristic_sigma`` on the pooled sample.

    Returns
    -------
    np.ndarray of float64, shape ``(n, m)``
    """
    if not np.isfinite(sigma) or sigma <= 0.0:
        raise ValueError(f"sigma must be a positive finite float; got {sigma}")
    sq = pairwise_squared_distances(X, Y)
    return np.exp(-sq / (2.0 * sigma * sigma))


def median_heuristic_sigma(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
) -> float:
    """Median-heuristic length scale on the pooled sample ``Z = X ∪ Y``.

    Returns the median of the off-diagonal Euclidean pairwise
    distances over ``Z``. This is the convention used in
    ``docs/pre_registration.md`` §6.1 ("σ chosen by median heuristic on the same
    features")
    and in the empirical sections of Chevyrev & Oberhauser (2022)
    and Alden et al. (2025).

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``.

    Returns
    -------
    float
        ``σ = median{ ‖z_i − z_j‖ : i < j, z ∈ Z }``. Falls back to
        ``1.0`` when that median is **zero or non-finite**.

        Read the trigger literally, because it is wider than it looks
        and this docstring got it wrong once. It is *not* "every
        pairwise distance is zero" — a **median** of zero needs only
        **half** the pairs to coincide, so a pool of 12 duplicated rows
        and 2 distinct ones (three distinct points in all) takes the
        fallback. Measured 2026-08-27; the claim it replaces, written
        into this docstring the same day, said the fallback fired only
        when the sample had "fewer than two distinct points", which is
        false. A NaN anywhere in the pool also lands here, since
        ``np.median`` propagates it and the finiteness test catches it.

        **What the fallback costs, stated rather than buried.** The
        features these kernels consume are φ-weighted at the locked
        c = 0.5, where ``‖x‖`` measures **1.2–2.4** (median 1.66;
        ``docs/phase2_diagnostics.md`` 2026-09-01, 48 windows). So
        ``σ = 1.0`` is wrong relative to a feature scale of ≈ 2 and
        still drives every off-diagonal RBF entry toward 0; ``MMD²`` collapses toward
        zero and the §6.1 RBF robustness arm — and the §6.7 Phase-5 RBF
        **headline** — reports a null with no power and no error. The
        route to it in real data is a degenerate window set, not an
        exotic input. The value is left at ``1.0`` rather than changed
        here: σ selection is pre-registered (§6.1: "σ **chosen by**
        median heuristic **on the same features**" — the trailing
        clause is what pins the pooled sample) and its degenerate
        branch is a protocol decision, not a cleanup. ``gcpsig.study2.gdelt.sweep.rff`` already guards the
        same hazard on its own side, splitting its sample rather than
        passing it twice, "dragging the median down".

        There is exactly one route to it in the code, the
        ``σ ≤ 0 or non-finite`` test below. A second guard,
        ``if n_z < 2: return 1.0``, stood above it until 2026-08-27 and
        was both unreachable and redundant: :func:`_validate_sample`
        requires ``≥ 1`` row of *each* of ``X`` and ``Y``, so
        ``n_z = n + m ≥ 2`` always; and were the validator ever relaxed,
        ``n_z = 1`` yields an empty distance set, ``np.median([]) = nan``,
        and the finiteness test returns ``1.0`` anyway. Three mutants
        lived on that branch permanently, because no test can reach code
        no caller can reach.

    Notes
    -----
    Permutation invariance: the pooled sample ``Z`` is invariant
    under the pooled-and-shuffled permutation procedure of §6.1,
    so computing the median heuristic once on ``(X, Y)`` and
    reusing it across permutations gives the same numerical
    answer as recomputing per permutation. The harness in
    ``permutation.py`` therefore allows callers to fix σ once via
    a closure over ``rbf_mmd_squared``; recomputation per
    permutation is also valid and equivalent.
    """
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    if Xa.shape[1] != Ya.shape[1]:
        raise ValueError(
            f"X and Y must share feature dimension; got X.shape={Xa.shape}, Y.shape={Ya.shape}"
        )
    Z = np.vstack([Xa, Ya])
    n_z = Z.shape[0]  # ≥ 2 by _validate_sample; see Returns for why no guard here
    sq = pairwise_squared_distances(Z, Z)
    iu, ju = np.triu_indices(n_z, k=1)
    dists = np.sqrt(sq[iu, ju])
    sigma = float(np.median(dists))
    if not np.isfinite(sigma) or sigma <= 0.0:
        return 1.0
    return sigma
