r"""Unbiased MMD² estimators for the linear and RBF kernels.

Implements the **unbiased quadratic-time estimator** of squared
MMD between two finite samples ``X = {X_i}_{i=1}^n`` and
``Y = {Y_j}_{j=1}^m`` with positive-definite kernel ``k``
(Gretton et al. 2012, JMLR 13, eq. 3; Chevyrev & Oberhauser 2022
§7.1; Alden et al. 2025 §2.2 eq. 5):

.. math::

   \widehat{\mathrm{MMD}}^2_u(X, Y)
     = \frac{1}{n(n-1)} \sum_{i \neq i'} k(X_i, X_{i'})
     + \frac{1}{m(m-1)} \sum_{j \neq j'} k(Y_j, Y_{j'})
     - \frac{2}{n m} \sum_{i, j} k(X_i, Y_j).

The estimator is unbiased for ``MMD²(P, Q)`` and can take negative
values in finite samples — that is the expected behaviour of an
unbiased estimator of a non-negative quantity, and the headline
test in ``docs/pre_registration.md`` §6.1 makes inference via the
permutation distribution rather than via the sign of the
statistic. The negativity is therefore not clipped.

References
----------
- Gretton, Borgwardt, Rasch, Schölkopf, Smola (2012), "A Kernel
  Two-Sample Test", JMLR 13, §2 (Lemma 6, Eq. 3).
- Chevyrev & Oberhauser (2022), "Signature Moments to Characterize
  Laws of Stochastic Processes", JMLR 23, §7.1 (Eq. 19).
- Alden, Horvath, Issa (2025), "Signature Maximum Mean Discrepancy
  Two-Sample Statistical Tests", arXiv:2506.01718, §2.2 (Eq. 5).
- ``docs/pre_registration.md`` §6.1 (linear-kernel headline,
  RBF-kernel robustness with median-heuristic σ).
- ``docs/phase3_diagnostics.md`` (formula provenance and unbiased
  vs biased estimator decision).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from gcpsig.mmd.kernels import (
    _validate_sample,
    linear_gram,
    median_heuristic_sigma,
    rbf_gram,
)


def _off_diagonal_sum(K: npt.NDArray[np.float64]) -> float:
    """Sum of off-diagonal entries of a square Gram matrix."""
    if K.shape[0] != K.shape[1]:
        raise ValueError(f"Gram matrix must be square; got shape {K.shape}")
    return float(K.sum() - np.trace(K))


def unbiased_mmd_squared_from_grams(
    K_xx: npt.NDArray[np.float64],
    K_yy: npt.NDArray[np.float64],
    K_xy: npt.NDArray[np.float64],
) -> float:
    """Unbiased MMD² from precomputed kernel Gram blocks.

    Lets callers that already hold a pooled Gram matrix (e.g.
    Test B's max-statistic permutation, where the same level
    Gram is reused across permutations) compute MMD² without
    rebuilding the kernel. ``K_xx`` and ``K_yy`` must be
    square; ``K_xy`` must have shape ``(n, m)`` with
    ``n = K_xx.shape[0]``, ``m = K_yy.shape[0]``, both ``≥ 2``.
    """
    n = K_xx.shape[0]
    m = K_yy.shape[0]
    if n < 2 or m < 2:
        raise ValueError(f"unbiased MMD² requires n ≥ 2 and m ≥ 2; got n={n}, m={m}")
    if K_xy.shape != (n, m):
        raise ValueError(f"K_xy shape {K_xy.shape} does not match (n={n}, m={m})")
    # NOTE (2026-08-27) — `term_xx + term_yy - term_xy` is a cancellation site, and it is a
    # SECOND one, distinct from the `‖a‖²+‖b‖²−2⟨a,b⟩` inside `pairwise_squared_distances`
    # that `docs/optimization_ledger.md` already names. On features carrying a common offset
    # μ, all three terms are O(‖μ‖²) while the answer is O(‖μx−μy‖²), so the relative error
    # grows as ‖μ‖²/MMD². Linear-kernel MMD²_u is translation-invariant in exact arithmetic,
    # so subtracting the pooled mean before forming the Grams removes the term outright.
    #
    # Measured (d = 1364, n = m = 60, longdouble reference):
    #
    #   ‖μ_pooled‖   direct rel. err   pooled-centred rel. err
    #        1e+02          2.211e-10                 5.902e-16
    #        1e+04          1.640e-05                 2.985e-15
    #        1e+06          2.619e-02                 2.995e-15
    #
    # Centring is genuinely more accurate, not merely different — its error stays at machine
    # epsilon whatever the offset. It is NOT applied, and the reason is not that the effect is
    # imaginary: at ‖μ‖ = 1e6 the permutation p-value does flip (0.59136 → 0.56811, B = 300).
    # It is that the production regime is nowhere near there. Measured at the locked c = 0.5,
    # ‖μ_pooled‖ = 1.70 (docs/phase2_diagnostics.md 2026-09-01) — about SIX orders below the
    # flip, with p-values identical at every scale up to 1e5. (This comment read "‖S‖ ≈ 9–13,
    # so ‖μ_pooled‖ ≈ 10" until 2026-09-01: wrong range, and the raw norm rather than the
    # φ-weighted one the estimator actually consumes.) Changing the estimator would perturb the last digits of every
    # MMD² already recorded, for a benefit that is currently zero, and the numerics of a
    # pre-registered estimator are a protocol decision rather than a cleanup.
    #
    # `TestNoCancellationAtProductionScale` guards the premise rather than the conclusion: it
    # fails if the feature scale ever moves far enough for this to matter.
    sum_xx = _off_diagonal_sum(K_xx)
    sum_yy = _off_diagonal_sum(K_yy)
    sum_xy = float(K_xy.sum())
    term_xx = sum_xx / (n * (n - 1))
    term_yy = sum_yy / (m * (m - 1))
    term_xy = 2.0 * sum_xy / (n * m)
    return float(term_xx + term_yy - term_xy)


def linear_mmd_squared(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
) -> float:
    r"""Unbiased MMD² estimator with the linear kernel ``k(x, y) = ⟨x, y⟩``.

    For samples ``X ∈ R^{n × d}`` and ``Y ∈ R^{m × d}``, returns

    .. math::

       \frac{1}{n(n-1)} \sum_{i \neq i'} \langle X_i, X_{i'}\rangle
       + \frac{1}{m(m-1)} \sum_{j \neq j'} \langle Y_j, Y_{j'}\rangle
       - \frac{2}{nm} \sum_{i, j} \langle X_i, Y_j\rangle.

    With the linear kernel this is an unbiased estimator of
    ``‖μ_X − μ_Y‖²`` in the Euclidean feature space; it is the
    headline statistic in ``docs/pre_registration.md`` §6.1 once
    ``X`` and ``Y`` are φ-weighted truncated signatures.

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``,
        ``n, m ≥ 2``. Must share feature dimension.

    Returns
    -------
    float
        Unbiased MMD². Can be negative in finite samples.

    Raises
    ------
    ValueError
        If either sample has fewer than 2 rows, or the feature
        dimensions disagree.
    """
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    K_xx = linear_gram(Xa, Xa)
    K_yy = linear_gram(Ya, Ya)
    K_xy = linear_gram(Xa, Ya)
    return unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)


def rbf_mmd_squared(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
    sigma: float | None = None,
) -> float:
    r"""Unbiased MMD² estimator with the RBF kernel.

    For samples ``X ∈ R^{n × d}`` and ``Y ∈ R^{m × d}`` and length
    scale ``σ > 0``, the kernel is
    ``k(x, y) = exp(−‖x − y‖² / (2σ²))`` and the estimator is the
    same Gretton 2012 form as :func:`linear_mmd_squared`.

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``,
        ``n, m ≥ 2``. Must share feature dimension.
    sigma
        Length scale. ``None`` (default) selects σ via the median
        heuristic on the pooled sample ``Z = X ∪ Y``, matching
        ``docs/pre_registration.md`` §6.1. The median heuristic is
        invariant under the pooled-and-shuffled permutation
        procedure (the pooled sample is invariant), so
        recomputing per permutation gives the same result as
        fixing σ once.

    Returns
    -------
    float
        Unbiased MMD² with the RBF kernel.

    Raises
    ------
    ValueError
        If either sample has fewer than 2 rows, the feature
        dimensions disagree, or an explicit ``sigma`` is
        non-positive.
    """
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    if sigma is None:
        sigma = median_heuristic_sigma(Xa, Ya)
    K_xx = rbf_gram(Xa, Xa, sigma)
    K_yy = rbf_gram(Ya, Ya, sigma)
    K_xy = rbf_gram(Xa, Ya, sigma)
    return unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)
