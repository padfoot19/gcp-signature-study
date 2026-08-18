"""Tests for ``gcpsig.acquisition.clean``."""

from __future__ import annotations

import gzip
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition import CleanReport, clean_archive
from gcpsig.acquisition.clean import PARQUET_SCHEMA

# ---------------------------------------------------------------------------
# Local helper — minimal valid GCP daily CSV (mirrors the helper in test_parse)
# ---------------------------------------------------------------------------


def _write_day(
    raw_dir: Path,
    *,
    day: date,
    start_unix: int,
    egg_ids: tuple[int, ...],
    rows: list[list[str]],
) -> Path:
    """Write one synthetic ``basketdata-YYYY-MM-DD.csv`` under ``raw_dir``."""
    n_seconds = len(rows)
    end_unix = start_unix + n_seconds - 1
    lines: list[str] = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(egg_ids)},"Eggs reporting"',
        f'11,2,{start_unix},"Start time"',
        f'11,3,{end_unix},"End time"',
        f'11,4,{n_seconds},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(e) for e in egg_ids),
    ]
    for offset, cells in enumerate(rows):
        lines.append(f"13,{start_unix + offset},," + ",".join(cells))
    target = raw_dir / f"basketdata-{day.isoformat()}.csv"
    target.write_text("\n".join(lines) + "\n")
    return target


def _read_year(out_dir: Path, year: int) -> pd.DataFrame:
    return pq.read_table(out_dir / f"{year}.parquet").to_pandas()


# ---------------------------------------------------------------------------
# §6.1 — out-of-bound flagging on hand-crafted boundary values
# ---------------------------------------------------------------------------


def test_out_of_bound_boundaries(tmp_path: Path) -> None:
    """Non-strict thresholds (≤55, ≥145) flag exactly the spec'd values."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    boundary_values = [54, 55, 56, 99, 100, 144, 145, 146]
    _write_day(
        raw_dir,
        day=date(2001, 1, 1),
        start_unix=978_307_200,
        egg_ids=(1,),
        rows=[[str(v)] for v in boundary_values],
    )
    clean_archive(raw_dir, out_dir)

    df = _read_year(out_dir, 2001).sort_values("timestamp").reset_index(drop=True)
    assert df["trial_sum"].astype(int).tolist() == boundary_values
    assert df["out_of_bound"].tolist() == [True, True, False, False, False, False, True, True]
    # §6.1 invariant: trial_sum retains the original out-of-bound value.
    assert df.loc[0, "trial_sum"] == 54
    assert df.loc[7, "trial_sum"] == 146


def test_out_of_bound_does_not_flag_null(tmp_path: Path) -> None:
    """Empty (null) cells stay NaN and do *not* trip the out-of-bound flag."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2001, 1, 2),
        start_unix=978_393_600,
        egg_ids=(1,),
        rows=[["100"], [""], ["55"]],
    )
    clean_archive(raw_dir, out_dir)
    df = _read_year(out_dir, 2001).sort_values("timestamp").reset_index(drop=True)
    assert df["out_of_bound"].tolist() == [False, False, True]
    assert pd.isna(df.loc[1, "trial_sum"])
    assert not df.loc[1, "rotten"]


# ---------------------------------------------------------------------------
# §6.2 — rotten-egg masking via JSON spec
# ---------------------------------------------------------------------------


def test_rotten_egg_masking_with_synthetic_spec(tmp_path: Path) -> None:
    """A rotten window blanks the targeted egg only and leaves others untouched."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    # 2003-04-15 falls inside the rotten window for egg 100.
    _write_day(
        raw_dir,
        day=date(2003, 4, 15),
        start_unix=1_050_364_800,  # 2003-04-15T00:00:00 UTC
        egg_ids=(28, 100),
        rows=[["97", "98"], ["99", "101"], ["102", "100"]],
    )
    spec = tmp_path / "rotten.json"
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    "start_utc": "2003-04-12T00:00:00",
                    "end_utc": "2003-05-15T00:00:00",
                    "reason": "synthetic test spec",
                }
            ]
        )
    )
    report = clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)

    df = _read_year(out_dir, 2003).sort_values(["timestamp", "egg_id"]).reset_index(drop=True)
    rotten_egg = df[df["egg_id"] == 100]
    sound_egg = df[df["egg_id"] == 28]
    assert rotten_egg["rotten"].all()
    assert rotten_egg["trial_sum"].isna().all()
    assert not sound_egg["rotten"].any()
    assert sound_egg["trial_sum"].astype(int).tolist() == [97, 99, 102]
    assert report.rotten_egg_seconds == 3
    assert report.null_trials == 3  # all three NaNs come from the rotten mask


def test_rotten_egg_window_outside_day_has_no_effect(tmp_path: Path) -> None:
    """A rotten window that does not cover the day leaves trial_sum intact."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2003, 4, 15),
        start_unix=1_050_364_800,
        egg_ids=(100,),
        rows=[["98"], ["99"], ["101"]],
    )
    spec = tmp_path / "rotten.json"
    # Window ends before the synthetic day starts.
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    "start_utc": "2002-01-01T00:00:00",
                    "end_utc": "2002-12-31T00:00:00",
                }
            ]
        )
    )
    report = clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)
    assert report.rotten_egg_seconds == 0
    df = _read_year(out_dir, 2003)
    assert not df["rotten"].any()
    assert df["trial_sum"].astype(int).tolist() == [98, 99, 101]


def test_rotten_egg_spec_none_means_no_masking(tmp_path: Path) -> None:
    """``rotten_egg_spec=None`` leaves every row's ``rotten`` flag False."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2003, 4, 15),
        start_unix=1_050_364_800,
        egg_ids=(100,),
        rows=[["100"], ["98"]],
    )
    report = clean_archive(raw_dir, out_dir, rotten_egg_spec=None)
    assert report.rotten_egg_seconds == 0
    df = _read_year(out_dir, 2003)
    assert not df["rotten"].any()


def test_rotten_egg_spec_invalid_window_raises(tmp_path: Path) -> None:
    spec = tmp_path / "rotten.json"
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    "start_utc": "2003-05-15T00:00:00",
                    "end_utc": "2003-04-12T00:00:00",
                }
            ]
        )
    )
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    with pytest.raises(ValueError, match="end_utc <= start_utc"):
        clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)


# ---------------------------------------------------------------------------
# §6.3 — null preservation as NaN, distinct from zero
# ---------------------------------------------------------------------------


def test_null_trials_preserved_as_nan_distinct_from_zero(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2001, 6, 1),
        start_unix=991_353_600,
        egg_ids=(1,),
        rows=[["100"], [""], ["0"], [""]],
    )
    report = clean_archive(raw_dir, out_dir)
    df = _read_year(out_dir, 2001).sort_values("timestamp").reset_index(drop=True)
    assert df.loc[0, "trial_sum"] == 100
    assert pd.isna(df.loc[1, "trial_sum"])
    # A literal 0 trial sum is a legitimate value, NOT a null.
    assert df.loc[2, "trial_sum"] == 0.0
    assert pd.isna(df.loc[3, "trial_sum"])
    assert report.null_trials == 2


# ---------------------------------------------------------------------------
# §6.4 — bad-day handling (removed and short)
# ---------------------------------------------------------------------------


def test_removed_day_is_skipped(tmp_path: Path) -> None:
    """A documented removed day produces no parquet rows but is counted."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    # 1998-08-05 is a default removed day per BAD_DAYS_REMOVED.
    _write_day(
        raw_dir,
        day=date(1998, 8, 5),
        start_unix=902_275_200,
        egg_ids=(1,),
        rows=[["100"]],
    )
    _write_day(
        raw_dir,
        day=date(1998, 8, 12),
        start_unix=902_880_000,
        egg_ids=(1,),
        rows=[["99"]],
    )
    report = clean_archive(raw_dir, out_dir)
    assert report.days_removed == 1
    assert report.days_processed == 1

    df = _read_year(out_dir, 1998)
    assert len(df) == 1
    assert df.iloc[0]["trial_sum"] == 99
    sidecar = json.loads((out_dir / "1998.metadata.json").read_text())
    assert sidecar["days_removed"] == 1
    assert sidecar["days_processed"] == 1


def test_short_day_retained_at_actual_length(tmp_path: Path) -> None:
    """A day with fewer than 86,400 seconds is retained and flagged short."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(1998, 8, 11),
        start_unix=902_793_600,
        egg_ids=(1, 28),
        rows=[["100", "99"], ["98", "101"], ["97", "102"]],
    )
    report = clean_archive(raw_dir, out_dir)
    assert report.days_processed == 1
    assert report.days_short == 1
    assert report.total_seconds == 3
    assert report.total_egg_seconds == 6
    df = _read_year(out_dir, 1998)
    assert len(df) == 6


def test_bad_days_spec_overrides_removed_set(tmp_path: Path) -> None:
    """A custom ``bad_days_spec`` replaces the default removed set."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    target = date(2010, 6, 15)
    _write_day(
        raw_dir,
        day=target,
        start_unix=1_276_560_000,
        egg_ids=(1,),
        rows=[["100"]],
    )
    spec = tmp_path / "bad_days.json"
    spec.write_text(json.dumps({"removed": ["2010-06-15"], "short": []}))
    report = clean_archive(raw_dir, out_dir, bad_days_spec=spec)
    assert report.days_removed == 1
    assert report.days_processed == 0
    assert not (out_dir / "2010.parquet").exists()


# ---------------------------------------------------------------------------
# §7 — output schema and sidecar metadata via the 1998-08-21 fixture
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_clean_archive_integration_with_sample_fixture(
    tmp_path: Path, sample_day_csv: Path
) -> None:
    """End-to-end: 1998-08-21 fixture → parquet schema and sidecar invariants."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / sample_day_csv.name).write_bytes(sample_day_csv.read_bytes())
    out_dir = tmp_path / "out"

    report = clean_archive(raw_dir, out_dir)
    assert isinstance(report, CleanReport)

    parquet_path = out_dir / "1998.parquet"
    sidecar_path = out_dir / "1998.metadata.json"
    assert parquet_path.exists()
    assert sidecar_path.exists()

    # Schema matches §7 exactly (column order, dtypes, tz).
    table = pq.read_table(parquet_path)
    assert table.schema.equals(PARQUET_SCHEMA)

    df = table.to_pandas()
    n_eggs = 4
    assert len(df) == 86_400 * n_eggs

    # Naturally sorted on (timestamp, egg_id) by construction.
    expected = df.sort_values(["timestamp", "egg_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(df.reset_index(drop=True), expected)

    # Sidecar metadata matches the §7 example structure for this single day.
    meta = json.loads(sidecar_path.read_text())
    assert meta == {
        "year": 1998,
        "days_processed": 1,
        "days_removed": 0,
        "days_short": 0,
        "total_seconds": 86_400,
        "total_egg_seconds": 86_400 * n_eggs,
        # Same null count test_parse pins from a text-level scan.
        "null_trials": 28_650,
        "out_of_bound_trials": int(df["out_of_bound"].sum()),
        "rotten_egg_seconds": 0,
        "active_eggs": [1, 28, 37, 1003],
    }

    # Cross-check trial-sum NaN count against the raw text fixture.
    n_empty_text = sum(
        1
        for line in sample_day_csv.read_text().splitlines()
        if line.startswith("13,")
        for cell in line.split(",")[3:7]
        if cell.strip() == ""
    )
    assert int(df["trial_sum"].isna().sum()) == n_empty_text


@pytest.mark.integration
def test_clean_archive_aggregates_match_per_year_sidecars(
    tmp_path: Path, sample_day_csv: Path
) -> None:
    """The ``CleanReport`` totals equal the sum of per-year sidecar fields."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / sample_day_csv.name).write_bytes(sample_day_csv.read_bytes())
    out_dir = tmp_path / "out"
    report = clean_archive(raw_dir, out_dir)

    sidecars = sorted(out_dir.glob("*.metadata.json"))
    metas = [json.loads(p.read_text()) for p in sidecars]
    assert report.days_processed == sum(m["days_processed"] for m in metas)
    assert report.days_removed == sum(m["days_removed"] for m in metas)
    assert report.days_short == sum(m["days_short"] for m in metas)
    assert report.total_seconds == sum(m["total_seconds"] for m in metas)
    assert report.total_egg_seconds == sum(m["total_egg_seconds"] for m in metas)
    assert report.null_trials == sum(m["null_trials"] for m in metas)
    assert report.out_of_bound_trials == sum(m["out_of_bound_trials"] for m in metas)
    assert report.rotten_egg_seconds == sum(m["rotten_egg_seconds"] for m in metas)


# ---------------------------------------------------------------------------
# Empty-input behaviour
# ---------------------------------------------------------------------------


def test_clean_archive_empty_raw_dir_writes_no_files(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    report = clean_archive(raw_dir, out_dir)
    assert report.years == ()
    assert report.days_processed == 0
    assert list(out_dir.iterdir()) == []


def test_same_day_present_as_both_csv_and_csv_gz_is_processed_once(tmp_path: Path) -> None:
    """When both forms of a day are on disk the ``.csv.gz`` wins and the day is not doubled.

    ``download_archive`` stores ``.csv.gz``; a decompressed copy alongside it is
    an ordinary accident of manual inspection. ``clean_archive`` documents the
    preference and de-duplicates, but no fixture had ever put both forms in the
    raw directory, so the de-duplication branch was never taken: with it
    disabled the day is appended twice and every second of it lands in the
    yearly parquet twice over — silently doubling that day's weight in the
    Phase-1 Stouffer Z, with a row count and a sidecar that both look plausible.

    The two files carry *different* trial sums so the assertion also fixes which
    of the two won, not merely that one of them did.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    day = date(2006, 3, 9)
    start_unix = 1_141_862_400  # 2006-03-09T00:00:00 UTC

    csv_path = _write_day(
        raw_dir,
        day=day,
        start_unix=start_unix,
        egg_ids=(1,),
        rows=[["101"], ["102"]],
    )
    # Same day, gzipped, with distinguishable values.
    gz_source = _write_day(
        tmp_path,
        day=day,
        start_unix=start_unix,
        egg_ids=(1,),
        rows=[["111"], ["112"]],
    )
    with gzip.open(raw_dir / f"{csv_path.name}.gz", "wt", encoding="utf-8", newline="") as fh:
        fh.write(gz_source.read_text())

    report = clean_archive(raw_dir, out_dir)

    assert report.days_processed == 1
    df = _read_year(out_dir, 2006).sort_values("timestamp").reset_index(drop=True)
    assert len(df) == 2
    assert df["trial_sum"].astype(int).tolist() == [111, 112]


def test_egg_ids_are_sorted_within_each_timestamp(tmp_path: Path) -> None:
    """Type-12 column order is *not* numeric; cleaning sorts eggs ascending."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    # Recording order (1003, 1, 28) — definitely not numeric.
    _write_day(
        raw_dir,
        day=date(2005, 7, 4),
        start_unix=1_120_435_200,
        egg_ids=(1003, 1, 28),
        rows=[["110", "100", "95"], ["112", "101", "98"]],
    )
    clean_archive(raw_dir, out_dir)
    df = _read_year(out_dir, 2005)
    first_second = df.iloc[:3]
    assert first_second["egg_id"].tolist() == [1, 28, 1003]
    # Trial sums permute with the egg-id sort, not the file's column order.
    np.testing.assert_array_equal(
        first_second["trial_sum"].to_numpy(),
        np.array([100, 95, 110], dtype=np.float32),
    )
