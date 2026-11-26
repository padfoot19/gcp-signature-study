"""Tests for ``gcpsig.eventset.index`` — the archive's reported cells, read without the trials.

Oracle: ``gcpsig.paths.window.build_window`` on the same synthetic archive. §4.5 reads
``Window.coverage`` and §5.1 ``Window.reported_seconds`` (pre-registration §4.5, criterion 5;
§5.1), so the index is right exactly when it agrees with the window §4.5 and §5.1 name.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.eventset.index import ArchiveIndex, build_archive_index
from gcpsig.paths.window import build_window

UTC = timezone.utc
EGGS = (1, 28, 37, 100, 2000)  # 100 is one of §4.2's unsynchronised eggs


def _day_table(day: date, rng: np.random.Generator) -> pa.Table:
    seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
    present = rng.random((86_400, len(EGGS))) > 0.05
    present[:, 2] &= day != date(2010, 1, 1)  # egg 37 absent all of New Year's Day
    present[3600:3660, :] = False  # a one-minute network outage at 01:00
    t, e = np.nonzero(present)
    trial = rng.binomial(200, 0.5, size=t.size).astype(np.float32)
    rotten = rng.random(t.size) < 0.01
    trial[rotten] = np.nan
    # Egg 2000 is rotten for all of 22:00-23:00 on 31 December: rows, no value.
    in_hour = (np.asarray(e) == 4) & (t >= 79_200) & (t < 82_800) & (day == date(2009, 12, 31))
    trial[in_hour] = np.nan
    return pa.table(
        {
            "timestamp": pa.array(seconds[t]),
            "egg_id": np.asarray(EGGS, dtype=np.int32)[e],
            "trial_sum": trial,
            "out_of_bound": rng.random(t.size) < 0.002,
            "rotten": rotten | in_hour,
        },
        schema=PARQUET_SCHEMA,
    )


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """2009-12-30 to 2010-01-02; 31 December in two row groups, 1 January split around 2 January."""
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(20261114)
    w = pq.ParquetWriter(d / "2009.parquet", PARQUET_SCHEMA)
    w.write_table(_day_table(date(2009, 12, 30), rng))
    dec31 = _day_table(date(2009, 12, 31), rng)
    w.write_table(dec31.slice(0, 200_000))
    w.write_table(dec31.slice(200_000))
    w.close()
    w = pq.ParquetWriter(d / "2010.parquet", PARQUET_SCHEMA)
    jan2 = _day_table(date(2010, 1, 2), rng)
    jan1 = _day_table(date(2010, 1, 1), rng)
    # New Year's Day in two parts around 2 January: the index closes the day when 2 January
    # arrives and must merge the second part into it.
    w.write_table(jan1.slice(0, 200_000))
    w.write_table(jan2)
    w.write_table(jan1.slice(200_000))
    w.close()
    return d


@pytest.fixture(scope="module")
def index(archive: Path) -> ArchiveIndex:
    return build_archive_index(archive, date(2009, 12, 30), date(2010, 1, 2))


def _windows() -> list[tuple[datetime, int]]:
    rng = np.random.default_rng(7)
    span = 4 * 86_400
    out = [
        (datetime(2009, 12, 31, 23, 30, tzinfo=UTC), 3600),  # across the year's end
        (datetime(2010, 1, 1, 0, 59, 30, tzinfo=UTC), 120),  # into the outage
        (datetime(2010, 1, 1, 1, 0, tzinfo=UTC), 60),  # the outage alone
        (datetime(2009, 12, 31, 21, 45, tzinfo=UTC), 900),  # egg 2000's rotten hour begins
        (datetime(2009, 12, 31, 22, 0, tzinfo=UTC), 3600),  # inside it: egg 2000 inactive
        (datetime(2009, 12, 30, tzinfo=UTC), 1),
        (datetime(2010, 1, 2, 23, 59, 59, tzinfo=UTC), 1),
    ]
    for _ in range(60):
        t = int(rng.choice([60, 300, 900, 3600, 7]))
        s = int(rng.integers(0, span - t))
        out.append((datetime(2009, 12, 30, tzinfo=UTC) + timedelta(seconds=s), t))
    return out


@pytest.mark.parametrize(("start", "seconds"), _windows())
def test_the_index_reads_each_window_as_build_window_does(
    archive: Path, index: ArchiveIndex, start: datetime, seconds: int
) -> None:
    window = build_window(archive, start, seconds)
    cells = index.window(start, seconds)
    assert cells.active_egg_ids == window.egg_ids
    assert cells.valid_cells == int(window.valid_mask.sum())
    assert cells.coverage == window.coverage
    assert np.array_equal(cells.reported, window.reported_seconds())


def test_the_cases_the_fixture_was_built_for_occur(index: ArchiveIndex) -> None:
    """The comparison above is only as strong as its fixture: each designed case is present."""
    assert 100 not in {e for d in index.days.values() for e in d.egg_ids}
    assert not index.window(datetime(2010, 1, 1, 1, 0, tzinfo=UTC), 60).reported.any()
    assert 37 not in index.window(datetime(2010, 1, 1, 12, tzinfo=UTC), 3600).active_egg_ids
    assert 2000 not in index.window(datetime(2009, 12, 31, 22, 0, tzinfo=UTC), 3600).active_egg_ids
    crossing = index.window(datetime(2009, 12, 31, 23, 30, tzinfo=UTC), 3600)
    assert crossing.reported.size == 3600 and crossing.active_egg_ids == (1, 28, 37, 2000)


def test_a_day_written_in_two_row_groups_is_whole(archive: Path, index: ArchiveIndex) -> None:
    start = datetime(2009, 12, 31, tzinfo=UTC)
    full = build_window(archive, start, 86_400)
    assert index.window(start, 86_400).valid_cells == int(full.valid_mask.sum())


def test_eggs_named_excluded_are_not_read(archive: Path) -> None:
    keep_all = build_archive_index(
        archive, date(2009, 12, 30), date(2009, 12, 30), excluded_eggs=frozenset()
    )
    start = datetime(2009, 12, 30, 6, tzinfo=UTC)
    assert 100 in keep_all.window(start, 600).active_egg_ids
    assert (
        keep_all.window(start, 600).active_egg_ids
        == build_window(archive, start, 600, excluded_eggs=frozenset()).egg_ids
    )


@pytest.mark.parametrize(
    ("start", "seconds"),
    [
        (datetime(2009, 12, 29, 23, 59, 59, tzinfo=UTC), 2),
        (datetime(2010, 1, 2, 23, 59, 59, tzinfo=UTC), 2),
        (datetime(2010, 1, 1, tzinfo=UTC), 0),
        (datetime(2010, 1, 1), 60),
        (datetime(2010, 1, 1, 0, 0, 0, 500, tzinfo=UTC), 60),
    ],
)
def test_a_window_the_index_cannot_read_is_refused(
    index: ArchiveIndex, start: datetime, seconds: int
) -> None:
    with pytest.raises(ValueError):
        index.window(start, seconds)


def test_a_span_ending_before_it_starts_is_refused(archive: Path) -> None:
    with pytest.raises(ValueError):
        build_archive_index(archive, date(2010, 1, 2), date(2010, 1, 1))


def test_a_day_with_no_file_has_no_cells(archive: Path) -> None:
    index = build_archive_index(archive, date(2009, 12, 30), date(2011, 1, 1))
    assert index.window(datetime(2010, 6, 1, tzinfo=UTC), 60).active_egg_ids == ()
    assert index.window(datetime(2010, 6, 1, tzinfo=UTC), 60).coverage == 0.0


def test_an_index_without_an_egg_is_the_index_built_without_it(
    archive: Path, index: ArchiveIndex
) -> None:
    """Oracle: the index built from the archive with the egg excluded, window by window."""
    egg = EGGS[1]
    built = build_archive_index(
        archive,
        date(2009, 12, 30),
        date(2010, 1, 2),
        excluded_eggs=index.excluded_eggs | {egg},
    )
    derived = index.without_egg(egg)
    assert derived.excluded_eggs == built.excluded_eggs
    assert set(derived.days) == set(built.days)
    for start, seconds in _windows():
        a, b = derived.window(start, seconds), built.window(start, seconds)
        assert (a.active_egg_ids, a.valid_cells) == (b.active_egg_ids, b.valid_cells)
        np.testing.assert_array_equal(a.reported, b.reported)
    assert all(egg not in cells.egg_ids for cells in derived.days.values())
    assert any(egg in cells.egg_ids for cells in index.days.values())
