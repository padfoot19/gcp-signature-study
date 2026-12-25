"""Tests A, B and C on many processes are the registered tests, value for value.

The oracle is the registered function of each, run here with nothing replaced.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pytest

from gcpsig.many_core import ManyCore
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError, permutation_test
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.supervised import test_a as test_a_module
from gcpsig.supervised import test_b as test_b_module
from gcpsig.supervised import tests_many_core as mc
from gcpsig.supervised.test_a import run_test_a_on_features
from gcpsig.supervised.test_b import run_test_b_on_features
from tests.supervised.phase3.test_many_core import differences

WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))
DEPTH = 5
SETTINGS: dict[str, Any] = {
    "depth": DEPTH,
    "T_seconds": 900,
    "c_phi": 0.5,
    "B": 100,
    "exploratory_reason": "a unit test",
}


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")


@pytest.fixture(scope="module")
def samples() -> tuple[Any, Any]:
    rng = np.random.default_rng(3)
    width = truncated_signature_dim(4, DEPTH)
    return rng.normal(size=(8, width)) + 0.05, rng.normal(size=(30, width))


def _tallies(pool: ManyCore) -> dict[str, tuple[int, int]]:
    return {t.function.rsplit(".", 1)[-1]: (t.read, t.in_place) for t in pool.tallies}


@pytest.mark.parametrize("kernel", ["linear", "rbf"])
def test_test_a_is_the_registered_one(samples: tuple[Any, Any], kernel: Any) -> None:
    want = run_test_a_on_features(*samples, kernel=kernel, seed=None, **SETTINGS)
    with ManyCore(WORKERS) as pool, mc.tests_on_many_cores(pool):
        got = run_test_a_on_features(*samples, kernel=kernel, seed=None, **SETTINGS)
    assert differences(want, got) == []
    assert len(set(want.permutation_distribution.tolist())) > 90
    assert _tallies(pool) == {"_test_a_share": (WORKERS, 0)}


@pytest.mark.parametrize("tau", [None, 3])
def test_test_b_is_the_registered_one(samples: tuple[Any, Any], tau: int | None) -> None:
    want = run_test_b_on_features(*samples, seed=7, tau=tau, **SETTINGS)
    with ManyCore(WORKERS) as pool, mc.tests_on_many_cores(pool):
        got = run_test_b_on_features(*samples, seed=7, tau=tau, **SETTINGS)
    assert differences(want, got) == []
    assert _tallies(pool) == {"_test_b_share": (WORKERS, 0)}


def test_what_the_registered_tests_refuse_is_refused(samples: tuple[Any, Any]) -> None:
    events, baselines = samples
    planted = events.copy()
    planted[2, 7] = np.nan
    with ManyCore(WORKERS) as pool, mc.tests_on_many_cores(pool):
        for bad in (planted, events[:1]):
            with pytest.raises(ValueError):
                run_test_a_on_features(bad, baselines, kernel="linear", seed=None, **SETTINGS)
            with pytest.raises(ValueError):
                run_test_b_on_features(bad, baselines, seed=None, **SETTINGS)


@pytest.mark.parametrize("B", [100, B_PREREG - 1])
def test_a_count_under_the_floor_is_refused_before_a_process_is_asked(
    samples: tuple[Any, Any], B: int
) -> None:
    """The floor each test is held to (10,000 shuffles) holds here: no reason given, no run."""
    asked = {**SETTINGS, "B": B, "exploratory_reason": None}
    with ManyCore(WORKERS) as pool, mc.tests_on_many_cores(pool):
        with pytest.raises(ProtocolViolationError):
            run_test_a_on_features(*samples, kernel="linear", seed=None, **asked)
        with pytest.raises(ProtocolViolationError):
            run_test_b_on_features(*samples, seed=None, **asked)
    assert _tallies(pool) == {}


def test_values_from_another_test_are_refused(
    samples: tuple[Any, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shares whose observed statistics are not this process's: the run stops."""
    with ManyCore(WORKERS) as pool:
        real = pool.map_or_none

        def moved(function: Any, inputs: Any) -> Any:
            return [[v + 1e-9 for v in values] for values in real(function, inputs)]

        monkeypatch.setattr(pool, "map_or_none", moved)
        with mc.tests_on_many_cores(pool):
            with pytest.raises(RuntimeError):
                run_test_a_on_features(*samples, kernel="linear", seed=None, **SETTINGS)
            with pytest.raises(RuntimeError):
                run_test_b_on_features(*samples, seed=None, **SETTINGS)


def test_a_process_that_raised_leaves_the_test_to_this_one(
    samples: tuple[Any, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    want_a = run_test_a_on_features(*samples, kernel="rbf", seed=None, **SETTINGS)
    want_b = run_test_b_on_features(*samples, seed=None, **SETTINGS)
    with ManyCore(WORKERS) as pool:
        real = pool.map_or_none
        monkeypatch.setattr(pool, "map_or_none", lambda f, i: [*real(f, i)[:-1], None])
        with mc.tests_on_many_cores(pool):
            got_a = run_test_a_on_features(*samples, kernel="rbf", seed=None, **SETTINGS)
            got_b = run_test_b_on_features(*samples, seed=None, **SETTINGS)
    assert differences(want_a, got_a) == [] == differences(want_b, got_b)


def test_the_names_are_the_registered_functions_again_afterwards() -> None:
    names = [
        (test_a_module, "_test_a_from_scaled_features"),
        (test_a_module, "permutation_test"),
        (test_b_module, "_test_b_from_levels"),
        (test_b_module, "_level_mmd_from_pooled_gram"),
    ]
    before = [getattr(m, n) for m, n in names]
    with ManyCore(1) as one, mc.tests_on_many_cores(one):
        assert [getattr(m, n) for m, n in names] == before
    with ManyCore(WORKERS) as pool, mc.tests_on_many_cores(pool):
        assert getattr(*names[0]) is not before[0] and getattr(*names[2]) is not before[2]
    assert [getattr(m, n) for m, n in names] == before
    assert vars(test_a_module)["permutation_test"] is permutation_test


def _fit(x: Any, scale: float) -> tuple[int, float]:
    if scale < 0:
        raise ValueError("a negative scale")
    return os.getpid(), float(x.sum() * scale)


def test_a_fit_is_read_for_the_input_it_was_made_from_and_no_other() -> None:
    x = np.arange(6.0)
    with ManyCore(WORKERS) as pool:
        fit = mc.fits_ahead(pool, _fit, [(x, 2.0), (x, -1.0)])
        there, value = fit(x.copy(), 2.0)
        assert there != os.getpid() and value == 30.0
        assert fit(x, 3.0) == (os.getpid(), 45.0)  # not asked for: fitted here
        with pytest.raises(ValueError):
            fit(x, -1.0)
    with ManyCore(1) as one:
        assert mc.fits_ahead(one, _fit, [(x, 2.0)]) is _fit
