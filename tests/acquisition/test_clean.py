"""Tests for ``gcpsig.acquisition.clean``."""

from __future__ import annotations

import gzip
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition import CleanReport, clean_archive
from gcpsig.acquisition._gcp_format import SECONDS_PER_DAY
from gcpsig.acquisition.clean import DEFAULT_ROTTEN_EGG_SPEC, PARQUET_SCHEMA, YearSummary
from gcpsig.acquisition.validate import _load_window_array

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
    assert df["trial_sum"].isna().loc[1]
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
    assert df["trial_sum"].isna().loc[1]
    # A literal 0 trial sum is a legitimate value, NOT a null.
    assert df.loc[2, "trial_sum"] == 0.0
    assert df["trial_sum"].isna().loc[3]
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
        # §4.1's second count (amendment 2026-12-08, second entry): what the archive retains, the
        # flagged trials still holding a value. No listed period touches the day, so it is the
        # first (and both are 0 here: the fixture's sums span 66..132).
        "out_of_bound_retained_trials": int((df["out_of_bound"] & df["trial_sum"].notna()).sum()),
        # The real day carries nothing outside 0-200 and is not a leap-second date (amendment
        # 2026-10-08, sixth entry): genuine archive bytes, so neither rule had anything to do.
        "out_of_support": [],
        "leap_seconds_dropped": 0,
        "rotten_egg_seconds": 0,
        # The default spec's digest, against 0 masked: the published list has no row for the
        # fixture's eggs on this day, so this is "it ran and matched nothing". Before 2026-09-08
        # the sidecar could not say so — a run with no spec and a run with a spec matching
        # nothing produced byte-identical parquet AND an identical sidecar, both recording
        # `rotten_egg_seconds: 0`, so the cleaned archive's only provenance record could
        # not distinguish "the §4.2 exclusion did not run" from "it ran and matched
        # nothing" (`s1-rotten-egg-exclusion`). Before 2026-11-05 this read `None`.
        "rotten_egg_spec": (
            "rotten_eggs.json:sha256="
            + hashlib.sha256(DEFAULT_ROTTEN_EGG_SPEC.read_bytes()).hexdigest()[:16]
        ),
        # Same argument, one step further on (S7, 2026-09-09): a `bad_days_spec` override
        # replaces the §4.2 removal list wholesale, so two runs over one raw directory can
        # retain DISJOINT day sets and — before this field — write a byte-identical sidecar.
        # `None` records that this run used the pre-registered `BAD_DAYS_REMOVED` default.
        "bad_days_spec": None,
        # Eggs 1, 28, 37 and 1003 are not among the seven `errors.html` names (§4.2).
        "unsynchronised_egg_seconds": 0,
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
    """The ``CleanReport`` totals equal the sum of per-year sidecar fields.

    Spans TWO calendar years, which is what makes the summation a claim. Until
    2026-09-09 this used the single 1998-08-21 fixture, so ``metas`` had length one and
    every ``sum(...)`` reduced to its one element — the assertion was symbolically
    ``report.X == years[0].X`` and said nothing about aggregation. Measured (review
    finding V3): collapsing all eight folds in ``_aggregate_report`` to ``years[:1]``
    left 431 tests green across every ``CleanReport`` consumer in the repository. No test
    in this file wrote days in more than one year.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / sample_day_csv.name).write_bytes(sample_day_csv.read_bytes())
    # A second year, with a deliberately different shape so no field's sum coincides
    # with either summand.
    second = date(2001, 6, 1)
    _write_day(
        raw_dir,
        day=second,
        start_unix=int(datetime(2001, 6, 1, tzinfo=timezone.utc).timestamp()),
        egg_ids=(1, 2, 3),
        rows=[["100", "", "150"] for _ in range(120)],
    )
    out_dir = tmp_path / "out"
    report = clean_archive(raw_dir, out_dir)

    sidecars = sorted(out_dir.glob("*.metadata.json"))
    metas = [json.loads(p.read_text()) for p in sidecars]
    # The oracle: without two sidecars the sums below are identities.
    assert len(metas) == 2, metas
    assert {m["year"] for m in metas} == {1998, 2001}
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


# ---------------------------------------------------------------------------
# §6.2 — the rotten window's own edges, and its timezone
# ---------------------------------------------------------------------------


def test_rotten_window_is_half_open_start_inclusive_end_exclusive(tmp_path: Path) -> None:
    """``[start_utc, end_utc)`` — the second at ``start`` is masked, the one at ``end`` is not.

    ``RottenEggPeriod`` documents an inclusive start and an exclusive end, but
    every rotten fixture used a window months wide around a three-second day,
    so neither edge was ever the deciding comparison: ``ts >= start`` could
    loosen to ``>`` and ``ts < end`` tighten to ``<=`` with all four rotten
    tests still green. Either corruption moves a second between "masked" and
    "measured", and a masked second is a ``NaN`` the Phase-1 z-score drops.

    The window here is exactly one second wide and lands on real data, so each
    comparison decides one row.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    start_unix = 1_050_364_800  # 2003-04-15T00:00:00 UTC
    _write_day(
        raw_dir,
        day=date(2003, 4, 15),
        start_unix=start_unix,
        egg_ids=(100,),
        rows=[["98"], ["99"], ["101"]],
    )
    spec = tmp_path / "rotten.json"
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    # [second 1, second 2) — one second wide, both edges on data.
                    "start_utc": "2003-04-15T00:00:01",
                    "end_utc": "2003-04-15T00:00:02",
                }
            ]
        )
    )

    report = clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)

    df = _read_year(out_dir, 2003).sort_values("timestamp").reset_index(drop=True)
    assert report.rotten_egg_seconds == 1
    assert df["rotten"].tolist() == [False, True, False]
    assert df.loc[0, "trial_sum"] == 98
    assert df["trial_sum"].isna().loc[1]
    assert df.loc[2, "trial_sum"] == 101


def test_rotten_spec_offset_timestamps_are_converted_not_relabelled(tmp_path: Path) -> None:
    """``+05:00`` in the spec means five hours earlier in UTC, not the same clock face.

    ``_parse_iso_utc`` branches on ``parsed.tzinfo is None``: naive timestamps
    are *assumed* UTC (``replace``), offset-carrying ones are *converted*
    (``astimezone``). Every rotten fixture in the suite is naive, so inverting
    the branch swapped the two treatments with nothing to notice — and the
    swapped ``replace`` on an offset timestamp shifts the whole rotten window
    by the offset, masking the wrong seconds of the archive.

    Written with an explicit ``+05:00`` rather than a naive string so the
    assertion does not depend on the machine's local timezone.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2003, 4, 15),
        start_unix=1_050_364_800,  # 2003-04-15T00:00:00 UTC
        egg_ids=(100,),
        rows=[["98"], ["99"], ["101"]],
    )
    spec = tmp_path / "rotten.json"
    # 05:00:00+05:00 == 00:00:00Z; 05:00:02+05:00 == 00:00:02Z. Masks seconds
    # 0 and 1 of the day. Read as a bare relabelling it would be 05:00Z, four
    # hours after the last row, and would mask nothing.
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    "start_utc": "2003-04-15T05:00:00+05:00",
                    "end_utc": "2003-04-15T05:00:02+05:00",
                }
            ]
        )
    )

    report = clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)

    df = _read_year(out_dir, 2003).sort_values("timestamp").reset_index(drop=True)
    assert report.rotten_egg_seconds == 2
    assert df["rotten"].tolist() == [True, True, False]


def test_rotten_spec_zero_length_window_is_rejected(tmp_path: Path) -> None:
    """``end_utc == start_utc`` is the tightest violation of ``end > start``.

    The existing negative fixture puts the end a month *before* the start, which
    proves the guard fires but not where: ``end <= start`` could relax to
    ``end < start`` and still reject it. Relaxed, a zero-length window is
    accepted and then masks nothing at all (the mask is ``ts >= start & ts <
    end``, empty when they coincide) — a rotten egg silently left in the data,
    which is the direction that inflates rather than deflates the Z.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    spec = tmp_path / "rotten.json"
    spec.write_text(
        json.dumps(
            [
                {
                    "egg_id": 100,
                    "start_utc": "2003-04-15T00:00:01",
                    "end_utc": "2003-04-15T00:00:01",
                }
            ]
        )
    )
    with pytest.raises(ValueError, match="end_utc <= start_utc"):
        clean_archive(raw_dir, out_dir, rotten_egg_spec=spec)


# ---------------------------------------------------------------------------
# §7 — sidecar counters, on data that makes them non-zero
# ---------------------------------------------------------------------------


def test_out_of_bound_counter_is_accumulated_not_subtracted(tmp_path: Path) -> None:
    """The §7 ``out_of_bound_trials`` counter has never been non-zero in any test.

    ``test_out_of_bound_boundaries`` checks the parquet *column*; the
    integration test checks the sidecar against ``df["out_of_bound"].sum()`` —
    but the 1998-08-21 archive fixture contains no out-of-bound trial at all
    (its trial sums span 66..132, inside [56, 144]), so that assertion compares
    0 with 0. The accumulator could therefore run backwards (``-=``) and report
    a *negative* count for the year with the whole suite green.

    Oracle: the eight boundary values contain exactly four out-of-bound trials
    (≤55: 54, 55; ≥145: 145, 146), counted here by hand rather than from the
    column the counter is supposed to be independent of.
    """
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

    report = clean_archive(raw_dir, out_dir)

    assert report.out_of_bound_trials == 4
    assert report.years[0].out_of_bound_trials == 4
    sidecar = json.loads((out_dir / "2001.metadata.json").read_text())
    assert sidecar["out_of_bound_trials"] == 4
    # No error list ran, so the archive retains all four (§4.1's second count).
    assert report.out_of_bound_retained_trials == 4
    assert sidecar["out_of_bound_retained_trials"] == 4


class TestTheTwoOutOfBoundCounts:
    """§4.1 (amendment 2026-12-08, second entry): "Two counts of out-of-bound trials are reported:
    those in the stream as served, and those the cleaned archive retains, which leaves out the
    trials §4.2's error list removes."

    Oracle: trials counted by hand on two eggs over two days, one egg listed for the first day.
    Egg 7 (listed on day 1) serves 54, 100, 146 then 150, 99, 50; egg 8 (never listed) serves
    55, 145, 100 then 100, 100, 100. Out of bound (``>= 145`` or ``<= 55``): egg 7 has 2 on day 1
    and 2 on day 2, egg 8 has 2 on day 1, so the stream holds 6. The error list removes egg 7's
    day 1, so the archive retains 4: egg 7's 2 on day 2 and egg 8's 2.
    """

    def _archive(self, tmp_path: Path) -> Path:
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        _write_day(
            raw_dir,
            day=date(2001, 1, 1),
            start_unix=978_307_200,
            egg_ids=(7, 8),
            rows=[["54", "55"], ["100", "145"], ["146", "100"]],
        )
        _write_day(
            raw_dir,
            day=date(2001, 1, 2),
            start_unix=978_393_600,
            egg_ids=(7, 8),
            rows=[["150", "100"], ["99", "100"], ["50", "100"]],
        )
        return raw_dir

    def _spec(self, tmp_path: Path) -> Path:
        spec = tmp_path / "rotten.json"
        spec.write_text(
            json.dumps(
                [
                    {
                        "egg_id": 7,
                        "start_utc": "2001-01-01T00:00:00",
                        "end_utc": "2001-01-02T00:00:00",
                        "reason": "synthetic",
                    }
                ]
            )
        )
        return spec

    def test_the_error_list_removes_its_trials_from_the_second_count_only(
        self, tmp_path: Path
    ) -> None:
        raw_dir = self._archive(tmp_path)
        report = clean_archive(raw_dir, tmp_path / "out", rotten_egg_spec=self._spec(tmp_path))
        assert (report.out_of_bound_trials, report.out_of_bound_retained_trials) == (6, 4)
        sidecar = json.loads((tmp_path / "out" / "2001.metadata.json").read_text())
        assert (sidecar["out_of_bound_trials"], sidecar["out_of_bound_retained_trials"]) == (6, 4)
        df = _read_year(tmp_path / "out", 2001)
        # The counts are the column's: flagged and still holding a value, against flagged at all.
        assert int((df["out_of_bound"] & df["trial_sum"].notna()).sum()) == 4
        assert int(df["out_of_bound"].sum()) == 6

    def test_without_an_error_list_the_two_counts_are_one(self, tmp_path: Path) -> None:
        raw_dir = self._archive(tmp_path)
        report = clean_archive(raw_dir, tmp_path / "out")
        assert (report.out_of_bound_trials, report.out_of_bound_retained_trials) == (6, 6)


def test_year_with_every_day_removed_writes_neither_parquet_nor_sidecar(
    tmp_path: Path,
) -> None:
    """ "One parquet and one sidecar per year that has at least one retained day."

    ``test_bad_days_spec_overrides_removed_set`` already covers the year where
    every day is dropped, but asserts only that the *parquet* is absent — so
    ``if days_processed > 0`` could widen to ``>= 0`` (or ``> -1``) and the run
    would emit a ``{YYYY}.metadata.json`` describing a year it processed
    nothing of, next to no parquet for it to describe.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    _write_day(
        raw_dir,
        day=date(2010, 6, 15),
        start_unix=1_276_560_000,
        egg_ids=(1,),
        rows=[["100"]],
    )
    spec = tmp_path / "bad_days.json"
    spec.write_text(json.dumps({"removed": ["2010-06-15"], "short": []}))

    report = clean_archive(raw_dir, out_dir, bad_days_spec=spec)

    assert report.days_processed == 0
    assert report.days_removed == 1
    assert not (out_dir / "2010.parquet").exists()
    assert not (out_dir / "2010.metadata.json").exists()
    assert list(out_dir.iterdir()) == []


def test_clean_archive_creates_a_nested_output_directory(tmp_path: Path) -> None:
    """ "Destination directory; created if missing" — including its parents.

    The default is ``Path("data/processed")``, two levels deep, so on a fresh
    checkout the very first ``clean_archive()`` call has to create ``data/`` on
    the way. Every fixture passed a one-level ``tmp_path / "out"`` whose parent
    already existed, leaving ``parents=True`` free to flip to ``False``.
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "data" / "processed"
    assert not out_dir.parent.exists()
    _write_day(
        raw_dir,
        day=date(2007, 2, 3),
        start_unix=1_170_460_800,
        egg_ids=(1,),
        rows=[["100"], ["99"]],
    )

    report = clean_archive(raw_dir, out_dir)

    assert report.days_processed == 1
    assert (out_dir / "2007.parquet").exists()


def test_bad_days_spec_without_a_removed_key_keeps_the_default(tmp_path: Path) -> None:
    """An absent ``removed`` key means "keep the default", not "remove nothing".

    ``raw.get("removed", [])`` made the two indistinguishable, so a caller supplying a spec
    only to override the informational ``short`` list silently re-admitted the four
    known-bad 1998 days into the cleaned parquet — where they flow into the Phase-1
    Stouffer-Z gate, which would then fail with no pointer to the cause (review finding F8,
    2026-08-25). An explicit empty list still means "remove nothing"; the two cases are now
    distinguished.
    """
    from gcpsig.acquisition._gcp_format import BAD_DAYS_REMOVED
    from gcpsig.acquisition.clean import _load_bad_days_removed

    absent = tmp_path / "no_removed_key.json"
    absent.write_text(json.dumps({"short": ["1998-08-11"]}))
    assert _load_bad_days_removed(absent) == BAD_DAYS_REMOVED

    explicit_empty = tmp_path / "empty_removed.json"
    explicit_empty.write_text(json.dumps({"removed": []}))
    assert _load_bad_days_removed(explicit_empty) == frozenset()

    override = tmp_path / "override.json"
    override.write_text(json.dumps({"removed": ["2001-01-01"]}))
    assert _load_bad_days_removed(override) == frozenset({date(2001, 1, 1)})


def test_a_failed_year_leaves_no_readable_parquet(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """``finally: writer.close()`` finalised the footer, so a crash left a truncated file.

    Valid, readable, and silently short — containing only the days written before the
    failure. The only signal was the absence of ``{YYYY}.metadata.json``, which nothing
    checks, and ``build_window`` on one of the lost days then took the zero-active-egg path
    and returned quietly (review finding F12, 2026-08-25).
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    for i, day in enumerate((date(2001, 1, 1), date(2001, 1, 2), date(2001, 1, 3))):
        _write_day(
            raw_dir,
            day=day,
            start_unix=978_307_200 + i * 86_400,
            egg_ids=(1,),
            rows=[["100"], ["101"]],
        )
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    # Imported from `parse`, not read off `clean` — `clean` re-imports the name but does
    # not re-export it, so `clean_module.load_raw_day` is an implementation detail mypy
    # correctly refuses. The monkeypatch target is still the name `clean` looks up.
    from gcpsig.acquisition.parse import load_raw_day as real_load_raw_day

    calls = {"n": 0}

    def failing(path: Path) -> object:
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("injected failure on the third day")
        return real_load_raw_day(path)

    monkeypatch.setattr("gcpsig.acquisition.clean.load_raw_day", failing)
    with pytest.raises(RuntimeError, match="injected"):
        clean_archive(raw_dir, out_dir)

    assert not (out_dir / "2001.parquet").exists(), (
        "a failed year left a readable {YYYY}.parquet — it is truncated, and nothing "
        "downstream can tell"
    )
    assert not (out_dir / "2001.parquet.partial").exists(), "the partial file was not cleaned up"


class TestRottenEggProvenance:
    """The sidecar must record whether the §4.2 exclusion ran, not just its effect.

    ``rotten_egg_seconds = 0`` is produced by both "the pre-registered exclusion was not
    applied" and "it was applied and matched nothing". Measured 2026-09-08 on the same raw
    day: those two runs produced byte-identical parquet and an identical sidecar. The
    cleaned archive is the §11 gate's input, so its provenance record has to separate them.
    """

    def test_no_spec_records_none(self, tmp_path: Path, sample_day_csv: Path) -> None:
        raw = tmp_path / "raw"
        raw.mkdir()
        (raw / sample_day_csv.name).write_bytes(sample_day_csv.read_bytes())
        report = clean_archive(raw, tmp_path / "out", rotten_egg_spec=None)
        assert report.years[0].rotten_egg_spec is None

    def test_a_spec_that_matches_nothing_is_still_recorded(
        self, tmp_path: Path, sample_day_csv: Path
    ) -> None:
        raw = tmp_path / "raw"
        raw.mkdir()
        (raw / sample_day_csv.name).write_bytes(sample_day_csv.read_bytes())
        spec = tmp_path / "rotten_eggs.json"
        spec.write_text(
            json.dumps(
                [
                    {
                        "egg_id": 999999,
                        "start_utc": "1999-01-01T00:00:00Z",
                        "end_utc": "1999-01-02T00:00:00Z",
                    }
                ]
            )
        )
        report = clean_archive(raw, tmp_path / "out2", rotten_egg_spec=spec)
        year = report.years[0]
        # Same observable effect as the run above ...
        assert year.rotten_egg_seconds == 0
        # ... and now distinguishable from it.
        assert year.rotten_egg_spec is not None
        assert year.rotten_egg_spec.startswith("rotten_eggs.json:sha256=")
        assert json.loads(year.metadata_path.read_text())["rotten_egg_spec"] == year.rotten_egg_spec


# ---------------------------------------------------------------------------
# Seams round (2026-09-09) — S1, S5, S7
# ---------------------------------------------------------------------------


class TestPayloadMustMatchItsNamedDay:
    """S1 — the join between the two ways this package partitions the same data.

    ``clean_archive`` files a day under the year in its FILENAME; every reader locates rows
    by the year of their TIMESTAMP. ``parse.load_raw_day`` checks the epochs against each
    other and never against the filename, so the two partitions agreed by convention only.
    A violating day did not fail — it was written, counted, and then reachable from neither
    reader.

    Exercised through ``clean_archive``, not against the guard directly
    (``testing_instructions.md`` §2.5: a guard nothing calls is decoration).
    """

    def test_a_day_whose_epochs_leave_its_named_day_is_rejected(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        raw.mkdir()
        # Named 1998-12-31; payload starts at 1999-01-01T00:00:00Z.
        epoch_1999 = int(datetime(1999, 1, 1, tzinfo=timezone.utc).timestamp())
        _write_day(
            raw,
            day=date(1998, 12, 31),
            start_unix=epoch_1999,
            egg_ids=(1,),
            rows=[["100"] for _ in range(120)],
        )
        with pytest.raises(ValueError, match="leave the UTC day"):
            clean_archive(raw_dir=raw, out_dir=tmp_path / "out")

    @staticmethod
    def _midnight(day: date) -> int:
        return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())

    def test_the_last_second_of_the_named_day_is_accepted(self, tmp_path: Path) -> None:
        """The inclusive upper edge. Pins `day_end = day_start + SECONDS_PER_DAY - 1`.

        Added 2026-09-09 by the mutation campaign. The round-4 test used a payload lying
        WHOLLY in the next day, so BOTH halves of the guard's condition fired at once and
        neither was individually pinned: `- 1` -> `+ 1` and `<` -> `>` each survived the
        entire 33-test file. Testing a guard on the one input that motivated it is the
        "ask the producer, not the defect" failure, committed against my own fix.
        """
        raw = tmp_path / "raw"
        raw.mkdir()
        day = date(2001, 6, 1)
        _write_day(
            raw,
            day=day,
            start_unix=self._midnight(day) + SECONDS_PER_DAY - 1,  # 23:59:59
            egg_ids=(1,),
            rows=[["100"]],
        )
        report = clean_archive(raw_dir=raw, out_dir=tmp_path / "out")
        assert report.days_processed == 1

    def test_one_second_past_the_named_day_is_rejected(self, tmp_path: Path) -> None:
        """Kills `day_end ... - 1` -> `+ 1`: only the END half of the condition fires here."""
        raw = tmp_path / "raw"
        raw.mkdir()
        day = date(2001, 6, 1)
        _write_day(
            raw,
            day=day,
            start_unix=self._midnight(day) + SECONDS_PER_DAY - 1,  # starts inside...
            egg_ids=(1,),
            rows=[["100"], ["100"]],  # ...ends at 00:00:00 of the NEXT day
        )
        with pytest.raises(ValueError, match="leave the UTC day"):
            clean_archive(raw_dir=raw, out_dir=tmp_path / "out")

    def test_a_payload_starting_before_the_named_day_is_rejected(self, tmp_path: Path) -> None:
        """Kills `raw.start_unix < day_start` -> `>`: only the START half fires here.

        With the comparison flipped, a day reaching back across midnight passes the guard —
        and `clean_archive` files its earlier rows under the later year, which is the exact
        defect S1 exists to stop.
        """
        raw = tmp_path / "raw"
        raw.mkdir()
        day = date(2001, 6, 1)
        _write_day(
            raw,
            day=day,
            start_unix=self._midnight(day) - 1,  # 23:59:59 of the PREVIOUS day
            egg_ids=(1,),
            rows=[["100"], ["100"]],
        )
        with pytest.raises(ValueError, match="leave the UTC day"):
            clean_archive(raw_dir=raw, out_dir=tmp_path / "out")

    def test_without_the_guard_the_rows_are_reachable_from_no_reader(self, tmp_path: Path) -> None:
        """The consequence, pinned — so the guard is understood as load-bearing.

        Writes the mis-dated day's rows directly under the FILENAME year (what
        ``clean_archive`` did before the guard) and shows the §11 reader, which partitions
        by TIMESTAMP year, cannot see them. Without this the first test reads as a
        formatting preference.
        """
        out = tmp_path / "out"
        out.mkdir()
        stamps = [datetime(1999, 1, 1, 0, 0, s, tzinfo=timezone.utc) for s in range(60)]
        table = pa.Table.from_pandas(
            pd.DataFrame(
                {
                    "timestamp": stamps,
                    "egg_id": [1] * 60,
                    "trial_sum": [100.0] * 60,
                    "out_of_bound": [False] * 60,
                    "rotten": [False] * 60,
                }
            ),
            schema=PARQUET_SCHEMA,
            preserve_index=False,
        )
        pq.write_table(table, out / "1998.parquet")  # filed under the FILENAME year

        arr, eggs = _load_window_array(
            out,
            pd.Timestamp("1999-01-01T00:00:00Z"),
            pd.Timestamp("1999-01-01T00:00:59Z"),
            exclude_out_of_bound=True,
        )
        assert arr.shape == (0, 0) and eggs == []
        # ...while the rows demonstrably exist.
        assert len(pq.read_table(out / "1998.parquet").to_pandas()) == 60


class TestStaleYearOutputsAreRemoved:
    """S5 — ``out_dir`` must be a function of the invocation.

    ``_process_year`` guards both writes on having retained a day and never removed a
    previous run's files, so a year that goes to zero retained days kept the earlier
    archive AND its sidecar — including the K4 ``rotten_egg_spec`` digest, which would then
    name a spec that did not produce the bytes beside it.
    """

    def test_a_year_that_retains_no_day_removes_the_previous_runs_output(
        self, tmp_path: Path
    ) -> None:
        raw, out = tmp_path / "raw", tmp_path / "out"
        raw.mkdir()
        out.mkdir()
        good_day = date(1998, 8, 9)  # not in BAD_DAYS_REMOVED
        _write_day(
            raw,
            day=good_day,
            start_unix=int(datetime(1998, 8, 9, tzinfo=timezone.utc).timestamp()),
            egg_ids=(1,),
            rows=[["100"] for _ in range(60)],
        )
        first = clean_archive(raw_dir=raw, out_dir=out)
        assert first.days_processed == 1
        assert (out / "1998.parquet").exists() and (out / "1998.metadata.json").exists()

        spec = tmp_path / "bad.json"
        spec.write_text(json.dumps({"removed": [good_day.isoformat()]}))
        second = clean_archive(raw_dir=raw, out_dir=out, bad_days_spec=spec)

        assert second.days_processed == 0 and second.days_removed == 1
        assert not (out / "1998.parquet").exists()
        assert not (out / "1998.metadata.json").exists()


class TestBadDaysSpecCarriesProvenance:
    """S7 — the sibling of the K4 rotten-egg field, owed for the same reason.

    A ``bad_days_spec`` override REPLACES the §4.2 list wholesale, so two runs over one raw
    directory can retain disjoint day sets. Before this field their sidecars were byte-
    identical, and the recorded incident the file already carries (F8) is about exactly this
    parameter silently re-admitting the four known-bad 1998 days.
    """

    def test_two_runs_retaining_disjoint_days_no_longer_share_a_sidecar(
        self, tmp_path: Path
    ) -> None:
        raw = tmp_path / "raw"
        raw.mkdir()
        for day in (date(1998, 8, 5), date(1998, 8, 9)):  # first IS pre-registered bad
            _write_day(
                raw,
                day=day,
                start_unix=int(
                    datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()
                ),
                egg_ids=(1,),
                rows=[["100"] for _ in range(60)],
            )

        out_a = tmp_path / "a"
        out_a.mkdir()
        clean_archive(raw_dir=raw, out_dir=out_a)  # §4.2 default drops 1998-08-05

        spec = tmp_path / "bad.json"
        spec.write_text(json.dumps({"removed": ["1998-08-09"]}))
        out_b = tmp_path / "b"
        out_b.mkdir()
        clean_archive(raw_dir=raw, out_dir=out_b, bad_days_spec=spec)

        meta_a = json.loads((out_a / "1998.metadata.json").read_text())
        meta_b = json.loads((out_b / "1998.metadata.json").read_text())

        # The archives retained DISJOINT days...
        days_a = set(pq.read_table(out_a / "1998.parquet").to_pandas()["timestamp"].dt.date)
        days_b = set(pq.read_table(out_b / "1998.parquet").to_pandas()["timestamp"].dt.date)
        assert days_a.isdisjoint(days_b)
        # ...so their sidecars must not be identical.
        assert meta_a != meta_b
        assert meta_a["bad_days_spec"] is None
        assert meta_b["bad_days_spec"] is not None
        assert meta_b["bad_days_spec"].startswith("bad.json:sha256=")


class TestSidecarSpecMatchesTheDataclass:
    """R2 — the sidecar schema in the spec `clean.py` cites as its authority.

    ``YearSummary``'s docstring says it "Mirrors the JSON written to
    ``{YYYY}.metadata.json`` (Phase 1 spec §7)". That mirror had no gate, and it broke
    **twice in two days**: `rotten_egg_spec` left it at ten keys on 2026-09-08, and
    `bad_days_spec` left it at eleven on 2026-09-09 — the second time in the very commit
    whose message observed that the *other* copy's gate had caught the same divergence.
    A claim enforced on one copy and asserted on the other diverges on the unenforced one.

    Scanned against the real document, not a fixture in the shape the parser expects
    (``testing_instructions.md`` §2.8 — the rule earned twice on this same file).
    """

    SPEC = Path(__file__).resolve().parents[2] / "docs" / "phase1_acquisition_spec.md"

    def _spec_sidecar_keys(self) -> list[str]:
        text = self.SPEC.read_text()
        marker = "data/processed/{YYYY}.metadata.json"
        assert marker in text, f"§7 sidecar prose not found in {self.SPEC}"
        block = text[text.index(marker) :]
        start = block.index("```json") + len("```json")
        end = block.index("```", start)
        return list(json.loads(block[start:end]).keys())

    def test_the_scrape_lands_on_the_section_7_block(self) -> None:
        """Asserts what the sibling CANNOT see: which fence the scrape found.

        This replaces an "oracle" that was strictly dominated (review finding V7,
        2026-09-09). Its docstring claimed "if this scrape silently returned [], it would
        pass" — measured, **false**: returning `[]` fails the sibling too, because the
        sibling demands exact set equality. And its `len(keys) >= 10` floor sat at exactly
        the count of the stale states the class exists to catch (ten keys on 2026-09-08,
        eleven on 09-09), so it passed on the real historical defect.

        The failure mode the sibling genuinely cannot see is the scrape landing on a
        *different* ```json fence in the same document — there is another one earlier —
        in which case both tests would fail for a reason nobody could read. This pins the
        location instead of restating the content.
        """
        text = self.SPEC.read_text()
        marker = "data/processed/{YYYY}.metadata.json"
        offset = text.index(marker)
        assert offset < text.index("## 8."), "scrape ran past §7"
        block_start = text.index("```json", offset)
        # NOT `text.index("```json") <= block_start` — `str.index(sub, offset)` is always
        # >= `str.index(sub)`, so that held for every possible document. It was a tautology
        # written to replace a dominated oracle (review finding L4, 2026-09-09). What
        # actually matters is that this is not the FIRST fence: §7's block is preceded by
        # others, so landing on the earliest one would be the silent failure.
        assert text.index("```json") < block_start, "scrape landed on the first fence"
        parsed = json.loads(text[block_start + len("```json") : text.index("```", block_start + 7)])
        # Content unique to the §7 example, so a different fence cannot satisfy this.
        assert parsed["year"] == 1998
        assert parsed["days_removed"] == 4

    def test_the_spec_block_carries_exactly_the_dataclass_keys(self) -> None:
        reference = YearSummary(
            year=0,
            days_processed=0,
            days_removed=0,
            days_short=0,
            total_seconds=0,
            total_egg_seconds=0,
            null_trials=0,
            out_of_bound_trials=0,
            out_of_bound_retained_trials=0,
            rotten_egg_seconds=0,
            out_of_support=(),
            leap_seconds_dropped=0,
            rotten_egg_spec=None,
            bad_days_spec=None,
            unsynchronised_egg_seconds=0,
            active_eggs=(),
            parquet_path=Path("x"),
            metadata_path=Path("x"),
        )
        assert set(self._spec_sidecar_keys()) == set(reference.to_metadata_dict())


class TestFilenameGrammarHasOneHome:
    """R3 — `clean` and `parse` held byte-identical copies of the archive filename regex.

    The divergence is silent in the dangerous direction: `parse` is where format tolerance
    lands, and a day the widened parser accepts is dropped by the unwidened cleaner at
    ``if match is None: continue`` — no warning, no ``days_removed`` increment, nothing in
    ``CleanReport``. Measured (finding R3): a compact-date variant accepted by `parse`
    alone left ``days_processed=1`` covering only the other day, whole suite green. That is
    the inverse of round 4's S1 — a day filed under the *wrong* year — and a day filed
    under *no* year was still silent.
    """

    def test_both_modules_bind_to_the_shared_pattern_rather_than_recompiling(self) -> None:
        """Asserted on the SOURCE, because identity cannot see this.

        ``re.compile`` consults ``re._cache``, so recompiling a byte-identical pattern
        returns the SAME object: ``clean._FILENAME_RE is DAILY_FILENAME_RE`` is ``True``
        even when `clean.py` declares its own ``re.compile(...)`` of the same string. The
        first version of this test asserted exactly that and survived restoring the
        duplicate — the same shape as the ``0.05`` tolerance pin that CPython's float
        deduplication made vacuous (``testing_instructions.md`` §2.2). What is being pinned
        is a binding, not an object.
        """
        import inspect

        from gcpsig.acquisition import clean as clean_mod
        from gcpsig.acquisition import parse as parse_mod

        for module in (clean_mod, parse_mod):
            source = inspect.getsource(module)
            line = next(ln for ln in source.splitlines() if ln.startswith("_FILENAME_RE: Final"))
            assert line.endswith("= DAILY_FILENAME_RE"), (
                f"{module.__name__} re-declares the filename grammar: {line!r}"
            )

    def test_the_pattern_still_accepts_and_rejects_what_the_archive_does(self) -> None:
        """The oracle: identity alone would pass if both were bound to a broken pattern."""
        from gcpsig.acquisition._gcp_format import DAILY_FILENAME_RE

        assert DAILY_FILENAME_RE.match("basketdata-1998-08-21.csv")
        assert DAILY_FILENAME_RE.match("basketdata-1998-08-21.csv.gz")
        assert not DAILY_FILENAME_RE.match("basketdata-1998-8-21.csv")
        assert not DAILY_FILENAME_RE.match("basketdata-19980821.csv")
        assert not DAILY_FILENAME_RE.match("basketdata-1998-08-21.txt")


# ---------------------------------------------------------------------------
# Values outside the Binomial(200, ½) support, and leap seconds (amendment 2026-10-08, sixth)
# ---------------------------------------------------------------------------


def test_a_trial_sum_outside_the_support_is_nulled_and_counted(tmp_path: Path) -> None:
    """§4.2: a value no draw can produce is a corrupt byte, nulled; in-range deviants are kept.

    Oracle: the support of Binomial(200, ½) is 0-200 inclusive, so -1, 201 and 20000 are
    nulled and 0, 200 and the out-of-bound 150 are kept. Before 2026-10-08 one cell of 20000
    moved a composite from Z = 1.51 to 38.47 (registry ``s1-trial-sum-support-bound``).
    """
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_dir = tmp_path / "out"
    values = [["-1", "100"], ["0", "100"], ["200", "100"], ["201", "100"], ["150", "20000"]]
    _write_day(raw_dir, day=date(2001, 1, 1), start_unix=978_307_200, egg_ids=(2, 1), rows=values)
    report = clean_archive(raw_dir, out_dir)

    df = _read_year(out_dir, 2001).sort_values(["timestamp", "egg_id"]).reset_index(drop=True)
    egg2 = df[df["egg_id"] == 2]["trial_sum"].tolist()
    egg1 = df[df["egg_id"] == 1]["trial_sum"].tolist()
    assert [v if v == v else None for v in egg2] == [None, 0.0, 200.0, None, 150.0]
    assert [v if v == v else None for v in egg1] == [100.0, 100.0, 100.0, 100.0, None]
    assert df[df["egg_id"] == 2]["out_of_bound"].tolist() == [False, True, True, False, True]
    assert not df[df["egg_id"] == 1]["out_of_bound"].any()

    meta = json.loads(report.years[0].metadata_path.read_text())
    assert meta["out_of_support"] == [["2001-01-01", 1, 1], ["2001-01-01", 2, 2]]
    assert report.out_of_support_trials == 3
    assert meta["null_trials"] == 3


def test_a_leap_second_is_counted_through_the_cleaner(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    end = 1_341_100_799  # 2012-06-30 23:59:59 UTC
    lines = [
        '10,4,200,"Trial size"',
        '11,1,1,"Eggs reporting"',
        f'11,2,{end - 2},"Start time"',
        f'11,3,{end},"End time"',
        '11,4,4,"Seconds of data"',
        '12,"gmtime",,1',
        f"13,{end - 2},,100",
        f"13,{end - 1},,101",
        f"13,{end},,102",
        f"13,{end},,199",
    ]
    (raw_dir / "basketdata-2012-06-30.csv").write_text("\n".join(lines) + "\n")
    report = clean_archive(raw_dir, tmp_path / "out")
    assert report.leap_seconds_dropped == 1
    assert json.loads(report.years[0].metadata_path.read_text())["leap_seconds_dropped"] == 1
    assert report.total_seconds == 3
