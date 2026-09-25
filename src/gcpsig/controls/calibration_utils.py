"""Calibration utilities for Phase 6 controls.

Three small primitives consumed by the four control runners (still to
land — Path A defers them to after Phase 3 Test A / Test B exist):

* ``ks_uniformity_test`` — checks whether a vector of permutation
  p-values is consistent with the uniform distribution on ``[0, 1]``,
  used by the pseudorandom and shuffled-event controls (§6.8.1, §6.8.2).
* ``power_curve`` — runs a user-supplied test function across a grid of
  injection magnitudes, used by the synthetic-injection control
  (§6.8.3) and by §9.1 / §9.2 calibration.
* ``autocorrelation_block_length`` — selects the block-bootstrap block
  length for Phase 4 enrichment (§9.3) from an anomaly-score time
  series.
* ``monotone_within`` and ``MONOTONE_TOLERANCE`` — the §6.8.3 "power monotone in each generator's
  magnitude" rule, the one copy every power curve in ``controls/`` is judged by.
* ``replicates_for_cut``, ``replicates_for_step_allowance`` and ``median_relative_se`` — the
  replicate-resolution rule every §6.8/§9 Monte Carlo count is held to (amendment 2026-09-25, eighth
  entry).

References
----------
- ``docs/pre_registration.md`` §6.8 (controls), §9 (calibration steps).
- ``docs/phase6_diagnostics.md`` (this commit's design notes).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.config import RNG_SEED

# ---------------------------------------------------------------------------
# K–S uniformity test
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class KSResult:
    """Result of a one-sample Kolmogorov–Smirnov test against ``Uniform(0, 1)``.

    Attributes
    ----------
    statistic
        K–S test statistic (the supremum of ``|F̂(x) − x|`` for ``x ∈ [0, 1]``).
    p_value
        K–S p-value under the null that the input came from ``Uniform(0, 1)``.
    alpha
        Significance level used to populate ``passed``.
    n
        Number of p-values fed to the test.
    passed
        ``True`` iff ``p_value > alpha`` (the K–S test does not reject
        uniformity at the chosen level).
    """

    statistic: float
    p_value: float
    alpha: float
    n: int
    passed: bool


def ks_uniformity_test(
    p_values: Sequence[float] | npt.NDArray[np.floating],
    *,
    alpha: float = 0.05,
) -> KSResult:
    """Test whether ``p_values`` is consistent with ``Uniform(0, 1)``.

    Parameters
    ----------
    p_values
        One-dimensional sequence of empirical p-values.
    alpha
        Significance threshold for the ``passed`` flag. Default 0.05 to
        match §6.8.1 / §6.8.2 acceptance criterion.

    Returns
    -------
    KSResult
        Statistic, p-value, and a ``passed`` flag.

    Raises
    ------
    ValueError
        If ``p_values`` is empty, contains non-finite entries, or has
        any value outside ``[0, 1]``.

    Notes
    -----
    Uses ``scipy.stats.kstest`` with the ``"uniform"`` reference. The
    pre-registration's acceptance rule is ``p_value > 0.05``; rejection
    here means the permutation-test calibration is broken.
    """
    arr = np.asarray(p_values, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"p_values must be 1-D; got shape {arr.shape}")
    if arr.size == 0:
        raise ValueError("p_values is empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError("p_values contains non-finite entries")
    if np.any((arr < 0.0) | (arr > 1.0)):
        raise ValueError("p_values must lie in [0, 1]")

    result = stats.kstest(arr, "uniform")
    statistic = float(result.statistic)
    p_value = float(result.pvalue)
    return KSResult(
        statistic=statistic,
        p_value=p_value,
        alpha=alpha,
        n=int(arr.size),
        passed=p_value > alpha,
    )


# ---------------------------------------------------------------------------
# §6.8.3 monotonicity
# ---------------------------------------------------------------------------

#: The §6.8.3 monotone tolerance: a power curve is monotone when no step down between adjacent
#: magnitudes exceeds this. Set 2026-05-07 (``docs/phase6_diagnostics.md``, first-chunk item 10),
#: before any power curve existed; written into the pre-registration by amendment 2026-09-25 (the
#: owner's decision on review finding R1). It had three copies, and the one that decided the
#: recorded §6.8.3 PASS was neither audited nor recorded (reuse lens R1, 2026-09-25).
MONOTONE_TOLERANCE: Final[float] = 0.05


def lattice_counts(powers: Sequence[float], n: int) -> list[int] | None:
    """Return the rejection counts behind ``powers`` if every one is ``k/n``, else ``None``.

    A rate computed as ``k / n`` sits within about ``n × 1e-16`` of ``k`` once multiplied back, so
    ``1e-9`` separates it from a hand-built value; the earlier ``1e-6`` read ``0.45 − 1e-9`` at
    ``n = 400`` as the count 180. The rules that decide in exact arithmetic on counts read their
    counts here: :func:`monotone_within` and the §9.1 independent tie band.
    """
    if n < 1:
        return None
    counts = [round(p * n) for p in powers]
    if all(abs(k - p * n) <= 1e-9 for k, p in zip(counts, powers, strict=True)):
        return counts
    return None


def require_monotone_tolerance(tolerance: float, *, name: str = "tolerance") -> None:
    """Refuse a monotone tolerance that is negative, NaN or infinite.

    The one check every entry point makes before any cell runs. A bad tolerance failed only at the
    end of a sweep, after every cell (about 3.4 h at the legacy sweep's defaults, or a whole set-level
    curve), and ``inf`` gave two answers: refused on the exact path, accepted on the floating-point
    one (linear lens L7, 2026-09-25).

    Raises
    ------
    ValueError
        If ``tolerance`` is not a finite non-negative number.
    """
    if not (math.isfinite(tolerance) and tolerance >= 0.0):
        raise ValueError(f"{name} must be finite and non-negative; got {tolerance}")


def monotone_within(
    powers: Sequence[float],
    *,
    tolerance: float = MONOTONE_TOLERANCE,
    n: int | None = None,
) -> bool:
    """Return ``True`` iff no step down between adjacent powers exceeds ``tolerance``.

    This is the §6.8.3 rule: power non-decreasing in the magnitude, within the tolerance, so a step
    down of exactly ``tolerance`` is still monotone. Given ``n`` and powers that are counts over
    ``n``, it is decided in exact arithmetic on the counts: in floating point a step of exactly the
    tolerance was judged by rounding (``0.14 − 0.03`` exceeds ``0.11``), the shape of invariants
    lens I5. Other powers fall back to the floating-point form. A non-finite power is not monotone.

    Parameters
    ----------
    powers
        Rejection rates in increasing order of magnitude.
    tolerance
        The largest step down still called monotone. Must be non-negative.
    n
        The number of replicates each power is a proportion of, if known.

    Raises
    ------
    ValueError
        If ``tolerance`` is negative, NaN or infinite (:func:`require_monotone_tolerance`).

    References
    ----------
    ``docs/pre_registration.md`` §6.8 item 3; ``docs/amendments.md`` 2026-09-25.
    """
    require_monotone_tolerance(tolerance)
    ps = [float(p) for p in powers]
    if not all(math.isfinite(p) for p in ps):
        return False
    counts = lattice_counts(ps, n) if n is not None else None
    if n is not None and counts is not None:
        bound = Fraction(str(tolerance)) * n
        return all(prev - nxt <= bound for prev, nxt in itertools.pairwise(counts))
    return all(nxt >= prev - tolerance for prev, nxt in itertools.pairwise(ps))


#: The one-tenth resolution rule (amendment 2026-09-25, eighth entry; the owner's decision on
#: review finding I1): a Monte Carlo rate a gate compares with a registered cut ``p0`` is estimated
#: from enough replicates that its binomial standard error at the cut is at most a tenth of the
#: cut's distance to the nearer of 0 and 1. No replicate count was registered for the §9.1
#: selection, and a 200-replicate Type-I arm had selected c = 1.0 where 2,000 selected 0.5
#: (amendment 2026-08-24).
RESOLUTION_FRACTION: Final[Fraction] = Fraction(1, 10)

#: A median the gates read (the §9.2 threshold, the Test-C floor) needs a relative standard error
#: of at most 5% (the same entry).
MEDIAN_RELATIVE_SE: Final[float] = 0.05


def replicates_for_cut(cut: float) -> int:
    """Smallest replicate count whose binomial SE at ``cut`` is at most a tenth of its nearer bound.

    ``√(p0(1 − p0)/n) ≤ min(p0, 1 − p0)/10`` gives ``n ≥ 100 · max(p0, 1 − p0)/min(p0, 1 − p0)``,
    computed in exact arithmetic from the decimal cut: 1,900 at α = 0.05, 400 at the 0.80 power
    target, 900 at the §6.8(v)(b) visibility bar of 0.10, 9,900 at §6.8.5's Type-I of 0.01.

    Raises
    ------
    ValueError
        If ``cut`` is not strictly between 0 and 1.
    """
    if not (math.isfinite(cut) and 0.0 < cut < 1.0):
        raise ValueError(f"cut must lie strictly between 0 and 1, got {cut!r}")
    p = Fraction(str(cut))
    low, high = min(p, 1 - p), max(p, 1 - p)
    return math.ceil(high / (low * RESOLUTION_FRACTION**2))


def replicates_for_step_allowance(tolerance: float) -> int:
    """Smallest replicate count at which ``tolerance`` covers two SEs of a step between two rates.

    A step is the difference of two independent estimates; at p = 1/2, where it is widest, its
    SE is ``√(1/(2n))``, so ``2√(1/(2n)) ≤ tolerance`` gives ``n ≥ 2 / tolerance²`` — 800 for the
    registered 0.05 (amendment 2026-09-25, eighth entry). The allowance was first sized as two SEs
    of a single rate at n = 400, which covers one SE of a step.
    """
    require_monotone_tolerance(tolerance)
    if tolerance == 0:
        raise ValueError("a zero allowance covers no step at any replicate count")
    t = Fraction(str(tolerance))
    return math.ceil(2 / t**2)


def median_relative_se(median: float, q1: float, q3: float, n: int) -> float:
    """Approximate relative SE of a sample median from its quartiles: ``√(π/2)·σ̂/√n / median``.

    ``σ̂ = IQR / 1.349``, the normal approximation, which is what a record holding only the median
    and quartiles supports. Returns ``inf`` for a non-positive or non-finite median or quartile,
    or ``n < 1``, so a caller comparing with :data:`MEDIAN_RELATIVE_SE` fails closed.
    """
    values = (median, q1, q3)
    if n < 1 or not all(math.isfinite(v) for v in values) or median <= 0 or q3 < q1:
        return math.inf
    sigma = (q3 - q1) / 1.349
    return math.sqrt(math.pi / 2) * sigma / math.sqrt(n) / median


# ---------------------------------------------------------------------------
# Power curve
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PowerCurveResult:
    """Result of a power sweep across an injection-magnitude grid.

    Attributes
    ----------
    deltas
        Injection magnitudes the test was evaluated at, in the order
        passed to ``power_curve``.
    powers
        Empirical rejection rate at each ``delta``. Same length as
        ``deltas``.
    n_simulations
        Number of independent simulations per ``delta``.
    alpha
        Nominal Type-I level the test function was assumed to operate at
        (recorded only for reporting).
    """

    deltas: tuple[float, ...]
    powers: tuple[float, ...]
    n_simulations: int
    alpha: float

    def power_at(self, delta: float, *, atol: float = 1e-9) -> float:
        """Return the empirical power at ``delta`` (must be in ``deltas``)."""
        for d, p in zip(self.deltas, self.powers, strict=True):
            if abs(d - delta) <= atol:
                return p
        raise KeyError(
            f"delta={delta} not in evaluated grid {self.deltas} (use ``atol`` to widen the match)"
        )

    def is_monotonic_increasing(self, *, tolerance: float = MONOTONE_TOLERANCE) -> bool:
        """Return ``True`` iff powers are non-decreasing within ``tolerance``: :func:`monotone_within`.

        Strict monotonicity is unrealistic for finite simulations; the relaxed criterion
        ``power[i+1] >= power[i] - tolerance`` is §6.8.3's rule as registered by amendment
        2026-09-25. The 0.05 was chosen as two standard errors at ``n_simulations = 400`` for power
        around 0.5; the protocol registers the number, not that derivation.
        """
        return monotone_within(self.powers, tolerance=tolerance, n=self.n_simulations)


def power_curve(
    test_func: Callable[[float, np.random.Generator], bool],
    deltas: Sequence[float],
    n_simulations: int,
    *,
    seed: int = RNG_SEED,
    alpha: float = 0.05,
) -> PowerCurveResult:
    """Estimate rejection-rate (power) curve across ``deltas``.

    Parameters
    ----------
    test_func
        Callable ``(delta, rng) -> bool``. Returns ``True`` iff the
        underlying test rejects the null at the implementation's
        configured Type-I level. Must be deterministic given the
        ``rng`` argument so the curve is reproducible.
    deltas
        One-dimensional sequence of injection magnitudes.
    n_simulations
        Number of independent simulations per ``delta``. Larger values
        reduce monte-carlo noise on each power estimate.
    seed
        Parent seed routed through ``numpy.random.SeedSequence`` to
        produce one fresh ``np.random.Generator`` per
        ``(delta, simulation)`` pair. Defaults to
        ``gcpsig.config.RNG_SEED``.
    alpha
        Nominal Type-I level the test_func operates at. Recorded on the
        result for downstream reporting; not enforced here.

    Returns
    -------
    PowerCurveResult
        Empirical power at each ``delta``.

    Raises
    ------
    ValueError
        If ``deltas`` is empty or ``n_simulations <= 0``.

    Notes
    -----
    Reproducibility
    ---------------
    Two parallel calls with the same ``(deltas, n_simulations, seed)``
    produce identical results. Each ``(delta, simulation_index)`` pair
    receives a unique child SeedSequence spawn, so adding a ``delta``
    to the grid does not perturb the seeds of pre-existing entries.
    """
    deltas_t = tuple(float(d) for d in deltas)
    if not deltas_t:
        raise ValueError("deltas is empty")
    if n_simulations <= 0:
        raise ValueError(f"n_simulations must be positive; got {n_simulations}")

    seed_seq = np.random.SeedSequence(seed)
    delta_seqs = seed_seq.spawn(len(deltas_t))

    powers_list: list[float] = []
    for delta, child_seq in zip(deltas_t, delta_seqs, strict=True):
        sim_seqs = child_seq.spawn(n_simulations)
        n_rejected = 0
        for sim_seq in sim_seqs:
            rng = np.random.default_rng(sim_seq)
            if test_func(delta, rng):
                n_rejected += 1
        powers_list.append(n_rejected / n_simulations)

    return PowerCurveResult(
        deltas=deltas_t,
        powers=tuple(powers_list),
        n_simulations=n_simulations,
        alpha=alpha,
    )


# ---------------------------------------------------------------------------
# Block-bootstrap block length
# ---------------------------------------------------------------------------


def autocorrelation_block_length(
    time_series: Sequence[float] | npt.NDArray[np.floating],
    *,
    threshold: float = 0.1,
    max_lag_seconds: int = 86_400,
) -> int:
    """Return the §9.3 sup-window block length from an ACF, capped at ``max_lag_seconds``.

    Implements §9.3 (amendment 2026-07-08): the block length is the
    smallest lag ``L`` such that ``|ACF(k)| < threshold`` for *every* lag
    ``k`` in ``[L, max_lag]`` — one lag beyond the largest lag whose
    ``|ACF|`` still meets the threshold. This **sup-window** rule replaces
    the earlier *first-crossing* rule ("the first lag at which
    autocorrelation drops below 0.1"), which was blind to an ACF that dips
    below ``threshold`` at short lag and re-rises near the cap (diurnal
    periodicity) — first-crossing returned the short block, and the
    moving-block bootstrap then destroyed the diurnal dependence. The two
    rules coincide for a monotonically decaying ACF. Used to calibrate the
    block bootstrap for the Phase 4 enrichment test.

    Parameters
    ----------
    time_series
        One-dimensional sequence of ``float``-valued samples.
    threshold
        Absolute ACF value the search drops below. ``0 < threshold ≤ 1``.
    max_lag_seconds
        Inclusive upper bound on the returned block length.

    Returns
    -------
    int
        The sup-window block length: ``last_exceedance + 1`` where
        ``last_exceedance`` is the largest lag ``k`` in
        ``[1, min(max_lag_seconds, n − 1)]`` with ``|ACF(k)| ≥ threshold``,
        clipped to ``[1, min(max_lag_seconds, n − 1)]``. Returns ``1`` when
        ``|ACF|`` is below ``threshold`` at every lag, and the cap
        ``min(max_lag_seconds, n − 1)`` when ``|ACF|`` still meets the
        threshold at that cap (the ACF never "stays below" — the capped
        case that triggers the §10 descriptive-only contingency).

    Raises
    ------
    ValueError
        If ``time_series`` has fewer than two samples, contains
        non-finite values, has zero variance (an all-constant series
        has no defined ACF), or any of the parameters fall outside the
        documented ranges.

    Notes
    -----
    The ACF is computed via FFT convolution of the centred series; this
    is O(n log n) and exact up to floating-point error. Lag 0 is excluded
    by definition (``ACF(0) = 1``); the scan runs over lags ``1 …
    max_lag`` recording the last threshold exceedance, so it is O(n) in
    the number of lags and independent of where the ACF first drops.
    """
    arr = np.asarray(time_series, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"time_series must be 1-D; got shape {arr.shape}")
    if arr.size < 2:
        raise ValueError(f"time_series too short; need >= 2 samples, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("time_series contains non-finite values")
    if not 0.0 < threshold <= 1.0:
        raise ValueError(f"threshold must lie in (0, 1]; got {threshold}")
    if max_lag_seconds < 1:
        raise ValueError(f"max_lag_seconds must be >= 1; got {max_lag_seconds}")

    n = arr.size
    if np.all(arr == arr[0]):
        raise ValueError("time_series has zero variance; ACF is undefined")
    max_lag = min(max_lag_seconds, n - 1)
    acf_vals = _acf_fft(arr, max_lag)

    # Sup-window rule (§9.3, amendment 2026-07-08): the block length is the
    # smallest L such that |ACF(k)| < threshold for *every* lag k in
    # [L, max_lag] — i.e. one lag beyond the largest lag whose |ACF| still
    # meets the threshold. Robust to an ACF that dips below `threshold` at
    # short lag and re-rises near the cap (diurnal periodicity), which the
    # earlier first-crossing rule mishandled by returning the short block.
    # Coincides with first-crossing for a monotonically decaying ACF.
    exceedances = np.flatnonzero(np.abs(acf_vals[1 : max_lag + 1]) >= threshold)
    if exceedances.size == 0:
        return 1
    # `exceedances` indexes acf_vals[1:], so lag = index + 1; the largest such
    # lag is the last threshold exceedance and the block is one lag beyond it.
    last_exceedance_lag = int(exceedances[-1]) + 1
    return min(last_exceedance_lag + 1, max_lag)


def _acf_fft(x: npt.NDArray[np.float64], max_lag: int) -> npt.NDArray[np.float64]:
    """Compute the autocorrelation function of ``x`` up to ``max_lag``.

    Uses real FFT to compute the autocovariance, then normalises by the
    lag-0 entry so ``acf[0] == 1.0``.
    """
    n = x.size
    centred = x - x.mean()
    var0 = float(np.dot(centred, centred))
    if var0 == 0.0:
        raise ValueError("time_series has zero variance; ACF is undefined")
    nfft = 1 << int(np.ceil(np.log2(2 * n)))
    spectrum = np.fft.rfft(centred, nfft)
    acov = np.fft.irfft(spectrum * np.conj(spectrum), nfft)[: max_lag + 1]
    normalised: npt.NDArray[np.float64] = acov / acov[0]
    return normalised
