"""Tests for ``gcpsig.controls.phase4_scan_run`` — §6.8.5's real-scan replicates, in chunks.

Oracles: the whole production scan over the same archive and fit (the chunks must concatenate to it
exactly, and form the same field); hand-computed second ranges for window positions; and the
production chunk count on the main set.

A bare "lens N" below names the ``scripts/`` round; this round's name the ``controls/`` round.
"""

from __future__ import annotations

import json
import pickle
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition._gcp_format import SECONDS_PER_DAY
from gcpsig.anomaly.enrichment import EventWindow, build_aggregate_score_field
from gcpsig.anomaly.scan import HoldoutFit, ScanResult, run_scan
from gcpsig.config import RNG_SEED
from gcpsig.controls import phase4_scan_run as scan_run
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import (
    check_scan_emissions,
    recall_overlays,
    recall_plant_record,
    recall_rho,
)
from gcpsig.controls.phase4_fields import ControlGrid, diurnal_offline_mask
from gcpsig.controls.phase4_scan_run import (
    EMIT_RECORD,
    FIDELITY_REPLICATE_IDS,
    FIT_RECORD,
    N_EGGS,
    RECALL_REPLICATE,
    ScanChunk,
    block_record_name,
    chunk_path,
    chunk_record_path,
    emit_replicate,
    fidelity_and_diurnality,
    fit_replicate,
    load_chunk,
    load_fit,
    load_replicate_field,
    plant_overlays,
    planted_runs,
    planted_scores,
    recall_from_field,
    recorded_chunks,
    replicate_dir,
    replicate_field,
    replicate_seed,
    save_chunk,
    save_fit,
    scan_and_save_chunks,
    scan_blocks,
    scan_chunk,
    scan_chunks,
    scan_commits,
    scan_part_commit,
    window_seconds_mask,
    write_exclusive,
)
from gcpsig.controls.runners._verdict import code_commit
from gcpsig.controls.runners.phase4_enrichment_control import (
    diurnality_from_field,
    recall_placements,
    scan_fidelity,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    PseudoArchiveEmitter,
    SecondOverlay,
    SharedCoinInterEggGenerator,
)

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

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
    results = [scan_chunk(archive, fit, SCAN_GRID, c) for c in chunks]
    return {c.index: r.scores for c, r in zip(chunks, results, strict=True)}


def _counting(scanned: list[int], chunked: dict[int, pd.DataFrame]) -> Any:
    """A stand-in for one chunk's scan: its recorded scores, noting which chunk was scanned."""

    def scan(chunk: ScanChunk) -> ScanResult:
        scanned.append(chunk.index)
        return ScanResult(scores=chunked[chunk.index], n_skipped_windows=0, n_partial_windows=0)

    return scan


def _save_as_scanned(
    scan_dir: Path, replicate: int, grid: ControlGrid, whole: pd.DataFrame, *, chunk_days: int
) -> None:
    """Save ``grid``'s chunks with their records as the scan does (:func:`scan_and_save_chunks`).

    The scan is substituted: each chunk's scores are ``whole``'s windows starting in it, which is
    what scanning that chunk of ``whole``'s archive gives. The records are the scan's own, so each
    names the span it was scanned on, ``grid`` and the chunk.
    """

    def scan(chunk: ScanChunk) -> ScanResult:
        starts = whole["window_start"]
        part = whole[(starts >= chunk.start) & (starts < chunk.end)].reset_index(drop=True)
        return ScanResult(scores=part, n_skipped_windows=0, n_partial_windows=0)

    chunks = scan_chunks(grid, chunk_days=chunk_days)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(scan_run, "_scan_one", scan)
        scan_and_save_chunks(Path("/abs/a"), None, grid, chunks, scan_dir, replicate, workers=1)  # type: ignore[arg-type]


class TestChunkedScan:
    def test_chunks_concatenate_to_the_whole_scan_through_disk(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Oracle: the whole scan. Both chunks go through the fork pool production's 12-core
        blocks take, each saved by its worker and read back, as the array does.

        The ``controls/`` round, chunk 2, lens 2, C3: lens 1's K6 moved this test off the deleted
        ``scan_chunks_parallel`` onto a serial chunk scan, and no test then reached the pool: every
        other ``workers=2`` call here has one chunk left, which takes the serial branch.
        """
        archive, fit, whole = scanned
        boundary = SCAN_GRID.start + timedelta(days=SCAN_CHUNK_DAYS)
        edges = {boundary - timedelta(seconds=300), boundary}
        assert edges <= set(whole["window_start"]), "the boundary windows must be scored"
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        assert [c.index for c in chunks] == [0, 1]
        skipped = scan_and_save_chunks(archive, fit, SCAN_GRID, chunks, tmp_path, 0, workers=2)
        assert set(skipped) == {0, 1}
        frames = {c.index: load_chunk(chunk_path(tmp_path, 0, c)) for c in chunks}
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
        """Oracle: the whole scan. The serial chunk scan the tests below read reproduces it."""
        pd.testing.assert_frame_equal(
            pd.concat([chunked[0], chunked[1]], ignore_index=True), scanned[2], check_exact=True
        )

    def test_only_the_plan_refuses_a_middle_gap_or_an_empty_extra(
        self, chunked: dict[int, pd.DataFrame]
    ) -> None:
        """Oracle: the planned chunks. On a two-chunk span a missing chunk empties an end day and an
        extra with scores repeats a window, so a later check refused every case in the test below
        with the same type (the end-day check until review round 13, I1, removed it). Here the ends
        are scored and no window repeats (the ``controls/`` round, chunk 2, lens 7, V1)."""
        first, second = chunked[0], chunked[1]
        cut = SCAN_GRID.start + timedelta(days=1)
        day0 = first[first["window_start"] < cut].reset_index(drop=True)
        day1 = first[first["window_start"] >= cut].reset_index(drop=True)
        replicate_field({0: day0, 1: day1, 2: second}, SCAN_GRID, chunk_days=1)
        with pytest.raises(ValueError):
            replicate_field({0: day0, 2: second}, SCAN_GRID, chunk_days=1)
        with pytest.raises(ValueError):
            replicate_field(
                {0: first, 1: second, 2: second.iloc[:0]}, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS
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

    def test_chunks_scanned_on_a_shorter_span_are_refused(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """A scan on a span a day shorter keeps the chunk indices and was accepted (review, S6); so
        was one starting a day later (the ``controls/`` round, chunk 2, lens 3, I5). Each chunk's
        record names the span it was scanned on, which the field's loader, the one every composer
        reads through, holds to the plan's (review round 13, I1).

        Oracle: the plans by hand. In chunks of two days, four days from 1 June or from 31 May and
        the scanned archive's three days from 1 June are each chunks 0 and 1, so only the span
        tells the scans apart: the archive has no file for 31 May or 4 June, and the chunks' scores
        are the same either way. Mirror: the same scores scanned on the plan's own span are a field.
        """
        whole = scanned[2]
        later_end = ControlGrid(SCAN_GRID.start, SCAN_GRID.n_days + 1)
        earlier_start = ControlGrid(SCAN_GRID.start - timedelta(days=1), SCAN_GRID.n_days + 1)
        for plan in (later_end, earlier_start):
            assert len(scan_chunks(plan, chunk_days=SCAN_CHUNK_DAYS)) == 2
        _save_as_scanned(tmp_path, 0, SCAN_GRID, whole, chunk_days=SCAN_CHUNK_DAYS)
        for plan in (later_end, earlier_start):
            with pytest.raises(ValueError):
                load_replicate_field(tmp_path, 0, plan, chunk_days=SCAN_CHUNK_DAYS)
        _save_as_scanned(tmp_path, 1, later_end, whole, chunk_days=SCAN_CHUNK_DAYS)
        field_ = load_replicate_field(tmp_path, 1, later_end, chunk_days=SCAN_CHUNK_DAYS)
        assert field_.n_windows_scored == len(whole)

    def test_a_span_whose_end_days_hold_no_scored_window_is_a_field(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Review round 13, I1: the main set ends inside the archive's permanent gap of 2015-12-14
        to 31, so its last day holds no scored window, and the field's loader refused it as a
        shorter scan. Here the plan is five days from 31 May, the scanned archive's three and a day
        with no file either side.

        Oracle: the whole scan's field over the plan's span, which holds the same scores."""
        whole = scanned[2]
        plan = ControlGrid(SCAN_GRID.start - timedelta(days=1), SCAN_GRID.n_days + 2)
        _save_as_scanned(tmp_path, 0, plan, whole, chunk_days=SCAN_CHUNK_DAYS)
        field_ = load_replicate_field(tmp_path, 0, plan, chunk_days=SCAN_CHUNK_DAYS)
        by_day = field_.present.reshape(plan.n_days, -1).any(axis=1)
        np.testing.assert_array_equal(by_day, [False, True, True, True, False])
        expected = build_aggregate_score_field(whole, start_date=plan.start, end_date=plan.end)
        np.testing.assert_array_equal(field_.normal_scores, expected.normal_scores)
        np.testing.assert_array_equal(field_.present, expected.present)

    def test_the_main_set_whose_last_scored_window_is_13_december_2015_is_a_field(
        self, tmp_path: Path
    ) -> None:
        """Review round 13, I1, on the production plan: the main set's 64 chunks of 92 days, the
        last 14 November 2015 to 1 January 2016, and the archive as served, whose last scored window
        can start no later than 2015-12-13 23:45 (``docs/phase1_diagnostics.md`` 2026-11-07: no
        file from 14 to 31 December). The lens's probe. Mirror: chunks scanned on the main set a
        day short, still 64 chunks, are refused.

        Oracle: §4.3's span and the chunk arithmetic by hand (5,844 days in chunks of 92 is 63 full
        chunks and one of 48 days; so is 5,843)."""
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_844)
        whole = pd.DataFrame(
            {
                "window_start": pd.to_datetime(
                    ["2000-01-01 00:00", "2000-01-01 00:05", "2015-12-13 23:45"], utc=True
                ),
                "score": [1.0, 2.0, 3.0],
            }
        )
        chunks = scan_chunks(grid)
        assert len(chunks) == 64
        assert (chunks[-1].start, chunks[-1].end) == (
            datetime(2015, 11, 14, tzinfo=UTC),
            datetime(2016, 1, 1, tzinfo=UTC),
        )
        _save_as_scanned(tmp_path, 0, grid, whole, chunk_days=scan_run.SCAN_CHUNK_DAYS)
        field_ = load_replicate_field(tmp_path, 0, grid)
        by_day = np.flatnonzero(field_.present.reshape(grid.n_days, -1).any(axis=1))
        assert field_.n_windows_scored == 3
        # 1 January 2000 and 13 December 2015, the last before the archive's gap of 14 to 31 December.
        assert by_day.tolist() == [0, grid.n_days - 19]
        short = ControlGrid(grid.start, grid.n_days - 1)
        assert len(scan_chunks(short)) == 64
        _save_as_scanned(tmp_path, 1, short, whole, chunk_days=scan_run.SCAN_CHUNK_DAYS)
        with pytest.raises(ValueError):
            load_replicate_field(tmp_path, 1, grid)

    def test_a_replicate_s_field_is_read_back_from_its_chunk_files(
        self,
        scanned: tuple[Path, HoldoutFit, pd.DataFrame],
        tmp_path: Path,
    ) -> None:
        """Oracle: the whole scan's field. A chunk's record beside its scores is not read as scores."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        _save_as_scanned(tmp_path, 3, SCAN_GRID, scanned[2], chunk_days=SCAN_CHUNK_DAYS)
        assert (chunk_path(tmp_path, 3, chunks[0]).parent / "chunk_000.json").exists()
        field_ = load_replicate_field(tmp_path, 3, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        whole = scanned[2]
        expected = build_aggregate_score_field(
            whole, start_date=SCAN_GRID.start, end_date=SCAN_GRID.end
        )
        np.testing.assert_array_equal(field_.normal_scores, expected.normal_scores)
        chunk_path(tmp_path, 3, chunks[1]).unlink()
        with pytest.raises(ValueError):
            load_replicate_field(tmp_path, 3, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    def test_saving_as_chunks_finish_resumes_where_a_run_stopped(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Oracle: the whole scan's field; a chunk already saved is not scanned again."""
        archive, fit, whole = scanned
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        first = scan_and_save_chunks(archive, fit, SCAN_GRID, chunks[:1], tmp_path, 0, workers=2)
        before = chunk_path(tmp_path, 0, chunks[0]).stat().st_mtime_ns
        rest = scan_and_save_chunks(archive, fit, SCAN_GRID, chunks, tmp_path, 0, workers=2)
        assert set(first) == {0} and set(rest) == {1}
        assert chunk_path(tmp_path, 0, chunks[0]).stat().st_mtime_ns == before
        field_ = load_replicate_field(tmp_path, 0, SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        expected = build_aggregate_score_field(
            whole, start_date=SCAN_GRID.start, end_date=SCAN_GRID.end
        )
        np.testing.assert_array_equal(field_.normal_scores, expected.normal_scores)

    def _composable(self, scan_dir: Path, commit: str) -> None:
        rep = replicate_dir(scan_dir, 0)
        _write(rep / EMIT_RECORD, {"plant": None, "provenance": {"git_head": commit}})
        _write(rep / FIT_RECORD, {"archive": "/abs/a", "provenance": {"git_head": commit}})

    def test_a_record_whose_scores_are_gone_is_replaced_by_the_rescan(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: the commit that computed each chunk (the ``controls/`` round, chunk 2, lens 3,
        I1). The rescan's scores landed, its record was refused, and the next run read the chunk
        as done, composing the new scores as the old commit's."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        archive, scan_dir = Path("/abs/a"), tmp_path / "s"
        scanned: list[int] = []
        monkeypatch.setattr(scan_run, "_scan_one", _counting(scanned, chunked))
        run = {"grid": SCAN_GRID, "chunks": chunks, "scan_dir": scan_dir, "replicate": 0}
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="aaaaaaa")  # type: ignore[arg-type]
        self._composable(scan_dir, "aaaaaaa")
        assert scan_part_commit(scan_dir, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == "aaaaaaa"
        chunk_path(scan_dir, 0, chunks[0]).unlink()
        scanned.clear()
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [0]
        doc = json.loads(chunk_record_path(scan_dir, 0, chunks[0]).read_text())
        assert doc["provenance"]["git_head"] == "bbbbbbb"
        with pytest.raises(ValueError):  # one part, two commits
            scan_part_commit(scan_dir, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    def test_a_chunk_a_finished_block_claims_is_not_rescanned(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: which commit computed the scores (the ``controls/`` round, chunk 2, lens 8, L1).

        A block's claim cannot be removed. A rescan interrupted between its scores and its record
        left the new scores beside the old claim, read as done and composed as the old commit's.
        Moving the block record aside allows the rescan, and composition sees two commits.
        """
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        archive, scan_dir = Path("/abs/a"), tmp_path / "s"
        scanned: list[int] = []
        monkeypatch.setattr(scan_run, "_scan_one", _counting(scanned, chunked))
        run = {"grid": SCAN_GRID, "chunks": chunks, "scan_dir": scan_dir, "replicate": 0}
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="aaaaaaa")  # type: ignore[arg-type]
        self._composable(scan_dir, "aaaaaaa")
        block = replicate_dir(scan_dir, 0) / block_record_name(0, "20260101T000000")
        doc = {"chunks_scanned": [c.index for c in chunks], "provenance": {"git_head": "aaaaaaa"}}
        block.write_text(json.dumps(doc))
        scanned.clear()
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [], "a chunk with its scores and its records is done"
        chunk_path(scan_dir, 0, chunks[1]).unlink()
        with pytest.raises(ValueError):
            scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [] and chunk_record_path(scan_dir, 0, chunks[1]).exists()
        block.rename(block.with_suffix(".aside"))
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [1]
        with pytest.raises(ValueError):  # one part, two commits
            scan_part_commit(scan_dir, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    def test_a_recorded_tree_s_claim_alone_makes_a_chunk_done(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: the recorded scans, whose chunks have scores and a block's claim and no record of
        their own. A resubmitted block scans nothing, and one chunk's lost scores are refused. Moving
        the block record aside then rescans the block's good chunks too, as the refusal says
        (the ``controls/`` round, chunk 2, lens 8 pass B, L2)."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        archive, scan_dir = Path("/abs/a"), tmp_path / "s"
        rep = replicate_dir(scan_dir, 0)
        rep.mkdir(parents=True)
        for chunk in chunks:
            result = ScanResult(
                scores=chunked[chunk.index], n_skipped_windows=0, n_partial_windows=0
            )
            save_chunk(result, chunk_path(scan_dir, 0, chunk))
        block = rep / block_record_name(0, "20261002T013358")
        doc = {"chunks_scanned": [c.index for c in chunks], "provenance": {"git_head": "aaaaaaa"}}
        block.write_text(json.dumps(doc))
        assert not list(rep.glob("chunk_*.json"))
        scanned: list[int] = []
        monkeypatch.setattr(scan_run, "_scan_one", _counting(scanned, chunked))
        run = {"grid": SCAN_GRID, "chunks": chunks, "scan_dir": scan_dir, "replicate": 0}
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [] and not list(rep.glob("chunk_*.json"))
        chunk_path(scan_dir, 0, chunks[1]).unlink()
        with pytest.raises(ValueError):
            scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == []
        block.rename(block.with_suffix(".aside"))
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert scanned == [0, 1]

    @pytest.mark.parametrize(
        ("block_head", "why"),
        [("aaaaaaa", "the driver's own tree"), ("ccccccc", "the chunk's record outranks a claim")],
    )
    def test_today_s_driver_tree_composes(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        block_head: str,
        why: str,
    ) -> None:
        """Oracle: what ``scripts/study1_phase4_scan_run.py`` writes today, a record for each chunk
        and a block record claiming it. Every other fixture had one or the other, so a refusal of
        the pair would first have shown at the lock-in composition, after the scans (the
        ``controls/`` round, chunk 2, lens 8 pass B, L3)."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        skipped = scan_and_save_chunks(
            Path("/abs/a"),
            None,  # type: ignore[arg-type]
            SCAN_GRID,
            chunks,
            tmp_path,
            0,
            workers=1,
            git_head="aaaaaaa",
        )
        self._composable(tmp_path, "aaaaaaa")
        block = replicate_dir(tmp_path, 0) / block_record_name(0, "20261105T000000")
        block.write_text(
            json.dumps({"chunks_scanned": sorted(skipped), "provenance": {"git_head": block_head}})
        )
        assert (
            scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == "aaaaaaa"
        ), why

    def test_a_record_that_cannot_be_written_leaves_no_scores(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: a record names the scores beside it (the ``controls/`` round, chunk 2, lens 8,
        L1). Only ``FileExistsError`` removed them, so a full disk left scores that another job's
        record could later land beside."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        scan_dir = tmp_path / "s"
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        real = scan_run.write_exclusive

        def no_room_for_a_record(path: Path, data: bytes) -> None:
            if path.suffix == ".json":
                raise OSError(122, "Disk quota exceeded")
            real(path, data)

        monkeypatch.setattr(scan_run, "write_exclusive", no_room_for_a_record)
        with pytest.raises(OSError):
            scan_and_save_chunks(
                Path("/abs/a"),
                None,  # type: ignore[arg-type]
                SCAN_GRID,
                chunks,
                scan_dir,
                0,
                workers=1,
                git_head="bbbbbbb",
            )
        assert not chunk_path(scan_dir, 0, chunks[0]).exists()

    def test_a_record_landing_during_a_scan_leaves_no_scores_beside_it(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: which job's work each file is (the ``controls/`` round, chunk 2, lens 3, I1).

        Job 2 takes job 1's scores for a kill's leftovers and removes them; job 1's record lands
        during job 2's scan. Job 2's scores do not stay under job 1's record, and the next run
        replaces both.
        """
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        archive, scan_dir = Path("/abs/a"), tmp_path / "s"
        replicate_dir(scan_dir, 0).mkdir(parents=True)
        record = chunk_record_path(scan_dir, 0, chunks[0])

        def beaten_by_job_1(chunk: ScanChunk) -> ScanResult:
            doc = {"chunk": chunk.index, "provenance": {"git_head": "aaaaaaa", "archive": "/abs/a"}}
            record.write_text(json.dumps(doc))
            return ScanResult(scores=chunked[chunk.index], n_skipped_windows=0, n_partial_windows=0)

        run = {"grid": SCAN_GRID, "chunks": chunks, "scan_dir": scan_dir, "replicate": 0}
        monkeypatch.setattr(scan_run, "_scan_one", beaten_by_job_1)
        with pytest.raises(FileExistsError):
            scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        assert not chunk_path(scan_dir, 0, chunks[0]).exists()
        assert json.loads(record.read_text())["provenance"]["git_head"] == "aaaaaaa"
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        scan_and_save_chunks(archive, None, **run, workers=1, git_head="bbbbbbb")  # type: ignore[arg-type]
        self._composable(scan_dir, "bbbbbbb")
        assert scan_part_commit(scan_dir, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == "bbbbbbb"

    def test_a_chunk_records_its_archive_as_a_real_path(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Oracle: the directory the job stood in (the ``controls/`` round, chunk 2, lens 3, I2)."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        monkeypatch.chdir(tmp_path)
        scan_and_save_chunks(Path("arch"), None, SCAN_GRID, chunks, tmp_path / "s", 0, workers=1)  # type: ignore[arg-type]
        doc = json.loads(chunk_record_path(tmp_path / "s", 0, chunks[0]).read_text())
        assert doc["provenance"]["archive"] == str((tmp_path / "arch").resolve())

    @pytest.mark.parametrize("relative_in", ["fit", "chunks", "both"])
    def test_a_relative_recorded_archive_is_refused(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        relative_in: str,
    ) -> None:
        """Oracle: a relative path names no one place (the ``controls/`` round, chunk 2, lens 3,
        I2). Every case here resolves to the one archive, so only the refusal stops it: one
        spelling written at two directories composed as one archive, and a relative path beside
        an absolute one composed only where the composer stood at the job's directory.
        """
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        head = "aaaaaaa"
        real = str((tmp_path / "arch").resolve())
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        scan_and_save_chunks(
            Path(real),
            None,  # type: ignore[arg-type]
            SCAN_GRID,
            chunks,
            tmp_path,
            0,
            workers=1,
            git_head=head,
        )
        self._composable(tmp_path, head)
        rep = replicate_dir(tmp_path, 0)
        _write(rep / FIT_RECORD, {"archive": real, "provenance": {"git_head": head}})
        assert scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == head
        if relative_in != "chunks":
            _write(rep / FIT_RECORD, {"archive": "arch", "provenance": {"git_head": head}})
        if relative_in != "fit":
            path = chunk_record_path(tmp_path, 0, chunks[1])
            doc = json.loads(path.read_text())
            doc["provenance"]["archive"] = "arch"
            path.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    def test_each_chunk_records_its_commit_and_archive(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Lens 4, S3: the record a chunk writes as it finishes, which composition reads."""
        archive, fit, _ = scanned
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        # Read before the scan, as the call resolves it: a commit landing during the minutes-long
        # scan failed this once (the controls/ round, chunk 2, lens 2).
        head = code_commit()
        scan_and_save_chunks(archive, fit, SCAN_GRID, chunks, tmp_path, 0, workers=1)
        for c in chunks:
            doc = json.loads(chunk_record_path(tmp_path, 0, c).read_text())
            assert doc["chunk"] == c.index
            assert doc["provenance"] == {"git_head": head, "archive": str(archive)}
        assert recorded_chunks(tmp_path, 0) == {c.index for c in chunks}

    def test_a_built_copy_s_chunk_records_name_no_commit(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Lens 7, V2: the oracle above is the code under test, which equals the bare resolver in a
        checkout. Oracle here: a copy of the package in a real repository's ignored ``.venv/``,
        whose chunk records must name no commit (R1)."""
        import shutil
        import subprocess

        from gcpsig.controls.runners import _verdict
        from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE

        repo = tmp_path / "repo"
        (repo / "src" / "pkg").mkdir(parents=True)
        (repo / "src" / "pkg" / "mod.py").write_text("x = 1\n")
        (repo / ".gitignore").write_text(".venv/\n")
        git = shutil.which("git")
        assert git is not None
        ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
        for args in (["init", "-q"], ["add", "-A"], [*ident, "commit", "-q", "-m", "t"]):
            subprocess.run([git, *args], cwd=repo, capture_output=True, check=True)
        copy = repo / ".venv" / "lib" / "pkg"
        copy.mkdir(parents=True)
        monkeypatch.setattr(_verdict, "_CODE_ROOT", copy)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        scan_and_save_chunks(tmp_path / "a", None, SCAN_GRID, chunks, tmp_path / "s", 0, workers=1)  # type: ignore[arg-type]
        for c in chunks:
            doc = json.loads(chunk_record_path(tmp_path / "s", 0, c).read_text())
            assert doc["provenance"]["git_head"] == GIT_COMMIT_UNAVAILABLE

    def test_a_killed_block_resumes_and_composes(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Lens 4, S3: chunk 0 finished, the job was killed in chunk 1 and wrote no block record;
        the resubmission scans chunk 1 only, and the replicate composes."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        scanned: list[int] = []
        head = "a" * 40
        monkeypatch.setattr(scan_run, "code_commit", lambda: head)

        def killed_in_chunk_1(chunk: ScanChunk) -> ScanResult:
            if chunk.index == 1:
                raise KeyboardInterrupt
            scanned.append(chunk.index)
            return ScanResult(scores=chunked[chunk.index], n_skipped_windows=0, n_partial_windows=0)

        archive = tmp_path / "root" / "rep00" / "archive"
        monkeypatch.setattr(scan_run, "_scan_one", killed_in_chunk_1)
        with pytest.raises(KeyboardInterrupt):
            scan_and_save_chunks(archive, None, SCAN_GRID, chunks, tmp_path, 0, workers=1)  # type: ignore[arg-type]
        monkeypatch.setattr(scan_run, "_scan_one", _counting(scanned, chunked))
        rest = scan_and_save_chunks(archive, None, SCAN_GRID, chunks, tmp_path, 0, workers=1)  # type: ignore[arg-type]
        assert scanned == [0, 1] and set(rest) == {1}
        rep = replicate_dir(tmp_path, 0)
        _write(rep / EMIT_RECORD, {"plant": None, "provenance": {"git_head": head}})
        _write(rep / FIT_RECORD, {"archive": str(archive), "provenance": {"git_head": head}})
        assert scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == head
        _write(
            rep / FIT_RECORD, {"archive": str(tmp_path / "other"), "provenance": {"git_head": head}}
        )
        with pytest.raises(ValueError):  # the fit and the chunks name different archives
            scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)

    @pytest.mark.parametrize("fit_through_link", [True, False])
    def test_one_archive_spelled_through_a_symlink_is_one_archive(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        fit_through_link: bool,
    ) -> None:
        """Lens 5, R4: the fit and the chunks named one archive, one of them through a symlinked
        root. The driver compares resolved paths; the composition compared strings. The chunk's
        linked spelling is written by hand: since the ``controls/`` round's chunk 2, lens 3, I2 the
        job resolves it, which had emptied this case, and a record from before that may not be
        (lens 8 pass B, L7)."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        real_root = tmp_path / "hpctmp" / "p4scan"
        (real_root / "rep00").mkdir(parents=True)
        (tmp_path / "link").symlink_to(real_root)
        real = real_root / "rep00" / "archive"
        linked = tmp_path / "link" / "rep00" / "archive"
        fit_archive = linked if fit_through_link else real
        head = "a" * 40
        monkeypatch.setattr(scan_run, "code_commit", lambda: head)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        scan_and_save_chunks(real, None, SCAN_GRID, chunks, tmp_path, 0, workers=1)  # type: ignore[arg-type]
        rep = replicate_dir(tmp_path, 0)
        _write(rep / EMIT_RECORD, {"plant": None, "provenance": {"git_head": head}})
        _write(rep / FIT_RECORD, {"archive": str(fit_archive), "provenance": {"git_head": head}})
        if not fit_through_link:
            record = chunk_record_path(tmp_path, 0, chunks[0])
            doc = json.loads(record.read_text())
            doc["provenance"]["archive"] = str(linked)
            _write(record, doc)
        assert scan_part_commit(tmp_path, (0,), SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS) == head

    def test_the_chunk_records_name_the_commit_the_caller_started_at(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Chunk 3, lens 8, L3: the records named the commit current when the scan began, after the task's
        start, so a commit landing between the two labelled chunks the old code computed. The
        resolver is made to name another commit, so a record taking it is told apart."""
        monkeypatch.setattr(scan_run, "code_commit", lambda: "b" * 40)
        monkeypatch.setattr(scan_run, "_scan_one", _counting([], chunked))
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        scan_and_save_chunks(
            tmp_path / "a",
            None,  # type: ignore[arg-type]
            SCAN_GRID,
            chunks,
            tmp_path / "s",
            0,
            workers=1,
            git_head="a" * 40,
        )
        heads = {
            json.loads(chunk_record_path(tmp_path / "s", 0, c).read_text())["provenance"][
                "git_head"
            ]
            for c in chunks
        }
        assert heads == {"a" * 40}

    def test_scores_without_a_record_are_scanned_again(
        self,
        chunked: dict[int, pd.DataFrame],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A kill between a chunk's scores and its record leaves scores no record vouches for."""
        chunks = scan_chunks(SCAN_GRID, chunk_days=SCAN_CHUNK_DAYS)
        scanned: list[int] = []
        monkeypatch.setattr(scan_run, "_scan_one", _counting(scanned, chunked))
        replicate_dir(tmp_path, 0).mkdir(parents=True)
        save_chunk(
            ScanResult(scores=chunked[0], n_skipped_windows=0, n_partial_windows=0),
            chunk_path(tmp_path, 0, chunks[0]),
        )
        scan_and_save_chunks(tmp_path / "a", None, SCAN_GRID, chunks, tmp_path, 0, workers=1)  # type: ignore[arg-type]
        assert scanned == [0, 1]
        assert recorded_chunks(tmp_path, 0) == {0, 1}

    def test_a_fit_round_trips_and_is_never_overwritten(
        self, scanned: tuple[Path, HoldoutFit, pd.DataFrame], tmp_path: Path
    ) -> None:
        """Oracle: a chunk scored with the reloaded fit equals one scored with the original."""
        archive, fit, _ = scanned
        save_fit(fit, tmp_path / "fit.pkl")
        written = (tmp_path / "fit.pkl").read_bytes()
        other = replace(fit, cache_key="0" * 16)  # another fit's bytes (lens 7, V8)
        with pytest.raises(FileExistsError):
            save_fit(other, tmp_path / "fit.pkl")
        assert (tmp_path / "fit.pkl").read_bytes() == written
        back = load_fit(tmp_path / "fit.pkl")
        assert back.holdout_window_starts == fit.holdout_window_starts
        one_hour = ScanChunk(0, SCAN_GRID.start, SCAN_GRID.start + timedelta(hours=1))
        np.testing.assert_array_equal(
            scan_chunk(archive, back, SCAN_GRID, one_hour).scores["score"],
            scan_chunk(archive, fit, SCAN_GRID, one_hour).scores["score"],
        )
        (tmp_path / "other.pkl").write_bytes(pickle.dumps({"not": "a fit"}))
        with pytest.raises(TypeError):
            load_fit(tmp_path / "other.pkl")

    def test_a_chunk_is_never_overwritten(
        self, chunked: dict[int, pd.DataFrame], tmp_path: Path
    ) -> None:
        save_chunk(
            ScanResult(scores=chunked[0], n_skipped_windows=0, n_partial_windows=0),
            tmp_path / "c.parquet",
        )
        written = (tmp_path / "c.parquet").read_bytes()
        other = ScanResult(
            scores=chunked[1], n_skipped_windows=0, n_partial_windows=0
        )  # other bytes (lens 7, V8)
        with pytest.raises(FileExistsError):
            save_chunk(other, tmp_path / "c.parquet")
        assert (tmp_path / "c.parquet").read_bytes() == written
        assert [p.name for p in tmp_path.iterdir()] == ["c.parquet"]  # no temporary left

    def test_a_writer_that_loses_the_race_refuses(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Chunk 1, lens 8, L3: another writer lands between this one's write and its publish, as a
        resubmitted subjob beside a running one does. It checked, then renamed over the winner."""
        import os

        target = tmp_path / "chunk_000.json"
        real_link = os.link

        def other_writer_first(src: Any, dst: Any) -> None:
            Path(dst).write_bytes(b"theirs")
            real_link(src, dst)

        monkeypatch.setattr(os, "link", other_writer_first)
        with pytest.raises(FileExistsError):
            write_exclusive(target, b"mine")
        assert target.read_bytes() == b"theirs"
        assert [p.name for p in tmp_path.iterdir()] == ["chunk_000.json"]


class TestChunkTable:
    def test_the_main_set_splits_into_sixty_chunks(self) -> None:
        """Oracle: 5,479 days in 92-day chunks is 59 whole chunks and one of 51 days."""
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479)
        chunks = scan_chunks(grid)
        assert len(chunks) == 60
        assert (chunks[-1].end - chunks[-1].start) == timedelta(days=51)
        assert chunks[0].start == grid.start and chunks[-1].end == grid.end
        assert all(a.end == b.start for a, b in pairwise(chunks))

    def test_the_scan_array_covers_each_fidelity_replicate_s_chunks_once(self) -> None:
        """Oracle: 60 chunks in blocks of 12 is five blocks a replicate, fifteen for three."""
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479)
        blocks = scan_blocks(grid, FIDELITY_REPLICATE_IDS)
        assert len(blocks) == 15 and FIDELITY_REPLICATE_IDS == (0, 1, 2) and RECALL_REPLICATE == 3
        for r in FIDELITY_REPLICATE_IDS:
            covered = [c.index for b in blocks if b.replicate == r for c in b.chunks]
            assert covered == list(range(60))
        for per_block in (0, -1):  # at -1 ``range`` would give an empty table, silently
            with pytest.raises(ValueError):
                scan_blocks(grid, (0,), per_block=per_block)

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
        a, b = plant_overlays(GRID, [([5], 0.1), ([400], 0.2)], plant=SharedCoinInterEggGenerator)
        assert a.generator == SharedCoinInterEggGenerator(rho=0.1)
        assert b.generator == SharedCoinInterEggGenerator(rho=0.2)
        assert set(a.seconds) == {date(2001, 6, 1)} and set(b.seconds) == {date(2001, 6, 2)}


class TestReplicates:
    def test_seeds_differ_by_replicate_and_repeat(self) -> None:
        seeds = [replicate_seed(r) for r in range(4)]
        assert len(set(seeds)) == 4 and seeds == [replicate_seed(r) for r in range(4)]

    def test_a_replicate_is_drawn_on_stream_70(self, tmp_path: Path) -> None:
        """Oracle: stream 70 as a literal, the number the verdict echoes, on the seed and on the
        draw. The emission check compares ``replicate_seed`` with itself, so it passed with the
        archives on stream 71, or with the driver recording another replicate's seed than the
        draw's (the ``controls/`` round, chunk 2, lens 7, V3).
        """

        def on_70(replicate: int) -> int:
            state = np.random.SeedSequence([RNG_SEED, 70, replicate]).generate_state(1, np.uint64)
            return int(state[0])

        assert [replicate_seed(r) for r in range(4)] == [on_70(r) for r in range(4)]
        got = emit_replicate(tmp_path / "got", GRID, 1)
        expected = PseudoArchiveEmitter(
            out_dir=tmp_path / "expected",
            egg_ids=tuple(range(1, N_EGGS + 1)),
            offline=diurnal_offline_mask(N_EGGS),
        ).emit(date(2001, 6, 1), date(2001, 6, 2), BinomialNullGenerator(), seed=on_70(1))
        np.testing.assert_array_equal(
            pq.read_table(got.years[0].parquet_path).column("trial_sum").to_numpy(),
            pq.read_table(expected.years[0].parquet_path).column("trial_sum").to_numpy(),
        )

    def test_a_replicate_is_thirty_eggs_with_the_diurnal_outage(self, tmp_path: Path) -> None:
        """Oracle: the diurnal mask takes ten eggs offline 01:00-05:00 UTC, among other nights."""
        report = emit_replicate(tmp_path, GRID, 0)
        frame = pq.read_table(report.years[0].parquet_path).to_pandas()
        assert frame["egg_id"].nunique() == N_EGGS
        at_3 = frame[frame["timestamp"] == pd.Timestamp("2001-06-01 03:00", tz="UTC")]
        at_12 = frame[frame["timestamp"] == pd.Timestamp("2001-06-01 12:00", tz="UTC")]
        assert (len(at_3), len(at_12)) == (N_EGGS - 10, N_EGGS)
        assert report.days_processed == GRID.n_days, "the grid's days, its last included"
        assert frame["timestamp"].max() == pd.Timestamp("2001-06-02 23:59:59", tz="UTC")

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
                tmp_path,
                GRID,
                0,
                overlays=plant_overlays(
                    GRID, [([5], 0.1), ([7], 0.1)], plant=SharedCoinInterEggGenerator
                ),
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

    @pytest.mark.parametrize("position", [-1, 576])
    def test_a_position_off_the_grid_is_refused(self, position: int) -> None:
        """Oracle: ``window_seconds_mask``'s refusal. A negative position read the span's end
        (the ``controls/`` round, chunk 2, lens 3, I7)."""
        starts = GRID.start + pd.to_timedelta(np.arange(0, 576) * 300, unit="s")
        scores = pd.DataFrame({"window_start": starts, "score": np.arange(576, dtype=float)})
        field_ = build_aggregate_score_field(scores, start_date=GRID.start, end_date=GRID.end)
        with pytest.raises(ValueError):
            planted_scores(field_, [position])


class TestFidelityRead:
    def test_fidelity_and_diurnality_read_the_three_null_replicates(self, tmp_path: Path) -> None:
        """Oracle: the control's own readers on the fields, called directly.

        Synthetic chunk scores on a 12-day grid: Box-Pierce over day lags 1-7 needs eight days,
        which no scan fixture affordable here has. Replicates 0 and 2 carry the same scores and 1
        different ones, so a reader that took one replicate thrice would be seen.
        """
        grid = ControlGrid(datetime(2001, 6, 1, tzinfo=UTC), 12)
        starts = grid.window_starts()[: grid.n_windows - 2]
        keep = np.ones(starts.size, dtype=bool)
        keep[::10] = False  # holdout-like gaps
        scores = {
            0: np.random.default_rng(1).standard_normal(starts.size),
            1: np.random.default_rng(2).standard_normal(starts.size),
        }
        scores[2] = scores[0]
        for r in FIDELITY_REPLICATE_IDS:
            frame = pd.DataFrame({"window_start": starts[keep], "score": scores[r][keep]})
            _save_as_scanned(tmp_path, r, grid, frame, chunk_days=5)
        events = [
            EventWindow(
                i,
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=5)),
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=6)),
            )
            for i in range(1, 4)
        ]
        fidelity, diurnality = fidelity_and_diurnality(tmp_path, grid, events, chunk_days=5)
        fields = [
            load_replicate_field(tmp_path, r, grid, chunk_days=5) for r in FIDELITY_REPLICATE_IDS
        ]
        assert fidelity == scan_fidelity(fields, events)
        assert fidelity.q[0] == fidelity.q[2] != fidelity.q[1]
        assert diurnality == tuple(diurnality_from_field(f) for f in fields)

    def test_a_replicate_scanned_on_a_shorter_span_is_refused(self, tmp_path: Path) -> None:
        """Review round 13, I1: (a-iv) and (c) read their replicates through the field's loader, which
        holds each chunk's recorded span to the plan's. Oracle: the plans by hand, twelve days and
        eleven in chunks of five are three chunks each. Mirror: the test above, every replicate
        scanned on the plan's span."""
        grid = ControlGrid(datetime(2001, 6, 1, tzinfo=UTC), 12)
        short = ControlGrid(grid.start, grid.n_days - 1)
        assert len(scan_chunks(grid, chunk_days=5)) == len(scan_chunks(short, chunk_days=5)) == 3
        starts = short.window_starts()[: short.n_windows - 2]
        frame = pd.DataFrame(
            {"window_start": starts, "score": np.random.default_rng(1).standard_normal(starts.size)}
        )
        for r in FIDELITY_REPLICATE_IDS:
            _save_as_scanned(tmp_path, r, short if r == 2 else grid, frame, chunk_days=5)
        events = [
            EventWindow(
                i,
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=5)),
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=6)),
            )
            for i in range(1, 4)
        ]
        with pytest.raises(ValueError):
            fidelity_and_diurnality(tmp_path, grid, events, chunk_days=5)
        load_replicate_field(tmp_path, 1, grid, chunk_days=5)


class TestRecall:
    """Oracles: planted boosts of known size, a hand-split run layout, and ρ_w at N = 30."""

    grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 30)
    events = tuple(
        EventWindow(
            i,
            pd.Timestamp(datetime(2001, 3, 3 + 3 * i, 5 * (i % 4), tzinfo=UTC)),
            pd.Timestamp(datetime(2001, 3, 3 + 3 * i, 5 * (i % 4) + 2, tzinfo=UTC)),
        )
        for i in range(8)
    )

    def _field(self, boost: dict[str, float]) -> Any:
        from gcpsig.controls.runners.phase4_enrichment_control import recall_placements

        rng = np.random.default_rng(3)
        scores = rng.standard_normal(self.grid.n_windows)
        aligned, independent = recall_placements(self.grid, self.events)
        scores[aligned] += boost.get("aligned", 0.0)
        scores[independent] += boost.get("independent", 0.0)
        starts = self.grid.window_starts()[: self.grid.n_windows - 2]
        frame = pd.DataFrame({"window_start": starts, "score": scores[: starts.size]})
        return build_aggregate_score_field(
            frame, start_date=self.grid.start, end_date=self.grid.end
        )

    def test_the_plant_is_ten_rho_w_at_thirty_eggs(self) -> None:
        """Oracle: rho_w(30, 900 s) = 0.334 / (29 * sqrt(450))."""
        assert recall_rho() == pytest.approx(10 * 0.334 / (29 * 450**0.5), rel=1e-12)

    def test_the_two_plants_never_share_a_second(self) -> None:
        aligned, independent = recall_overlays(self.grid, self.events)
        assert aligned.generator == SharedCoinInterEggGenerator(rho=recall_rho())
        for day in set(aligned.seconds) & set(independent.seconds):
            assert not (aligned.seconds[day] & independent.seconds[day]).any()

    def test_runs_split_where_positions_break_and_holdout_runs_come_back_empty(self) -> None:
        starts = GRID.start + pd.to_timedelta(np.arange(0, 574) * 300, unit="s")
        scores = pd.DataFrame({"window_start": starts, "score": np.arange(574, dtype=float)})
        scores = scores.drop(index=[20, 21]).reset_index(drop=True)
        field_ = build_aggregate_score_field(scores, start_date=GRID.start, end_date=GRID.end)
        runs = planted_runs(field_, [12, 10, 11, 20, 21, 30, 31, 31])
        assert [r.size for r in runs] == [3, 0, 2]
        # Contiguous means adjacent: windows two positions apart are two runs (round 7, V8).
        assert [r.size for r in planted_runs(field_, [10, 12])] == [1, 1]
        assert [r.size for r in planted_runs(field_, [10, 11])] == [2]
        np.testing.assert_array_equal(runs[0], field_.normal_scores[[10, 11, 12]])
        assert planted_runs(field_, []) == []

    def test_equal_boosts_read_equal_and_a_one_sided_boost_does_not(self) -> None:
        equal = recall_from_field(
            self._field({"aligned": 1.0, "independent": 1.0}), self.grid, self.events
        )
        assert equal.equal and equal.aligned > 0.5 and equal.independent > 0.5
        one_sided = recall_from_field(self._field({"aligned": 1.0}), self.grid, self.events)
        assert not one_sided.equal and one_sided.aligned > one_sided.independent
        assert one_sided.n_runs_aligned == one_sided.n_runs_independent == 8


# ------------------------------------------------------------------------- the parts' commits

_FIDELITY_SHA = "67449724a7daf205aec7e4bc21f78e6d0b6cfc0b"
_RECALL_SHA = "95acd4dffab4e3fe7a3c6b8b50ae366809b80d17"
#: The main set, whose 60 chunks the production blocks claim 12 at a time.
MAIN = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479)
_BLOCKS = [list(range(12 * b, 12 * b + 12)) for b in range(5)]


def _write(path: Path, doc: Any) -> None:
    path.write_text(json.dumps(doc))


def _scan_records(
    scan_dir: Path,
    heads: dict[int, list[str | None]],
    claims: dict[int, list[list[int]]] | None = None,
) -> None:
    """Write each replicate's records as the recorded scans have them: emission, fit, one per block.

    Today's driver also writes a record per chunk and names the archive, a tree
    :meth:`TestChunkedScan.test_today_s_driver_tree_composes` builds.

    ``heads[r]`` is ``[emission, fit, block 0, ...]``, and block b claims ``claims[r][b]``, by
    default the production layout (five blocks of twelve chunks). The heads are the 2026-10-16
    verdict's, read on Atlas on 2026-10-21: every record of (a-iv)'s replicates names ``6744972``
    and the recall replicate's ``95acd4d``, the emission records among them; and each replicate's
    60 chunks are claimed once.
    """
    for replicate, (emit_head, fit_head, *block_heads) in heads.items():
        rep = replicate_dir(scan_dir, replicate)
        rep.mkdir(parents=True)
        _write(rep / EMIT_RECORD, {"plant": None, "provenance": {"git_head": emit_head}})
        _write(rep / FIT_RECORD, {"provenance": {"git_head": fit_head}})
        blocks = (claims or {}).get(replicate, _BLOCKS)
        for i, (head, chunks) in enumerate(zip(block_heads, blocks, strict=True)):
            name = block_record_name(5 * replicate + i, "20261002T013358")
            _write(rep / name, {"chunks_scanned": chunks, "provenance": {"git_head": head}})


def _verdict_heads() -> dict[int, list[str | None]]:
    heads: dict[int, list[str | None]] = {r: [_FIDELITY_SHA] * 7 for r in FIDELITY_REPLICATE_IDS}
    heads[RECALL_REPLICATE] = [_RECALL_SHA] * 7
    return heads


class TestScanCommits:
    """The scan parts' commits are read from their records (the ``scripts/`` round, lens 1, K2),
    per chunk (lens 3, I2)."""

    def test_each_part_reads_its_replicates_records(self, tmp_path: Path) -> None:
        _scan_records(tmp_path, _verdict_heads())
        got = scan_commits(tmp_path, ["fidelity", "recall"], grid=MAIN)
        assert got == {"fidelity": _FIDELITY_SHA, "recall": _RECALL_SHA}

    def test_a_typed_commit_must_agree_with_the_records(self, tmp_path: Path) -> None:
        _scan_records(tmp_path, _verdict_heads())
        got = scan_commits(tmp_path, ["recall"], {"recall": "95acd4d"}, grid=MAIN)
        assert got == {"recall": _RECALL_SHA}
        with pytest.raises(ValueError):
            scan_commits(tmp_path, ["recall"], {"recall": "deadbeef"}, grid=MAIN)
        with pytest.raises(ValueError):  # a prefix too short to name a commit
            scan_commits(tmp_path, ["recall"], {"recall": "95a"}, grid=MAIN)
        with pytest.raises(ValueError):  # typed for a part not composed
            scan_commits(tmp_path, ["fidelity"], {"recall": "95acd4d"}, grid=MAIN)

    @pytest.mark.parametrize("head", [None, "", "unknown"])
    def test_a_record_naming_no_commit_is_refused(self, tmp_path: Path, head: str | None) -> None:
        """Every record of the part names the same non-commit, so only this check can refuse it."""
        heads = _verdict_heads()
        for r in FIDELITY_REPLICATE_IDS:
            heads[r] = [head] * len(heads[r])
        _scan_records(tmp_path, heads)
        assert scan_commits(tmp_path, ["recall"], grid=MAIN) == {"recall": _RECALL_SHA}
        with pytest.raises(ValueError):
            scan_commits(tmp_path, ["fidelity"], grid=MAIN)

    @pytest.mark.parametrize("head", [None, "", "unknown"])
    def test_own_chunk_records_naming_no_commit_are_refused(
        self, tmp_path: Path, head: str | None
    ) -> None:
        """Lens 7, V4: chunks with records of their own, every record of the part naming the same
        non-commit, so only the record-head check can refuse it. The emission's is the one that
        fires; the test below reaches the chunk's (the ``controls/`` round, chunk 2, lens 8 pass B,
        L4)."""
        heads = _verdict_heads()
        for r in FIDELITY_REPLICATE_IDS:
            heads[r] = [head, head]  # emission and fit
        _scan_records(tmp_path, heads, {r: [] for r in FIDELITY_REPLICATE_IDS})
        for r in FIDELITY_REPLICATE_IDS:
            for index in range(60):
                doc = {"chunk": index, "provenance": {"git_head": head}}
                _write(replicate_dir(tmp_path, r) / f"chunk_{index:03d}.json", doc)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_block_claim_naming_no_commit_is_a_value_error(self, tmp_path: Path) -> None:
        """Lens 7, V4: one claim with no commit beside committed records. Without its own check
        the null head reached ``sorted`` and raised ``TypeError``."""
        heads = _verdict_heads()
        heads[1][4] = None  # one block of replicate 1
        _scan_records(tmp_path, heads)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    @pytest.mark.parametrize("which", [0, 1, 2])
    def test_a_part_whose_records_name_two_commits_is_refused(
        self, tmp_path: Path, which: int
    ) -> None:
        """The emission, the fit or one block at another commit: each is part of the computation."""
        heads = _verdict_heads()
        heads[2][which] = _RECALL_SHA
        _scan_records(tmp_path, heads)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_replicate_without_its_records_is_refused(self, tmp_path: Path) -> None:
        heads = _verdict_heads()
        heads[RECALL_REPLICATE] = [_RECALL_SHA] * 2  # emission and fit, no block run
        _scan_records(tmp_path, heads, {RECALL_REPLICATE: []})
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, (RECALL_REPLICATE,), MAIN)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, (RECALL_REPLICATE + 1,), MAIN)
        _scan_records(tmp_path / "no_emission", _verdict_heads())
        (replicate_dir(tmp_path / "no_emission", 0) / EMIT_RECORD).unlink()
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path / "no_emission", FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_block_that_scanned_nothing_is_not_counted(self, tmp_path: Path) -> None:
        """Lens 3, I2's first cell: block 0 resubmitted at HEAD after the run had finished."""
        heads = _verdict_heads()
        heads[0].append("5273bd8b9952f3ff9555312814ae9fcfa191a8c4")
        _scan_records(tmp_path, heads, {0: [*_BLOCKS, []]})
        got = scan_commits(tmp_path, ["fidelity"], grid=MAIN)
        assert got == {"fidelity": _FIDELITY_SHA}

    @pytest.mark.parametrize(
        "blocks",
        [
            [*_BLOCKS[:4], list(range(48, 54))],  # a walltime-killed block: 54-59 unclaimed
            [*_BLOCKS, [5]],  # chunk 5 claimed twice
            [*_BLOCKS, [60]],  # a chunk not planned
        ],
    )
    def test_chunks_not_claimed_exactly_once_are_refused(
        self, tmp_path: Path, blocks: list[list[int]]
    ) -> None:
        """Lens 3, I2's second cell: records that do not cover the chunks cannot vouch for them."""
        heads = _verdict_heads()
        heads[0] = [_FIDELITY_SHA] * (2 + len(blocks))
        _scan_records(tmp_path, heads, {0: blocks})
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_chunk_record_s_null_commit_is_a_value_error(self, tmp_path: Path) -> None:
        """Oracle: the stated refusal. With the emission and fit naming a commit, a null head reached
        ``sorted`` and raised ``TypeError``, as the block claim's sibling below did (the
        ``controls/`` round, chunk 2, lens 8 pass B, L4)."""
        heads = _verdict_heads()
        for r in FIDELITY_REPLICATE_IDS:
            heads[r] = heads[r][:2]  # emission and fit
        _scan_records(tmp_path, heads, {r: [] for r in FIDELITY_REPLICATE_IDS})
        for r in FIDELITY_REPLICATE_IDS:
            for index in range(60):
                doc = {"chunk": index, "provenance": {"git_head": None}}
                _write(replicate_dir(tmp_path, r) / f"chunk_{index:03d}.json", doc)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_chunk_s_own_record_stands_with_no_block_claim(self, tmp_path: Path) -> None:
        """Lens 4, S3: replicate 0's chunks carry their own records and no block claims them. *(This
        was named "is read before the block claims", with no claim to read before, until the
        ``controls/`` round, chunk 2, lens 8 pass B, L3.)*"""
        heads = _verdict_heads()
        heads[0] = heads[0][:2]  # emission and fit only
        _scan_records(tmp_path, heads, {0: []})
        for index in range(60):
            doc = {"chunk": index, "provenance": {"git_head": _FIDELITY_SHA}}
            _write(replicate_dir(tmp_path, 0) / f"chunk_{index:03d}.json", doc)
        assert scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN) == _FIDELITY_SHA
        _write(replicate_dir(tmp_path, 0) / "chunk_007.json", dict(doc, chunk=5))
        with pytest.raises(ValueError):  # chunk 5's record under chunk 7's name
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    def test_a_block_record_without_its_chunks_is_refused(self, tmp_path: Path) -> None:
        """An extra record that does not say what it scanned, every chunk claimed besides: it may
        have scanned at its commit, so it is refused, not read as a no-op."""
        _scan_records(tmp_path, _verdict_heads())
        assert scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN) == _FIDELITY_SHA
        extra = replicate_dir(tmp_path, 1) / block_record_name(5, "20261021T000000")
        _write(extra, {"provenance": {"git_head": _RECALL_SHA}})
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, FIDELITY_REPLICATE_IDS, MAIN)

    @pytest.mark.parametrize("doc", [[{"provenance": {"git_head": _RECALL_SHA}}], "x", 3])
    def test_a_record_that_is_not_an_object_is_a_value_error(
        self, tmp_path: Path, doc: Any
    ) -> None:
        """Lens 3, I6: a list raised ``AttributeError``."""
        _scan_records(tmp_path, _verdict_heads())
        _write(replicate_dir(tmp_path, RECALL_REPLICATE) / FIT_RECORD, doc)
        with pytest.raises(ValueError):
            scan_part_commit(tmp_path, (RECALL_REPLICATE,), MAIN)


class TestScanEmissions:
    """The recall replicate's plant must be the composing calendar's (lens 3, I1)."""

    grid = TestRecall.grid
    events = TestRecall.events

    def _emit(self, scan_dir: Path, plant: dict[str, Any] | None, replicate: int) -> None:
        rep = replicate_dir(scan_dir, replicate)
        rep.mkdir(parents=True, exist_ok=True)
        record = {"seed": replicate_seed(replicate), "plant": plant}
        _write(rep / EMIT_RECORD, {**record, "provenance": {"git_head": _RECALL_SHA}})

    def _plant(self, events: Any) -> dict[str, Any]:
        return recall_plant_record(recall_overlays(self.grid, events), events)

    def test_the_composing_calendars_plant_passes(self, tmp_path: Path) -> None:
        self._emit(tmp_path, self._plant(self.events), RECALL_REPLICATE)
        check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    @pytest.mark.parametrize("seed", [None, 1])
    def test_an_emission_off_its_replicate_s_seed_is_refused(
        self, tmp_path: Path, seed: int | None
    ) -> None:
        """Oracle: the seed the driver records, ``replicate_seed``'s (the ``controls/`` round, chunk
        2, lens 1, K2): a record stating none, or another seed, is refused. That it is stream 70's,
        as the verdict echoes, is :meth:`TestReplicates.test_a_replicate_is_drawn_on_stream_70`'s."""
        for r in FIDELITY_REPLICATE_IDS:
            self._emit(tmp_path, None, r)
        check_scan_emissions(tmp_path, ["fidelity"], self.grid, self.events)
        path = replicate_dir(tmp_path, 1) / EMIT_RECORD
        record = json.loads(path.read_text())
        record["seed"] = seed
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["fidelity"], self.grid, self.events)

    def test_a_plant_at_other_seconds_is_refused(self, tmp_path: Path) -> None:
        """Oracle: ``recall_overlays`` on the composition's seed. The counts are equal on any
        stream, so the seconds' digest is what shows stream 34 drew them (the ``controls/`` round,
        chunk 3, lens 1)."""
        other = recall_plant_record(recall_overlays(self.grid, self.events, seed=1), self.events)
        assert other["seconds_planted"] == self._plant(self.events)["seconds_planted"]
        self._emit(tmp_path, other, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    def test_a_plant_on_another_calendar_is_refused(self, tmp_path: Path) -> None:
        """Oracle: the plant computed on the calendar less its last event."""
        self._emit(tmp_path, self._plant(self.events[:-1]), RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    def test_the_digest_alone_refuses_another_calendar(self, tmp_path: Path) -> None:
        """The same events in another order plant the same seconds; only the digest differs."""
        reordered = tuple(reversed(self.events))
        plant = self._plant(reordered)
        assert plant["seconds_planted"] == self._plant(self.events)["seconds_planted"]
        self._emit(tmp_path, plant, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    def test_the_plant_is_read_at_the_seed_given(self, tmp_path: Path) -> None:
        """Oracle: ``compose`` passes ``plan.seed``. A plant drawn there passes, and one drawn at
        the default is refused under it; the check read the default whatever it was given, which
        ``seconds_sha256`` made a refusal of the right record (the ``controls/`` round, chunk 2,
        lens 8, L4)."""
        seed = RNG_SEED + 1

        def emit(scan_dir: Path, plant: dict[str, Any]) -> None:
            rep = replicate_dir(scan_dir, RECALL_REPLICATE)
            rep.mkdir(parents=True)
            record = {"seed": replicate_seed(RECALL_REPLICATE, seed=seed), "plant": plant}
            _write(rep / EMIT_RECORD, {**record, "provenance": {"git_head": _RECALL_SHA}})

        emit(
            tmp_path / "at_seed",
            recall_plant_record(recall_overlays(self.grid, self.events, seed=seed), self.events),
        )
        check_scan_emissions(tmp_path / "at_seed", ["recall"], self.grid, self.events, seed=seed)
        emit(tmp_path / "at_default", self._plant(self.events))
        with pytest.raises(ValueError):
            check_scan_emissions(
                tmp_path / "at_default", ["recall"], self.grid, self.events, seed=seed
            )

    def test_a_record_without_the_digest_is_read_on_its_planted_totals(
        self, tmp_path: Path
    ) -> None:
        """The 2026-10-16 recall record predates both digests; its planted-second totals refuse a
        calendar of other lengths. Until 2026-11-05 this kept ``seconds_sha256``, added two weeks
        after that record, which refused first, so no test read the totals (the ``controls/`` round,
        chunk 2, lens 7, V2)."""
        plant = self._plant(self.events)
        del plant["events_sha256"], plant["seconds_sha256"]
        self._emit(tmp_path / "same", plant, RECALL_REPLICATE)
        check_scan_emissions(tmp_path / "same", ["recall"], self.grid, self.events)
        other = self._plant(self.events[:-1])
        del other["events_sha256"], other["seconds_sha256"]
        self._emit(tmp_path / "other", other, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path / "other", ["recall"], self.grid, self.events)

    def test_an_event_moved_at_its_length_is_refused_by_the_digests_only(
        self, tmp_path: Path
    ) -> None:
        """Lens 8, L1: event 3 a day later, as #96 was re-dated on 2026-10-08. Oracle: the planted
        seconds' totals are unchanged, so a record with neither digest passes; with both, refused.
        Each is pinned alone by :meth:`test_the_digest_alone_refuses_another_calendar` and the
        seconds digest's own tests."""
        day = pd.Timedelta(days=1)
        moved = tuple(
            EventWindow(e.event_id, e.start + day, e.end + day) if e.event_id == 3 else e
            for e in self.events
        )
        plant = self._plant(moved)
        assert plant["seconds_planted"] == self._plant(self.events)["seconds_planted"]
        self._emit(tmp_path / "digest", plant, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path / "digest", ["recall"], self.grid, self.events)
        del plant["events_sha256"], plant["seconds_sha256"]
        self._emit(tmp_path / "legacy", plant, RECALL_REPLICATE)
        check_scan_emissions(tmp_path / "legacy", ["recall"], self.grid, self.events)

    @pytest.mark.parametrize(
        ("key", "value"),
        [("rho", None), ("rho", 1), ("rho_over_rho_w", None), ("rho_over_rho_w", 10)],
    )
    def test_a_strength_that_is_not_a_float_is_a_mismatch(
        self, tmp_path: Path, key: str, value: Any
    ) -> None:
        """Oracle: the stated comparison, of floats. A null raised ``TypeError`` past the check, not
        its ``ValueError``. The integer 10 equals the planted ratio, so only the type refuses it;
        the integer 1 was refused by its value too (the ``controls/`` round, chunk 2, lens 7's cut
        list)."""
        plant = self._plant(self.events)
        plant[key] = value
        self._emit(tmp_path, plant, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    @pytest.mark.parametrize(
        ("key", "value"),
        [("rho_over_rho_w", 5.0), ("rho", 1e-3), ("generator", "BinomialNullGenerator")],
    )
    def test_a_plant_of_another_strength_or_kind_is_refused(
        self, tmp_path: Path, key: str, value: Any
    ) -> None:
        plant = self._plant(self.events)
        plant[key] = value
        self._emit(tmp_path, plant, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    @pytest.mark.parametrize("key", ["rho", "rho_over_rho_w"])
    def test_a_plant_a_millionth_stronger_is_refused(self, tmp_path: Path, key: str) -> None:
        """Lens 7, V1: the cases above sit half a unit from the plant; this pins the tolerance.

        A relative change of 2**-20 (about 1e-6, exactly representable) must be refused; the
        comparison is to the last ulps (1e-12), which the v2 record's 10.000000000000002 meets.
        """
        plant = self._plant(self.events)
        plant[key] = plant[key] * (1 + 2**-20)
        self._emit(tmp_path, plant, RECALL_REPLICATE)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    def test_the_record_states_the_generator_the_overlays_carry(self, tmp_path: Path) -> None:
        """Lens 5, R3: the record named a typed constant, so an archive planted by a superseded
        generator composed against a calendar the current one plants."""
        aligned, independent = recall_placements(self.grid, self.events)
        rho = recall_rho()
        other = plant_overlays(
            self.grid, [(aligned, rho), (independent, rho)], plant=InterEggCorrelationGenerator
        )
        record = recall_plant_record(other, self.events)
        assert record["generator"] == "InterEggCorrelationGenerator"
        self._emit(tmp_path, record, RECALL_REPLICATE)
        with pytest.raises(ValueError):  # the composing design plants SharedCoinInterEggGenerator
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)

    def test_a_fidelity_replicate_with_a_plant_or_no_record_is_refused(
        self, tmp_path: Path
    ) -> None:
        for r in FIDELITY_REPLICATE_IDS:
            self._emit(tmp_path, None, r)
        check_scan_emissions(tmp_path, ["fidelity"], self.grid, self.events)
        self._emit(tmp_path, self._plant(self.events), 1)
        with pytest.raises(ValueError):
            check_scan_emissions(tmp_path, ["fidelity"], self.grid, self.events)
        with pytest.raises(ValueError):  # the recall replicate has no record here
            check_scan_emissions(tmp_path, ["recall"], self.grid, self.events)


# ------------------------------------------------- the mutation campaign's cells (2026-11-03)


class TestTheCampaignCells:
    @pytest.mark.parametrize(
        "positions", [[-1, 5], [0, 2 * 288]], ids=["one-below", "one-past-the-end"]
    )
    def test_any_position_off_the_grid_is_refused_among_good_ones(
        self, positions: list[int]
    ) -> None:
        """Oracle: the stated range. One bad position beside good ones is enough."""
        with pytest.raises(ValueError):
            window_seconds_mask(GRID, positions)

    def test_the_first_position_is_on_the_grid(self) -> None:
        assert list(window_seconds_mask(GRID, [0])) == [date(2001, 6, 1)]

    @pytest.mark.parametrize("positions", [[-1, 5], [0, 576]], ids=["below", "past"])
    def test_planted_scores_refuse_one_bad_position_among_good(self, positions: list[int]) -> None:
        starts = GRID.start + pd.to_timedelta(np.arange(0, 576) * 300, unit="s")
        scores = pd.DataFrame({"window_start": starts, "score": np.arange(576, dtype=float)})
        field_ = build_aggregate_score_field(scores, start_date=GRID.start, end_date=GRID.end)
        with pytest.raises(ValueError):
            planted_scores(field_, positions)
        assert planted_scores(field_, [0]).size == 1

    def test_a_block_of_one_chunk(self) -> None:
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479)
        assert len(scan_blocks(grid, (0,), per_block=1)) == 60

    def test_a_typed_commit_of_six_digits_is_too_short_to_check(self, tmp_path: Path) -> None:
        """Oracle: the stated seven-digit minimum: a prefix shorter names no commit."""
        rep = replicate_dir(tmp_path, RECALL_REPLICATE)
        rep.mkdir(parents=True)
        provenance = {"git_head": "dc5278c0ffee"}
        (rep / EMIT_RECORD).write_text(json.dumps({"provenance": provenance}))
        (rep / FIT_RECORD).write_text(json.dumps({"provenance": provenance}))
        name = block_record_name(15, "20261015T134758")
        chunks = [c.index for c in scan_chunks(GRID)]
        (rep / name).write_text(json.dumps({"chunks_scanned": chunks, "provenance": provenance}))
        assert scan_commits(tmp_path, ["recall"], {"recall": "dc5278c"}, grid=GRID)
        with pytest.raises(ValueError):
            scan_commits(tmp_path, ["recall"], {"recall": "dc5278"}, grid=GRID)

    def test_the_plant_carries_one_strength(self) -> None:
        """Oracle: the stated refusal. One generator at two strengths is two plants."""
        mask = {date(2001, 6, 1): np.zeros(SECONDS_PER_DAY, dtype=bool)}
        overlays = (
            SecondOverlay(InterEggCorrelationGenerator(rho=0.01), mask),
            SecondOverlay(InterEggCorrelationGenerator(rho=0.02), mask),
        )
        with pytest.raises(ValueError):
            recall_plant_record(overlays, [])

    def test_the_seconds_digest_reads_each_day_and_each_mask(self) -> None:
        """Oracle: the record's purpose, that it can contradict a plant: another day or another
        second gives another digest."""
        generator = InterEggCorrelationGenerator(rho=0.01)
        mask = np.zeros(SECONDS_PER_DAY, dtype=bool)
        mask[10:20] = True
        moved = np.roll(mask, 1)

        def digest(day: date, m: np.ndarray) -> str:
            record = recall_plant_record((SecondOverlay(generator, {day: m}),), [])
            return str(record["seconds_sha256"])

        base = digest(date(2001, 6, 1), mask)
        assert digest(date(2001, 6, 2), mask) != base
        assert digest(date(2001, 6, 1), moved) != base

    def test_the_strength_is_recorded_in_units_of_rho_w(self) -> None:
        generator = InterEggCorrelationGenerator(rho=0.01)
        mask = {date(2001, 6, 1): np.zeros(SECONDS_PER_DAY, dtype=bool)}
        record = recall_plant_record((SecondOverlay(generator, mask),), [])
        assert record["rho_over_rho_w"] == pytest.approx(0.01 / rho_window_equivalent(30, 900.0))

    def test_diurnality_is_each_replicate_s_in_order_when_all_three_differ(
        self, tmp_path: Path
    ) -> None:
        """Oracle: §6.8 item 5 (c), "measured on ... (a-iv)'s replicates": one reading each, in
        replicate order (the owner's decision, 2026-11-28; until then replicate 0's alone). The
        fixture above makes replicate 2 equal replicate 0, so it could not tell the order apart."""
        grid = ControlGrid(datetime(2001, 6, 1, tzinfo=UTC), 12)
        starts = grid.window_starts()[: grid.n_windows - 2]
        for r in FIDELITY_REPLICATE_IDS:
            values = np.random.default_rng(10 + r).standard_normal(starts.size)
            frame = pd.DataFrame({"window_start": starts, "score": values})
            _save_as_scanned(tmp_path, r, grid, frame, chunk_days=5)
        events = [
            EventWindow(
                i,
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=5)),
                pd.Timestamp(grid.start + timedelta(days=3 * i, hours=6)),
            )
            for i in range(1, 4)
        ]
        _, diurnality = fidelity_and_diurnality(tmp_path, grid, events, chunk_days=5)
        fields = [
            load_replicate_field(tmp_path, r, grid, chunk_days=5) for r in FIDELITY_REPLICATE_IDS
        ]
        readings = [diurnality_from_field(f) for f in fields]
        assert len(set(readings)) == 3, "the fixture must make all three differ"
        assert diurnality == tuple(readings)
