"""The battery's record is the same bytes on many processes as on one.

The oracle is the registered run: ``scripts/study1_battery_run.py`` at one worker, on the driver
suite's made-up archive (``tests/alternatives/test_battery_run_driver.py``, its ``e2e``), under
each rule.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.period_battery as pb
from gcpsig.alternatives import many_core as mc
from gcpsig.alternatives import timing_archive as ta
from gcpsig.alternatives.egghosts import Period, family_of
from gcpsig.many_core import ManyCore
from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.network.many_core import tiles_ahead
from tests.alternatives.test_battery_run_driver import (  # noqa: F401 -- two fixtures, by name
    _argv,
    _job,
    _setup,
    e2e,
    world,
)

pytestmark = pytest.mark.usefixtures("iisignature_only")
WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))

#: What each rule's run asks the pool for, by the function's name.
ASKED = {
    "central": {"_window", "stack_features", "family_contrasts", "_share_of_values", "_over_tiles"},
    "period": {"_window", "_over_tiles", "_read_windows"},
}


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")


@pytest.mark.parametrize("carrier", ["central", "period"])
def test_the_record_is_the_one_worker_run_s(
    carrier: str,
    e2e: dict[str, Any],  # noqa: F811
    world: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pools: list[ManyCore] = []
    module = _job()
    _setup(monkeypatch, module, world)
    real = module.ManyCore

    def kept(*args: Any, **kwargs: Any) -> ManyCore:
        pools.append(real(*args, **kwargs))
        return pools[-1]

    monkeypatch.setattr(module, "ManyCore", kept)
    names = [getattr(br, n) for n in ("_window", "build_window", "period_accumulator")]
    out = world["tmp"] / f"many-{carrier}"
    assert module.main(_argv(world, out, carrier=carrier, workers=WORKERS)) == 0
    one = world["tmp"] / f"e2e-{carrier}"
    assert (out / br.RECORD_FILE).read_bytes() == (one / br.RECORD_FILE).read_bytes()
    # The pool did the work: every name it answers for was asked, and nothing was done twice.
    (pool,) = pools
    done = {t.function.rsplit(".", 1)[-1]: t for t in pool.tallies}
    assert set(done) == ASKED[carrier]
    assert all(t.read > 0 and t.in_place == 0 for t in pool.tallies), capsys.readouterr().out
    assert [getattr(br, n) for n in ("_window", "build_window", "period_accumulator")] == names


class TestTheTiles:
    """The period rule's tiles, on the suite's own blocks."""

    def test_a_tile_whose_read_raised_is_read_in_its_own_place(
        self,
        world: dict[str, Any],  # noqa: F811
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The pool answers none of them: every tile is read here, and the blocks are the same."""
        lookup, blocks = family_of(world["periods"]), world["blocks"]
        want = br.period_accumulator(
            world["archive"], blocks, lookup, lambda *_: None, min_family_eggs=1
        )
        with ManyCore(WORKERS, mc.EggHosts(world["periods"], lookup)) as pool:
            real = pool.map

            def raised(function: Any, inputs: Any) -> Any:
                return [[None] * len(answers) for answers in real(function, inputs)]

            monkeypatch.setattr(pool, "map", raised)
            with mc.on_many_cores(pool):
                got = br.period_accumulator(
                    world["archive"], blocks, lookup, lambda *_: None, min_family_eggs=1
                )
        assert want.event_ids == got.event_ids
        for a, b in zip(
            vars(want.network(0.5)).values(), vars(got.network(0.5)).values(), strict=True
        ):
            assert np.array_equal(a, b)

    def test_an_answer_computed_with_other_arguments_is_refused(
        self,
        world: dict[str, Any],  # noqa: F811
    ) -> None:
        lookup = family_of(world["periods"])
        with ManyCore(WORKERS, mc.EggHosts(world["periods"], lookup)) as pool:
            answered = tiles_ahead(
                pool,
                pb.read_tile,
                mc._BatteryWindows(world["archive"]),
                world["blocks"],
                lookup,
                tau=3,
            )
            with pytest.raises(RuntimeError, match="other arguments"):
                answered(None, lookup, tau=5)


def _off_in_one_value(x: Any, y: Any) -> float:
    return linear_mmd_squared(x, y) + 1.0


def _never(_x: Any, _y: Any) -> float:
    return float("nan")


class TestThePermutations:
    """§6.9.4's test: its shuffles run here, its values come from the pool."""

    @pytest.mark.parametrize("statistic", [linear_mmd_squared, ta._rbf_statistic])
    def test_every_value_and_the_p_are_the_registered_test_s(self, statistic: Any) -> None:
        rng = np.random.default_rng(5)
        x, y = rng.normal(size=(9, 3)), rng.normal(size=(40, 3)) + 0.2
        want = permutation_test(x, y, statistic, 200, seed=11)
        with ManyCore(WORKERS) as pool:
            got = mc.permutations_ahead(pool, x, y, statistic, 200, seed=11)
            changed = mc.permutations_ahead(pool, x, y, _off_in_one_value, 200, seed=11)
        assert (got.observed, got.p_value, got.B) == (want.observed, want.p_value, want.B)
        assert got.permutation_distribution.tobytes() == want.permutation_distribution.tobytes()
        # A statistic that differs gives values that differ: the pool's are what is read.
        assert changed.permutation_distribution.tobytes() != want.permutation_distribution.tobytes()

    def test_it_raises_what_the_registered_test_raises(self) -> None:
        x = np.zeros((4, 2))
        for statistic, b in ((_never, 5), (linear_mmd_squared, 0)):
            with pytest.raises(ValueError):
                permutation_test(x, x, statistic, b, seed=1)
            with ManyCore(WORKERS) as pool, pytest.raises(ValueError):
                mc.permutations_ahead(pool, x, x, statistic, b, seed=1)


def test_one_worker_replaces_nothing() -> None:
    before = {n: getattr(br, n) for n in ("headline_events", "period_accumulator", "_window")}
    with ManyCore(1) as pool, mc.on_many_cores(pool):
        assert {n: getattr(br, n) for n in before} == before
        assert vars(ta)["permutation_test"] is permutation_test


def test_a_process_builds_the_family_lookup_from_the_locked_periods() -> None:
    periods = [Period(3, "Orion", None, None, 0.0, 0.0, row=1, basis="planted")]
    held = mc.EggHosts(periods, family_of(periods))
    assert held.__getstate__()["_lookup"] is None
    with pytest.raises(KeyError):
        held.load("site_of")
