"""A window's read unpacks only its own packed bytes (``DayCells.valid``; ledger row 24).

The change is a speed change and must move nothing. Three oracles, each named for what it can see:

- **The cells before packing.** A day's boolean array, packed as ``build_archive_index`` packs it
  (``np.packbits`` along the seconds). ``valid(first, stop)`` must be that array's
  ``[:, first:stop]`` for every range a window can ask. This oracle is independent of either
  unpack, so it says the read is *right*, not only unchanged.
- **The whole-day unpack**, the method as it stood at ``03f9905e`` (copied verbatim below as
  :func:`_whole_day_valid`). Through the real entry points, :func:`match_window` and
  :func:`match_contrast`, in §4.5's plain match, Phase 5's exact-active-set preference and
  §7.8-D2's era match, every :class:`MatchedWindow` field and the random stream's state after the
  draw must equal the whole-day unpack's. This is a change-detector by design: it shows the
  change moved nothing, not that either reading is right (``test_matching.py``'s brute-force
  pools do that). Outside the fast path's domain, the two must agree in value or in exception
  type.
- **The bytes unpacked**, counted by a spy on ``np.unpackbits`` while a whole :func:`match_window`
  runs. A candidate's read must unpack no more than its own bytes. The identity tests cannot see
  this: reverting the call site to the whole-day unpack is an equivalent mutant for them, so
  this is the test that the faster read is the one taken.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells, WindowCells
from gcpsig.eventset.matching import (
    MatchedWindow,
    Occupancy,
    candidate_starts,
    match_contrast,
    match_window,
)

FIRST, LAST = date(2010, 1, 4), date(2010, 3, 7)
SPLIT = date(2010, 2, 8)
TWO_EPOCHS = RosterEpochs(labels=("e00", "e01"), starts=(FIRST, SPLIT), last_day=LAST)
#: Wednesday rosters rotate week by week, each within ±2 of the others, so Phase 5's preference
#: finds an exact set for some windows and falls back for others.
ROSTERS = ((1, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 7), (1, 2, 3, 4, 5))
#: Starts off the byte grid (seconds 13 and 5), durations that are not whole bytes, a window and
#: candidates crossing midnight, a window in each epoch, and one (2010-02-24 at 15:00:13, where
#: egg 8 reports) whose active eggs no candidate shares, so Phase 5's preference falls back.
WINDOWS: tuple[tuple[datetime, int], ...] = (
    (datetime(2010, 1, 20, 6, 0, 13, tzinfo=UTC), 300),
    (datetime(2010, 1, 27, 23, 31, 5, tzinfo=UTC), 907),
    (datetime(2010, 2, 17, 12, 0, 13, tzinfo=UTC), 61),
    (datetime(2010, 2, 24, 23, 40, 13, tzinfo=UTC), 3600),
    (datetime(2010, 2, 3, 0, 20, 13, tzinfo=UTC), 900),
    (datetime(2010, 2, 24, 15, 0, 13, tzinfo=UTC), 300),
)


def _whole_day_valid(self: DayCells, first: int, stop: int) -> npt.NDArray[np.bool_]:
    """``DayCells.valid`` as it stood at ``03f9905e``, verbatim: the whole day unpacked."""
    bits = np.unpackbits(self.packed, axis=1, count=DAY_SECONDS)
    return np.asarray(bits[:, first:stop], dtype=bool)


#: Egg 8 reports on 2010-02-24 only inside the last window's own seconds, which the windows'
#: registered occupancy keeps every candidate out of.
LONE = date(2010, 2, 24)
LONE_SECONDS = (54_013, 54_313)


def _roster(day: date) -> tuple[int, ...]:
    roster = ROSTERS[(day - FIRST).days // 7 % 3] if day.weekday() == 2 else ROSTERS[0]
    return (*roster, 8) if day == LONE else roster


def _cells_by_day(rng: np.random.Generator) -> dict[date, npt.NDArray[np.bool_]]:
    """Each day's cells before packing. 90–99% reporting; every 5th Wednesday at 60% (coverage
    fails); 2010-01-27 has a 20-second outage each minute; 2010-02-10 is missing; egg 8 is
    :data:`LONE`'s."""
    out: dict[date, npt.NDArray[np.bool_]] = {}
    day = FIRST
    while day <= LAST:
        if day != date(2010, 2, 10):
            p = 0.6 if day.weekday() == 2 and (day - FIRST).days // 7 % 5 == 4 else 0.9
            eggs = _roster(day)
            valid = rng.random((len(eggs), DAY_SECONDS)) < rng.uniform(p, p + 0.09)
            if day == date(2010, 1, 27):
                for minute in range(1440):
                    valid[:, minute * 60 + 20 : minute * 60 + 40] = False
            if day == LONE:
                lone = np.zeros(DAY_SECONDS, dtype=bool)
                lone[slice(*LONE_SECONDS)] = True
                valid[eggs.index(8)] &= lone
            out[day] = valid
        day += timedelta(days=1)
    return out


@pytest.fixture(scope="module")
def cells() -> dict[date, npt.NDArray[np.bool_]]:
    return _cells_by_day(np.random.default_rng(2026120601))


@pytest.fixture(scope="module")
def index(cells: dict[date, npt.NDArray[np.bool_]]) -> ArchiveIndex:
    return ArchiveIndex(
        first_day=FIRST,
        last_day=LAST,
        days={
            d: DayCells(day=d, egg_ids=_roster(d), packed=np.packbits(v, axis=1))
            for d, v in cells.items()
        },
    )


@pytest.fixture
def whole_day(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[], None]]:
    """Switch ``DayCells.valid`` to the whole-day unpack for the rest of the test."""

    def switch() -> None:
        monkeypatch.setattr(DayCells, "valid", _whole_day_valid)

    yield switch


# --- the cells before packing ---------------------------------------------------------------


def _ranges() -> list[tuple[int, int]]:
    rng = np.random.default_rng(11)
    edges = [
        (0, 1),
        (0, 8),
        (7, 9),
        (8, 16),
        (1, 2),
        (86_399, 86_400),
        (0, 86_400),
        (43_200, 43_200),
    ]
    random = [
        (int(a), int(a) + int(t))
        for a, t in zip(
            rng.integers(0, DAY_SECONDS, 200),
            rng.choice([1, 7, 61, 300, 907, 3600], 200),
            strict=True,
        )
        if a + t <= DAY_SECONDS
    ]
    return edges + random


def test_a_read_is_the_days_cells_before_packing(
    cells: dict[date, npt.NDArray[np.bool_]], index: ArchiveIndex
) -> None:
    """Oracle: the boolean array ``np.packbits`` packed, sliced; every range off the byte grid."""
    for day in (FIRST, date(2010, 1, 27), date(2010, 2, 24)):
        for first, stop in _ranges():
            got = index.days[day].valid(first, stop)
            assert got.dtype == np.bool_
            np.testing.assert_array_equal(got, cells[day][:, first:stop])


def test_every_window_reads_as_the_whole_day_unpack_reads_it(
    index: ArchiveIndex, whole_day: Callable[[], None]
) -> None:
    """``ArchiveIndex.window`` is the only caller of ``valid`` in ``src``: every field of its
    record, for windows of one second to 25 hours (three days read), starting anywhere, mostly off
    the byte grid."""
    rng = np.random.default_rng(12)
    span = ((LAST - FIRST).days + 1) * DAY_SECONDS
    windows = [(int(rng.integers(0, span - t)), t) for t in [1, 7, 61, 907, 3600, 90_000] * 40]
    t0 = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)

    def read() -> list[WindowCells]:
        return [index.window(t0 + timedelta(seconds=s), t) for s, t in windows]

    fast = read()
    whole_day()
    slow = read()
    for a, b in zip(fast, slow, strict=True):
        assert (a.duration_seconds, a.active_egg_ids, a.valid_cells, a.coverage) == (
            b.duration_seconds,
            b.active_egg_ids,
            b.valid_cells,
            b.coverage,
        )
        assert a.reported.dtype == b.reported.dtype and np.array_equal(a.reported, b.reported)


@pytest.mark.parametrize(
    ("first", "stop"),
    [
        (0, 0),
        (8, 8),
        (86_400, 86_400),
        (5, 3),  # reversed: within one byte
        (20, 10),  # reversed across bytes, where a negative count would trim
        (86_399, 0),
        (-10, 5),
        (-10, 86_400),
        (-10, -2),
        (86_399, 86_500),
        (100, 86_500),
        (86_400, 86_500),
    ],
)
@pytest.mark.parametrize(
    "packed",
    [
        "day",
        "short",  # fewer bytes than a day: the whole-day unpack pads with zeros
        "long",  # more bytes than a day: the whole-day unpack truncates
        "no_eggs",
        "one_dimensional",
        "int16",
    ],
)
def test_outside_the_day_the_read_behaves_as_it_did(first: int, stop: int, packed: str) -> None:
    """Oracle: the whole-day unpack, verbatim. Same value, dtype and shape, or the same exception
    type, for ranges and packings no window produces."""
    rng = np.random.default_rng(13)
    arrays: dict[str, npt.NDArray[Any]] = {
        "day": np.packbits(rng.random((3, DAY_SECONDS)) < 0.5, axis=1),
        "short": np.packbits(rng.random((3, 1001)) < 0.5, axis=1),
        "long": rng.integers(0, 256, (3, DAY_SECONDS // 8 + 7), dtype=np.uint8),
        "no_eggs": np.zeros((0, DAY_SECONDS // 8), dtype=np.uint8),
        "one_dimensional": np.packbits(rng.random(DAY_SECONDS) < 0.5),
        "int16": rng.integers(0, 256, (3, DAY_SECONDS // 8), dtype=np.int16),
    }
    day = DayCells(day=FIRST, egg_ids=(1, 2, 3), packed=arrays[packed])
    try:
        expected: object = _whole_day_valid(day, first, stop)
    except Exception as exc:  # the exception's type is what is compared
        with pytest.raises(type(exc)) as caught:
            day.valid(first, stop)
        assert type(caught.value) is type(exc)
        return
    got = day.valid(first, stop)
    assert isinstance(expected, np.ndarray)
    assert got.dtype == expected.dtype and got.shape == expected.shape
    assert np.array_equal(got, expected)


@pytest.mark.parametrize(
    ("first", "stop"),
    [(3, 3), (0, 86_400), (86_000, 86_400), (8, 9), (992, 1000), (996, 1004), (1000, 1001)],
)
def test_the_edges_of_a_short_or_long_row_read_as_before(first: int, stop: int) -> None:
    """Rows that are not a day, at their edges: the whole-day unpack's ``count`` pads a short row
    with zeros and truncates a long one. (8, 9) on a one-byte row is the case that found numpy
    leaving the padding of an empty cut unzeroed, so a read past a row's end is the whole-day
    unpack's; the 125-byte row ends at second 1,000, inside the ranges beside it. A mutant that
    drops the row-length guard is killed here only through that unzeroed memory, so the kill is
    probabilistic (it held in the mutation run of 2026-12-06); no window of a built index has a
    short row."""
    rng = np.random.default_rng(14)
    for width in (1, 125, DAY_SECONDS // 8 - 1, DAY_SECONDS // 8 + 3):
        day = DayCells(
            day=FIRST, egg_ids=(1, 2), packed=rng.integers(0, 256, (2, width), dtype=np.uint8)
        )
        got, expected = day.valid(first, stop), _whole_day_valid(day, first, stop)
        assert got.shape == expected.shape and np.array_equal(got, expected)


# --- no aliasing ----------------------------------------------------------------------------


def test_a_read_cannot_be_written_through_to_the_index(
    cells: dict[date, npt.NDArray[np.bool_]], index: ArchiveIndex
) -> None:
    """Each read is a new array: writing into one changes neither the index nor the next read."""
    day = index.days[FIRST]
    packed_before = day.packed.copy()
    first = day.valid(1001, 1907)
    assert not np.shares_memory(first, day.packed)
    first[:] = ~first
    np.testing.assert_array_equal(day.valid(1001, 1907), cells[FIRST][:, 1001:1907])
    np.testing.assert_array_equal(day.packed, packed_before)
    start = datetime(2010, 1, 4, 23, 50, 3, tzinfo=UTC)
    window = index.window(start, 1200)
    before = window.reported.copy()
    window.reported[:] = ~window.reported
    np.testing.assert_array_equal(index.window(start, 1200).reported, before)


# --- through the entry points ---------------------------------------------------------------


def _match_all(
    index: ArchiveIndex, seed: int, *, prefer: bool, epochs: RosterEpochs | None
) -> tuple[list[MatchedWindow], Mapping[str, Any], tuple[list[int], list[int]]]:
    """Each window matched in turn on one occupancy and one stream, as a contrast is; the windows
    themselves occupied, as registered windows are."""
    occupancy = Occupancy(
        (int(start.timestamp()), int(start.timestamp()) + t) for start, t in WINDOWS
    )
    rng = np.random.default_rng(seed)
    matched = [
        match_window(
            start,
            t,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=occupancy,
            rng=rng,
            prefer_exact_active_set=prefer,
            epochs=epochs,
        )
        for start, t in WINDOWS
    ]
    return matched, rng.bit_generator.state, (occupancy._starts, occupancy._stops)


def _assert_same_records(a: list[MatchedWindow], b: list[MatchedWindow]) -> None:
    assert len(a) == len(b)
    for x, y in zip(a, b, strict=True):
        for f in fields(MatchedWindow):
            assert getattr(x, f.name) == getattr(y, f.name), f.name


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize(
    ("prefer", "epochs"),
    [(False, None), (True, None), (False, TWO_EPOCHS), (True, TWO_EPOCHS)],
    ids=["plain", "exact_active_set", "era", "exact_active_set_era"],
)
def test_match_window_draws_as_the_whole_day_unpack_draws(
    index: ArchiveIndex,
    whole_day: Callable[[], None],
    seed: int,
    prefer: bool,
    epochs: RosterEpochs | None,
) -> None:
    """Every field of every record, the stream's state after the draws, and the occupancy left
    behind, with the occupancy carried across the windows."""
    fast = _match_all(index, seed, prefer=prefer, epochs=epochs)
    whole_day()
    slow = _match_all(index, seed, prefer=prefer, epochs=epochs)
    _assert_same_records(fast[0], slow[0])
    assert fast[1] == slow[1]
    assert fast[2] == slow[2]


@pytest.mark.parametrize("prefer", [False, True])
def test_match_contrast_draws_as_the_whole_day_unpack_draws(
    index: ArchiveIndex, whole_day: Callable[[], None], prefer: bool
) -> None:
    def run() -> tuple[tuple[MatchedWindow, ...], Mapping[str, Any]]:
        rng = np.random.default_rng(5)
        out = match_contrast(
            WINDOWS,
            tau=15,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            registry=EventRegistry(events=()),
            rng=rng,
            prefer_exact_active_set=prefer,
        )
        return out, rng.bit_generator.state

    fast = run()
    whole_day()
    slow = run()
    _assert_same_records(list(fast[0]), list(slow[0]))
    assert fast[1] == slow[1]


def test_a_window_outside_the_span_is_refused_as_before(
    index: ArchiveIndex, whole_day: Callable[[], None]
) -> None:
    def refused() -> type[BaseException]:
        with pytest.raises(ValueError) as caught:
            match_window(
                datetime(2010, 3, 7, 23, 59, 0, tzinfo=UTC),
                120,
                tau=3,
                index=index,
                first_day=FIRST,
                last_day=LAST,
                occupancy=Occupancy(),
                rng=np.random.default_rng(0),
            )
        return type(caught.value)

    fast = refused()
    whole_day()
    assert refused() is fast is ValueError


def test_the_fixture_reaches_the_cases_it_was_built_for(index: ArchiveIndex) -> None:
    """The identity above is only as strong as its fixture: both branches of Phase 5's
    preference occur, the era match removes candidates, criteria 5 and 6 each remove candidates,
    and some candidate windows cross midnight."""
    exact = _match_all(index, 0, prefer=True, epochs=None)[0]
    assert {m.exact_active_set for m in exact} == {True, False}
    plain = _match_all(index, 0, prefer=False, epochs=None)[0]
    era = _match_all(index, 0, prefer=False, epochs=TWO_EPOCHS)[0]
    assert era[0].pool_size < plain[0].pool_size, "the first window, before any draw differs"
    assert any(m.pool_size < m.pool_size_without_coverage for m in plain)
    assert any(m.pool_size < m.pool_size_without_share for m in plain)
    start, t = WINDOWS[3]
    crossing = [
        s for s in candidate_starts(start, t, FIRST, LAST) if (s % DAY_SECONDS) + t > DAY_SECONDS
    ]
    assert crossing


# --- the bytes unpacked ---------------------------------------------------------------------


@pytest.mark.parametrize(("start", "t"), [WINDOWS[0], WINDOWS[1], WINDOWS[3]])
def test_a_candidates_read_unpacks_only_its_own_bytes(
    index: ArchiveIndex, monkeypatch: pytest.MonkeyPatch, start: datetime, t: int
) -> None:
    """A spy on ``np.unpackbits`` over one whole match: every unpack is of at most the bytes a
    ``t``-second piece can touch, ``t // 8 + 2`` a row, and there is exactly one unpack for each
    day piece read, the window's own and each candidate's, on a day the index holds. Reverting
    the read to the whole-day unpack (10,800 bytes a row) fails this, where the identity tests
    above cannot tell the two apart."""
    widths: list[int] = []
    unpack = np.unpackbits

    def spy(a: npt.NDArray[np.uint8], *args: Any, **kwargs: Any) -> npt.NDArray[np.uint8]:
        widths.append(int(a.shape[-1]))
        return unpack(a, *args, **kwargs)

    monkeypatch.setattr(np, "unpackbits", spy)
    m = match_window(
        start,
        t,
        tau=3,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        occupancy=Occupancy(),
        rng=np.random.default_rng(0),
    )
    assert m.pool_size > 0
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    reads = [int((start - epoch).total_seconds()), *candidate_starts(start, t, FIRST, LAST)]
    pieces = sum(
        (epoch + timedelta(seconds=s + k * DAY_SECONDS)).date() in index.days
        for s in reads
        for k in range((s % DAY_SECONDS + t - 1) // DAY_SECONDS + 1)
    )
    assert len(widths) == pieces
    assert max(widths) <= t // 8 + 2
