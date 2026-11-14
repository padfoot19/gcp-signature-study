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
