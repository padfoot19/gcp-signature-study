"""The supplementaries' record is the same bytes on many processes as on one.

The oracle is the registered run: ``scripts/study1_supplementaries_run.py`` at one worker, on its
own suite's made-up archive (``tests/supervised/test_supplementaries_run.py``, its ``e2e``), where
Phase 5's period reading carried, so both of A1's halves are read.
"""

from __future__ import annotations

import os
from typing import Any

import pytest

from gcpsig.many_core import ManyCore, Tally
from gcpsig.network import lagged
from gcpsig.supervised import supplementaries_many_core as mc
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3 import many_core as phase3_many_core
from tests.supervised.test_supplementaries_run import (  # noqa: F401 -- two fixtures, by name
    CONFIG5,
    _argv,
    _configs,
    _job,
    e2e,
    world,
)

WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))
NAMES = ("build_window", "window_source", "central_windows", "scan_windows", "_lagged_tile")


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")


def test_the_record_is_the_one_worker_run_s(
    e2e: dict[str, Any],  # noqa: F811
    world: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pools: list[ManyCore] = []
    module = _job()
    _configs(monkeypatch)
    monkeypatch.setattr(module, "load_event_registry", lambda _: world["registry"])
    real = vars(phase3_many_core)["ManyCore"]

    def kept(*args: Any, **kwargs: Any) -> ManyCore:
        pools.append(real(*args, **kwargs))
        return pools[-1]

    monkeypatch.setattr(phase3_many_core, "ManyCore", kept)
    before = {name: getattr(sr, name) for name in NAMES}
    out = world["tmp"] / "many"
    assert module.main(_argv(world, out, workers=WORKERS)) == 0
    assert (out / sr.RECORD_FILE).read_bytes() == e2e["path"].read_bytes()
    period = e2e["doc"]["lagged_correlation_period"]
    assert period["not_run"] is None and period["result"], "A1's period half was not read"
    # The pool did the work: every name it answers for was asked, and nothing was done twice.
    # The first pool built the index, where the span is more than a year.
    pool = pools[-1]
    done: dict[str, Tally] = {t.function: t for t in pool.tallies}
    asked = {
        "gcpsig.network.phase5_run.match_contrast",
        "gcpsig.supervised.supplementaries_run.build_window",
        "gcpsig.supervised.supplementary.sub_window_profile",
        "gcpsig.network.many_core._read_windows",
        "gcpsig.network.lagged.lagged_triple",
        "gcpsig.network.many_core._over_tiles",
    }
    assert asked <= set(done)
    assert all(done[name].read > 0 and done[name].in_place == 0 for name in asked)
    assert {name: getattr(sr, name) for name in NAMES} == before


def test_the_period_half_s_answers_are_the_pool_s(
    world: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changed in the pool's hands, the answers change what is read; lost, they are read here."""
    options: dict[str, Any] = {"null_draws": CONFIG5.null_draws}
    want = sr.lagged_period_triples(world["archive"], world["blocks"], **options)

    def triples(change: Any) -> list[sr.LaggedBlock]:
        with ManyCore(WORKERS) as pool:
            real = pool.map

            def changed(function: Any, inputs: Any) -> Any:
                return [[change(a) for a in answers] for answers in real(function, inputs)]

            monkeypatch.setattr(pool, "map", changed)
            with mc.on_many_cores(pool):
                return sr.lagged_period_triples(world["archive"], world["blocks"], **options)

    def as_bytes(blocks: list[sr.LaggedBlock]) -> list[Any]:
        return [None if b.triples is None else b.triples.tobytes() for b in blocks]

    assert as_bytes(triples(lambda _: None)) == as_bytes(want)
    assert as_bytes(triples(lambda a: (a[0] + 1.0, a[1]))) != as_bytes(want)


def test_one_worker_replaces_nothing() -> None:
    before = {name: getattr(sr, name) for name in NAMES}
    triple = lagged.lagged_triple
    with ManyCore(1) as pool, mc.on_many_cores(pool):
        assert {name: getattr(sr, name) for name in NAMES} == before
        assert lagged.lagged_triple is triple
