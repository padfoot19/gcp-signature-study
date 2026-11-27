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
from gcpsig.paths.features import (
    NoCompleteSubpathError,
    stack_window_features,
    subpath_expected_signature,
    window_feature,
)
from gcpsig.paths.window import Window, build_window, centred_window_start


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
        # 2020 archive only → window in 2019 fails. The `match=` was dropped when the
        # message changed in 2026-08-24: the type is the contract a caller can branch on,
        # the wording is not (CLAUDE.md, "An exception's type is behaviour").
        with pytest.raises(FileNotFoundError):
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
        assert path.shape == (2 * 60 + 1, 4)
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
            assert p.shape == (2 * 60 + 1, 4)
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
        # The origin restart (amendment 2026-08-24) gives 61 points over 60 seconds, so
        # τ runs 0 → 1 *inclusive*: the window's own end, not the second before it. Under
        # the pre-amendment construction this was 59/60, and that shortfall was the
        # visible symptom of the discarded first second — one point missing, not a
        # separate convention. `time_augment`'s own half-open [0, 1) note describes a
        # series handed n points for T seconds, which is no longer what §5.1 hands it.
        assert tau_lead.max() == pytest.approx(1.0)
        assert tau_lag.max() == pytest.approx(1.0)

    def test_per_egg_path_endpoints_are_zero_at_start(self, null_archive_dir: Path) -> None:
        # Morrill block layout for input channels (τ, S):
        # columns are (τ_lead, S_lead, τ_lag, S_lag). At j=0 lead and lag both equal
        # x_0 = (τ=0, S(0)). Since the 2026-08-24 origin restart S(0) is the prepended
        # origin, so all four columns are 0 at j=0 — before it, S(0) = z(0) was the
        # egg's first second, which the signature then discarded.
        window = build_window(
            null_archive_dir,
            datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            60,
        )
        paths = window.per_egg_paths()
        for p in paths.values():
            assert p[0, 0] == 0.0  # τ_lead
            assert p[0, 1] == 0.0  # S_lead — the origin
            assert p[0, 2] == 0.0  # τ_lag
            assert p[0, 3] == 0.0  # S_lag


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

    @pytest.mark.parametrize(
        ("scale", "new_duration", "offset"),
        # T = 120: the start moves by ⌊T/2⌋ − ⌊T′/2⌋, so the centre stays at second 60; 0.625
        # gives T′ = 75, odd, whose extra second falls after the centre (37 before, 38 after).
        [(0.5, 60, 30), (0.75, 90, 15), (0.625, 75, 23), (1.25, 150, -15), (1.5, 180, -30)],
    )
    def test_a_centred_scale_keeps_the_centre(
        self, two_day_null_archive_dir: Path, scale: float, new_duration: int, offset: int
    ) -> None:
        """§6.4's duration perturbations keep the window's centre (amendment 2026-10-07, third).

        Oracle: the centred window is the archive slice starting ``offset`` seconds from the
        original start, read off a window wide enough to hold both.
        """
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        wide = build_window(two_day_null_archive_dir, t_start - timedelta(seconds=60), 240)
        w = w0.with_duration_scale(scale, anchor="centre")
        assert w.duration_seconds == new_duration
        assert w.t_start == t_start + timedelta(seconds=offset)
        assert offset + new_duration // 2 == 120 // 2
        np.testing.assert_array_equal(
            w.trial_sums, wide.trial_sums[60 + offset : 60 + offset + new_duration]
        )

    def test_the_default_anchor_is_the_start(self, two_day_null_archive_dir: Path) -> None:
        t_start = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        w0 = build_window(two_day_null_archive_dir, t_start, 120)
        assert w0.with_duration_scale(1.5).t_start == t_start
        assert w0.with_duration_scale(1.5, anchor="start").t_start == t_start

    def test_rejects_an_unknown_anchor(self, null_archive_dir: Path) -> None:
        w0 = build_window(null_archive_dir, datetime(2020, 1, 1, 12, tzinfo=timezone.utc), 120)
        with pytest.raises(ValueError):
            w0.with_duration_scale(0.5, anchor="end")  # type: ignore[arg-type]


class TestNetworkZSeries:
    """§5.1 steps 1-2 exposed for the sub-path feature map (2026-07-11)."""

    def test_network_path_built_from_z_series(self, null_archive_dir: Path) -> None:
        import numpy as np

        from gcpsig.paths.transforms import lift_to_path

        w = build_window(null_archive_dir, datetime(2020, 1, 1, 6, 0, tzinfo=timezone.utc), 60)
        net = w.network_z_series()
        assert net.shape == (60,)
        rebuilt = lift_to_path(net, T=float(w.duration_seconds))
        np.testing.assert_allclose(rebuilt, w.network_path(), rtol=0.0, atol=0.0)


class TestASecondNoEggReportsIsLeftOutOfTheFeature:
    """The window's unreported seconds reach its §5.1 feature (amendment 2026-11-11, fourth entry).

    A second no egg reports is ``0.0`` in ``network_z_series``. The feature is the mean over the
    sub-paths that hold none, and the bridge every consumer takes passes the window's own flags.
    Oracle: the same window read before the outage, with the incomplete sub-windows cut out of
    its series.
    """

    T0 = datetime(2020, 1, 1, 6, 0, tzinfo=timezone.utc)

    @staticmethod
    def _drop(archive_dir: Path, start: datetime, n_seconds: int, egg: int | None = None) -> None:
        """Remove ``n_seconds`` of rows from ``start``: one egg's, or every egg's."""
        path = archive_dir / "2020.parquet"
        df = pq.read_table(path).to_pandas()
        gap = (df["timestamp"] >= start) & (df["timestamp"] < start + timedelta(seconds=n_seconds))
        if egg is not None:
            gap &= df["egg_id"] == egg
        assert int(gap.sum()) > 0
        pq.write_table(
            pa.Table.from_pandas(df.loc[~gap], schema=PARQUET_SCHEMA, preserve_index=False), path
        )

    def test_a_second_is_reported_when_any_egg_reports(self, null_archive_dir: Path) -> None:
        # One egg silent for seconds 10-19: still reported. Every egg silent for 31-35: not.
        self._drop(null_archive_dir, self.T0 + timedelta(seconds=10), 10, egg=2)
        self._drop(null_archive_dir, self.T0 + timedelta(seconds=31), 5)
        w = build_window(null_archive_dir, self.T0, 60)
        reported = w.reported_seconds()
        assert reported.shape == (60,)
        assert reported.dtype == np.bool_
        assert np.flatnonzero(~reported).tolist() == [31, 32, 33, 34, 35]

    def test_a_window_with_no_active_egg_reports_no_second(self) -> None:
        w = Window(
            t_start=self.T0,
            duration_seconds=6,
            egg_ids=(),
            trial_sums=np.zeros((6, 0), dtype=np.float32),
            valid_mask=np.zeros((6, 0), dtype=bool),
        )
        assert w.reported_seconds().tolist() == [False] * 6
        with pytest.raises(NoCompleteSubpathError):
            window_feature(w, tau=3, depth=4)

    @pytest.mark.parametrize("tau", [3, 15])
    def test_the_feature_is_the_mean_over_the_windows_complete_sub_paths(
        self, null_archive_dir: Path, tau: int
    ) -> None:
        """Seconds 31-35 unreported: at τ = 3 sub-windows 30-32 and 33-35 go, at τ = 15 30-44."""
        clean = build_window(null_archive_dir, self.T0, 60).network_z_series()
        self._drop(null_archive_dir, self.T0 + timedelta(seconds=31), 5)
        w = build_window(null_archive_dir, self.T0, 60)
        assert len(w.egg_ids) == 3  # the eggs are active; it is the seconds that are missing
        gone = range(30, 36) if tau == 3 else range(30, 45)
        cut = np.delete(clean, list(gone))
        expected = subpath_expected_signature(cut, tau=tau, depth=4)
        assert np.array_equal(window_feature(w, tau=tau, depth=4), expected)
        assert np.array_equal(stack_window_features([w], tau=tau, depth=4)[0], expected)
        # Read as zero increments, the five seconds gave another vector.
        imputed = subpath_expected_signature(w.network_z_series(), tau=tau, depth=4)
        assert not np.allclose(imputed, expected, rtol=1e-6)

    def test_with_every_second_reported_the_feature_is_unchanged(
        self, null_archive_dir: Path
    ) -> None:
        self._drop(null_archive_dir, self.T0 + timedelta(seconds=10), 10, egg=2)
        w = build_window(null_archive_dir, self.T0, 60)
        assert w.coverage < 1.0  # cells are missing, but no second is
        assert np.array_equal(
            window_feature(w, tau=3, depth=4),
            subpath_expected_signature(w.network_z_series(), tau=3, depth=4),
        )

    def test_on_the_exclusion_arm_a_second_left_with_no_trial_is_unreported(
        self, null_archive_dir: Path
    ) -> None:
        """§8's arm removes out-of-bound trials: a second it empties leaves with its sub-path."""
        path = null_archive_dir / "2020.parquet"
        df = pq.read_table(path).to_pandas()
        df.loc[df["timestamp"] == self.T0 + timedelta(seconds=12), "out_of_bound"] = True
        pq.write_table(pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), path)
        primary = build_window(null_archive_dir, self.T0, 60)
        arm = primary.without_out_of_bound()
        assert primary.reported_seconds().all()
        assert np.flatnonzero(~arm.reported_seconds()).tolist() == [12]
        cut = np.delete(arm.network_z_series(), [12, 13, 14])
        assert np.array_equal(
            window_feature(arm, tau=3, depth=4), subpath_expected_signature(cut, tau=3, depth=4)
        )


# ---------------------------------------------------------------------------
# The origin restart, on the two constructors the 2026-08-19 amendment missed
# ---------------------------------------------------------------------------


class TestEverySecondEntersTheWindowPaths:
    """The property the 2026-08-24 amendment extended to ``window.py``.

    ``tests/paths/test_features.py::TestEverySecondEntersTheFeature`` has guarded this for
    the sub-path feature map since 2026-08-19. Nothing guarded the same property on
    ``Window.network_path`` or ``Window.per_egg_paths``, which carry their own copy of the
    §5.1 lift — so the amendment landed in one of four implementations and the divergence
    survived five days and a full test suite. Measured before the extension (T = 900,
    L = 5): slamming second 0 to the maximum trial value moved the network-path signature
    by 8.1e-15 *relative* — exact invariance, not attenuation — against 7.0e+08 after.

    These are the call sites, not the primitive: ``lift_to_path`` having the property
    proves nothing about a constructor that does not call it.
    """

    def _sig(self, path: np.ndarray) -> np.ndarray:
        from gcpsig.paths.signature import truncated_signature

        return truncated_signature(path, 4)

    def test_first_second_moves_the_network_path(self, null_archive_dir: Path) -> None:
        w = build_window(null_archive_dir, datetime(2020, 1, 1, tzinfo=timezone.utc), 60)
        base = self._sig(w.network_path())
        bumped = Window(
            t_start=w.t_start,
            duration_seconds=w.duration_seconds,
            egg_ids=w.egg_ids,
            trial_sums=np.concatenate([w.trial_sums[:1] + 40.0, w.trial_sums[1:]]),
            valid_mask=w.valid_mask,
        )
        assert np.abs(base - self._sig(bumped.network_path())).max() > 1.0, (
            "network_path is invariant to the window's first second — the cumulative sum "
            "is starting at z(0) again instead of at the origin"
        )

    def test_first_second_moves_every_per_egg_path(self, null_archive_dir: Path) -> None:
        w = build_window(null_archive_dir, datetime(2020, 1, 1, tzinfo=timezone.utc), 60)
        bumped = Window(
            t_start=w.t_start,
            duration_seconds=w.duration_seconds,
            egg_ids=w.egg_ids,
            trial_sums=np.concatenate([w.trial_sums[:1] + 40.0, w.trial_sums[1:]]),
            valid_mask=w.valid_mask,
        )
        before, after = w.per_egg_paths(), bumped.per_egg_paths()
        for egg_id in w.egg_ids:
            moved = np.abs(self._sig(before[egg_id]) - self._sig(after[egg_id])).max()
            assert moved > 1.0, f"egg {egg_id}: its own first second is inert ({moved:.2e})"

    def test_network_path_is_exactly_the_m_equals_one_sub_path_case(
        self, null_archive_dir: Path
    ) -> None:
        """The claim four binding documents make, now byte-identical rather than 7.8 % off.

        ``pre_registration.md`` §5.1 and ``proposal_v2.tex`` §5.1 both call the
        whole-window signature "the whole-window (m = 1) signature";
        ``paths/features.py`` says the whole-window construction "is the m = 1 case"; and
        ``supervised/test_d.py`` labels its own branch ``# Whole-window (m = 1)
        construction``. Until 2026-08-24 the two differed by 7.8 % at T = 900, L = 5,
        entirely because ``window.py`` had not received the origin restart.
        """
        from gcpsig.paths.features import subpath_expected_signature
        from gcpsig.paths.signature import truncated_signature

        w = build_window(null_archive_dir, datetime(2020, 1, 1, tzinfo=timezone.utc), 60)
        whole = truncated_signature(w.network_path(), 4)
        m_one = subpath_expected_signature(w.network_z_series(), tau=60, depth=4)
        np.testing.assert_array_equal(whole, m_one)


# ---------------------------------------------------------------------------
# The three routes to a window that is empty of data but not of eggs
# ---------------------------------------------------------------------------


class TestWindowCannotBeSilentlyEmpty:
    """One defect with three faces, from the 2026-08-24 review of ``paths/``.

    Both live consumers already guard against a window with no data — ``anomaly.scan``
    skips and counts, Study 2's sweep provider refuses — and **both test ``egg_ids``**.
    ``egg_ids`` is computed from the rows read, *before* the reindex onto the whole-second
    grid; ``valid_mask`` comes from after it. When the two disagree the window reports
    active eggs while holding nothing, and every guard in the codebase passes it through.

    Measured before the fix: shifting ``t_start`` by **one microsecond** turned a
    coverage-1.00 window into ``egg_ids=(1, 2, 3)`` at coverage 0.00, neither guard fired,
    and the §5.1 feature came back finite with 62 of 1364 entries non-zero — the
    deterministic straight-line-in-τ signature that every dead window shares. See
    ``docs/phase2_diagnostics.md`` 2026-08-24.
    """

    @pytest.mark.parametrize("microseconds", [1, 1000, 500_000])
    def test_sub_second_start_is_rejected(self, tmp_path: Path, microseconds: int) -> None:
        """Deliberately run against an **empty** archive directory.

        Against a real archive this passes whether or not the ``t_start`` guard exists,
        because the zero-measurement invariant downstream also raises ``ValueError`` —
        measured: removing the guard left all 47 tests in this file green. An empty
        directory discriminates on *type* without pinning any message: with the guard the
        request is rejected before the archive is consulted (``ValueError``); without it,
        execution reaches the year check and raises ``FileNotFoundError``.
        """
        with pytest.raises(ValueError):
            build_window(
                tmp_path,
                datetime(2020, 1, 1, 12, 0, 0, microseconds, tzinfo=timezone.utc),
                60,
            )

    def test_sub_second_start_is_rejected_below_microsecond_resolution(
        self, tmp_path: Path
    ) -> None:
        """``pd.Timestamp`` subclasses ``datetime`` and carries nanoseconds ``.microsecond``
        truncates, so a ns-precision start would slip a ``microsecond``-only check."""
        import pandas as pd

        with pytest.raises(ValueError):
            build_window(tmp_path, pd.Timestamp("2020-01-01T12:00:00.000000001Z"), 60)

    def test_a_second_aligned_start_reaches_the_archive(self, tmp_path: Path) -> None:
        """The other half of the discriminator: an aligned start must get *past* the guard.

        Without this, a guard that rejected every ``t_start`` would satisfy the tests above.
        Against the same empty directory an aligned start must reach the year check and
        fail there instead.
        """
        with pytest.raises(FileNotFoundError):
            build_window(tmp_path, datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc), 60)

    def test_second_aligned_start_still_works(self, null_archive_dir: Path) -> None:
        """The control: the guard must not reject the ordinary case."""
        w = build_window(null_archive_dir, datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc), 60)
        assert w.egg_ids == (1, 2, 3)
        assert w.coverage == 1.0

    def test_window_straddling_an_absent_year_raises(self, null_archive_dir: Path) -> None:
        """Half a window of imputed zeros, previously returned in silence.

        The archive holds 2020 only. Before the fix this returned ``valid_mask.mean() ==
        0.50`` with seconds 60-119 imputed to z = 0 — while the docstring promised
        ``FileNotFoundError`` for exactly this. New Year's Eve is a canonical GCP formal
        event, so the boundary is not a corner case here.
        """
        with pytest.raises(FileNotFoundError):
            build_window(
                null_archive_dir,
                datetime(2020, 12, 31, 23, 59, 0, tzinfo=timezone.utc),
                120,
            )

    def test_window_ending_exactly_at_the_boundary_does_not_raise(
        self, null_archive_dir: Path
    ) -> None:
        """The off-by-one the strict check would otherwise introduce.

        The interval is half-open, so a window ending at 2021-01-01T00:00:00Z never reads
        2021. Demanding ``2021.parquet`` for it would make the last window of the archive
        unbuildable — a fix worse than the defect.
        """
        w = build_window(
            null_archive_dir, datetime(2020, 12, 31, 23, 59, 0, tzinfo=timezone.utc), 60
        )
        assert w.duration_seconds == 60

    def test_a_present_year_with_no_rows_is_still_an_outage_not_an_error(
        self, null_archive_dir: Path
    ) -> None:
        """The distinction the year check must preserve.

        A missing archive **file** is a gap in the archive; missing **rows** inside a year
        that is present is a genuine outage, and §5.1's z = 0 imputation is justified for
        the second and not the first. The emitter writes 2020-01-01 only, so a mid-year
        window finds the file and no rows.
        """
        w = build_window(null_archive_dir, datetime(2020, 6, 15, 12, 0, tzinfo=timezone.utc), 60)
        assert w.egg_ids == ()
        assert w.coverage == 0.0

    def test_egg_ids_without_any_measurement_raises(self, null_archive_dir: Path) -> None:
        """The invariant itself, reached by a route the ``t_start`` guard cannot close.

        Here the *archive's* timestamps are off-grid rather than the request's: every row
        is shifted 500 ms, so the rows are read (``egg_ids`` is populated) and then all
        dropped by the reindex. This is the disagreement both live guards are blind to.
        """
        parquet_path = null_archive_dir / "2020.parquet"
        df = pq.read_table(parquet_path).to_pandas()
        df["timestamp"] = df["timestamp"] + timedelta(milliseconds=500)
        pq.write_table(
            pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), parquet_path
        )
        with pytest.raises(ValueError):
            build_window(null_archive_dir, datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc), 60)

    def test_coverage_reports_the_measured_fraction(self, null_archive_dir: Path) -> None:
        """``coverage`` is a fact, and must track the mask rather than the egg count."""
        parquet_path = null_archive_dir / "2020.parquet"
        df = pq.read_table(parquet_path).to_pandas()
        t_start = datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        kill = (
            (df["timestamp"] >= t_start)
            & (df["timestamp"] < t_start + timedelta(seconds=30))
            & (df["egg_id"] == 2)
        )
        df.loc[kill, "trial_sum"] = np.nan
        df.loc[kill, "rotten"] = True
        pq.write_table(
            pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), parquet_path
        )
        w = build_window(null_archive_dir, t_start, 60)
        assert w.egg_ids == (1, 2, 3)
        # 30 of 180 cells nulled.
        assert w.coverage == pytest.approx(1.0 - 30.0 / 180.0)


class TestWindowContractAndIdentity:
    """The two guards a hand-built ``Window`` never had (review findings F6, F7)."""

    @staticmethod
    def _fields(**over: object) -> dict[str, object]:
        base: dict[str, object] = {
            "t_start": datetime(2020, 1, 1, tzinfo=timezone.utc),
            "duration_seconds": 30,
            "egg_ids": (1, 2),
            "trial_sums": np.full((30, 2), 100.0, dtype=np.float32),
            "valid_mask": np.ones((30, 2), dtype=bool),
        }
        base.update(over)
        return base

    def test_the_valid_case_constructs(self) -> None:
        """Without this, a guard rejecting everything would satisfy the cases below."""
        assert Window(**self._fields()).duration_seconds == 30  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "override",
        [
            pytest.param({"duration_seconds": 60}, id="rows_ne_duration"),
            pytest.param({"egg_ids": (1, 2, 3)}, id="egg_ids_wider_than_array"),
            pytest.param({"valid_mask": np.ones((30, 1), dtype=bool)}, id="mask_shape_mismatch"),
            pytest.param({"trial_sums": np.zeros(30, dtype=np.float32)}, id="trial_sums_1d"),
            pytest.param({"t_start": datetime(2020, 1, 1)}, id="naive_t_start"),
        ],
    )
    def test_shape_contract_violations_raise(self, override: dict[str, object]) -> None:
        """``rows != duration_seconds`` is the dangerous one: it does not crash.

        ``network_path`` hands ``time_augment`` a ``T`` that disagrees with the series
        length, so the τ channel — a signature coordinate — is silently rescaled and every
        level of the feature moves. Measured before the guard: 30 rows against
        ``duration_seconds=60`` put τ at 0 → 0.483 rather than 0 → 1.
        """
        with pytest.raises(ValueError):
            Window(**self._fields(**override))  # type: ignore[arg-type]

    def test_equal_content_compares_equal_and_hashes_together(self) -> None:
        """``eq=False`` left ``object.__eq__``, so all three used identity.

        A NaN is placed deliberately: a null trial is part of a window's identity, so two
        windows with NaN in the same cells must be equal — plain ``array_equal`` would say
        otherwise.
        """
        arr = np.full((30, 2), 100.0, dtype=np.float32)
        arr[3, 1] = np.nan
        a = Window(**self._fields(trial_sums=arr.copy()))  # type: ignore[arg-type]
        b = Window(**self._fields(trial_sums=arr.copy()))  # type: ignore[arg-type]
        assert a == b
        assert hash(a) == hash(b)
        assert a in [b]
        assert len({a, b}) == 1

    def test_differing_content_compares_unequal(self) -> None:
        """The other side: equality must not have become unconditional."""
        arr = np.full((30, 2), 100.0, dtype=np.float32)
        other = arr.copy()
        other[0, 0] = 99.0
        a = Window(**self._fields(trial_sums=arr))  # type: ignore[arg-type]
        assert a != Window(**self._fields(trial_sums=other))  # type: ignore[arg-type]
        assert a != "not a window"

    def test_a_re_sliced_window_equals_its_source(self, null_archive_dir: Path) -> None:
        """The assertion the old docstring said was "one ``assert`` away", now true.

        ``supervised/test_d.py`` builds perturbed copies via ``with_start_offset``. Under
        identity semantics this was unconditionally ``False`` — reading as a genuine content
        mismatch — while its negation passed vacuously and tested nothing.
        """
        w = build_window(null_archive_dir, datetime(2020, 1, 1, tzinfo=timezone.utc), 60)
        assert w.with_start_offset(0) == w
        assert w.with_start_offset(60) != w


class TestOutOfBoundSensitivityArm:
    """The §8 robustness arm that had no implementation path (review finding F9).

    ``pre_registration.md`` §5 (as amended 2026-08-21) **retains** out-of-bound trials in the
    primary analysis; ``proposal_v2.tex`` §8 lists "out-of-bound trials — the primary
    analysis with them retained (default) and excluded" among six sensitivity analyses that
    accompany the primary results "whatever they show". Until 2026-08-25 ``build_window``
    read three columns and dropped the flag, so no Phase 3-5 window could tell which of its
    trials were out-of-bound and the excluded arm could not be run at all. That the gap was
    real rather than theoretical is shown by ``alternatives/timing_archive.py``, which needed
    the column and built its own window type to carry it.
    """

    @staticmethod
    def _archive_with_flagged_trials(archive_dir: Path) -> datetime:
        """Plant out-of-bound trials the way the cleaner does: value kept, flag set."""
        t0 = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        df = pq.read_table(archive_dir / "2020.parquet").to_pandas()
        sel = (
            (df["timestamp"] >= t0)
            & (df["timestamp"] < t0 + timedelta(seconds=10))
            & (df["egg_id"] == 2)
        )
        df.loc[sel, "trial_sum"] = 147.0  # |147 - 100| >= 45
        df.loc[sel, "out_of_bound"] = True
        pq.write_table(
            pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False),
            archive_dir / "2020.parquet",
        )
        return t0

    def test_the_primary_analysis_retains_them(self, null_archive_dir: Path) -> None:
        """The pre-registered default. Retention is the protocol, not an oversight."""
        t0 = self._archive_with_flagged_trials(null_archive_dir)
        w = build_window(null_archive_dir, t0, 60)
        col = w.egg_ids.index(2)
        assert w.out_of_bound is not None
        assert w.out_of_bound.sum() == 10
        assert np.allclose(w.trial_sums[:10, col], 147.0)
        assert w.coverage == 1.0

    def test_the_exclusion_arm_removes_them(self, null_archive_dir: Path) -> None:
        t0 = self._archive_with_flagged_trials(null_archive_dir)
        w = build_window(null_archive_dir, t0, 60)
        col = w.egg_ids.index(2)
        excluded = w.without_out_of_bound()
        assert np.isnan(excluded.trial_sums[:10, col]).all()
        assert not excluded.valid_mask[:10, col].any()
        assert excluded.coverage == pytest.approx(1.0 - 10.0 / 180.0)

    def test_the_exclusion_arm_does_not_mutate_the_primary(self, null_archive_dir: Path) -> None:
        """A sensitivity arm that edited its input would corrupt the result it compares to."""
        t0 = self._archive_with_flagged_trials(null_archive_dir)
        w = build_window(null_archive_dir, t0, 60)
        before = w.trial_sums.copy()
        w.without_out_of_bound()
        np.testing.assert_array_equal(w.trial_sums, before)

    def test_the_two_arms_actually_differ(self, null_archive_dir: Path) -> None:
        """Guard the guard: if the z-series matched, the arm would report nothing."""
        t0 = self._archive_with_flagged_trials(null_archive_dir)
        w = build_window(null_archive_dir, t0, 60)
        assert not np.allclose(w.network_z_series(), w.without_out_of_bound().network_z_series())

    @pytest.mark.parametrize("excluded_arm", [True, False])
    def test_a_re_slice_keeps_its_parents_arm(
        self, null_archive_dir: Path, excluded_arm: bool
    ) -> None:
        """Test D's perturbations of the §8 arm stay in the arm (review, ``supervised/`` K4).

        ``build_window`` reads the primary, so a re-slice of the exclusion arm came back with the
        flagged trials in it. Dropping the carry fails the arm's case; always applying it fails
        the primary's.
        """
        t0 = self._archive_with_flagged_trials(null_archive_dir)
        primary = build_window(null_archive_dir, t0, 60)
        parent = primary.without_out_of_bound() if excluded_arm else primary
        for child in (
            parent.with_start_offset(-5),
            parent.with_duration_scale(2.0),
            parent.with_duration_scale(1.5, anchor="centre"),
        ):
            assert child.t_start <= t0  # the ten flagged seconds are inside every child
            assert child.out_of_bound is not None
            assert child.out_of_bound.sum() == 10
            assert child.out_of_bound_excluded is excluded_arm
            visible = int(np.sum(child.trial_sums == 147.0))
            assert visible == (0 if excluded_arm else 10)
            assert child.excluded_eggs == parent.excluded_eggs

    def test_a_window_without_flags_refuses_rather_than_returning_itself(self) -> None:
        """Silently returning ``self`` would report the primary as the sensitivity arm."""
        w = Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=2,
            egg_ids=(1,),
            trial_sums=np.zeros((2, 1), dtype=np.float32),
            valid_mask=np.ones((2, 1), dtype=bool),
        )
        assert w.out_of_bound is None
        with pytest.raises(ValueError):
            w.without_out_of_bound()

    def test_unread_flags_are_not_equal_to_no_flags_set(self) -> None:
        """``None`` means "never read", which is not the same as "nothing was flagged"."""
        common: dict[str, object] = {
            "t_start": datetime(2020, 1, 1, tzinfo=timezone.utc),
            "duration_seconds": 2,
            "egg_ids": (1,),
            "trial_sums": np.zeros((2, 1), dtype=np.float32),
            "valid_mask": np.ones((2, 1), dtype=bool),
        }
        unread = Window(**common)  # type: ignore[arg-type]
        clean = Window(**common, out_of_bound=np.zeros((2, 1), dtype=bool))  # type: ignore[arg-type]
        assert unread != clean
        assert clean == Window(**common, out_of_bound=np.zeros((2, 1), dtype=bool))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# §5.3 placement: centred on the window holding the median registered second (2026-10-08)
# ---------------------------------------------------------------------------


def _utc(
    year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


def _hour_windows(starts: list[datetime], seconds: int = 3600) -> list[tuple[datetime, datetime]]:
    return [(s, s + timedelta(seconds=seconds - 1)) for s in starts]


class TestCentredWindowStart:
    """Oracles computed by hand: offset ⌊L/2⌋ − ⌊T/2⌋ into the chosen registered window."""

    def test_a_single_window_centres_on_its_midpoint(self) -> None:
        (window,) = _hour_windows([_utc(2006, 7, 29, 12, 30)])
        assert centred_window_start([window], 900) == _utc(2006, 7, 29, 12, 52, 30)
        assert centred_window_start([window], 3600) == _utc(2006, 7, 29, 12, 30)

    def test_a_window_shorter_than_t_extends_into_the_archive(self) -> None:
        one_second = (_utc(2000, 1, 1, 6), _utc(2000, 1, 1, 6))
        assert centred_window_start([one_second], 60) == _utc(2000, 1, 1, 5, 59, 30)
        odd = (_utc(2000, 1, 1, 6), _utc(2000, 1, 1, 6, 3))  # 181 s: ⌊181/2⌋ - 30 = 60
        assert centred_window_start([odd], 60) == _utc(2000, 1, 1, 6, 1)

    def test_event_223_takes_its_seventh_session(self) -> None:
        """14 one-hour sessions: the 25,200th of 50,400 seconds ends session 7 (Sat 08-19 12:30)."""
        saturdays = [_utc(2006, 7, 29) + timedelta(weeks=k) for k in range(7)]
        starts = [d + timedelta(hours=h, minutes=30) for d in saturdays for h in (12, 22)]
        assert centred_window_start(_hour_windows(starts), 900) == _utc(2006, 8, 19, 12, 52, 30)

    def test_event_351_takes_its_sixth_hour(self) -> None:
        starts = [_utc(2010, 11, 12, 4) + timedelta(days=k) for k in range(11)]
        assert centred_window_start(_hour_windows(starts), 900) == _utc(2010, 11, 17, 4, 22, 30)

    def test_the_median_second_weighs_windows_by_length(self) -> None:
        """The 550th of 1,100 registered seconds lies in the 1,000-s window, first or second."""
        short_then_long = [
            (_utc(2000, 1, 1), _utc(2000, 1, 1, 0, 1, 39)),  # 100 s
            (_utc(2000, 1, 2), _utc(2000, 1, 2, 0, 16, 39)),  # 1,000 s
        ]
        long_then_short = [
            (_utc(2000, 1, 1), _utc(2000, 1, 1, 0, 16, 39)),  # 1,000 s
            (_utc(2000, 1, 2), _utc(2000, 1, 2, 0, 1, 39)),  # 100 s
        ]
        # ⌊1000/2⌋ - ⌊60/2⌋ = 470 s into the long window, in both orders
        assert centred_window_start(short_then_long, 60) == _utc(2000, 1, 2, 0, 7, 50)
        assert centred_window_start(long_then_short, 60) == _utc(2000, 1, 1, 0, 7, 50)

    def test_the_order_windows_are_given_in_does_not_matter(self) -> None:
        """Two equal windows given latest first: the 600th of 1,200 seconds ends the EARLIER one.

        (An odd number of equal windows has the same median from either end, so it cannot tell
        a sorted reading from an unsorted one.)
        """
        earlier, later = _hour_windows([_utc(2000, 1, 1), _utc(2000, 1, 2)], seconds=600)
        assert centred_window_start([later, earlier], 60) == _utc(2000, 1, 1, 0, 4, 30)

    def test_invalid_inputs_are_refused(self) -> None:
        (window,) = _hour_windows([_utc(2000, 1, 1)])
        with pytest.raises(ValueError):
            centred_window_start([], 900)
        with pytest.raises(ValueError):
            centred_window_start([window], 0)
        with pytest.raises(ValueError):
            centred_window_start([(window[1], window[0] - timedelta(seconds=1))], 900)


# ---------------------------------------------------------------------------
# §4.2 — the unsynchronised eggs leave Phases 3-5 (amendment 2026-11-05)
# ---------------------------------------------------------------------------


#: Typed from `errors.html`, "Synchronization": "Eggs 100, 103, 107, 108, 114, 1025, 1026".
_PUBLISHED_UNSYNCHRONISED = (100, 103, 107, 108, 114, 1025, 1026)


class TestUnsynchronisedEggs:
    """Oracle: the page's list, and the eggs' own columns read with the exclusion off."""

    KEPT = (1, 2)
    START = datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    @pytest.fixture
    def archive(self, tmp_path: Path) -> Path:
        out = tmp_path / "archive"
        emitter = PseudoArchiveEmitter(
            out_dir=out, egg_ids=(*self.KEPT, *_PUBLISHED_UNSYNCHRONISED)
        )
        emitter.emit(
            start_date=date(2020, 1, 1),
            end_date=date(2020, 1, 1),
            generator=BinomialNullGenerator(),
            seed=778,
        )
        return out

    def test_the_constant_is_the_pages_list(self) -> None:
        from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS

        assert UNSYNCHRONISED_EGGS == frozenset(_PUBLISHED_UNSYNCHRONISED)

    def test_by_default_a_window_does_not_hold_them(self, archive: Path) -> None:
        window = build_window(archive, self.START, 60)
        assert window.egg_ids == self.KEPT
        assert window.roster_egg_ids == self.KEPT
        assert window.trial_sums.shape == (60, 2)

    def test_opting_out_holds_them(self, archive: Path) -> None:
        """The mirror: the archive holds all nine, so the default's two are a filter's doing."""
        everything = (*self.KEPT, *_PUBLISHED_UNSYNCHRONISED)
        window = build_window(archive, self.START, 60, excluded_eggs=frozenset())
        assert window.egg_ids == everything
        assert window.roster_egg_ids == everything

    def test_the_network_series_is_the_kept_eggs_alone(self, archive: Path) -> None:
        """§5.1's Z_net over the two kept eggs, computed from the opted-out window's columns."""
        full = build_window(archive, self.START, 60, excluded_eggs=frozenset())
        z = (full.trial_sums[:, :2].astype(np.float64) - 100.0) / math.sqrt(50.0)
        expected = z.sum(axis=1) / math.sqrt(2.0)
        np.testing.assert_allclose(
            build_window(archive, self.START, 60).network_z_series(), expected
        )

    def test_a_window_holding_only_them_holds_nothing(self, tmp_path: Path) -> None:
        """A window with no other egg is empty, as an outage is, rather than an error."""
        out = tmp_path / "only"
        PseudoArchiveEmitter(out_dir=out, egg_ids=(100, 103)).emit(
            start_date=date(2020, 1, 1),
            end_date=date(2020, 1, 1),
            generator=BinomialNullGenerator(),
            seed=779,
        )
        window = build_window(out, self.START, 60)
        assert window.egg_ids == ()
        assert window.roster_egg_ids == ()
        assert window.excluded_eggs == frozenset(_PUBLISHED_UNSYNCHRONISED)

    @pytest.mark.parametrize("excluded", [frozenset(_PUBLISHED_UNSYNCHRONISED), frozenset()])
    def test_a_re_slice_keeps_its_parents_rule(
        self, archive: Path, excluded: frozenset[int]
    ) -> None:
        """Test D's perturbations: dropping the argument fails one case, hard-coding it the other."""
        parent = build_window(archive, self.START, 60, excluded_eggs=excluded)
        for child in (
            parent.with_start_offset(30),
            parent.with_duration_scale(2.0),
            parent.with_duration_scale(0.5, anchor="centre"),
        ):
            assert child.egg_ids == parent.egg_ids
            assert child.roster_egg_ids == parent.roster_egg_ids
            assert child.excluded_eggs == excluded

    def test_the_sensitivity_copy_keeps_its_parents_rule(self, archive: Path) -> None:
        window = build_window(archive, self.START, 60)
        assert window.without_out_of_bound().excluded_eggs == frozenset(_PUBLISHED_UNSYNCHRONISED)

    def test_a_window_cannot_carry_an_egg_it_names_as_excluded(self) -> None:
        with pytest.raises(ValueError):
            Window(
                t_start=self.START,
                duration_seconds=1,
                egg_ids=(100,),
                trial_sums=np.full((1, 1), 100.0, dtype=np.float32),
                valid_mask=np.ones((1, 1), dtype=bool),
                excluded_eggs=frozenset({100}),
            )

    def test_a_roster_cannot_carry_one_either(self) -> None:
        with pytest.raises(ValueError):
            Window(
                t_start=self.START,
                duration_seconds=1,
                egg_ids=(1,),
                trial_sums=np.full((1, 1), 100.0, dtype=np.float32),
                valid_mask=np.ones((1, 1), dtype=bool),
                roster_egg_ids=(1, 100),
                excluded_eggs=frozenset({100}),
            )

    def test_a_different_rule_is_a_different_window(self, null_archive_dir: Path) -> None:
        """Eggs 1-3 only, so content agrees and only the rule differs."""
        default = build_window(null_archive_dir, self.START, 60)
        opted_out = build_window(null_archive_dir, self.START, 60, excluded_eggs=frozenset())
        np.testing.assert_array_equal(default.trial_sums, opted_out.trial_sums)
        assert default != opted_out
        assert default == build_window(null_archive_dir, self.START, 60)

    def test_they_do_not_read_as_missing_in_section_6_9_4(self, archive: Path) -> None:
        """Through §6.9.4's own seam: a complete window has missing rate 0 with them excluded."""
        from gcpsig.alternatives.timing_archive import from_window

        artefact = from_window(build_window(archive, self.START, 60))
        assert artefact.roster_width == 2
        assert artefact.valid_mask.mean() == 1.0

    def test_phase_4s_feature_excludes_them(self, archive: Path) -> None:
        """Through the scan's own reader, against the kept eggs' series computed from the columns."""
        from gcpsig.anomaly.scan import Unscored, _signature_for_window
        from gcpsig.paths.features import subpath_expected_signature

        full = build_window(archive, self.START, 900, excluded_eggs=frozenset())
        z = (full.trial_sums[:, :2].astype(np.float64) - 100.0) / math.sqrt(50.0)
        expected = subpath_expected_signature(z.sum(axis=1) / math.sqrt(2.0), tau=3, depth=5)
        got = _signature_for_window(archive, self.START, 900)
        assert not isinstance(got, Unscored)
        np.testing.assert_allclose(got, expected)

    def test_phase_1s_reader_keeps_them(self, archive: Path) -> None:
        """The §11 reproduction follows GCP's own procedure, so egg 100 reaches it (§1.3)."""
        from gcpsig.acquisition.validate import _load_window_array

        _sums, eggs = _load_window_array(
            archive, self.START, self.START + timedelta(seconds=60), exclude_out_of_bound=True
        )
        assert set(_PUBLISHED_UNSYNCHRONISED) <= set(eggs)
