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
from gcpsig.mmd.permutation import ProtocolViolationError, permutation_test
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
    "central": {"_window", "stack_features", "family_contrasts", "share_of_values", "_over_tiles"},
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


def test_one_worker_replaces_nothing() -> None:
    before = {n: getattr(br, n) for n in ("headline_events", "period_accumulator", "_window")}
    with ManyCore(1) as pool, mc.on_many_cores(pool):
        assert {n: getattr(br, n) for n in before} == before
        assert vars(ta)["permutation_test"] is permutation_test


def test_section_694_under_the_floor_is_refused_before_a_process_is_asked() -> None:
    """§6.9.4 is a primary battery test: fewer than 10,000 shuffles need a stated reason."""
    present = np.ones((60, 4), dtype=bool)
    windows = [
        ta.ArtefactWindow(valid_mask=present, out_of_bound=~present, roster_width=4)
        for _ in range(4)
    ]
    with ManyCore(WORKERS) as pool, mc.on_many_cores(pool):
        assert vars(ta)["permutation_test"] is not permutation_test
        with pytest.raises(ProtocolViolationError):
            ta.run_timing_archive_test(windows[:2], windows[2:], B=9_999)
        assert pool.tallies == []


def test_a_process_builds_the_family_lookup_from_the_locked_periods() -> None:
    periods = [Period(3, "Orion", None, None, 0.0, 0.0, row=1, basis="planted")]
    held = mc.EggHosts(periods, family_of(periods))
    assert held.__getstate__()["_lookup"] is None
    with pytest.raises(KeyError):
        held.load("site_of")
