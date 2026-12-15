"""The event bootstrap of an MMD²: a percentile interval of tie-corrected replicates, resampling events.

Not Efron's bias-corrected (BC) percentile interval: there is no z₀ adjustment of the percentiles.
Each replicate's MMD² is corrected for the ties resampling puts back, and the interval is the plain
2.5th and 97.5th percentiles of the corrected replicates (:func:`event_bootstrap_interval`). Until
round 1 this line called it "bias-corrected percentile", which names the BC method.

**The correction is one constant, the sample's own** (Efron's bias correction: the bootstrap's
estimate of its own bias, E*[θ̂*] − θ̂, subtracted). Resampling n event rows with replacement into
the unbiased estimator shifts it, in expectation over the resamples, by exactly
``tr(Σ̂_X)/n``, Σ̂_X the sample's event-row covariance at divisor n − 1, in the kernel's feature
space: ``(tr G − 1ᵀG1/n) / (n(n − 1))`` on the event Gram G. Every replicate is taken less that
one number, so the replicates' bootstrap mean is the sample's MMD² exactly. Until 2026-12-09 each
replicate was taken less its own rows' trace at divisor n, which removes only (n − 1)²/n² of the
shift and leaves (2n − 1)/n² of it, upward: 0.44 of it at n = 4, 0.004 at n = 465 (round 1's
conformance finding F1, confirmed by enumerating every resample). The owner's decision of
2026-12-08, item 6(a); its amendment is 2026-12-08's thirteenth entry (drafted in
``docs/drafts/amendments_2026-12-08_A.md``).

§6.9.5's convention (amendment 2026-09-07), which §7.1 names for the MMD² tests' p ≥ 0.20 input
(Tests A and B since amendment 2026-11-14, second entry, read one-sided at 10,000 resamples). It
lived in :mod:`gcpsig.alternatives.day_of_week` as a private helper until the Phase-3 driver
needed the same interval; one implementation now serves both.

References
----------
- ``docs/pre_registration.md`` §6.9.5, §7.1; ``docs/amendments.md`` 2026-09-07 and 2026-11-14
  (second entry); amendment 2026-12-08, thirteenth entry (the constant correction).
- Efron & Tibshirani (1993), *An Introduction to the Bootstrap*, ch. 10: the bootstrap estimate of
  bias, E*[θ̂*] − θ̂, and the bias-corrected estimate it gives.
"""

from __future__ import annotations

from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.mmd.kernels import linear_gram, rbf_gram
from gcpsig.mmd.statistic import _off_diagonal_sum

#: Smallest stratum that gets a bootstrap CI (§6.9.5, amendment 2026-09-07).
#:
#: Below this the tie-corrected interval still misses its nominal rate — measured 10.0% at
#: n = 4 against a nominal 2.5%, one-directionally toward asserting an effect — so the stratum
#: reports its point estimate and an *underpowered* note instead. The seven-way scheme §6.9.5
#: permits is exactly where strata this small arise. That measurement read the per-replicate
#: correction this module made until 2026-12-09. Re-measured under the constant one, on §9's null
#: windows: 6.3–6.9% at n = 4 and 1.6–2.2% at n = 8, across the c grid
#: (``docs/phase3_diagnostics.md`` 2026-12-09). The floor stays 8, and any change to it is an
#: amendment of its own (amendment 2026-12-08, thirteenth entry, item 3).
MIN_N_FOR_CI: Final[int] = 8


def event_bootstrap_interval(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> tuple[float | None, float | None]:
    """Percentile 95% CI for MMD² over tie-corrected replicates, resampling event rows.

    A plain percentile interval, not Efron's BC: the percentiles are not adjusted.

    Cheap: the φ-scaled signatures are precomputed, so each replicate recomputes only the
    linear MMD² on resampled event rows against the fixed baseline.

    **Each replicate is bias-corrected by subtracting ``tr(Σ̂_X)/n``, one constant from the sample
    at divisor n − 1, and no CI is reported below ``MIN_N_FOR_CI``.** Both are load-bearing, and
    neither was here until 2026-09-07.

    ``linear_mmd_squared`` is the **unbiased** estimator: it removes the ``i = i′`` diagonal
    but not *duplicated rows*. Resampling with replacement puts ties back, and the ties
    restore exactly the bias the estimator exists to remove — the shift is ``tr(Σ̂_X)/n``,
    confirmed to four significant figures across five configurations and at production
    dimension (1364-dim φ-weighted signatures), and exact in expectation over every resample
    (``tests/mmd/test_bootstrap.py`` enumerates them).

    The consequence was not subtle. On null data where the true per-stratum MMD² is zero,
    the reported CI excluded zero **from above** in 27.7% / 16.0% / 7.0% of replicates at
    n = 4 / 8 / 20, against a nominal 2.5% — and the misses were **one-directional**, always
    toward asserting an effect. Correcting gave 10.0% / 2.0% / 2.0%, which is what set the
    n ≥ 8 floor: at n = 4 a 10% residual remained and no interval was honest enough to report.
    Those corrected rates were measured under the per-replicate correction of 2026-09-07, which
    left (2n − 1)/n² of the shift; the constant leaves none. Re-measured under it, on §9's null
    windows, the rates are 6.3–6.9% / 1.6–2.2% / 0.5–0.6% (:data:`MIN_N_FOR_CI`).

    Resampling **both** arms was measured and rejected (20.7% / 12.7% / 7.0%): ties inflate
    the ``K_yy`` term as well as ``K_xx``, and both push MMD² up, so the errors compound
    rather than cancel. That is the intuitive fix and it does not work.

    Returns ``(None, None)`` when the stratum is below the floor; the caller reports the
    point estimate with an *underpowered* note. Amendment 2026-09-07, §6.9.5.
    """
    n = event_features.shape[0]
    if n < MIN_N_FOR_CI:
        return None, None
    stats = event_bootstrap_statistics(event_features, baseline_features, n_boot=n_boot, seed=seed)
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def event_bootstrap_statistics(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> npt.NDArray[np.float64]:
    """Return each bootstrap replicate's bias-corrected linear MMD², resampling event rows.

    Replicate ``b`` draws ``n`` event rows with replacement from ``default_rng(seed)``, as the
    loop over :func:`gcpsig.mmd.statistic.linear_mmd_squared` did, and returns that estimator on
    the resampled rows against the fixed baselines, less one constant: ``tr(Σ̂)/n`` of the
    sample's event rows, Σ̂ at divisor n − 1 (Efron's bias correction, module docstring).

    **Computed from sums, not from each replicate's Grams.** The estimator is three sums over
    inner products. With the baselines fixed, the baseline term is computed once, and so are the
    event rows' Gram ``G`` and each event row's inner product with the baseline sum. A replicate
    drawing row ``i`` ``c_i`` times then has event sum ``cᵀGc − cᵀdiag(G)`` and cross sum
    ``c · (X Σ_j Y_j)``. At the headline (450 events, 4,500 baselines) a replicate's own Grams cost
    about 3 GFLOP, and 10,000 of them hours. The sums reassociate the arithmetic, so the values
    are not byte-identical to the per-replicate form; their agreement at production size is
    ``docs/optimization_ledger.md`` row 21, measured when each replicate's trace term was its own,
    ``(cᵀdiag(G)/n − cᵀGc/n²)/n``.

    Raises
    ------
    ValueError
        If ``n_boot`` is not positive, either sample has fewer than 2 rows, or the widths differ.
    """
    x = np.asarray(event_features, dtype=np.float64)
    y = np.asarray(baseline_features, dtype=np.float64)
    if n_boot < 1:
        raise ValueError(f"n_boot must be positive; got {n_boot}")
    if x.ndim != 2 or y.ndim != 2 or x.shape[1] != y.shape[1] or min(len(x), len(y)) < 2:
        raise ValueError(
            f"need two 2-D samples of width d, at least 2 rows; got {x.shape}, {y.shape}"
        )
    m, n = y.shape[0], x.shape[0]
    gram = x @ x.T
    diagonal = np.diag(gram).copy()
    cross = x @ y.sum(axis=0)
    # The baseline term as the reference forms it, so it is the same number.
    term_yy = _off_diagonal_sum(linear_gram(y, y)) / (m * (m - 1))
    # tr(Σ̂_X, ddof 1)/n from the centred rows, not from the Gram: tr G − 1ᵀG1/n is the same number
    # in ℝ and cancels the mean's square in float64.
    centred = x - x.mean(axis=0)
    shift = float(np.einsum("ij,ij->", centred, centred)) / ((n - 1) * n)
    return _resampled_statistics(
        gram, diagonal, cross, term_yy, shift, m=m, n_boot=n_boot, seed=seed
    )


def _resampled_statistics(
    gram: npt.NDArray[np.float64],
    diagonal: npt.NDArray[np.float64],
    cross: npt.NDArray[np.float64],
    term_yy: float,
    shift: float,
    *,
    m: int,
    n_boot: int,
    seed: int,
) -> npt.NDArray[np.float64]:
    """Run the resampling loop both kernels share, on the event Gram and the event-baseline sums.

    ``gram`` is the event rows' kernel matrix, ``diagonal`` its diagonal, ``cross[i]`` the sum of
    row i's kernel values against the ``m`` baselines and ``term_yy`` the baseline term.
    ``shift`` is the tie correction, subtracted from every replicate: the sample's ``tr(Σ̂)/n`` in
    the kernel's feature space at divisor n − 1, ``(tr G − 1ᵀG1/n)/(n(n − 1))``, which is the
    bootstrap mean of the shift duplicated rows put back (module docstring). Until 2026-12-09
    each replicate subtracted its own rows' ``(cᵀdiag(G)/n − cᵀGc/n²)/n``, whose bootstrap mean
    is (n − 1)²/n² of it.
    """
    n = gram.shape[0]
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        counts = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(np.float64)
        quad = float(counts @ gram @ counts)
        diag_sum = float(counts @ diagonal)
        term_xx = (quad - diag_sum) / (n * (n - 1))
        term_xy = 2.0 * float(counts @ cross) / (n * m)
        out[b] = term_xx + term_yy - term_xy - shift
    return out


def rbf_event_bootstrap_interval(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    sigma: float,
    n_boot: int,
    seed: int,
) -> tuple[float | None, float | None]:
    """Return the event bootstrap's 95% percentile interval for an RBF MMD², at a fixed bandwidth.

    The same construction as :func:`event_bootstrap_interval` on the Gaussian kernel: event rows
    resampled against the fixed baselines, each replicate tie-corrected by one constant, the
    sample's covariance trace in the kernel's feature space at divisor n − 1 over n, no interval
    below :data:`MIN_N_FOR_CI`. ``sigma`` is the observed test's own (the median heuristic on the
    pooled sample), held fixed across replicates. Phase 5's joint-RBF test reads it at p ≥ 0.20
    (§7.4's preamble, amendment 2026-11-10, sixth entry). The correction is derived exactly as the
    linear one; its coverage on the RBF kernel has not been measured, as the linear one's was
    (amendment 2026-09-07).
    """
    if event_features.shape[0] < MIN_N_FOR_CI:
        return None, None
    stats = rbf_event_bootstrap_statistics(
        event_features, baseline_features, sigma=sigma, n_boot=n_boot, seed=seed
    )
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def rbf_event_bootstrap_statistics(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    sigma: float,
    n_boot: int,
    seed: int,
) -> npt.NDArray[np.float64]:
    """Return each bootstrap replicate's tie-corrected RBF MMD², resampling event rows.

    Each is less one constant, the sample's feature-space ``tr(Σ̂)/n`` at divisor n − 1
    (:func:`_resampled_statistics`).

    Raises
    ------
    ValueError
        If ``n_boot`` or ``sigma`` is not positive, either sample has fewer than 2 rows, or the
        widths differ.
    """
    x = np.asarray(event_features, dtype=np.float64)
    y = np.asarray(baseline_features, dtype=np.float64)
    if n_boot < 1:
        raise ValueError(f"n_boot must be positive; got {n_boot}")
    if not (np.isfinite(sigma) and sigma > 0.0):
        raise ValueError(f"sigma must be finite and positive; got {sigma}")
    if x.ndim != 2 or y.ndim != 2 or x.shape[1] != y.shape[1] or min(len(x), len(y)) < 2:
        raise ValueError(
            f"need two 2-D samples of width d, at least 2 rows; got {x.shape}, {y.shape}"
        )
    m, n = y.shape[0], x.shape[0]
    gram = rbf_gram(x, x, sigma)
    diagonal = np.diag(gram).copy()
    cross = rbf_gram(x, y, sigma).sum(axis=1)
    term_yy = _off_diagonal_sum(rbf_gram(y, y, sigma)) / (m * (m - 1))
    # The feature space has no centred rows to read, so the trace is the Gram's; its entries lie in
    # (0, 1], so tr G − 1ᵀG1/n cancels nothing large.
    shift = (float(diagonal.sum()) - float(gram.sum()) / n) / (n * (n - 1))
    return _resampled_statistics(
        gram, diagonal, cross, term_yy, shift, m=m, n_boot=n_boot, seed=seed
    )


def interval_above_zero(interval: tuple[float | None, float | None]) -> bool:
    """§7.1's p ≥ 0.20 input for Tests A and B: whether the interval lies wholly above 0.

    Read on the side their p tests (amendment 2026-11-14, second entry): an interval wholly below
    0 beside p ≥ 0.20 is a clean null.

    Raises
    ------
    ValueError
        If the interval was withheld (below :data:`MIN_N_FOR_CI`) or is not two finite values in
        order: §7.1 then has no input to read, and a clean null is not to be assumed.
    """
    lo, hi = interval
    if lo is None or hi is None:
        raise ValueError("the interval was withheld: too few events for an event bootstrap")
    if not (np.isfinite(lo) and np.isfinite(hi) and lo <= hi):
        raise ValueError(f"not an interval: ({lo}, {hi})")
    return lo > 0.0
