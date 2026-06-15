"""Tests for :mod:`gcpsig.alternatives.day_of_week` — §6.9.5 (exploratory)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.day_of_week import (
    EXPLORATORY,
    DayOfWeekResult,
    StratumEffect,
    run_day_of_week_analysis,
)
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.window import Window

# 2000-01-03 is a Monday; offsets 0..6 walk Mon..Sun.
_MONDAY = datetime(2000, 1, 3, tzinfo=timezone.utc)


def _window(seed: int, day_offset: int, *, n_seconds: int = 120, n_eggs: int = 5) -> Window:
    ts = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed)
    return Window(
        t_start=_MONDAY + timedelta(days=day_offset),
        duration_seconds=n_seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=ts,
        valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
    )


def _events_across_week(n: int, *, seed0: int = 1000) -> list[Window]:
    return [_window(seed0 + k, k % 7) for k in range(n)]


def _baselines(n: int, *, seed0: int = 5000) -> list[Window]:
    return [_window(seed0 + k, 0) for k in range(n)]


class TestStructure:
    def test_weekday_weekend_strata_and_contrast(self) -> None:
        result = run_day_of_week_analysis(
            _events_across_week(14), _baselines(16), depth=4, c_phi=1.0, n_boot=100, seed=42
        )
        assert isinstance(result, DayOfWeekResult)
        assert result.scheme == "weekday_weekend"
        assert [s.name for s in result.strata] == ["weekday", "weekend"]
        # Headline contrast is present (both strata adequately populated).
        assert result.weekday_mmd_squared is not None
        assert result.weekend_mmd_squared is not None
        assert result.weekday_weekend_difference == pytest.approx(
            result.weekday_mmd_squared - result.weekend_mmd_squared
        )

    def test_seven_way_scheme(self) -> None:
        result = run_day_of_week_analysis(
            _events_across_week(21),
            _baselines(12),
            depth=4,
            c_phi=1.0,
            scheme="seven_way",
            n_boot=50,
        )
        assert len(result.strata) == 7
        assert [s.name for s in result.strata] == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def test_underpowered_stratum_has_no_mmd(self) -> None:
        # All events on Monday -> the weekend stratum is empty (n < 2).
        events = [_window(1000 + k, 0) for k in range(8)]
        result = run_day_of_week_analysis(events, _baselines(10), depth=4, c_phi=1.0, n_boot=50)
        weekend = next(s for s in result.strata if s.name == "weekend")
        assert weekend.n_events == 0
        assert weekend.mmd_squared is None
        assert "underpowered" in weekend.note

    def test_determinism(self) -> None:
        ev, bl = _events_across_week(14), _baselines(16)
        a = run_day_of_week_analysis(ev, bl, depth=4, c_phi=1.0, n_boot=100, seed=7)
        b = run_day_of_week_analysis(ev, bl, depth=4, c_phi=1.0, n_boot=100, seed=7)
        assert a.weekday_mmd_squared == b.weekday_mmd_squared
        assert [s.ci95_low for s in a.strata] == [s.ci95_low for s in b.strata]

    def test_invalid_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="scheme must be"):
            run_day_of_week_analysis(
                _events_across_week(8),
                _baselines(8),
                scheme="fortnightly",  # type: ignore[arg-type]
            )


class TestExploratoryNoVerdict:
    def test_flag_set(self) -> None:
        assert EXPLORATORY is True

    def test_result_carries_no_verdict_field(self) -> None:
        # Descriptive only: no rejected/passed/verdict surface.
        fields = set(DayOfWeekResult.__dataclass_fields__)
        assert not (fields & {"rejected", "passed", "verdict"})
        assert not (set(StratumEffect.__dataclass_fields__) & {"rejected", "passed", "verdict"})


@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — same reason as "
        "the acquisition/anomaly/Phase-4 xfails. The real §6.9.5 run builds the "
        "event + §4.5-matched-baseline windows from the cleaned archive (the "
        "matching is the deferred orchestration layer) at the locked §9.1 c. "
        "xpass once the archive is restored and materialised under data/processed/."
    ),
    strict=False,
)
def test_real_archive_day_of_week() -> None:
    from gcpsig.paths.window import build_window

    parquet_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    t0 = datetime(2001, 9, 11, 12, 0, tzinfo=timezone.utc)
    events = [build_window(parquet_dir, t0 + timedelta(days=k), 900) for k in range(8)]
    baselines = [build_window(parquet_dir, t0 + timedelta(days=60 + k), 900) for k in range(8)]
    result = run_day_of_week_analysis(events, baselines, depth=5, c_phi=1.0, n_boot=100)
    assert result.scheme == "weekday_weekend"
