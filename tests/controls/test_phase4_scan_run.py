"""Tests for ``gcpsig.controls.phase4_scan_run`` — §6.8.5's real-scan replicates, in chunks.

Oracles: the whole production scan over the same archive and fit (the chunks must concatenate to it
exactly, and form the same field); hand-computed second ranges for window positions; and the
production chunk count on the main set.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition._gcp_format import SECONDS_PER_DAY
from gcpsig.anomaly.enrichment import build_aggregate_score_field
from gcpsig.anomaly.scan import HoldoutFit, ScanResult, run_scan
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_scan_run import (
    N_EGGS,
    ScanChunk,
    emit_replicate,
    fit_replicate,
    load_chunk,
    plant_overlays,
    planted_scores,
    replicate_field,
    replicate_seed,
    save_chunk,
    scan_chunks,
    scan_chunks_parallel,
    window_seconds_mask,
)
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

UTC = timezone.utc
GRID = ControlGrid(datetime(2001, 6, 1, tzinfo=UTC), 2)
#: The chunked-scan grid: three days in chunks of two, so the one internal boundary sits between
#: two scored windows (575 and 576). In any two-day grid the production holdout draw takes window
#: 288, so a chunk scoring one window too many there was invisible (mutation, 2026-09-26).
SCAN_GRID = ControlGrid(datetime(2001, 6, 1, tzinfo=UTC), 3)
SCAN_CHUNK_DAYS = 2


@pytest.fixture(scope="module")
def scanned(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[Path, HoldoutFit, pd.DataFrame]:
    """A 3-day, 3-egg archive, its production fit, and the whole production scan."""
    root = tmp_path_factory.mktemp("scan")
    PseudoArchiveEmitter(out_dir=root / "archive", egg_ids=(1, 2, 3)).emit(
        date(2001, 6, 1), date(2001, 6, 3), BinomialNullGenerator(), seed=3
    )
    fit = fit_replicate(root / "archive", SCAN_GRID, root / "cache")
    whole = run_scan(
        root / "archive",
        SCAN_GRID.start,
        SCAN_GRID.end,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
    ).scores
    return root / "archive", fit, whole


@pytest.fixture(scope="module")
def chunked(scanned: tuple[Path, HoldoutFit, pd.DataFrame]) -> dict[int, pd.DataFrame]:
    """The same scan in chunks of two days and one, on one worker."""
    archive, fit, _ = scanned
    chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
    results = scan_chunks_parallel(archive, fit, SCAN_GRID, chunks, workers=1)
    return {c.index: r.scores for c, r in zip(chunks, results, strict=True)}


class TestChunkedScan:
    def test_chunks_concatenate_to_the_whole_scan_through_disk(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Oracle: the whole scan. Each chunk is saved and read back, as the array does."""
        archive, fit, whole = scanned
        boundary = SCAN_GRID.start + timedelta(days=SCAN_CHUNK_DAYS)
        edges = {boundary - timedelta(seconds=300), boundary}
        assert edges <= set(whole["window_start"]), "the boundary windows must be scored"
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        assert [c.index for c in chunks] == [0, 1]
        frames = {}
        for chunk, result in zip(
            chunks, scan_chunks_parallel(archive, fit, SCAN_GRID, chunks, workers=2), strict=True
        ):
            save_chunk(result, tmp_path / f"chunk_{chunk.index}.parquet")
            frames[chunk.index] = load_chunk(tmp_path / f"chunk_{chunk.index}.parquet")
        pd.testing.assert_frame_equal(
            pd.concat([frames[0], frames[1]], ignore_index=True), whole, check_exact=True
        )
        field_ = replicate_field(frames, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        expected = build_aggregate_score_field(
            whole, start_date=SCAN_GRID.start, end_date=SCAN_GRID.end
        )
        np.testing.assert_array_equal(field_.normal_scores, expected.normal_scores)
        np.testing.assert_array_equal(field_.values, expected.values)
        np.testing.assert_array_equal(field_.present, expected.present)

    def test_one_worker_gives_the_same_chunks(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], chunked: dict[int, pd.DataFrame]
    ) -> None:
        """The fork pool above and a single process both reproduce the whole scan."""
        pd.testing.assert_frame_equal(
            pd.concat([chunked[0], chunked[1]], ignore_index=True), scanned[2], check_exact=True
        )

    def test_a_missing_or_unplanned_chunk_is_refused(
        self, chunked: dict[int, pd.DataFrame]
    ) -> None:
        first, second = chunked[0], chunked[1]
        replicate_field({0: first, 1: second}, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        with pytest.raises(ValueError):
            replicate_field({0: first}, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        with pytest.raises(ValueError):
            replicate_field({0: first, 1: second, 2: second}, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        with pytest.raises(ValueError):
            replicate_field({0: first, 1: first}, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    def test_a_chunk_is_never_overwritten(
        self, chunked: dict[int, pd.DataFrame], tmp_path: Path
    ) -> None:
        result = ScanResult(scores=chunked[0], n_skipped_windows=0)
        save_chunk(result, tmp_path / "c.parquet")
        with pytest.raises(FileExistsError):
            save_chunk(result, tmp_path / "c.parquet")


class TestChunkTable:
    def test_the_main_set_splits_into_sixty_chunks(self) -> None:
        """Oracle: 5,479 days in 92-day chunks is 59 whole chunks and one of 51 days."""
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479)
        chunks = scan_chunks(grid)
        assert len(chunks) == 60
        assert (chunks[-1].end - chunks[-1].start) == timedelta(days=51)
        assert chunks[0].start == grid.start and chunks[-1].end == grid.end
        assert all(a.end == b.start for a, b in pairwise(chunks))

    @pytest.mark.parametrize("chunk_days", [0, -1])
    def test_a_non_positive_chunk_length_is_refused(self, chunk_days: int) -> None:
        """At -1 ``range`` would return no chunk at all, silently."""
        with pytest.raises(ValueError):
            scan_chunks(GRID, chunk_days=chunk_days)

    def test_chunks_are_ordered(self) -> None:
        assert scan_chunks(GRID, chunk_days=1)[1] == ScanChunk(
            1, GRID.start + timedelta(days=1), GRID.end
        )


class TestPlants:
    def test_a_window_s_seconds_including_one_across_midnight(self) -> None:
        """Oracle: position p covers seconds [300p, 300p + 900) from the grid's start."""
        mask = window_seconds_mask(GRID, [2, 287])
        day1, day2 = mask[date(2001, 6, 1)], mask[date(2001, 6, 2)]
        assert np.flatnonzero(day1).tolist() == [
            *range(600, 1_500),
            *range(86_100, SECONDS_PER_DAY),
        ]
        assert np.flatnonzero(day2).tolist() == list(range(0, 600))

    def test_only_marked_days_are_keyed(self) -> None:
        assert list(window_seconds_mask(GRID, [10])) == [date(2001, 6, 1)]
        assert window_seconds_mask(GRID, []) == {}

    @pytest.mark.parametrize("position", [-1, 2 * 288])
    def test_a_position_off_the_grid_is_refused(self, position: int) -> None:
        with pytest.raises(ValueError):
            window_seconds_mask(GRID, [position])

    def test_overlays_carry_their_rho_and_windows(self) -> None:
        a, b = plant_overlays(GRID, [([5], 0.1), ([400], 0.2)])
        assert a.generator.rho == 0.1 and b.generator.rho == 0.2  # type: ignore[attr-defined]
        assert set(a.seconds) == {date(2001, 6, 1)} and set(b.seconds) == {date(2001, 6, 2)}


class TestReplicates:
    def test_seeds_differ_by_replicate_and_repeat(self) -> None:
        seeds = [replicate_seed(r) for r in range(4)]
        assert len(set(seeds)) == 4 and seeds == [replicate_seed(r) for r in range(4)]

    def test_a_replicate_is_thirty_eggs_with_the_diurnal_outage(self, tmp_path: Path) -> None:
        """Oracle: the diurnal mask takes ten eggs offline 01:00-05:00 UTC, among other nights."""
        report = emit_replicate(tmp_path, GRID, 0)
        frame = pq.read_table(report.years[0].parquet_path).to_pandas()
        assert frame["egg_id"].nunique() == N_EGGS
        at_3 = frame[frame["timestamp"] == pd.Timestamp("2001-06-01 03:00", tz="UTC")]
        at_12 = frame[frame["timestamp"] == pd.Timestamp("2001-06-01 12:00", tz="UTC")]
        assert (len(at_3), len(at_12)) == (N_EGGS - 10, N_EGGS)

    def test_two_replicates_differ_and_one_repeats(self, tmp_path: Path) -> None:
        def values(out: Path, replicate: int) -> np.ndarray:
            report = emit_replicate(out, GRID, replicate)
            return np.asarray(pq.read_table(report.years[0].parquet_path).column("trial_sum"))

        a, b, again = (
            values(tmp_path / "a", 0),
            values(tmp_path / "b", 1),
            values(tmp_path / "c", 0),
        )
        assert not np.array_equal(a, b)
        np.testing.assert_array_equal(a, again)

    def test_overlapping_plant_groups_are_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            emit_replicate(
                tmp_path, GRID, 0, overlays=plant_overlays(GRID, [([5], 0.1), ([7], 0.1)])
            )


class TestPlantedScores:
    def test_only_scored_planted_windows_are_read(self) -> None:
        """Oracle: the field's own normal scores at the planted positions it scored."""
        starts = GRID.start + pd.to_timedelta(np.arange(0, 576) * 300, unit="s")
        scores = pd.DataFrame({"window_start": starts, "score": np.arange(576, dtype=float)})
        scores = scores.drop(index=[10, 11]).reset_index(drop=True)  # holdout windows
        field_ = build_aggregate_score_field(scores, start_date=GRID.start, end_date=GRID.end)
        got = planted_scores(field_, [9, 10, 11, 12])
        np.testing.assert_array_equal(got, field_.normal_scores[[9, 12]])
        assert got.size == 2 and np.isfinite(got).all()
