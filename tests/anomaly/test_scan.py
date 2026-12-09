"""Tests for ``gcpsig.anomaly.scan`` (Phase 4 chunk 3).

Cover:

- Constants: ``WINDOW_SECONDS``, ``STRIDE_SECONDS``,
  ``HOLDOUT_FRACTION`` pinned to pre-reg Appendix A.
- ``build_window_starts``: arithmetic count, edge cases (empty
  range, one window exactly, range shorter than one window).
- Holdout-split determinism, sensitivity to parameters,
  partition correctness (disjoint and exhaustive).
- Cache hit/miss: first ``fit_holdout_scorer`` call writes; second
  call reads.
- Streaming memory bound: peak ``tracemalloc`` allocation during a
  scan is below an empirically-set budget that catches accidental
  batching (the would-be ``(n_windows, signature_dim)`` feature
  matrix is ~18 MB at the fixture's archive size; observed
  streamed peak ~12 MB; budget 24 MB so naive batched
  implementations that materialise the matrix would push peak well
  above 24 MB and fail).
- End-to-end synthetic scan: schema, row count, no NaN, monotone
  ``window_start``.
- Null score distribution sanity: scores are mostly finite, not
  pathologically constant.
- Holdout windows never appear in the scan output.
- End-to-end determinism: two runs produce identical
  ``DataFrame`` outputs.
- Real-archive integration test, ``@pytest.mark.integration`` +
  xfailed for the same reason as the existing
  ``tests/acquisition/test_*`` xfails — archive under repair.

The 6-day synthetic archive used in most tests is built once per
session by ``conftest.py``'s ``synthetic_null_archive`` fixture, then
reused; tests that need a *fresh* archive or *fresh* scan build
their own under ``tmp_path``.
"""

from __future__ import annotations

import tracemalloc
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.anomaly import (
    HOLDOUT_FRACTION,
    STRIDE_SECONDS,
    WINDOW_SECONDS,
    HoldoutFit,
    ScanResult,
    fit_holdout_scorer,
    run_scan,
)
from gcpsig.anomaly.scan import build_window_starts
from gcpsig.anomaly.score import KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    PseudoArchiveEmitter,
)
from gcpsig.paths.features import complete_subpaths, window_feature
from gcpsig.paths.window import build_window

# ---------------------------------------------------------------------------
# Local helpers (for tests that need a *fresh* archive)
# ---------------------------------------------------------------------------


_LOCAL_FIRST_DAY = date(2000, 1, 1)
_LOCAL_LAST_DAY = date(2000, 1, 6)
_LOCAL_EGGS: tuple[int, ...] = tuple(range(1, 9))


def _emit_synthetic_archive(archive_dir: Path, *, seed: int = 1) -> None:
    """Emit a 6-day synthetic null archive into ``archive_dir``.

    Function-scoped helper for tests that need a fresh archive
    (notably ``TestHoldoutCacheIntegration``, which exercises empty
    cache dirs). The session-scoped fixture in ``conftest.py`` is
    preferred for tests that just need *some* archive.
    """
    archive_dir.mkdir(parents=True, exist_ok=True)
    emitter = PseudoArchiveEmitter(out_dir=archive_dir, egg_ids=_LOCAL_EGGS)
    emitter.emit(_LOCAL_FIRST_DAY, _LOCAL_LAST_DAY, BinomialNullGenerator(), seed=seed)


def _local_date_range() -> tuple[datetime, datetime]:
    start = datetime(
        _LOCAL_FIRST_DAY.year, _LOCAL_FIRST_DAY.month, _LOCAL_FIRST_DAY.day, tzinfo=timezone.utc
    )
    end = start + timedelta(days=(_LOCAL_LAST_DAY - _LOCAL_FIRST_DAY).days + 1)
    return start, end


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestLockedConstants:
    def test_window_seconds(self) -> None:
        # Pre-reg Appendix A row "Anomaly scan window".
        assert WINDOW_SECONDS == 900

    def test_stride_seconds(self) -> None:
        # Pre-reg Appendix A row "Anomaly scan stride".
        assert STRIDE_SECONDS == 300

    def test_holdout_fraction(self) -> None:
        # Pre-reg §6.6 "10% of windows sampled uniformly from the main set".
        assert HOLDOUT_FRACTION == 0.10


# ---------------------------------------------------------------------------
# Window-index construction
# ---------------------------------------------------------------------------


class TestBuildWindowStarts:
    def test_count_matches_arithmetic(self) -> None:
        # (1 hour − 900 s) / 300 s + 1 = 10 windows in a 1-hour range.
        start = datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = start + timedelta(hours=1)
        starts = build_window_starts(start, end)
        assert len(starts) == 10
        assert starts[0] == start
        # Last window-start ends exactly at ``end``.
        assert starts[-1] + timedelta(seconds=WINDOW_SECONDS) == end

    def test_one_day_yields_expected_window_count(self) -> None:
        # (86400 − 900) / 300 + 1 windows in 24 hours.
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        starts = build_window_starts(start, end)
        assert len(starts) == (86400 - WINDOW_SECONDS) // STRIDE_SECONDS + 1

    def test_range_shorter_than_one_window_returns_empty(self) -> None:
        start = datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = start + timedelta(seconds=WINDOW_SECONDS - 1)
        assert build_window_starts(start, end) == []

    def test_range_exactly_one_window_returns_one_entry(self) -> None:
        start = datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = start + timedelta(seconds=WINDOW_SECONDS)
        starts = build_window_starts(start, end)
        assert starts == [start]

    def test_empty_range_returns_empty(self) -> None:
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        assert build_window_starts(start, start) == []
        # end < start: also empty.
        end = start - timedelta(days=1)
        assert build_window_starts(start, end) == []

    def test_non_positive_window_seconds_rejected(self) -> None:
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        with pytest.raises(ValueError, match="window_seconds"):
            build_window_starts(start, end, window_seconds=0)

    def test_non_positive_stride_seconds_rejected(self) -> None:
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        with pytest.raises(ValueError, match="stride_seconds"):
            build_window_starts(start, end, stride_seconds=0)


# ---------------------------------------------------------------------------
# Holdout split: determinism, sensitivity, partition correctness
# ---------------------------------------------------------------------------


class TestHoldoutSplit:
    def test_determinism_same_inputs(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        test_k_neighbors: int,
        tmp_path: Path,
    ) -> None:
        start, end = synthetic_null_range
        # Use two different cache dirs so each run does a fresh draw
        # — this tests the sampling code's determinism, not just the
        # cache's read-back path.
        fit_a = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=tmp_path / "cache_a",
            k_neighbors=test_k_neighbors,
        )
        fit_b = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=tmp_path / "cache_b",
            k_neighbors=test_k_neighbors,
        )
        assert fit_a.cache_hit is False
        assert fit_b.cache_hit is False
        assert fit_a.cache_key == fit_b.cache_key
        assert fit_a.holdout_window_starts == fit_b.holdout_window_starts

    def test_partition_disjoint_and_exhaustive(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        synthetic_null_holdout_fit: HoldoutFit,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        start, end = synthetic_null_range
        all_windows = set(build_window_starts(start, end))
        holdout = set(synthetic_null_holdout_fit.holdout_window_starts)
        scored = set(synthetic_null_scan_result.scores["window_start"].dt.to_pydatetime().tolist())

        assert holdout.isdisjoint(scored), "holdout leaked into scored set"
        # Holdout ∪ scored ∪ skipped = all windows. Synthetic null
        # never produces zero-active-egg windows, so skipped is empty
        # and the partition is exact.
        assert synthetic_null_scan_result.n_skipped_windows == 0
        assert holdout | scored == all_windows

    def test_holdout_fraction_approximately_locked(
        self,
        synthetic_null_range: tuple[datetime, datetime],
        synthetic_null_holdout_fit: HoldoutFit,
    ) -> None:
        start, end = synthetic_null_range
        all_windows = build_window_starts(start, end)
        frac = len(synthetic_null_holdout_fit.holdout_window_starts) / len(all_windows)
        # Within ±0.5% of 10% — the holdout size is
        # round(n_windows · holdout_fraction), so rounding error is at
        # most ±0.5 / n_windows ≈ 0.029% here.
        assert abs(frac - HOLDOUT_FRACTION) < 0.005, (
            f"holdout fraction {frac:.4f} too far from {HOLDOUT_FRACTION}; "
            f"n_windows={len(all_windows)}, "
            f"n_holdout={len(synthetic_null_holdout_fit.holdout_window_starts)}"
        )

    def test_different_seed_different_holdout(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        test_k_neighbors: int,
        tmp_path: Path,
    ) -> None:
        start, end = synthetic_null_range
        fit_a = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=tmp_path / "cache_a",
            seed=1,
            k_neighbors=test_k_neighbors,
        )
        fit_b = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=tmp_path / "cache_b",
            seed=2,
            k_neighbors=test_k_neighbors,
        )
        assert fit_a.cache_key != fit_b.cache_key
        assert fit_a.holdout_window_starts != fit_b.holdout_window_starts


# ---------------------------------------------------------------------------
# Holdout cache hit/miss (needs a fresh cache dir per case)
# ---------------------------------------------------------------------------


class TestHoldoutCacheIntegration:
    def test_first_call_writes_second_call_reads(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        test_k_neighbors: int,
        tmp_path: Path,
    ) -> None:
        cache = tmp_path / "cache"
        start, end = synthetic_null_range

        fit_first = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=cache,
            k_neighbors=test_k_neighbors,
        )
        assert fit_first.cache_hit is False
        assert fit_first.cache_file.is_file()

        fit_second = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=cache,
            k_neighbors=test_k_neighbors,
        )
        assert fit_second.cache_hit is True
        assert fit_second.cache_key == fit_first.cache_key
        assert fit_second.holdout_window_starts == fit_first.holdout_window_starts

    @pytest.mark.parametrize(
        ("field", "new_value"),
        [
            ("seed", 9999),
            ("window_seconds", 600),
            ("stride_seconds", 150),
            ("holdout_fraction", 0.20),
        ],
    )
    def test_any_parameter_change_misses_cache(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        test_k_neighbors: int,
        tmp_path: Path,
        field: str,
        new_value: object,
    ) -> None:
        cache = tmp_path / "cache"
        start, end = synthetic_null_range
        # Prime the cache with the baseline parameters.
        fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=cache,
            k_neighbors=test_k_neighbors,
        )
        # ``k_neighbors`` is *not* in the cache key (it doesn't affect
        # the holdout draw, only the scorer construction). Vary one of
        # the actually-keyed parameters and confirm a fresh draw.
        fit_b = fit_holdout_scorer(
            synthetic_null_archive,
            start,
            end,
            holdout_cache_dir=cache,
            k_neighbors=test_k_neighbors,
            **{field: new_value},  # type: ignore[arg-type]
        )
        assert fit_b.cache_hit is False, (
            f"changing {field}={new_value!r} did not produce a cache miss"
        )


# ---------------------------------------------------------------------------
# Feature span: what the scan can see (§6.6 disclosure)
# ---------------------------------------------------------------------------


class TestTheScanFeatureSpan:
    """§6.6 discloses that the scan sees 44 dimensions (amendment 2026-09-18, fourth entry).

    Each §5.1 coordinate is a polynomial in a 3-second sub-path's three one-second steps,
    homogeneous of its word's degree, so the 1,364 coordinates at L = 5 span 3 + 6 + 10 + 14 + 11
    = 44 dimensions (``docs/phase4_diagnostics.md`` 2026-09-18), and the variance norm keeps every
    one and drops only exact nulls. Nothing read that off the fitted scan, so a change to the
    scan's feature call or to the truncation would have changed what the scan sees silently. On
    this holdout the smallest kept singular value is 5.4e-3 of the largest and the largest dropped
    one 3.1e-16, against a threshold of 1364 · eps = 3.0e-13: the count is 44 under any truncation
    between those, and moves under one that drops a real direction or keeps a null one.
    """

    def test_the_fit_keeps_all_44_dimensions(self, synthetic_null_holdout_fit: HoldoutFit) -> None:
        state = synthetic_null_holdout_fit.scorer.state
        assert state.centred_corpus.shape == (173, 1364)
        assert state.numerical_rank == 3 + 6 + 10 + 14 + 11


# ---------------------------------------------------------------------------
# Streaming memory bound
# ---------------------------------------------------------------------------


class TestStreamingMemoryBound:
    """Peak Python-side allocation during ``run_scan`` is below an
    empirically-set budget that catches accidental batching.

    Numbers documented in ``docs/phase4_diagnostics.md`` chunk-3 entry:
    for the 6-day synthetic archive (~1726 windows) the would-be
    batched signature matrix is ``1726 × 1364 × 8 bytes ≈ 18 MB``,
    and the holdout corpus is ``~173 × 1364 × 8 bytes ≈ 1.9 MB``.
    Observed streamed peak across runs is ~12 MB (dominated by
    iisignature's prepared-state cache for ``(d=4, depth=5)`` plus
    pandas DataFrame construction at the end). Budget set at 24 MB —
    a naive batched implementation that materialises the
    ``(n_windows, 1364)`` matrix on top of the same per-call overhead
    would push peak past 30 MB and fail.

    The test uses a *fresh* archive and a *fresh* scan inside its own
    tracemalloc block; reusing the session-scoped scan result would
    not give a meaningful "peak during the scan" measurement.
    """

    _MEMORY_BUDGET_BYTES = 24 * 1024 * 1024

    def test_run_scan_stays_under_memory_budget(self, tmp_path: Path) -> None:
        archive = tmp_path / "archive"
        _emit_synthetic_archive(archive)
        cache = tmp_path / "cache"
        start, end = _local_date_range()
        fit = fit_holdout_scorer(
            archive,
            start,
            end,
            holdout_cache_dir=cache,
            k_neighbors=20,
        )
        # Measure only the scan itself; the holdout corpus is already
        # materialised in ``fit.scorer.state.centred_corpus`` and does
        # not enter this measurement.
        tracemalloc.start()
        try:
            run_scan(
                archive,
                start,
                end,
                fit.scorer,
                holdout_window_starts=fit.holdout_window_starts,
            )
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()

        n_windows = len(build_window_starts(start, end))
        # 1364 = sum_{n=1..5} 4^n for the 4-channel lead-lag network path.
        batched_signature_matrix_bytes = n_windows * 1364 * 8

        assert peak < self._MEMORY_BUDGET_BYTES, (
            f"run_scan peak {peak / 1e6:.2f} MB exceeds budget "
            f"{self._MEMORY_BUDGET_BYTES / 1e6:.0f} MB; "
            f"would-be batched signature matrix is "
            f"{batched_signature_matrix_bytes / 1e6:.1f} MB. "
            "Did someone accidentally materialise the feature matrix?"
        )


# ---------------------------------------------------------------------------
# End-to-end synthetic scan
# ---------------------------------------------------------------------------


class TestEndToEndSynthetic:
    def test_returns_scanresult_with_expected_schema(
        self,
        synthetic_null_range: tuple[datetime, datetime],
        synthetic_null_holdout_fit: HoldoutFit,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        start, end = synthetic_null_range
        assert isinstance(synthetic_null_scan_result, ScanResult)
        assert isinstance(synthetic_null_holdout_fit, HoldoutFit)
        df = synthetic_null_scan_result.scores
        assert list(df.columns) == ["window_start", "score", "over_null_bar"]
        assert pd.api.types.is_datetime64_any_dtype(df["window_start"])
        assert df["score"].dtype == np.float64
        # Every egg reports every second of the synthetic null, so no window is over the bar.
        assert df["over_null_bar"].dtype == bool and not df["over_null_bar"].any()
        n_windows = len(build_window_starts(start, end))
        n_holdout = len(synthetic_null_holdout_fit.holdout_window_starts)
        assert len(df) == n_windows - n_holdout
        assert synthetic_null_scan_result.n_skipped_windows == 0

    def test_window_start_strictly_increasing(
        self,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        diffs = synthetic_null_scan_result.scores["window_start"].diff().dropna()
        assert (diffs > pd.Timedelta(0)).all()

    def test_no_nan_in_scores(
        self,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        assert synthetic_null_scan_result.scores["score"].notna().all()


# ---------------------------------------------------------------------------
# Null-distribution sanity (not a calibration test — that's chunk 5)
# ---------------------------------------------------------------------------


class TestNullScoreDistributionSanity:
    def test_distribution_is_not_pathological(
        self,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        """Sanity guard: scores aren't all equal, all zero, or all +inf.

        Not a uniformity test (that's pre-reg §6.8 / chunk 5
        enrichment). Just confirms ``run_scan`` produced a *sensible-
        looking* score series on null data — at least one finite
        positive value, a reasonable spread, and no NaN.
        """
        scores = synthetic_null_scan_result.scores["score"].to_numpy()
        finite = scores[np.isfinite(scores)]
        # At least 90% of scores are finite — under a well-fitted
        # corpus on a null archive there should be very few
        # out-of-subspace saturations.
        assert len(finite) >= 0.90 * len(scores)
        # Distribution is non-degenerate.
        assert finite.min() > 0.0
        assert finite.std() > 0.0
        # And not artificially constant.
        assert finite.max() / finite.min() > 2.0


# ---------------------------------------------------------------------------
# Holdout-not-scored invariant
# ---------------------------------------------------------------------------


class TestHoldoutNotScored:
    def test_no_holdout_timestamp_appears_in_scan_output(
        self,
        synthetic_null_holdout_fit: HoldoutFit,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        holdout = set(synthetic_null_holdout_fit.holdout_window_starts)
        scored = set(synthetic_null_scan_result.scores["window_start"].dt.to_pydatetime().tolist())
        leaked = holdout & scored
        assert not leaked, f"{len(leaked)} holdout windows appeared in scan output"


# ---------------------------------------------------------------------------
# End-to-end determinism (byte-identical reruns)
# ---------------------------------------------------------------------------


class TestEndToEndDeterminism:
    def test_two_runs_produce_identical_dataframes(
        self,
        synthetic_null_archive: Path,
        synthetic_null_range: tuple[datetime, datetime],
        synthetic_null_holdout_fit: HoldoutFit,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        """Same inputs → byte-identical ``ScanResult.scores`` DataFrames.

        Compares a fresh scan against the session-shared scan result.
        Reproducibility is the strong invariant — any divergence
        signals nondeterminism in the scan path (SVD, partition, or
        kNN-Mean aggregation should all be deterministic).
        """
        start, end = synthetic_null_range
        # Run a second scan using the same fit; should match the
        # session-cached one byte-for-byte.
        result_b = run_scan(
            synthetic_null_archive,
            start,
            end,
            synthetic_null_holdout_fit.scorer,
            holdout_window_starts=synthetic_null_holdout_fit.holdout_window_starts,
        )
        pd.testing.assert_frame_equal(synthetic_null_scan_result.scores, result_b.scores)
        assert synthetic_null_scan_result.n_skipped_windows == result_b.n_skipped_windows


# ---------------------------------------------------------------------------
# A window with no feature is not scored
# ---------------------------------------------------------------------------


class TestAWindowWithNoFeatureIsNotScored:
    """§6.6 scores a window only when every sub-path is complete, and counts the others.

    Amendment 2026-11-11, fourth entry: a window with no active egg, or with eggs and no
    complete 3-second sub-path, has no feature, and is skipped and counted. Amendment
    2026-11-27, second entry: a window with some complete sub-paths but not all is not scored
    either, does not enter the holdout corpus, and is counted apart. Oracle: which of the
    archive's windows had their seconds deleted, set by the fixture.
    """

    DAY = datetime(2000, 1, 1, tzinfo=timezone.utc)
    W = 900

    @classmethod
    def _archive(cls, root: Path) -> Path:
        """One null day with four damaged windows.

        Window 1 (00:15) loses every third second of every egg, window 2 (00:30) every row,
        window 3 (00:45) the 300 seconds from its 300th, and window 5 (01:15) one second, its
        451st.
        """
        emitter = PseudoArchiveEmitter(out_dir=root, egg_ids=(1, 2, 3))
        emitter.emit(cls.DAY.date(), cls.DAY.date(), BinomialNullGenerator(), seed=7)
        path = root / "2000.parquet"
        df = pq.read_table(path).to_pandas()
        second = (df["timestamp"] - pd.Timestamp(cls.DAY)).dt.total_seconds().astype(int)
        gone = (
            ((second // cls.W == 1) & (second % 3 == 0))
            | (second // cls.W == 2)
            | ((second >= 3 * cls.W + 300) & (second < 3 * cls.W + 600))
            | (second == 5 * cls.W + 450)
        )
        pq.write_table(
            pa.Table.from_pandas(df.loc[~gone], schema=PARQUET_SCHEMA, preserve_index=False), path
        )
        return root

    def _scan(self, archive: Path, scorer: KNNAnomalyScorer) -> ScanResult:
        return run_scan(
            archive,
            self.DAY,
            self.DAY + timedelta(hours=2),
            scorer,
            window_seconds=self.W,
            stride_seconds=self.W,
        )

    def test_the_cases_are_live(self, tmp_path: Path) -> None:
        archive = self._archive(tmp_path)
        reported = {
            k: build_window(archive, self.DAY + timedelta(seconds=self.W * k), self.W)
            for k in (1, 3, 5)
        }
        assert all(len(w.egg_ids) == 3 for w in reported.values())
        assert [int(w.reported_seconds().sum()) for w in reported.values()] == [600, 600, 899]

    def test_the_scan_counts_featureless_and_partial_windows_apart(
        self, tmp_path: Path, synthetic_null_holdout_fit: HoldoutFit
    ) -> None:
        result = self._scan(self._archive(tmp_path), synthetic_null_holdout_fit.scorer)
        assert result.n_skipped_windows == 2  # windows 1 and 2: no complete sub-path
        assert result.n_partial_windows == 2  # windows 3 and 5: some sub-paths, not all
        scored = [t.to_pydatetime() for t in result.scores["window_start"]]
        assert scored == [self.DAY + timedelta(seconds=self.W * k) for k in (0, 4, 6, 7)]

    def test_one_unreported_second_leaves_a_window_unscored(
        self, tmp_path: Path, synthetic_null_holdout_fit: HoldoutFit
    ) -> None:
        """Window 5 has 299 of its 300 sub-paths complete: until the amendment it was scored."""
        archive = self._archive(tmp_path)
        five = build_window(archive, self.DAY + timedelta(seconds=5 * self.W), self.W)
        assert int(complete_subpaths(five.reported_seconds(), tau=3).sum()) == 299
        result = self._scan(archive, synthetic_null_holdout_fit.scorer)
        assert pd.Timestamp(self.DAY + timedelta(seconds=5 * self.W)) not in set(
            result.scores["window_start"]
        )

    def test_a_complete_window_is_scored_on_its_feature_as_before(
        self, tmp_path: Path, synthetic_null_holdout_fit: HoldoutFit
    ) -> None:
        """Every second reported: the score is the scorer's on §5.1's feature, byte for byte."""
        archive = self._archive(tmp_path)
        scorer = synthetic_null_holdout_fit.scorer
        result = self._scan(archive, scorer)
        for k in (0, 4, 6, 7):
            start = self.DAY + timedelta(seconds=self.W * k)
            window = build_window(archive, start, self.W)
            want = scorer.score(window_feature(window, tau=3, depth=5))
            got = result.scores.loc[result.scores["window_start"] == pd.Timestamp(start), "score"]
            assert float(got.iloc[0]) == want

    def test_the_holdout_fit_leaves_both_kinds_out_of_the_corpus(
        self, tmp_path: Path, test_k_neighbors: int
    ) -> None:
        """The corpus is the complete windows exactly: the norm fitted on them, refitted alone."""
        archive = self._archive(tmp_path / "archive")
        fit = fit_holdout_scorer(
            archive,
            self.DAY,
            self.DAY + timedelta(days=1),
            holdout_cache_dir=tmp_path / "cache",
            window_seconds=self.W,
            stride_seconds=self.W,
            holdout_fraction=1.0,
            k_neighbors=test_k_neighbors,
        )
        assert len(fit.holdout_window_starts) == 96
        assert fit.n_holdout_signatures_fit == 92
        complete = [
            window_feature(
                build_window(archive, self.DAY + timedelta(seconds=self.W * k), self.W),
                tau=3,
                depth=5,
            )
            for k in range(96)
            if k not in (1, 2, 3, 5)
        ]
        want = KNNAnomalyScorer(fit_variance_norm(np.stack(complete)), k=test_k_neighbors)
        probe = window_feature(build_window(archive, self.DAY, self.W), tau=3, depth=5)
        assert fit.scorer.score(probe) == want.score(probe)


# ---------------------------------------------------------------------------
# Real-archive integration test — xfailed pending archive restoration
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — "
        "tests/acquisition/test_validate.py's bulk-download tests are "
        "xfailed for the same reason. This test will pass once the "
        "archive is restored and a small subset is materialised under "
        "data/processed/; remove the xfail marker in a separate commit "
        "at that time."
    ),
    strict=False,
)
def test_real_archive_one_month_scan_schema(tmp_path: Path) -> None:
    """Sanity-check end-to-end shape against one month of real archive data.

    Assumes a cleaned per-year parquet sits at ``data/processed/{year}.parquet``
    in the repository root, written by ``gcpsig.acquisition.clean.clean_archive``.
    Once available, this test confirms:

    1. ``fit_holdout_scorer`` builds a non-empty corpus.
    2. ``run_scan`` returns the expected schema and a positive number
       of rows.
    3. No NaN scores; ``window_start`` strictly increasing.

    The real-archive scan exercises the same code path as the synthetic
    tests above, so the assertions are deliberately shape-only. Score
    calibration is a chunk-5 / chunk-6 question, not this chunk's.
    """
    archive_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    start = datetime(2010, 1, 1, tzinfo=timezone.utc)
    end = datetime(2010, 2, 1, tzinfo=timezone.utc)
    fit = fit_holdout_scorer(
        archive_dir,
        start,
        end,
        holdout_cache_dir=tmp_path / "cache",
    )
    result = run_scan(
        archive_dir,
        start,
        end,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
    )
    assert len(result.scores) > 0
    assert list(result.scores.columns) == ["window_start", "score", "over_null_bar"]
    assert result.scores["score"].notna().all()
    diffs = result.scores["window_start"].diff().dropna()
    assert (diffs > pd.Timedelta(0)).all()
