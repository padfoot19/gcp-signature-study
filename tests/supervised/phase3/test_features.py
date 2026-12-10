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
from gcpsig.paths.features import complete_subpaths, whole_window_echo, window_feature
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.window import build_window
from gcpsig.supervised.phase3 import features as features_module
from gcpsig.supervised.phase3.features import (
    ArmLeftNoSubpathError,
    ArmRunRefusedError,
    contrast_feature_matrices,
    contrast_features,
)

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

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
    """04:58-05:03: the arm's removal leaves the window only partly complete, its sub-paths after
    05:00 broken and those before whole (read from the arm's own window here). §8 refuses a run
    only at a window left with **none**, so the arm runs, its feature the mean over the complete
    sub-paths (2026-12-06's refusal, :class:`ArmLeftNoSubpathError`, is not met)."""
    arm = contrast_features(
        archive, [_pair(13, _at(4, 58), (_at(7),), tau=3)], tau=3, arm="out_of_bound_excluded"
    )
    window = build_window(archive, _at(4, 58), 300).without_out_of_bound()
    complete = complete_subpaths(window.reported_seconds(), tau=3)
    assert 0 < complete.sum() < complete.size, "the fixture's window is partly complete"
    primary_window = build_window(archive, _at(4, 58), 300)
    assert complete.sum() < complete_subpaths(primary_window.reported_seconds(), tau=3).sum()
    assert np.array_equal(arm.events[0], window_feature(window, tau=3, depth=6))
    primary = contrast_features(archive, [_pair(13, _at(4, 58), (_at(7),), tau=3)], tau=3)
    assert not np.array_equal(arm.events[0], primary.events[0])


def test_the_error_list_arm_reads_its_archive_with_out_of_bound_trials_kept(archive: Path) -> None:
    """§8's error-list arm reads its own cleaning of the archive as it is: out-of-bound trials
    kept, as the primary analysis keeps them; only the out-of-bound arm removes them. Oracle: the
    arm's linear MMD² at the headline depth on features each computed alone from ``build_window``
    on the arm's archive (here the fixture's, standing in for it), against the same statistic with
    the out-of-bound trials removed, which the fixture's 04:58 and 05:58 windows make differ.
    Until round 1 (reuse R3) nothing pinned the central rule's copy of this choice: an arm map
    that also removed them on the error-list arm passed every test in this file, while the period
    rule's tiles, deciding it themselves, kept them."""
    from gcpsig.mmd import linear_mmd_squared

    matched = [
        _pair(21, _at(4, 58), (_at(5, 58), _at(7))),
        _pair(22, _at(9, 15, 30), (_at(10), _at(11))),
    ]
    arm = contrast_features(archive, matched, tau=3, arm="error_list")
    assert arm.arm == "error_list"
    events, baselines = arm.at_depth(5)

    def oracle(removed: bool) -> float:
        def row(start: datetime) -> np.ndarray:
            window = build_window(archive, start, 300)
            window = window.without_out_of_bound() if removed else window
            return window_feature(window, tau=3, depth=5)

        e = np.asarray([row(p.t_start) for p, _ in matched])
        b = np.asarray([row(s) for _, m in matched for s in m.baselines])
        return float(linear_mmd_squared(e, b))

    assert float(linear_mmd_squared(events, baselines)) == oracle(removed=False)
    assert oracle(removed=True) != oracle(removed=False), "the fixture's trials must matter"


def test_an_arm_that_leaves_a_window_with_no_sub_path_is_refused(archive: Path) -> None:
    """05:00-06:00: egg 1 alone, every third trial out of bound, so with them removed every
    3-second sub-path holds an empty second."""
    matched = [_pair(14, _at(5, 10), (_at(8),), tau=3)]
    contrast_features(archive, matched, tau=3)  # the primary analysis reads it
    window = build_window(archive, _at(5, 10), 300).without_out_of_bound()
    assert not complete_subpaths(window.reported_seconds(), tau=3).any()
    with pytest.raises(ArmLeftNoSubpathError) as refused:
        contrast_features(archive, matched, tau=3, arm="out_of_bound_excluded")
    # §8's refusal, the protocol's outcome, names the window it met (2026-12-06), and is still the
    # arm-refusal family Phase 4's arms catch.
    assert isinstance(refused.value, ArmRunRefusedError)
    assert (refused.value.arm, refused.value.unit, refused.value.start, refused.value.tau) == (
        "out_of_bound_excluded",
        "window",
        _at(5, 10).isoformat(),
        3,
    )
    assert refused.value.what == "event 14's window"


def test_an_arm_that_leaves_a_baseline_with_no_sub_path_is_refused_at_the_baseline(
    archive: Path,
) -> None:
    """The event's window whole under the arm, one of its baselines in 05:00-06:00: the refusal
    names the baseline, by its own start."""
    matched = [_pair(17, _at(9), (_at(8), _at(5, 20)), tau=3)]
    with pytest.raises(ArmLeftNoSubpathError) as refused:
        contrast_features(archive, matched, tau=3, arm="out_of_bound_excluded")
    assert (refused.value.unit, refused.value.start) == ("window", _at(5, 20).isoformat())
    assert refused.value.what == "a baseline of event 17"


def test_a_refusal_survives_a_worker_and_is_recorded_by_its_fields() -> None:
    """Raised in a worker process, a refusal reaches the run as itself (pickled by its fields), and
    the record keeps each field beside its words."""
    import pickle

    refusal = ArmLeftNoSubpathError(
        "error_list", "tile", "2010-01-25T13:00:00+00:00", 3, "the tile"
    )
    back = pickle.loads(pickle.dumps(refusal))
    assert type(back) is ArmLeftNoSubpathError
    assert (back.arm, back.unit, back.start, back.tau, back.what) == (
        "error_list",
        "tile",
        "2010-01-25T13:00:00+00:00",
        3,
        "the tile",
    )
    assert str(back) == str(refusal)
    assert refusal.record() == {
        "reason": str(refusal),
        "unit": "tile",
        "start": "2010-01-25T13:00:00+00:00",
        "tau": 3,
        "what": "the tile",
    }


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


# ------------------------------------------------------- one depth, no echo (§7.8-D2's era check)


@pytest.mark.parametrize("depth", [4, 5, 6])
@pytest.mark.parametrize("arm", ["primary", "out_of_bound_excluded"])
def test_the_matrices_are_the_depth_6_build_s_leading_levels_bit_for_bit(
    archive: Path, depth: int, arm: str
) -> None:
    """``docs/optimization_ledger.md`` row 25: what the era check read until 2026-12-06 was
    ``contrast_features(...).at_depth(5)``, the depth-6 build's leading levels. The windows include
    00:30:10's, which no egg reports (no echo there), and 04:58's, partly complete under the arm."""
    matched = [*MATCHED, _pair(13, _at(4, 58), (_at(7),), tau=3)]
    events, baselines = contrast_feature_matrices(archive, matched, tau=3, depth=depth, arm=arm)
    old_events, old_baselines = contrast_features(archive, matched, tau=3, arm=arm).at_depth(depth)
    for new, old in ((events, old_events), (baselines, old_baselines)):
        assert new.dtype == old.dtype and new.shape == old.shape
        assert np.ascontiguousarray(new).tobytes() == np.ascontiguousarray(old).tobytes()


def test_the_matrices_compute_each_window_at_its_depth_and_build_no_echo(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The saving, read at the calls: every window's feature at depth 5, never 6, and the
    whole-window echo never built. The mirror, ``contrast_features``, calls both (the spies'
    positive control)."""
    depths: list[int] = []
    echoes: list[int] = []
    feature, echo = window_feature, whole_window_echo

    def feature_spy(window: object, *, tau: int, depth: int) -> object:
        depths.append(depth)
        return feature(window, tau=tau, depth=depth)  # type: ignore[arg-type]

    def echo_spy(windows: object) -> object:
        echoes.append(1)
        return echo(windows)  # type: ignore[arg-type]

    monkeypatch.setattr(features_module, "window_feature", feature_spy)
    monkeypatch.setattr(features_module, "whole_window_echo", echo_spy)
    contrast_features(archive, MATCHED, tau=3)
    assert set(depths) == {6} and echoes, "the spies see the depth-6 build and its echo"
    depths.clear()
    echoes.clear()
    contrast_feature_matrices(archive, MATCHED, tau=3, depth=5)
    assert depths == [5] * 7  # two events and their five baselines
    assert echoes == []


def test_the_matrices_refuse_a_depth_that_is_not_locked_and_what_the_contrast_refuses(
    archive: Path,
) -> None:
    for depth in (3, 7):
        with pytest.raises(ValueError):
            contrast_feature_matrices(archive, MATCHED, tau=3, depth=depth)
    with pytest.raises(ValueError):
        contrast_feature_matrices(
            archive, [MATCHED[0], _pair(16, _at(13), (_at(14),), t=900)], tau=3, depth=5
        )
    with pytest.raises(ValueError):
        contrast_feature_matrices(archive, MATCHED, tau=15, depth=5)
    with pytest.raises(ValueError):
        contrast_feature_matrices(archive, MATCHED, tau=3, depth=5, arm="neither")
    with pytest.raises(ArmLeftNoSubpathError):
        contrast_feature_matrices(
            archive,
            [_pair(14, _at(5, 10), (_at(8),), tau=3)],
            tau=3,
            depth=5,
            arm="out_of_bound_excluded",
        )
