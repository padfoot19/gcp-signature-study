"""Tests for ``gcpsig.mmd.bootstrap`` — the event bootstrap of an MMD² (§6.9.5, §7.1).

Oracles:

- **Each replicate by its definition**, as the per-replicate loop formed it before 2026-11-14:
  the unbiased linear MMD² of the resampled event rows against the fixed baselines
  (``linear_mmd_squared``), with the rows drawn by ``default_rng(seed).integers(0, n, size=n)``
  in turn, less the sample's ``tr(Σ̂)/n`` at divisor n − 1 (``np.cov``), one constant (the owner's
  decision of 2026-12-08, item 6(a), amendment 2026-12-08, thirteenth entry). Until 2026-12-09 it
  was less the resampled rows' own trace at divisor n.
- **Efron's bias correction, by enumeration** (Efron & Tibshirani 1993, ch. 10: the bootstrap's
  bias is E*[θ̂*] − θ̂). Every one of the nⁿ resamples is formed and its unbiased MMD² averaged, so
  the bootstrap mean is exact, with no Monte Carlo error; the module's replicates must then have
  that mean equal to the sample's MMD², to rounding. Round 1's conformance finding F1 did the same
  enumeration and found the per-replicate form short by (2n − 1)/n² of the shift.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable

import numpy as np
import pytest

from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.bootstrap import (
    MIN_N_FOR_CI,
    event_bootstrap_interval,
    event_bootstrap_statistics,
    interval_above_zero,
)


def _by_definition(x: np.ndarray, y: np.ndarray, n_boot: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = x.shape[0]
    shift = float(np.trace(np.cov(x, rowvar=False, ddof=1))) / n
    out = np.empty(n_boot)
    for b in range(n_boot):
        r = x[rng.integers(0, n, size=n)]
        out[b] = linear_mmd_squared(r, y) - shift
    return out


@pytest.mark.parametrize(
    ("n", "m", "d", "shift"), [(12, 40, 30, 0.0), (30, 90, 64, 0.4), (8, 8, 5, 2.0)]
)
def test_each_replicate_is_its_definition(n: int, m: int, d: int, shift: float) -> None:
    rng = np.random.default_rng(n * 1000 + m)
    x = rng.standard_normal((n, d)) + shift + 1.7
    y = rng.standard_normal((m, d)) + 1.7
    fast = event_bootstrap_statistics(x, y, n_boot=300, seed=5)
    np.testing.assert_allclose(fast, _by_definition(x, y, 300, 5), rtol=1e-9, atol=1e-12)


def _every_resample(n: int) -> list[list[int]]:
    """All nⁿ draws of n rows with replacement, each equally likely under the bootstrap."""
    return [list(idx) for idx in itertools.product(range(n), repeat=n)]


def _subtracted(
    stats: np.ndarray, x: np.ndarray, unbiased: Callable[[np.ndarray], float], seed: int
) -> np.ndarray:
    """What the module took from each replicate: the unbiased statistic on the rows it drew, less
    its replicate. The rows are redrawn by the module's recipe (``integers(0, n, size=n)``)."""
    draws = np.random.default_rng(seed)
    n = x.shape[0]
    return np.asarray([unbiased(x[draws.integers(0, n, size=n)]) - s for s in stats])


@pytest.mark.parametrize(("n", "d", "m"), [(4, 3, 6), (5, 2, 7)])
def test_the_replicates_bootstrap_mean_is_the_samples_statistic_exactly(
    n: int, d: int, m: int
) -> None:
    """Efron's bias correction removes the tie shift exactly (module docstring's oracle).

    The shift E*[U*] − θ̂ comes from enumerating every resample, and equals the sample's
    ``tr(Σ̂, ddof 1)/n``, the algebra's prediction. The module subtracts that one number from
    every replicate, so its replicates' bootstrap mean is θ̂. The fixture separates the forms: the
    per-replicate correction's enumerated mean misses θ̂ by (2n − 1)/n² of the shift, 0.4375 of
    it at n = 4 and 0.36 at n = 5.
    """
    rng = np.random.default_rng(20261208)
    x = rng.normal(size=(n, d)) + 0.7
    y = rng.normal(size=(m, d))
    theta = float(linear_mmd_squared(x, y))
    resamples = _every_resample(n)
    u = np.asarray([float(linear_mmd_squared(x[idx], y)) for idx in resamples])
    shift = float(u.mean()) - theta
    np.testing.assert_allclose(shift, np.trace(np.cov(x, rowvar=False, ddof=1)) / n, rtol=1e-12)
    own = np.asarray([np.trace(np.cov(x[idx], rowvar=False, ddof=0)) / n for idx in resamples])
    np.testing.assert_allclose(
        float((u - own).mean()) - theta, (2 * n - 1) / n**2 * shift, rtol=1e-12
    )
    seed = 3
    stats = event_bootstrap_statistics(x, y, n_boot=200, seed=seed)
    subtracted = _subtracted(stats, x, lambda r: float(linear_mmd_squared(r, y)), seed)
    np.testing.assert_allclose(subtracted, shift, rtol=1e-10)
    # So the module's replicates, over every resample, average to the sample's MMD²: zero residual.
    np.testing.assert_allclose(float(u.mean()) - float(subtracted[0]), theta, rtol=1e-10)


def test_the_interval_is_the_replicates_percentiles() -> None:
    rng = np.random.default_rng(3)
    x, y = rng.standard_normal((20, 10)) + 0.5, rng.standard_normal((60, 10))
    stats = event_bootstrap_statistics(x, y, n_boot=500, seed=9)
    assert event_bootstrap_interval(x, y, n_boot=500, seed=9) == (
        float(np.percentile(stats, 2.5)),
        float(np.percentile(stats, 97.5)),
    )


def test_below_the_floor_the_interval_is_withheld() -> None:
    rng = np.random.default_rng(4)
    x, y = rng.standard_normal((MIN_N_FOR_CI - 1, 5)), rng.standard_normal((40, 5))
    assert event_bootstrap_interval(x, y, n_boot=50, seed=1) == (None, None)


@pytest.mark.parametrize(
    ("interval", "above"),
    [
        ((0.01, 0.2), True),
        ((-0.01, 0.2), False),
        ((-0.3, -0.1), False),
        ((0.0, 0.1), False),
        # A point interval [a, a] is an interval, two finite values in order: it lies wholly above
        # 0 exactly when a > 0. The bootstrap gives one where every event row is the same.
        ((0.25, 0.25), True),
        ((-0.25, -0.25), False),
    ],
)
def test_the_interval_is_read_on_the_side_the_p_tests(
    interval: tuple[float, float], above: bool
) -> None:
    """Amendment 2026-11-14, second entry: only an interval wholly above 0 is the tension cell;
    one wholly below 0 is a clean null."""
    assert interval_above_zero(interval) is above


@pytest.mark.parametrize("interval", [(None, None), (0.2, 0.1), (float("nan"), 0.1)])
def test_no_input_is_not_read_as_a_clean_null(interval: tuple[float | None, float | None]) -> None:
    with pytest.raises(ValueError):
        interval_above_zero(interval)


@pytest.mark.parametrize("bad", [{"n_boot": 0}, {"x": np.zeros((1, 3))}, {"y": np.zeros((5, 4))}])
def test_malformed_input_is_refused(bad: dict[str, object]) -> None:
    args: dict[str, object] = {"x": np.zeros((5, 3)), "y": np.zeros((5, 3)), "n_boot": 10}
    args.update(bad)
    with pytest.raises(ValueError):
        event_bootstrap_statistics(args["x"], args["y"], n_boot=args["n_boot"], seed=0)  # type: ignore[arg-type]


class TestTheRbfEventBootstrap:
    """Oracle: each replicate computed directly on the same draws, the unbiased RBF MMD² of the
    resampled rows against the fixed baselines less one constant, the sample's covariance trace
    in the kernel's feature space at divisor n − 1 over n: ``(1 − mean K_xx)/(n − 1)`` on the
    Gaussian kernel, whose diagonal is 1, K_xx the sample's own Gram. And by enumeration, as the
    linear one: every resample's unbiased RBF MMD² averaged, the module's correction equal to it.
    """

    def test_each_replicate_is_the_direct_computation(self) -> None:
        from gcpsig.mmd.bootstrap import rbf_event_bootstrap_statistics
        from gcpsig.mmd.kernels import rbf_gram
        from gcpsig.mmd.statistic import unbiased_mmd_squared_from_grams

        rng = np.random.default_rng(5)
        x = rng.standard_normal((12, 3)) + 0.3
        y = rng.standard_normal((30, 3))
        sigma, n_boot, seed = 1.3, 40, 17
        fast = rbf_event_bootstrap_statistics(x, y, sigma=sigma, n_boot=n_boot, seed=seed)
        draws = np.random.default_rng(seed)
        kyy = rbf_gram(y, y, sigma)
        shift = (1.0 - rbf_gram(x, x, sigma).mean()) / (12 - 1)
        direct = []
        for _ in range(n_boot):
            xr = x[draws.integers(0, 12, size=12)]
            kxx = rbf_gram(xr, xr, sigma)
            stat = unbiased_mmd_squared_from_grams(kxx, kyy, rbf_gram(xr, y, sigma))
            direct.append(stat - shift)
        np.testing.assert_allclose(fast, direct, rtol=1e-10, atol=1e-14)

    def test_its_replicates_bootstrap_mean_is_the_samples_statistic_exactly(self) -> None:
        from gcpsig.mmd.bootstrap import rbf_event_bootstrap_statistics
        from gcpsig.mmd.kernels import rbf_gram
        from gcpsig.mmd.statistic import unbiased_mmd_squared_from_grams

        rng = np.random.default_rng(20261209)
        n, sigma, seed = 4, 1.3, 2
        x, y = rng.normal(size=(n, 3)), rng.normal(size=(6, 3))
        kyy = rbf_gram(y, y, sigma)

        def unbiased(xr: np.ndarray) -> float:
            kxx, kxy = rbf_gram(xr, xr, sigma), rbf_gram(xr, y, sigma)
            return float(unbiased_mmd_squared_from_grams(kxx, kyy, kxy))

        theta = unbiased(x)
        shift = float(np.mean([unbiased(x[idx]) for idx in _every_resample(n)])) - theta
        stats = rbf_event_bootstrap_statistics(x, y, sigma=sigma, n_boot=100, seed=seed)
        np.testing.assert_allclose(_subtracted(stats, x, unbiased, seed), shift, rtol=1e-10)

    def test_its_interval_and_its_refusals(self) -> None:
        from gcpsig.mmd.bootstrap import (
            MIN_N_FOR_CI,
            rbf_event_bootstrap_interval,
            rbf_event_bootstrap_statistics,
        )

        rng = np.random.default_rng(6)
        x, y = rng.standard_normal((20, 3)), rng.standard_normal((40, 3))
        stats = rbf_event_bootstrap_statistics(x, y, sigma=1.0, n_boot=200, seed=3)
        lo, hi = rbf_event_bootstrap_interval(x, y, sigma=1.0, n_boot=200, seed=3)
        assert (lo, hi) == (np.percentile(stats, 2.5), np.percentile(stats, 97.5))
        assert rbf_event_bootstrap_interval(
            x[: MIN_N_FOR_CI - 1], y, sigma=1.0, n_boot=10, seed=3
        ) == (None, None)
        for bad in (0.0, float("nan"), -1.0):
            with pytest.raises(ValueError):
                rbf_event_bootstrap_statistics(x, y, sigma=bad, n_boot=10, seed=3)
