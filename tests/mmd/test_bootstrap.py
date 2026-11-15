"""Tests for ``gcpsig.mmd.bootstrap`` — the event bootstrap of an MMD² (§6.9.5, §7.1).

Oracle: each replicate by its definition, as the per-replicate loop formed it before
2026-11-14: the unbiased linear MMD² of the resampled event rows against the fixed baselines
(``linear_mmd_squared``), less the resampled rows' ``tr(Σ̂)/n``, with the rows drawn by
``default_rng(seed).integers(0, n, size=n)`` in turn.
"""

from __future__ import annotations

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
    out = np.empty(n_boot)
    for b in range(n_boot):
        r = x[rng.integers(0, n, size=n)]
        c = r - r.mean(axis=0)
        out[b] = linear_mmd_squared(r, y) - float((c**2).sum(axis=1).mean()) / n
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
    [((0.01, 0.2), True), ((-0.01, 0.2), False), ((-0.3, -0.1), False), ((0.0, 0.1), False)],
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
    resampled rows against the fixed baselines less the trace of their covariance in the kernel's
    feature space over n, ``(1 − mean K_xx)/n`` on the Gaussian kernel, whose diagonal is 1."""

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
        direct = []
        for _ in range(n_boot):
            xr = x[draws.integers(0, 12, size=12)]
            kxx = rbf_gram(xr, xr, sigma)
            stat = unbiased_mmd_squared_from_grams(kxx, kyy, rbf_gram(xr, y, sigma))
            direct.append(stat - (1.0 - kxx.mean()) / 12)
        np.testing.assert_allclose(fast, direct, rtol=1e-10, atol=1e-14)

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
