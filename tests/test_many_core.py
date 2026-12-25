"""The pool that calls registered functions ahead: an answer is read only for its own input."""

from __future__ import annotations

import types
from collections.abc import Iterator
from typing import Any

import numpy as np
import pytest

from gcpsig.many_core import (
    Ahead,
    ManyCore,
    Shared,
    UnlikeRegisteredError,
    bound,
    left_to_the_run,
    run_ahead,
)

# A module of made-up registered functions, which a run calls by its module's names.
registered = types.ModuleType("registered")


def scaled(x: float, *, by: float) -> float:
    if x < 0:
        raise ValueError(f"negative: {x}")
    if x == 99:
        raise UnlikeRegisteredError("read ahead, and not the registered one")
    return x * by


def drawn(n: int, rng: np.random.Generator) -> np.ndarray[Any, Any]:
    return rng.normal(size=n)


@pytest.fixture(autouse=True)
def _names() -> Iterator[None]:
    vars(registered).update(scaled=scaled, drawn=drawn)
    yield


@pytest.fixture(scope="module")
def pool() -> Iterator[ManyCore]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("OMP_NUM_THREADS", "1")
        mp.setenv("OPENBLAS_NUM_THREADS", "1")
        with ManyCore(2) as opened:
            yield opened


SCALED = Ahead(registered, "scaled", lambda *_, **__: 0.0)


def test_the_run_reads_its_answers(pool: ManyCore) -> None:
    def run() -> list[float]:
        return [vars(registered)["scaled"](float(x), by=0.1) for x in range(5)]

    assert run_ahead(pool, run, [SCALED]) == [x * 0.1 for x in map(float, range(5))]
    tally = pool.tallies[-1]
    assert (tally.noted, tally.read, tally.in_place) == (5, 5, 0)


def test_an_input_that_was_not_noted_is_computed_in_place(pool: ManyCore) -> None:
    """The second call depends on the first's answer, so it was noted wrong."""

    def run() -> float:
        call = vars(registered)["scaled"]
        return float(call(call(2.0, by=3.0), by=5.0))

    assert run_ahead(pool, run, [SCALED]) == 30.0
    tally = pool.tallies[-1]
    assert (tally.noted, tally.read, tally.in_place) == (2, 1, 1)


def test_a_call_that_raises_raises_in_its_own_place(pool: ManyCore) -> None:
    seen: list[float] = []

    def run() -> None:
        for x in (1.0, 2.0, -3.0, 4.0):
            seen.append(vars(registered)["scaled"](x, by=1.0))

    with pytest.raises(ValueError, match=r"negative: -3\.0"):
        run_ahead(pool, run, [SCALED])
    assert seen[4:] == [1.0, 2.0]


def test_a_reading_unlike_the_registered_one_stops_the_run(pool: ManyCore) -> None:
    """The call is not made again in place, whether a process met it or the noting run did."""
    called: list[float] = []

    def run() -> None:
        called.append(vars(registered)["scaled"](99.0, by=0.1))

    with pytest.raises(UnlikeRegisteredError):
        run_ahead(pool, run, [SCALED])
    assert called == [0.0]  # the noting run's stand-in alone
    with pytest.raises(UnlikeRegisteredError), left_to_the_run():
        scaled(99.0, by=0.1)
    with left_to_the_run():
        scaled(-1.0, by=0.1)


def test_a_stream_is_left_where_the_function_leaves_it(pool: ManyCore) -> None:
    """Two draws from one stream: the second is noted at the wrong state, and still right."""

    def run() -> list[bytes]:
        rng = np.random.default_rng(3)
        return [vars(registered)["drawn"](4, rng).tobytes() for _ in range(2)]

    want = run()
    assert run_ahead(pool, run, [Ahead(registered, "drawn", lambda *_: np.zeros(4))]) == want
    tally = pool.tallies[-1]
    assert (tally.read, tally.in_place) == (1, 1)


def test_each_read_is_a_result_of_its_own(pool: ManyCore) -> None:
    """The registered function returns a new array each call, so a caller may change it."""

    def run() -> list[float]:
        out = []
        for _ in range(2):
            got = vars(registered)["drawn"](3, np.random.default_rng(1))
            got += 1.0
            out.append(float(got[0]))
        return out

    first, second = run_ahead(pool, run, [Ahead(registered, "drawn", lambda *_: np.zeros(3))])
    assert first == second == run()[0]


def test_an_input_that_cannot_be_sent_is_computed_in_place(pool: ManyCore) -> None:
    vars(registered)["called"] = called

    def run() -> int:
        return int(vars(registered)["called"](lambda: 7))

    assert run_ahead(pool, run, [Ahead(registered, "called", lambda _: 0)]) == 7
    assert (pool.tallies[-1].noted, pool.tallies[-1].in_place) == (0, 1)


def called(function: Any) -> int:
    return int(function())


class Named(Shared):
    """Shares one list, by name."""

    def __init__(self, held: list[int]) -> None:
        self.held = held

    def token(self, obj: object) -> object | None:
        return "held" if obj is self.held else None

    def load(self, token: Any) -> object:
        assert token == "held"
        return self.held


def total(held: list[int], times: int) -> int:
    return sum(held) * times


def test_a_shared_object_is_sent_once_and_named_after(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    held = list(range(10_000))
    vars(registered)["total"] = total
    with ManyCore(2, Named(held)) as pool:
        sizes: list[int] = []
        real = pool.compute

        def compute(function: Any, sent: Any, tally: Any) -> Any:
            sizes.extend(map(len, sent))
            return real(function, sent, tally)

        monkeypatch.setattr(pool, "compute", compute)
        got = run_ahead(
            pool,
            lambda: [vars(registered)["total"](held, n) for n in (1, 2)],
            [Ahead(registered, "total", lambda *_: 0)],
        )
    assert got == [sum(held), 2 * sum(held)]
    assert len(sizes) == 2 and max(sizes) < 200


def test_map_raises_the_first_that_raises(pool: ManyCore) -> None:
    assert pool.map(abs, [(-1,), (2,)]) == [1, 2]
    with pytest.raises(ValueError, match="'x'"):
        pool.map(int, [("1",), ("x",), ("y",)])


def test_bound_puts_the_name_back_and_refuses_one_that_is_not_there() -> None:
    with pytest.raises(ZeroDivisionError), bound(registered, "scaled", abs):
        assert vars(registered)["scaled"] is abs
        raise ZeroDivisionError
    assert vars(registered)["scaled"] is scaled
    with pytest.raises(AttributeError), bound(registered, "absent", abs):
        pass


def test_a_pool_is_refused_where_a_process_may_start_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    with pytest.raises(ValueError, match="OMP_NUM_THREADS"):
        ManyCore(2)
    with ManyCore(1) as single:
        assert not single.on and run_ahead(single, lambda: 3, [SCALED]) == 3
    with pytest.raises(ValueError, match="positive"):
        ManyCore(0)
