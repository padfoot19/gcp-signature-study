"""Tests for ``gcpsig.supervised.phase3.features`` — one contrast's feature matrices.

Oracles: each window's §5.1 feature computed alone by ``window_feature`` on the window
``build_window`` builds, at each depth separately; and for the echo, the truncated signature of the
window's whole-window path (§5.1: the echo "is byte-identical to this feature map evaluated at
τ_s = T").
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.paths.features import window_feature
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.window import build_window
from gcpsig.supervised.phase3.features import ArmRunRefusedError, contrast_features

UTC = timezone.utc
DAY = date(2008, 3, 5)
EGGS = (1, 2, 3)


def _at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(DAY.year, DAY.month, DAY.day, hour, minute, second, tzinfo=UTC)


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One day. 00:30:10 has no egg reporting. 05:00-06:00 only egg 1 reports, and every third
    of its trials there is out of bound."""
    rng = np.random.default_rng(14)
    valid = rng.random((86_400, len(EGGS))) < 0.97
    valid[:, 0] = True  # egg 1 always reports, so only the designed second is empty
    valid[1810, :] = False
    valid[5 * 3600 : 6 * 3600, 1:] = False
    t, e = np.nonzero(valid)
    oob = (t >= 5 * 3600) & (t < 6 * 3600) & (t % 3 == 0)
    d = tmp_path_factory.mktemp("archive")
    pq.write_table(
        pa.table(
            {
                "timestamp": pa.array(
                    pd.date_range(pd.Timestamp(DAY, tz="UTC"), periods=86_400, freq="s")[t]
                ),
                "egg_id": np.asarray(EGGS, dtype=np.int32)[e],
                "trial_sum": rng.binomial(200, 0.5, size=t.size).astype(np.float32),
                "out_of_bound": oob,
                "rotten": np.zeros(t.size, dtype=bool),
            },
            schema=PARQUET_SCHEMA,
        ),
        d / f"{DAY.year}.parquet",
    )
    return d


def _pair(
    event_id: int, start: datetime, baselines: tuple[datetime, ...], t: int = 300, tau: int = 3
) -> tuple[PlannedWindow, MatchedWindow]:
    return (
        PlannedWindow(event_id, t, start, "main", False, False),
        MatchedWindow(start, t, tau, baselines, len(baselines), len(baselines), len(baselines)),
    )


MATCHED = [
    _pair(11, _at(0, 28), (_at(2), _at(3, 7, 1))),  # the event's window holds 00:30:10
    _pair(12, _at(9, 15, 30), (_at(10), _at(11), _at(12, 0, 59))),
]


def test_each_row_is_its_windows_own_feature_at_each_depth(archive: Path) -> None:
    features = contrast_features(archive, MATCHED, tau=3)
    assert features.event_ids == (11, 12)
    assert features.baseline_event_ids == (11, 11, 12, 12, 12)
    windows = [build_window(archive, p.t_start, 300) for p, _ in MATCHED]
    baselines = [build_window(archive, s, 300) for _, m in MATCHED for s in m.baselines]
    for depth in (4, 5, 6):
        events, base = features.at_depth(depth)
        for row, window in zip(events, windows, strict=True):
            assert np.array_equal(row, window_feature(window, tau=3, depth=depth))
        for row, window in zip(base, baselines, strict=True):
            assert np.array_equal(row, window_feature(window, tau=3, depth=depth))


def test_the_echo_reads_only_windows_with_every_second_reported(archive: Path) -> None:
    features = contrast_features(archive, MATCHED, tau=3)
    assert features.echo_event_rows == (1,), "event 11's window holds 00:30:10"
    assert features.echo_baseline_rows == (0, 1, 2, 3, 4)
    window = build_window(archive, MATCHED[1][0].t_start, 300)
    assert np.array_equal(features.echo_events[0], truncated_signature(window.network_path(), 6))


def test_the_out_of_bound_arm_removes_those_trials(archive: Path) -> None:
    arm = contrast_features(
        archive, [_pair(13, _at(4, 58), (_at(7),), tau=3)], tau=3, arm="out_of_bound_excluded"
    )
    window = build_window(archive, _at(4, 58), 300).without_out_of_bound()
    assert np.array_equal(arm.events[0], window_feature(window, tau=3, depth=6))
    primary = contrast_features(archive, [_pair(13, _at(4, 58), (_at(7),), tau=3)], tau=3)
    assert not np.array_equal(arm.events[0], primary.events[0])


def test_an_arm_that_leaves_a_window_with_no_sub_path_is_refused(archive: Path) -> None:
    """05:00-06:00: egg 1 alone, every third trial out of bound, so with them removed every
    3-second sub-path holds an empty second."""
    matched = [_pair(14, _at(5, 10), (_at(8),), tau=3)]
    contrast_features(archive, matched, tau=3)  # the primary analysis reads it
    with pytest.raises(ArmRunRefusedError):
        contrast_features(archive, matched, tau=3, arm="out_of_bound_excluded")


def test_a_primary_window_with_no_sub_path_is_an_error_not_a_refusal(archive: Path) -> None:
    """Admission and matching read the primary's cells, so this means the archive is not the
    index's: it is a ValueError and not the arm's refusal."""
    matched = [_pair(15, _at(0, 30, 9), (_at(8),), t=3, tau=3)]
    with pytest.raises(ValueError) as caught:
        contrast_features(archive, matched, tau=3)
    assert not isinstance(caught.value, ArmRunRefusedError)


def test_a_contrast_is_one_t_and_one_tau(archive: Path) -> None:
    with pytest.raises(ValueError):
        contrast_features(archive, [MATCHED[0], _pair(16, _at(13), (_at(14),), t=900)], tau=3)
    with pytest.raises(ValueError):
        contrast_features(archive, MATCHED, tau=15)
    with pytest.raises(ValueError):
        contrast_features(archive, MATCHED, tau=3, arm="neither")


def test_only_the_locked_depths_are_read(archive: Path) -> None:
    features = contrast_features(archive, MATCHED[1:], tau=3)
    with pytest.raises(ValueError):
        features.at_depth(3)
