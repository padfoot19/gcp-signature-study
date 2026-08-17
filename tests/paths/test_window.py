"""Tests for ``gcpsig.paths.window``.

These tests build synthetic 1-day archives via ``PseudoArchiveEmitter``
so the path layer is exercised through the same parquet schema the
real archive uses.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MeanShiftGenerator,
    PseudoArchiveEmitter,
)
from gcpsig.paths.window import Window, build_window


@pytest.fixture
def null_archive_dir(tmp_path: Path) -> Path:
    """One-day pseudo-archive (2020-01-01) of pure-null Binomial trials."""
    out = tmp_path / "archive"
    emitter = PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2, 3))
    emitter.emit(
        start_date=date(2020, 1, 1),
        end_date=date(2020, 1, 1),
        generator=BinomialNullGenerator(),
        seed=12345,
    )
    return out


@pytest.fixture
def two_day_null_archive_dir(tmp_path: Path) -> Path:
    """Two-day pseudo-archive (2020-01-01 .. 2020-01-02) for cross-day windows."""
    out = tmp_path / "archive"
    emitter = PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2))
    emitter.emit(
        start_date=date(2020, 1, 1),
        end_date=date(2020, 1, 2),
        generator=BinomialNullGenerator(),
        seed=23456,
    )
    return out


# ---------------------------------------------------------------------------
# build_window — input validation and basic shapes
# ---------------------------------------------------------------------------


class TestBuildWindowValidation:
    def test_naive_datetime_rejected(self, null_archive_dir: Path) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            build_window(null_archive_dir, datetime(2020, 1, 1, 0, 0, 0), 60)

    def test_zero_duration_rejected(self, null_archive_dir: Path) -> None:
        with pytest.raises(ValueError, match="positive"):
            build_window(
                null_archive_dir,
                datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                0,
            )

    def test_negative_duration_rejected(self, null_archive_dir: Path) -> None:
        with pytest.raises(ValueError, match="positive"):
            build_window(
                null_archive_dir,
                datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                -10,
            )

    def test_missing_year_raises(self, null_archive_dir: Path) -> None:
        # 2020 archive only → window in 2019 fails.
        with pytest.raises(FileNotFoundError, match="No parquet"):
            build_window(
                null_archive_dir,
                datetime(2019, 6, 1, 0, 0, 0, tzinfo=timezone.utc),
                60,
            )


class TestBuildWindowShapes:
    def test_basic_shapes(self, null_archive_dir: Path) -> None:
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        assert window.duration_seconds == 60
        assert window.egg_ids == (1, 2, 3)
        assert window.trial_sums.shape == (60, 3)
        assert window.valid_mask.shape == (60, 3)
        assert window.trial_sums.dtype == np.float32
        assert window.valid_mask.dtype == bool

    def test_t_start_normalised_to_utc(self, null_archive_dir: Path) -> None:
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        assert window.t_start.tzinfo is not None
        assert window.t_start.utcoffset() == timedelta(0)

    def test_no_null_trials_in_synthetic_archive(self, null_archive_dir: Path) -> None:
        # ``BinomialNullGenerator`` never emits NaN so valid_mask is all True
        # and every trial_sum is finite.
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        assert window.valid_mask.all()
        assert np.isfinite(window.trial_sums).all()


# ---------------------------------------------------------------------------
# Active-egg policy and valid-mask correctness
# ---------------------------------------------------------------------------


class TestActiveEggPolicy:
    def test_all_null_egg_excluded(self, null_archive_dir: Path) -> None:
        # Punch a single egg's column to NaN for every second in a 60-s window
        # by rewriting the parquet directly. Use the existing emitter output.
        parquet_path = null_archive_dir / "2020.parquet"
        table = pq.read_table(parquet_path)
        df = table.to_pandas()
        t_start = datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        t_end = t_start + timedelta(seconds=60)
        kill_mask = (df["timestamp"] >= t_start) & (df["timestamp"] < t_end) & (df["egg_id"] == 2)
        df.loc[kill_mask, "trial_sum"] = np.nan
        df.loc[kill_mask, "rotten"] = True
        # Round-trip via the cleaned-parquet schema so the file shape is preserved.
        new_table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)
        pq.write_table(new_table, parquet_path)

        window = build_window(null_archive_dir, t_start, 60)
        # Egg 2 had every second NaN → excluded.
        assert window.egg_ids == (1, 3)
        assert window.trial_sums.shape == (60, 2)

    def test_partial_null_egg_retained_with_mask(self, null_archive_dir: Path) -> None:
        parquet_path = null_archive_dir / "2020.parquet"
        table = pq.read_table(parquet_path)
        df = table.to_pandas()
        t_start = datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        # Null the first half of egg 2's seconds in the window.
        half_end = t_start + timedelta(seconds=30)
        kill_mask = (
            (df["timestamp"] >= t_start) & (df["timestamp"] < half_end) & (df["egg_id"] == 2)
        )
        df.loc[kill_mask, "trial_sum"] = np.nan
        df.loc[kill_mask, "rotten"] = True
        new_table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)
        pq.write_table(new_table, parquet_path)

        window = build_window(null_archive_dir, t_start, 60)
        # Egg 2 is still active (has measurements in the second half).
        assert window.egg_ids == (1, 2, 3)
        # First 30 s of egg 2 are NaN; remaining 30 s are valid.
        col2 = window.egg_ids.index(2)
        assert not window.valid_mask[:30, col2].any()
        assert window.valid_mask[30:, col2].all()
        assert np.isnan(window.trial_sums[:30, col2]).all()
        assert np.isfinite(window.trial_sums[30:, col2]).all()

    def test_window_with_no_rows_at_all_has_zero_egg_columns(self, null_archive_dir: Path) -> None:
        """The no-rows branch: ``egg_ids`` and the array width must agree.

        The archive covers 2020-01-01 only, so a mid-year window finds the year file
        (no ``FileNotFoundError``) but no rows, and ``build_window`` takes the
        ``df.empty`` shortcut. Nothing exercised that branch, so the column count it
        allocates was unconstrained — and a width other than ``len(egg_ids)`` would
        put every downstream consumer (``network_average``, ``valid_mask``
        normalisation) on an array whose columns do not correspond to eggs.
        """
        t_start = datetime(2020, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        window = build_window(null_archive_dir, t_start, 60)
        assert window.egg_ids == ()
        assert window.trial_sums.shape == (60, len(window.egg_ids))
        assert window.valid_mask.shape == (60, len(window.egg_ids))
        assert window.trial_sums.shape == (60, 0)
        assert window.valid_mask.shape == (60, 0)


# ---------------------------------------------------------------------------
# Cross-day window
# ---------------------------------------------------------------------------


class TestCrossDayWindow:
    def test_window_spans_midnight(self, two_day_null_archive_dir: Path) -> None:
        # 600-second window straddling 2020-01-01 23:55 → 2020-01-02 00:05.
        t_start = datetime(2020, 1, 1, 23, 55, 0, tzinfo=timezone.utc)
        window = build_window(two_day_null_archive_dir, t_start, 600)
        assert window.duration_seconds == 600
        assert window.trial_sums.shape == (600, 2)
        assert window.valid_mask.all()


# ---------------------------------------------------------------------------
# Window.network_path / per_egg_paths
# ---------------------------------------------------------------------------


class TestWindowPaths:
    def test_network_path_shape_and_dtype(self, null_archive_dir: Path) -> None:
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        path = window.network_path()
        assert path.shape == (2 * 60 - 1, 4)
        assert path.dtype == np.float64
        assert np.isfinite(path).all()

    def test_per_egg_paths_keys_and_shapes(self, null_archive_dir: Path) -> None:
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        paths = window.per_egg_paths()
        assert set(paths.keys()) == {1, 2, 3}
        for p in paths.values():
            assert p.shape == (2 * 60 - 1, 4)
            assert p.dtype == np.float64
            assert np.isfinite(p).all()

    def test_time_coordinate_range(self, null_archive_dir: Path) -> None:
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        path = window.network_path()
        # Morrill block layout: input (n, 2) with channels (τ, S) becomes
        # output (2n-1, 4) with columns (τ_lead, S_lead, τ_lag, S_lag) —
        # leads in cols [0, 2), lags in cols [2, 4).
        tau_lead = path[:, 0]
        tau_lag = path[:, 2]
        assert tau_lead.min() == 0.0
        assert tau_lag.min() == 0.0
        assert tau_lead.max() < 1.0
        assert tau_lag.max() < 1.0
        assert tau_lead.max() == pytest.approx(59.0 / 60.0)
        assert tau_lag.max() == pytest.approx(59.0 / 60.0)

    def test_per_egg_path_endpoints_are_zero_at_start(self, null_archive_dir: Path) -> None:
        # Morrill block layout for input channels (τ, S):
        # columns are (τ_lead, S_lead, τ_lag, S_lag). At j=0 the lead and lag
        # both equal x_0 = (τ=0, S(0)=z(0)), so τ_lead and τ_lag are both 0
        # but S_lead = S_lag = z(0) is generally non-zero.
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        paths = window.per_egg_paths()
        for p in paths.values():
            # τ_lead (col 0) and τ_lag (col 2) at the start are both 0.
            assert p[0, 0] == 0.0
            assert p[0, 2] == 0.0


# ---------------------------------------------------------------------------
# Integration: pure-null displacement
# ---------------------------------------------------------------------------


class TestNullArchiveSanity:
    def test_null_network_path_displacement_small(self, null_archive_dir: Path) -> None:
        # Phase 6's central premise: pure-null data should produce a path
        # whose total cumulative displacement is small relative to the
        # window length. For 60 seconds × 3 eggs of Binomial(200, 0.5),
        # |S_net(60)| has mean 0 and standard deviation sqrt(60) ≈ 7.75.
        # The total path length T = 60 → ratio |S| / T ~ 0.13.
        # Bound |S|/T < 1 generously to make the test robust.
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        path = window.network_path()
        # Morrill block layout: columns are (τ_lead, S_lead, τ_lag, S_lag),
        # so S_lead is column 1.
        s_lead = path[:, 1]
        s_max = float(np.max(np.abs(s_lead)))
        assert s_max < float(window.duration_seconds), (
            f"|S_net| displacement {s_max:.2f} exceeded window length "
            f"{window.duration_seconds} — Binomial null should not drift this far."
        )
        # Stricter: well within 5σ of the random-walk variance √n.
        assert s_max < 5.0 * math.sqrt(window.duration_seconds)

    def test_signal_archive_drifts_more_than_null(self, tmp_path: Path) -> None:
        # Sanity check the test above is meaningful: with a 0.5σ mean shift
        # injected, the network path drifts noticeably more.
        out_null = tmp_path / "null"
        out_signal = tmp_path / "signal"
        common_seed = 7777
        PseudoArchiveEmitter(out_dir=out_null, egg_ids=(1, 2, 3)).emit(
            start_date=date(2020, 1, 1),
            end_date=date(2020, 1, 1),
            generator=BinomialNullGenerator(),
            seed=common_seed,
        )
        PseudoArchiveEmitter(out_dir=out_signal, egg_ids=(1, 2, 3)).emit(
            start_date=date(2020, 1, 1),
            end_date=date(2020, 1, 1),
            generator=MeanShiftGenerator(delta_sigma=0.5),
            seed=common_seed,
        )
        t_start = datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        # Use a much longer window so the signal accumulates above noise.
        # E[S_net(T)] = √N · δ · T → at T = 3600, N = 3, δ = 0.5,
        # signal drift ≈ √3 · 0.5 · 3600 ≈ 3118; noise std ≈ √3600 = 60.
        # Null is bounded by ~5 · √T ≈ 300; signal sits well above that.
        duration = 3600
        null_path = build_window(out_null, t_start, duration).network_path()
        signal_path = build_window(out_signal, t_start, duration).network_path()
        # Morrill block layout: S_lead is column 1.
        null_drift = float(np.max(np.abs(null_path[:, 1])))
        signal_drift = float(np.max(np.abs(signal_path[:, 1])))
        assert signal_drift > 5.0 * null_drift, (
            f"Signal drift {signal_drift:.1f} should dwarf null drift "
            f"{null_drift:.1f} at delta = 0.5 sigma over T = {duration} s."
        )


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


class TestReproducibility:
    def test_repeated_builds_byte_identical(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 1, 23, 45, tzinfo=timezone.utc)
        w1 = build_window(null_archive_dir, t_start, 120)
        w2 = build_window(null_archive_dir, t_start, 120)
        assert w1.egg_ids == w2.egg_ids
        np.testing.assert_array_equal(w1.trial_sums, w2.trial_sums)
        np.testing.assert_array_equal(w1.valid_mask, w2.valid_mask)
        np.testing.assert_array_equal(w1.network_path(), w2.network_path())

    def test_window_dataclass_is_frozen(self) -> None:
        w = Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=10,
            egg_ids=(1,),
            trial_sums=np.zeros((10, 1), dtype=np.float32),
            valid_mask=np.ones((10, 1), dtype=bool),
        )
        with pytest.raises((AttributeError, TypeError)):
            w.duration_seconds = 20  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Window perturbation helpers (Test D consumer)
# ---------------------------------------------------------------------------


class TestWithStartOffset:
    def test_zero_offset_is_equivalent_window(self, two_day_null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        w_shifted = w0.with_start_offset(0)
        assert w_shifted.t_start == w0.t_start
        assert w_shifted.duration_seconds == w0.duration_seconds
        assert w_shifted.egg_ids == w0.egg_ids
        np.testing.assert_array_equal(w_shifted.trial_sums, w0.trial_sums)
        np.testing.assert_array_equal(w_shifted.valid_mask, w0.valid_mask)

    def test_positive_offset_shifts_forward(self, two_day_null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        w_shifted = w0.with_start_offset(60)
        assert w_shifted.t_start == t_start + timedelta(seconds=60)
        assert w_shifted.duration_seconds == 120
        # Different time slice — content should differ from w0.
        assert not np.array_equal(w_shifted.trial_sums, w0.trial_sums)

    def test_negative_offset_shifts_backward(self, two_day_null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        w_shifted = w0.with_start_offset(-300)
        assert w_shifted.t_start == t_start + timedelta(seconds=-300)

    def test_offset_can_cross_day_boundary(self, two_day_null_archive_dir: Path) -> None:
        # 11:30 PM + 90 min = 1:00 AM next day — crosses midnight, valid in 2-day archive.
        t_start = datetime(2020, 1, 1, 23, 30, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 60)
        w_shifted = w0.with_start_offset(90 * 60)
        assert w_shifted.t_start == datetime(2020, 1, 2, 1, 0, 0, tzinfo=timezone.utc)
        # Within archive bounds, has data.
        assert w_shifted.trial_sums.shape == (60, 2)

    def test_rejects_when_parquet_dir_is_none(self) -> None:
        w = Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=60,
            egg_ids=(1,),
            trial_sums=np.zeros((60, 1), dtype=np.float32),
            valid_mask=np.ones((60, 1), dtype=bool),
        )
        with pytest.raises(ValueError, match="parquet-backed"):
            w.with_start_offset(60)


class TestWithDurationScale:
    def test_unit_scale_is_equivalent_window(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 120)
        w_scaled = w0.with_duration_scale(1.0)
        assert w_scaled.duration_seconds == 120
        assert w_scaled.t_start == w0.t_start
        np.testing.assert_array_equal(w_scaled.trial_sums, w0.trial_sums)

    def test_shrinking_scale(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 120)
        w_scaled = w0.with_duration_scale(0.5)
        assert w_scaled.duration_seconds == 60
        # First 60 seconds of the original window equal the scaled-down window.
        np.testing.assert_array_equal(w_scaled.trial_sums, w0.trial_sums[:60])

    def test_growing_scale(self, two_day_null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        w_scaled = w0.with_duration_scale(1.5)
        assert w_scaled.duration_seconds == 180
        np.testing.assert_array_equal(w_scaled.trial_sums[:120], w0.trial_sums)

    def test_scale_rounds_to_integer_seconds(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 100)
        w_scaled = w0.with_duration_scale(0.755)
        # 100 * 0.755 = 75.5 → rounds to 76.
        assert w_scaled.duration_seconds == 76

    def test_rejects_zero_scale(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 120)
        with pytest.raises(ValueError, match="positive finite"):
            w0.with_duration_scale(0.0)

    def test_rejects_negative_scale(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 120)
        with pytest.raises(ValueError, match="positive finite"):
            w0.with_duration_scale(-1.0)

    def test_rejects_scale_that_rounds_to_zero(self, null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 2)
        # 2 * 0.1 = 0.2 → rounds to 0 → must reject.
        with pytest.raises(ValueError, match="non-positive"):
            w0.with_duration_scale(0.1)

    def test_accepts_scale_that_rounds_to_one_second(self, null_archive_dir: Path) -> None:
        """One second is the smallest legal scaled duration and must be accepted.

        The rejection case above rounds to 0, which a guard reading ``<= 1`` would
        also reject — so it locates the bound only from one side. ``build_window``
        itself accepts ``duration_seconds = 1`` (its own guard is ``<= 0``), so the
        two must agree on where "non-positive" starts.
        """
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(null_archive_dir, t_start, 2)
        w_scaled = w0.with_duration_scale(0.5)
        assert w_scaled.duration_seconds == 1
        assert w_scaled.trial_sums.shape == (1, len(w_scaled.egg_ids))
        np.testing.assert_array_equal(w_scaled.trial_sums, w0.trial_sums[:1])

    def test_rejects_when_parquet_dir_is_none(self) -> None:
        w = Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=60,
            egg_ids=(1,),
            trial_sums=np.zeros((60, 1), dtype=np.float32),
            valid_mask=np.ones((60, 1), dtype=bool),
        )
        with pytest.raises(ValueError, match="parquet-backed"):
            w.with_duration_scale(0.5)


class TestNetworkZSeries:
    """§5.1 steps 1-2 exposed for the sub-path feature map (2026-07-11)."""

    def test_network_path_built_from_z_series(self, null_archive_dir: Path) -> None:
        import numpy as np

        from gcpsig.paths.transforms import cumulative_sum, lead_lag, time_augment

        w = build_window(null_archive_dir, datetime(2020, 1, 1, 6, 0, tzinfo=timezone.utc), 60)
        net = w.network_z_series()
        assert net.shape == (60,)
        rebuilt = lead_lag(time_augment(cumulative_sum(net), T=float(w.duration_seconds)))
        np.testing.assert_allclose(rebuilt, w.network_path(), rtol=0.0, atol=0.0)
