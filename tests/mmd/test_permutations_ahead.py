"""A permutation test's values computed by a pool are the registered test's, value for value.

The oracle is :func:`gcpsig.mmd.permutation.permutation_test`, run here on the rows themselves.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives.timing_archive import _rbf_statistic
from gcpsig.many_core import ManyCore
from gcpsig.mmd import permutations_ahead as pa
from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import linear_mmd_squared

WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))
#: Not a multiple of any pool's size, so the shares are of unequal lengths.
B = 199


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")


def _samples(columns: int = 3) -> tuple[Any, Any]:
    rng = np.random.default_rng(5)
    return rng.normal(size=(9, columns)), rng.normal(size=(40, columns)) + 0.2


def _one_more(x: Any, y: Any) -> float:
    return linear_mmd_squared(x, y) + 1.0


def _in_order(x: Any, y: Any) -> float:
    """Depend on the order of the rows, which a kernel statistic all but does not."""
    weights = np.arange(1, 1 + len(x) + len(y), dtype=np.float64)
    return float(weights @ np.vstack([x, y])[:, 0])


def _never(_x: Any, _y: Any) -> float:
    return float("nan")


def _by_process(_x: Any, _y: Any) -> float:
    return float(os.getpid())


@pytest.mark.parametrize("statistic", [linear_mmd_squared, _rbf_statistic, _in_order])
def test_every_value_and_the_p_are_the_registered_test_s(statistic: Any) -> None:
    x, y = _samples()
    want = permutation_test(x, y, statistic, B, seed=11)
    with ManyCore(WORKERS) as pool:
        got = pa.permutations_ahead(pool, x, y, statistic, B, seed=11)
        other = pa.permutations_ahead(pool, x, y, _one_more, B, seed=11)
    assert (got.observed, got.p_value, got.B) == (want.observed, want.p_value, want.B)
    assert got.permutation_distribution.tobytes() == want.permutation_distribution.tobytes()
    # Another statistic gives other values: the pool's are what is read.
    assert other.permutation_distribution.tobytes() != want.permutation_distribution.tobytes()


def test_the_default_stream_is_the_registered_one() -> None:
    """No seed: the registered stream depends on the samples' sizes, which row numbers keep."""
    x, y = _samples()
    want = permutation_test(x, y, linear_mmd_squared, B)
    with ManyCore(WORKERS) as pool:
        got = pa.permutations_ahead(pool, x, y, linear_mmd_squared, B)
    assert got.permutation_distribution.tobytes() == want.permutation_distribution.tobytes()


def test_it_raises_what_the_registered_test_raises() -> None:
    x, _ = _samples()
    for y, statistic, b in (
        (x, _never, 5),
        (x, linear_mmd_squared, 0),
        (x[:, :2], linear_mmd_squared, 5),
    ):
        with pytest.raises(ValueError):
            permutation_test(x, y, statistic, b, seed=1)
        with ManyCore(WORKERS) as pool, pytest.raises(ValueError):
            pa.permutations_ahead(pool, x, y, statistic, b, seed=1)


def test_a_pool_that_computes_another_observed_statistic_is_refused() -> None:
    x, y = _samples()
    with ManyCore(WORKERS) as pool, pytest.raises(RuntimeError):
        pa.permutations_ahead(pool, x, y, _by_process, 5, seed=1)


def test_a_share_that_raised_leaves_the_test_to_this_process() -> None:
    x, y = _samples()
    want = permutation_test(x, y, linear_mmd_squared, 50, seed=3)
    shares = [pa.share_of_values(x, y, linear_mmd_squared, 50, 3, k, 2) for k in range(2)]
    read = [shares[0], None]
    assert (
        pa.answered(read, x, y, linear_mmd_squared, 50, seed=3).permutation_distribution.tobytes()
        == want.permutation_distribution.tobytes()
    )
    # A share computed for another number of shuffles is not this test's.
    long = [pa.share_of_values(x, y, linear_mmd_squared, 60, 3, k, 2) for k in range(2)]
    with pytest.raises(RuntimeError):
        pa.answered(long, x, y, linear_mmd_squared, 50, seed=3)
