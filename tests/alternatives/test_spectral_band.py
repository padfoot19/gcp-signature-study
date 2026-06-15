"""Tests for :mod:`gcpsig.alternatives.spectral_band` — §6.9.6 (exploratory)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.spectral_band import (
    DEFAULT_BANDS,
    EXPLORATORY,
    BandComparison,
    SpectralBandResult,
    run_spectral_band_analysis,
    window_band_powers,
)
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.window import Window

_DT = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _window(
    seed: int,
    *,
    n_seconds: int = 256,
    n_eggs: int = 5,
    sinusoid_hz: float | None = None,
    amplitude: float = 12.0,
) -> Window:
    ts = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed).astype(np.float64)
    if sinusoid_hz is not None:
        t = np.arange(n_seconds)
        wave = amplitude * np.sin(2.0 * np.pi * sinusoid_hz * t)
        ts = ts + wave[:, None]  # coherent across eggs
    return Window(
        t_start=_DT,
        duration_seconds=n_seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=ts.astype(np.float32),
        valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
    )


class TestWindowBandPowers:
    def test_shape_and_nonnegative(self) -> None:
        powers = window_band_powers(_window(1))
        assert powers.shape == (len(DEFAULT_BANDS),)
        assert np.all(powers >= 0.0)

    def test_too_short_rejected(self) -> None:
        with pytest.raises(ValueError, match="≥4 seconds"):
            window_band_powers(_window(1, n_seconds=3))


class TestStructure:
    def test_three_band_comparisons(self) -> None:
        ev = [_window(1000 + k) for k in range(10)]
        bl = [_window(5000 + k) for k in range(12)]
        result = run_spectral_band_analysis(ev, bl, n_boot=100, seed=42)
        assert isinstance(result, SpectralBandResult)
        assert [b.name for b in result.bands] == ["low", "mid", "high"]
        assert result.n_event_windows == 10
        assert result.n_baseline_windows == 12

    def test_determinism(self) -> None:
        ev = [_window(1000 + k) for k in range(8)]
        bl = [_window(5000 + k) for k in range(8)]
        a = run_spectral_band_analysis(ev, bl, n_boot=100, seed=3)
        b = run_spectral_band_analysis(ev, bl, n_boot=100, seed=3)
        assert [x.difference for x in a.bands] == [x.difference for x in b.bands]
        assert [x.difference_ci95_low for x in a.bands] == [x.difference_ci95_low for x in b.bands]

    def test_frequency_localisation(self) -> None:
        # Inject a 0.05 Hz sinusoid (mid band) into the event windows only; the
        # mid-band event power should exceed baseline, and exceed the event's own
        # low/high bands' event-minus-baseline difference. Demonstrates the
        # periodogram localises injected temporal structure to its band.
        ev = [_window(1000 + k, sinusoid_hz=0.05) for k in range(12)]
        bl = [_window(5000 + k) for k in range(12)]
        result = run_spectral_band_analysis(ev, bl, n_boot=200, seed=42)
        by_name = {b.name: b for b in result.bands}
        assert by_name["mid"].event_mean_power > by_name["mid"].baseline_mean_power
        # The mid-band difference dominates the other bands' differences.
        assert by_name["mid"].difference > by_name["low"].difference
        assert by_name["mid"].difference > by_name["high"].difference

    def test_custom_band_partition_reported(self) -> None:
        bands = (("slow", 0.001, 0.05), ("fast", 0.05, 0.5))
        ev = [_window(1000 + k) for k in range(6)]
        bl = [_window(5000 + k) for k in range(6)]
        result = run_spectral_band_analysis(ev, bl, bands=bands, n_boot=50, seed=1)
        assert [b.name for b in result.bands] == ["slow", "fast"]
        assert result.config_echo["bands"] == [["slow", 0.001, 0.05], ["fast", 0.05, 0.5]]


class TestExploratoryNoVerdict:
    def test_flag_set(self) -> None:
        assert EXPLORATORY is True

    def test_result_carries_no_verdict_field(self) -> None:
        fields = set(SpectralBandResult.__dataclass_fields__)
        assert not (fields & {"rejected", "passed", "verdict"})
        assert not (set(BandComparison.__dataclass_fields__) & {"rejected", "passed", "verdict"})


@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — same reason as "
        "the acquisition/anomaly/Phase-4 xfails. The real §6.9.6 run builds the "
        "event + §4.5-matched-baseline windows from the cleaned archive (the "
        "matching is the deferred orchestration layer); the per-egg z-score "
        "series rely on the Phase-2 NaN-imputation policy for gap-free spectra. "
        "xpass once the archive is restored and materialised under data/processed/."
    ),
    strict=False,
)
def test_real_archive_spectral_band() -> None:
    from gcpsig.paths.window import build_window

    parquet_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    t0 = datetime(2001, 9, 11, 12, 0, tzinfo=timezone.utc)
    events = [build_window(parquet_dir, t0 + timedelta(hours=k), 900) for k in range(4)]
    baselines = [build_window(parquet_dir, t0 + timedelta(days=30 + k), 900) for k in range(4)]
    result = run_spectral_band_analysis(events, baselines, n_boot=100)
    assert [b.name for b in result.bands] == ["low", "mid", "high"]
