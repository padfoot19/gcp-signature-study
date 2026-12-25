"""DayReader's window is build_window's, field for field and byte for byte.

The oracle is :func:`gcpsig.paths.window.build_window` on the same made-up archive, which holds
each fault the reader leaves to it: an egg out for a while, null trials, a day with two rows for
one egg and second, an egg reporting on one day alone, and row groups that split a second.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.many_core import UnlikeRegisteredError
from gcpsig.paths import day_reader as reader_module
from gcpsig.paths.day_reader import DayReader
from gcpsig.paths.window import Window, build_window

DAYS = (((1, 5, 9, 37, 112), ""), ((1, 5, 9, 112, 200), ""), ((5, 9, 37), "twice"), ((2, 3), ""))


def _day(i: int, eggs: tuple[int, ...], fault: str, rng: np.random.Generator) -> pa.Table:
    seconds = np.repeat(np.arange(86_400), len(eggs))
    egg = np.tile(np.array(eggs, dtype=np.int32), 86_400)
    trials = rng.binomial(200, 0.5, seconds.size).astype(np.float32)
    trials[rng.random(seconds.size) < 1e-3] = 150.0
    trials[(egg == eggs[0]) & (seconds % 5_000 < 1_500)] = np.nan
    kept = np.flatnonzero(~((egg == eggs[1]) & (seconds > 30_000) & (seconds < 33_000)))
    if fault == "twice":
        kept = np.sort(np.concatenate([kept, kept[50_000:50_010]]))
    midnight = np.datetime64("2010-03-01", "ns").astype("int64") + i * 86_400 * 10**9
    return pa.table(
        {
            "timestamp": pa.array(midnight + seconds[kept] * 10**9).cast(
                pa.timestamp("ns", tz="UTC")
            ),
            "egg_id": egg[kept],
            "trial_sum": trials[kept],
            "out_of_bound": np.nan_to_num(trials[kept], nan=100.0) >= 145,
            "rotten": np.zeros(kept.size, dtype=bool),
        },
        schema=PARQUET_SCHEMA,
    )


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("reader")
    rng = np.random.default_rng(7)
    with pq.ParquetWriter(out / "2010.parquet", PARQUET_SCHEMA) as writer:
        for i, (eggs, fault) in enumerate(DAYS):
            # 100,003 rows a group: a group ends inside a second, so its cells are in two groups.
            writer.write_table(_day(i, eggs, fault, rng), row_group_size=100_003)
    return out


def _same(want: Window, got: Window) -> bool:
    arrays = ("trial_sums", "valid_mask", "out_of_bound")
    return want == got and all(
        (a.dtype, a.strides, a.tobytes()) == (b.dtype, b.strides, b.tobytes())
        for a, b in ((getattr(want, n), getattr(got, n)) for n in arrays)
    )


START = datetime(2010, 3, 1, tzinfo=UTC)


def test_every_window_is_build_windows(archive: Path) -> None:
    rng = np.random.default_rng(3)
    reader = DayReader(archive)
    for i in range(60):
        seconds = int(rng.choice([60, 300, 900, 3_600]))
        start = START + timedelta(seconds=int(rng.integers(0, 4 * 86_400 - seconds)))
        excluded = frozenset[int]() if i % 3 else frozenset({9, 112})
        want = build_window(archive, start, seconds, excluded_eggs=excluded)
        assert _same(want, reader.window(start, seconds, excluded_eggs=excluded)), (start, seconds)
    # Both ways are exercised: windows cut from the grid, and the third day's left to build_window.
    assert reader.cut > 30 and reader.fell_back > 0


def test_a_group_is_decoded_once_and_split_seconds_are_whole(archive: Path) -> None:
    file = pq.ParquetFile(archive / "2010.parquet")
    split = [
        file.metadata.row_group(g).column(0).statistics.max
        for g in range(file.metadata.num_row_groups - 1)
        if file.metadata.row_group(g).column(0).statistics.max
        == file.metadata.row_group(g + 1).column(0).statistics.min
    ]
    assert split, "no row group ends inside a second: the fixture lost its case"
    reader = DayReader(archive)
    at = split[0].to_pydatetime() - timedelta(seconds=30)
    want = build_window(archive, at, 60)
    assert want.valid_mask[30].any() and _same(want, reader.window(at, 60))
    assert (reader.cut, reader.decoded) == (1, 2)
    assert _same(want, reader.window(at, 60)) and reader.decoded == 2


@pytest.mark.parametrize(
    ("start", "seconds", "error"),
    [
        (datetime(2010, 3, 1), 60, ValueError),
        (START + timedelta(microseconds=5), 60, ValueError),
        (START, 0, ValueError),
        (datetime(2011, 3, 1, tzinfo=UTC), 60, FileNotFoundError),
        (datetime(2010, 12, 31, 23, 59, 30, tzinfo=UTC), 60, FileNotFoundError),
    ],
)
def test_it_refuses_what_build_window_refuses(
    archive: Path, start: datetime, seconds: int, error: type[Exception]
) -> None:
    for read in (lambda *a: build_window(archive, *a), DayReader(archive).window):
        with pytest.raises(error):
            read(start, seconds)


def test_a_stretch_with_no_egg_is_build_windows_empty_window(archive: Path) -> None:
    start = datetime(2010, 6, 1, tzinfo=UTC)
    want = build_window(archive, start, 60)
    assert want.egg_ids == () and _same(want, DayReader(archive).window(start, 60))


@pytest.mark.parametrize("silent", [True, False])
@pytest.mark.parametrize("empty_second", [True, False])
def test_eggs_that_begin_in_descending_order_are_left_to_build_window(
    tmp_path: Path, silent: bool, empty_second: bool
) -> None:
    """With an egg that delivers nothing, build_window lays such a window out by column."""
    seconds, egg = (x.ravel() for x in np.meshgrid(np.arange(60), np.arange(1, 12), indexing="ij"))
    trials = np.random.default_rng(0).binomial(200, 0.5, seconds.size).astype(np.float32)
    trials[seconds < 11 - egg] = np.nan
    trials[(silent & (egg == 11)) | (empty_second & (seconds == 40))] = np.nan
    stamps = int(START.timestamp()) * 10**9 + seconds * 10**9
    table = {
        "timestamp": pa.array(stamps).cast(pa.timestamp("ns", tz="UTC")),
        "egg_id": egg.astype(np.int32),
        "trial_sum": pa.array(trials),
        "out_of_bound": np.nan_to_num(trials, nan=100.0) >= 145,
        "rotten": np.zeros(egg.size, dtype=bool),
    }
    pq.write_table(pa.table(table, schema=PARQUET_SCHEMA), tmp_path / "2010.parquet")
    want, reader = build_window(tmp_path, START, 60), DayReader(tmp_path)
    assert want.trial_sums.flags.f_contiguous == silent, "the fixture lost its case"
    assert _same(want, reader.window(START, 60)) and reader.fell_back == 1


def test_one_plain_window_in_a_hundred_is_built_by_build_window_too(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reader's first, and the same ones of the rest whichever reader cuts them."""
    built: list[datetime] = []

    def counted(directory: Path, start: datetime, seconds: int, **options: Any) -> Window:
        built.append(start)
        return build_window(directory, start, seconds, **options)

    monkeypatch.setattr(reader_module, "build_window", counted)
    starts = [START + timedelta(seconds=60 * i) for i in range(1, 1_201)]
    checks = []
    for first in (0, 7):
        built.clear()
        reader = DayReader(archive)
        for start in starts[first:]:
            reader.window(start, 60)
        assert built[0] == starts[first] and built == sorted(built)
        assert (reader.checked, reader.fell_back) == (len(built), 0)
        checks.append(built[1:])
    assert checks[0] == checks[1] and 4 <= len(checks[0]) <= 24


def test_an_error_of_its_own_is_not_the_callers(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError("the reader's own")

    monkeypatch.setattr(DayReader, "_cut", broken)
    reader = DayReader(archive)
    assert _same(build_window(archive, START, 60), reader.window(START, 60))
    assert (reader.cut, reader.fell_back) == (0, 1)
    with pytest.raises(FileNotFoundError):
        reader.window(datetime(2011, 3, 1, tzinfo=UTC), 60)


def test_a_window_build_window_refuses_stops_the_reader(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*_: Any, **__: Any) -> Any:
        raise ValueError("refused")

    monkeypatch.setattr(reader_module, "build_window", refuses)
    reader = DayReader(archive)
    for start in (START, START + timedelta(hours=1)):
        with pytest.raises(UnlikeRegisteredError):
            reader.window(start, 60)


def _by_column(window: Window) -> Window:
    return replace(window, trial_sums=np.asfortranarray(window.trial_sums))


def _one_trial_more(window: Window) -> Window:
    trials = window.trial_sums.copy()
    trials.flat[np.flatnonzero(window.valid_mask)[0]] += 1
    return replace(window, trial_sums=trials)


def _another_roster(window: Window) -> Window:
    return replace(window, roster_egg_ids=(*(window.roster_egg_ids or ()), 999))


@pytest.mark.parametrize("changed", [_by_column, _one_trial_more, _another_roster])
def test_a_window_that_is_not_build_windows_stops_the_reader(
    archive: Path, monkeypatch: pytest.MonkeyPatch, changed: Any
) -> None:
    """It gives nothing afterwards either: the windows between two checks are not to be trusted."""
    cut = DayReader._cut

    def wrong(self: DayReader, *args: Any) -> Window | None:
        window = cut(self, *args)
        return None if window is None else changed(window)

    monkeypatch.setattr(DayReader, "_cut", wrong)
    reader = DayReader(archive)
    for start in (START, START + timedelta(hours=1)):
        with pytest.raises(UnlikeRegisteredError):
            reader.window(start, 60)


def test_it_keeps_no_more_groups_than_asked(archive: Path) -> None:
    reader = DayReader(archive, pieces=2)
    for hour in (0, 6, 12, 0):
        start = START + timedelta(hours=hour)
        assert _same(build_window(archive, start, 60), reader.window(start, 60))
    assert reader.decoded == 4 and len(reader._held) == 2
    with pytest.raises(ValueError, match="pieces"):
        DayReader(archive, pieces=0)
