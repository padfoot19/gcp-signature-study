"""Tests for ``gcpsig.eventset.admission`` — §4.2's bar and §5.1's complete sub-path per window.

Oracle: the window ``build_window`` builds from the same archive, read by
``gcpsig.paths.window.exceeds_null_bar`` (§4.2) and ``gcpsig.paths.features.window_feature``
(§5.1: it raises ``NoCompleteSubpathError`` for a window with no complete sub-path).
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
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import ArchiveIndex, build_archive_index
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.paths.features import NoCompleteSubpathError, window_feature
from gcpsig.paths.window import build_window, exceeds_null_bar

UTC = timezone.utc
DAY = date(2006, 5, 10)
EGGS = (1, 2, 3, 4, 5)


def _valid(rng: np.random.Generator) -> np.ndarray:
    """The day's (second, egg) validity, block by block (hours, UTC)."""
    valid = rng.random((86_400, len(EGGS))) < 0.97  # 00-02 and the rest: ordinary
    h = 3600
    valid[2 * h : 4 * h] = rng.random((2 * h, len(EGGS))) < 0.6  # 02-04: about 40% null
    valid[4 * h : 6 * h : 2] = False  # 04-06: every other second empty
    valid[6 * h : 8 * h : 10] = False  # 06-08: one second in ten empty
    pattern = np.ones((10, len(EGGS)), dtype=bool)  # 08-09: exactly 30% null, every 10 s
    for egg in range(len(EGGS)):
        pattern[[(egg * 2 + k) % 10 for k in range(3)], egg] = False
    valid[8 * h : 9 * h] = np.tile(pattern, (360, 1))
    return valid


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("archive")
    valid = _valid(np.random.default_rng(29))
    t, e = np.nonzero(valid)
    seconds = pd.date_range(pd.Timestamp(DAY, tz="UTC"), periods=86_400, freq="s")
    table = pa.table(
        {
            "timestamp": pa.array(seconds[t]),
            "egg_id": np.asarray(EGGS, dtype=np.int32)[e],
            "trial_sum": np.full(t.size, 100.0, dtype=np.float32),
            "out_of_bound": np.zeros(t.size, dtype=bool),
            "rotten": np.zeros(t.size, dtype=bool),
        },
        schema=PARQUET_SCHEMA,
    )
    pq.write_table(table, d / f"{DAY.year}.parquet")
    return d


@pytest.fixture(scope="module")
def index(archive: Path) -> ArchiveIndex:
    return build_archive_index(archive, DAY, DAY)


def _planned(i: int, hour: float, seconds: int) -> PlannedWindow:
    start = datetime(DAY.year, DAY.month, DAY.day, tzinfo=UTC) + timedelta(seconds=int(hour * 3600))
    return PlannedWindow(i, seconds, start, "main", False, False)


WINDOWS = [
    _planned(1, 0.5, 900),  # ordinary
    _planned(2, 2.5, 900),  # about 40% null: the stratum
    _planned(3, 4.5, 900),  # every other second empty: over the bar, and no sub-path at all
    _planned(4, 6.5, 900),  # one in ten empty: admitted; complete at τ_s = 3, none at 15
    _planned(5, 8.0, 600),  # exactly 30% null: admitted
    _planned(6, 8.0, 3600),  # exactly 30% null over the hour
    _planned(7, 1.9, 900),  # straddles into the 40% block; the oracle decides it
]


@pytest.mark.parametrize("tau", [3, 15])
def test_admission_reads_each_window_as_build_window_does(
    archive: Path, index: ArchiveIndex, tau: int
) -> None:
    admission = admit_windows(WINDOWS, index, tau=tau)
    formal, stratum, no_subpath = [], [], []
    for w in WINDOWS:
        window = build_window(archive, w.t_start, w.duration_seconds)
        try:
            window_feature(window, tau=tau, depth=4)
            complete = True
        except NoCompleteSubpathError:
            complete = False
        if not complete:
            no_subpath.append(w.event_id)
        elif exceeds_null_bar(window):
            stratum.append(w.event_id)
        else:
            formal.append(w.event_id)
    assert [w.event_id for w in admission.formal] == formal
    assert [w.event_id for w in admission.null_stratum] == stratum
    assert (
        sorted(x.event_id for x in admission.excluded if x.rule == "no_complete_subpath")
        == no_subpath
    )
    assert all(x.tau == tau for x in admission.excluded if x.rule == "no_complete_subpath")
    over = [
        w.event_id
        for w in WINDOWS
        if exceeds_null_bar(build_window(archive, w.t_start, w.duration_seconds))
    ]
    assert sorted(x.event_id for x in admission.excluded if x.rule == "null_fraction") == over


def test_the_designed_cases_occur(index: ArchiveIndex) -> None:
    """The comparison is only as strong as the fixture: each case is where it was put."""
    at3 = admit_windows(WINDOWS, index, tau=3)
    at15 = admit_windows(WINDOWS, index, tau=15)
    assert 2 in [w.event_id for w in at3.null_stratum]
    assert 4 in [w.event_id for w in at3.formal] and 4 not in [w.event_id for w in at15.formal]
    assert {5, 6} <= {w.event_id for w in at3.formal}, "exactly 30% null is admitted"
    assert {(x.event_id, x.rule) for x in at3.excluded} >= {
        (3, "null_fraction"),
        (3, "no_complete_subpath"),
    }


def test_tau_below_two_is_refused(index: ArchiveIndex) -> None:
    with pytest.raises(ValueError):
        admit_windows(WINDOWS, index, tau=1)
