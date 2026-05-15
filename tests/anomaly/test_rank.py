"""Tests for ``gcpsig.anomaly.rank`` (Phase 4 chunk 4).

Cover:

- Descending sort: distinct scores → contiguous 1..N rank,
  monotonically decreasing score.
- Tie-break: identical scores resolve by ascending ``window_start``;
  earlier window gets the lower rank-index.
- ``+∞`` handling: saturating windows rank above all finite
  windows; their internal order obeys the same window_start tie-break.
- Purity: input DataFrame is not mutated.
- Determinism: two calls on the same input return byte-identical
  output.
- Schema: output columns are exactly ``[rank, window_start, score]``
  with the expected dtypes; ``rank`` is 1-indexed ``int64``.
- Edge cases: empty input returns empty schema-correct DataFrame;
  single-row input has ``rank = 1``.
- Validation: missing columns / NaN in score raise ``ValueError``.
- Integration with chunk 3: ranks ``synthetic_null_scan_result``
  consistently with a manual ``argsort`` reference.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly import ScanResult, run_rank

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _scores_df(
    *,
    timestamps: list[datetime],
    scores: list[float],
) -> pd.DataFrame:
    """Build a chunk-3-shaped scores DataFrame for unit tests."""
    df = pd.DataFrame({"window_start": timestamps, "score": scores})
    df["window_start"] = pd.to_datetime(df["window_start"], utc=True)
    df["score"] = df["score"].astype(np.float64)
    return df


def _ts_range(
    n: int, *, start: datetime | None = None, stride_seconds: int = 300
) -> list[datetime]:
    """``n`` ascending UTC timestamps with the production 300 s stride."""
    base = start or datetime(2000, 1, 1, tzinfo=timezone.utc)
    return [base + timedelta(seconds=i * stride_seconds) for i in range(n)]


# ---------------------------------------------------------------------------
# Descending sort with distinct scores
# ---------------------------------------------------------------------------


class TestDescendingSort:
    def test_distinct_scores_sorted_descending(self) -> None:
        timestamps = _ts_range(5)
        scores = [0.5, 3.2, 1.1, 4.7, 2.0]
        df = _scores_df(timestamps=timestamps, scores=scores)
        ranked = run_rank(df)
        assert list(ranked["score"]) == sorted(scores, reverse=True)
        # Rank is contiguous 1..N.
        assert list(ranked["rank"]) == list(range(1, 6))

    def test_rank_one_is_highest_score(self) -> None:
        timestamps = _ts_range(4)
        scores = [1.0, 2.0, 5.0, 3.0]
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))
        top = ranked.iloc[0]
        assert top["rank"] == 1
        assert top["score"] == 5.0
        assert top["window_start"] == pd.Timestamp(timestamps[2])


# ---------------------------------------------------------------------------
# Tie-break on window_start ascending
# ---------------------------------------------------------------------------


class TestTieBreak:
    def test_two_pairs_of_ties_resolve_by_window_start(self) -> None:
        # Five windows; deliberate ties at score=1.0 (windows 0, 4)
        # and score=2.0 (windows 1, 2); window 3 is the unique top.
        timestamps = _ts_range(5)
        scores = [1.0, 2.0, 2.0, 3.0, 1.0]
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))

        # Analytical expected order:
        # rank 1: score=3.0 → window 3
        # rank 2: score=2.0 earliest of {1, 2} → window 1
        # rank 3: score=2.0 next → window 2
        # rank 4: score=1.0 earliest of {0, 4} → window 0
        # rank 5: score=1.0 next → window 4
        expected_indices = [3, 1, 2, 0, 4]
        expected_starts = [pd.Timestamp(timestamps[i]) for i in expected_indices]
        assert list(ranked["window_start"]) == expected_starts
        assert list(ranked["rank"]) == [1, 2, 3, 4, 5]

    def test_earlier_window_gets_lower_rank_index(self) -> None:
        # Three identical scores; the chronologically earliest window
        # must end up at the lowest rank-index of the tie group.
        timestamps = _ts_range(3)
        scores = [1.5, 1.5, 1.5]
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))
        starts = list(ranked["window_start"])
        assert starts == [pd.Timestamp(t) for t in timestamps]


# ---------------------------------------------------------------------------
# +inf handling
# ---------------------------------------------------------------------------


class TestInfHandling:
    def test_inf_ranks_above_all_finite(self) -> None:
        # Two +inf windows interleaved with three finite ones.
        timestamps = _ts_range(5)
        scores = [1.0, np.inf, 2.0, np.inf, 0.5]
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))
        # Top two rows: both +inf, in window_start ascending order.
        assert np.isinf(ranked.iloc[0]["score"])
        assert np.isinf(ranked.iloc[1]["score"])
        assert ranked.iloc[0]["window_start"] == pd.Timestamp(timestamps[1])
        assert ranked.iloc[1]["window_start"] == pd.Timestamp(timestamps[3])
        # Remaining three are finite and ranked descending.
        finite = ranked.iloc[2:]
        assert list(finite["score"]) == [2.0, 1.0, 0.5]

    def test_inf_ties_resolve_by_window_start(self) -> None:
        # Three +inf windows; output order is window_start ascending.
        timestamps = _ts_range(4)
        # Window 0 finite, windows 1/2/3 are +inf.
        scores = [0.5, np.inf, np.inf, np.inf]
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))
        # Top three are the +inf group, in window_start ascending order.
        inf_block = ranked.iloc[:3]
        assert all(np.isinf(s) for s in inf_block["score"])
        assert list(inf_block["window_start"]) == [pd.Timestamp(timestamps[i]) for i in (1, 2, 3)]
        # Last row: the lone finite window.
        assert ranked.iloc[3]["score"] == 0.5

    def test_all_inf_input_returns_window_start_ascending(self) -> None:
        timestamps = _ts_range(4)
        scores = [np.inf] * 4
        ranked = run_rank(_scores_df(timestamps=timestamps, scores=scores))
        assert list(ranked["window_start"]) == [pd.Timestamp(t) for t in timestamps]
        assert all(np.isinf(s) for s in ranked["score"])


# ---------------------------------------------------------------------------
# Purity: input is not mutated
# ---------------------------------------------------------------------------


class TestPurity:
    def test_input_dataframe_unchanged_after_call(self) -> None:
        timestamps = _ts_range(5)
        scores = [1.0, 2.0, 5.0, 3.0, 4.0]
        df = _scores_df(timestamps=timestamps, scores=scores)
        snapshot = df.copy(deep=True)
        run_rank(df)
        pd.testing.assert_frame_equal(df, snapshot)


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


class TestDeterminism:
    def test_two_calls_produce_identical_output(self) -> None:
        timestamps = _ts_range(8)
        # Deliberate ties to exercise the secondary sort.
        scores = [1.0, 2.0, 1.0, np.inf, 3.0, np.inf, 2.0, 0.5]
        df = _scores_df(timestamps=timestamps, scores=scores)
        out_a = run_rank(df)
        out_b = run_rank(df)
        pd.testing.assert_frame_equal(out_a, out_b)


# ---------------------------------------------------------------------------
# Schema and dtypes
# ---------------------------------------------------------------------------


class TestSchema:
    def test_output_columns_exact_order(self) -> None:
        df = _scores_df(timestamps=_ts_range(3), scores=[1.0, 2.0, 3.0])
        ranked = run_rank(df)
        assert list(ranked.columns) == ["rank", "window_start", "score"]

    def test_rank_dtype_is_int64(self) -> None:
        df = _scores_df(timestamps=_ts_range(3), scores=[1.0, 2.0, 3.0])
        ranked = run_rank(df)
        assert ranked["rank"].dtype == np.int64

    def test_window_start_is_utc_datetime(self) -> None:
        df = _scores_df(timestamps=_ts_range(3), scores=[1.0, 2.0, 3.0])
        ranked = run_rank(df)
        assert pd.api.types.is_datetime64_any_dtype(ranked["window_start"])
        # UTC-aware
        assert ranked["window_start"].dt.tz is not None

    def test_score_dtype_is_float64(self) -> None:
        df = _scores_df(timestamps=_ts_range(3), scores=[1.0, 2.0, 3.0])
        ranked = run_rank(df)
        assert ranked["score"].dtype == np.float64

    def test_rank_is_1_indexed_and_contiguous(self) -> None:
        df = _scores_df(timestamps=_ts_range(5), scores=[5.0, 4.0, 3.0, 2.0, 1.0])
        ranked = run_rank(df)
        assert ranked["rank"].iloc[0] == 1
        assert ranked["rank"].iloc[-1] == 5
        assert (ranked["rank"].diff().dropna() == 1).all()

    def test_no_extra_columns_pass_through(self) -> None:
        """Ranking should not propagate spurious columns from the input.

        Defends the chunk-4 contract: the ranking step is *not* in the
        business of holdout-vs-scored bookkeeping or any other
        metadata. If a future chunk adds an ``is_holdout`` flag to
        the scan output, it must not silently appear in the rank
        output.
        """
        timestamps = _ts_range(3)
        df = pd.DataFrame(
            {
                "window_start": pd.to_datetime(timestamps, utc=True),
                "score": [1.0, 2.0, 3.0],
                "is_holdout": [False, False, False],
                "spurious": [42, 17, 9],
            }
        )
        ranked = run_rank(df)
        assert list(ranked.columns) == ["rank", "window_start", "score"]
        assert "is_holdout" not in ranked.columns
        assert "spurious" not in ranked.columns


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_empty_input_returns_empty_schema_correct_dataframe(self) -> None:
        df = _scores_df(timestamps=[], scores=[])
        ranked = run_rank(df)
        assert ranked.empty
        assert list(ranked.columns) == ["rank", "window_start", "score"]
        assert ranked["rank"].dtype == np.int64
        assert pd.api.types.is_datetime64_any_dtype(ranked["window_start"])
        assert ranked["score"].dtype == np.float64

    def test_single_row_input_returns_rank_one(self) -> None:
        df = _scores_df(timestamps=_ts_range(1), scores=[3.14])
        ranked = run_rank(df)
        assert len(ranked) == 1
        assert ranked.iloc[0]["rank"] == 1
        assert ranked.iloc[0]["score"] == 3.14


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_missing_window_start_rejected(self) -> None:
        df = pd.DataFrame({"score": [1.0, 2.0]})
        with pytest.raises(ValueError, match="window_start"):
            run_rank(df)

    def test_missing_score_rejected(self) -> None:
        df = pd.DataFrame({"window_start": pd.to_datetime(_ts_range(2), utc=True)})
        with pytest.raises(ValueError, match="score"):
            run_rank(df)

    def test_nan_in_score_rejected(self) -> None:
        df = _scores_df(timestamps=_ts_range(3), scores=[1.0, float("nan"), 2.0])
        with pytest.raises(ValueError, match="NaN"):
            run_rank(df)


# ---------------------------------------------------------------------------
# Integration with chunk 3
# ---------------------------------------------------------------------------


class TestIntegrationWithChunk3:
    def test_ranking_synthetic_null_scan_result(
        self,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        """Rank chunk 3's synthetic-null scan output end-to-end.

        Independent reference: ``argsort(-score, kind='stable')`` with
        a secondary sort by ``window_start`` produces the same row
        ordering. Score column survives byte-identical through the
        rank step.
        """
        scores_df = synthetic_null_scan_result.scores
        ranked = run_rank(scores_df)

        assert len(ranked) == len(scores_df)
        # Schema check.
        assert list(ranked.columns) == ["rank", "window_start", "score"]
        # Rank is 1..N.
        assert ranked["rank"].iloc[0] == 1
        assert ranked["rank"].iloc[-1] == len(scores_df)

        # Reference ordering via a parallel pandas sort_values.
        expected = scores_df.sort_values(
            by=["score", "window_start"],
            ascending=[False, True],
            kind="stable",
        ).reset_index(drop=True)
        pd.testing.assert_series_equal(
            ranked["window_start"],
            expected["window_start"],
            check_names=False,
        )
        pd.testing.assert_series_equal(
            ranked["score"],
            expected["score"],
            check_names=False,
        )

        # Score column is preserved byte-identical (just permuted).
        assert sorted(ranked["score"].to_list()) == sorted(scores_df["score"].to_list())
