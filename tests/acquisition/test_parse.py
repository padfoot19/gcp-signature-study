"""Tests for ``gcpsig.acquisition.parse``."""

from __future__ import annotations

import gzip
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.acquisition import RawDayData, load_raw_day
from gcpsig.acquisition._gcp_format import (
    BAD_DAYS_REMOVED,
    SECONDS_PER_DAY,
)

# ---------------------------------------------------------------------------
# Tests against the committed 1998-08-21 fixture
# ---------------------------------------------------------------------------


def test_parse_sample_basic_metadata(sample_day_csv: Path) -> None:
    """Header fields parse to the values stamped in the fixture."""
    raw = load_raw_day(sample_day_csv)
    assert isinstance(raw, RawDayData)
    assert raw.day == date(1998, 8, 21)
    assert raw.start_unix == 903_657_600
    assert raw.end_unix == 903_743_999
    assert raw.seconds_of_data == SECONDS_PER_DAY
    assert raw.day_type == "full"


def test_parse_sample_egg_ids_preserve_column_order(sample_day_csv: Path) -> None:
    """Egg-ID tuple matches the type-12 line column order.

    NOTE (review finding F4, 2026-09-09): this test does NOT discriminate column order
    from numerical sort — the real fixture's IDs are `(1, 28, 37, 1003)`, already
    ascending, so `tuple(sorted(...))` passes it and all 49 tests in this file. The clause
    IS pinned, by `test_clean.py::test_egg_ids_are_sorted_within_each_timestamp`, which
    uses the header `(1003, 1, 28)` and kills that mutant. This assertion checks the
    fixture's IDs are read at all; the ordering claim is defended 470 lines away in
    another file, and the sentence below used to imply otherwise."""
    raw = load_raw_day(sample_day_csv)
    assert raw.egg_ids == (1, 28, 37, 1003)
    assert raw.n_eggs == 4


def test_parse_sample_array_shapes_and_dtypes(sample_day_csv: Path) -> None:
    """timestamps is int64 and trial_sums is float32 with the declared shape."""
    raw = load_raw_day(sample_day_csv)
    assert raw.timestamps.dtype == np.int64
    assert raw.trial_sums.dtype == np.float32
    assert raw.timestamps.shape == (SECONDS_PER_DAY,)
    assert raw.trial_sums.shape == (SECONDS_PER_DAY, raw.n_eggs)
    assert raw.n_seconds == SECONDS_PER_DAY


def test_parse_sample_first_and_last_seconds(sample_day_csv: Path) -> None:
    """First and last type-13 records reproduce verbatim."""
    raw = load_raw_day(sample_day_csv)
    assert int(raw.timestamps[0]) == 903_657_600
    assert int(raw.timestamps[-1]) == 903_743_999
    np.testing.assert_array_equal(raw.trial_sums[0], np.array([100, 95, 102, 94], dtype=np.float32))
    # Last second of the fixture: egg 1003 reports null (trailing empty field).
    last_row = raw.trial_sums[-1]
    np.testing.assert_array_equal(last_row[:3], np.array([104, 101, 101], dtype=np.float32))
    assert np.isnan(last_row[3])


def test_parse_sample_timestamps_are_monotonic_one_per_second(sample_day_csv: Path) -> None:
    """Timestamps step exactly one second at every record."""
    raw = load_raw_day(sample_day_csv)
    diffs = np.diff(raw.timestamps)
    assert int(diffs.min()) == 1
    assert int(diffs.max()) == 1


def test_parse_sample_null_field_count_matches_documented(sample_day_csv: Path) -> None:
    """null_count counts every empty trial field (28,650 in the fixture).

    The Phase 1 spec quotes the 25,860 figure for *seconds with at least one
    null among the four eggs*; this test additionally verifies that derived
    statistic on the parsed array.
    """
    raw = load_raw_day(sample_day_csv)
    assert raw.null_count == 28_650
    seconds_with_any_null = int(np.isnan(raw.trial_sums).any(axis=1).sum())
    assert seconds_with_any_null == 25_860


def test_parse_sample_zero_is_not_null(sample_day_csv: Path) -> None:
    """Trial sums of 0 (if any) survive parsing as 0.0, not NaN."""
    raw = load_raw_day(sample_day_csv)
    # The fixture itself may not contain any 0s; the invariant under test is
    # that NaN flags only empty fields. We verify by counting NaN against an
    # equivalent text-level scan.
    n_nan = int(np.isnan(raw.trial_sums).sum())
    n_empty_text = sum(
        1
        for line in sample_day_csv.read_text().splitlines()
        if line.startswith("13,")
        for cell in line.split(",")[3:7]
        if cell.strip() == ""
    )
    assert n_nan == n_empty_text


# ---------------------------------------------------------------------------
# Synthetic-input tests for behaviour we cannot exercise via the 1998-08-21 fixture
# ---------------------------------------------------------------------------


def _write_synthetic_day(
    path: Path,
    *,
    day: date,
    start_unix: int,
    egg_ids: tuple[int, ...],
    rows: list[list[str]],
    trial_size: int = 200,
    include_human_ts: bool = False,
) -> Path:
    """Construct a minimal valid GCP daily CSV.

    ``rows`` provides per-second trial-sum cells for each egg, in the same
    order as ``egg_ids``. Empty strings represent null trials.
    ``trial_size`` controls the value emitted for the type-10 field 4 line
    (defaults to the spec-required 200; override for negative tests).
    ``include_human_ts`` switches the type-13 lines from the older
    ``13,<epoch>,,<cells>`` form to the newer ``13,<epoch>,"<ts>",<cells>``
    form with a UTC human-readable timestamp populated from the epoch.
    """
    n_seconds = len(rows)
    end_unix = start_unix + n_seconds - 1
    lines: list[str] = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        f'10,4,{trial_size},"Trial size"',
        f'11,1,{len(egg_ids)},"Eggs reporting"',
        f'11,2,{start_unix},"Start time"',
        f'11,3,{end_unix},"End time"',
        f'11,4,{n_seconds},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(e) for e in egg_ids),
    ]
    for offset, cells in enumerate(rows):
        epoch = start_unix + offset
        if include_human_ts:
            human = datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            lines.append(f'13,{epoch},"{human}",' + ",".join(cells))
        else:
            lines.append(f"13,{epoch},," + ",".join(cells))
    text = "\n".join(lines) + "\n"
    target = path / f"basketdata-{day.isoformat()}.csv"
    target.write_text(text)
    return target


def test_parse_synthetic_short_day_is_flagged(tmp_path: Path) -> None:
    day = date(1998, 8, 11)  # documented-short day
    path = _write_synthetic_day(
        tmp_path,
        day=day,
        start_unix=900_000_000,
        egg_ids=(1, 28),
        rows=[["100", "97"], ["", "103"], ["88", "112"]],
    )
    raw = load_raw_day(path)
    assert raw.seconds_of_data == 3
    assert raw.day_type == "short"
    assert raw.null_count == 1
    assert np.isnan(raw.trial_sums[1, 0])
    assert raw.trial_sums[1, 1] == 103.0


def test_parse_synthetic_removed_day_classified_as_removed(tmp_path: Path) -> None:
    day = next(iter(BAD_DAYS_REMOVED))
    path = _write_synthetic_day(
        tmp_path,
        day=day,
        start_unix=902_000_000,
        egg_ids=(1,),
        rows=[["100"], ["99"]],
    )
    raw = load_raw_day(path)
    assert raw.day == day
    assert raw.day_type == "removed"


def test_parse_synthetic_zero_is_kept_distinct_from_null(tmp_path: Path) -> None:
    day = date(2001, 1, 1)
    path = _write_synthetic_day(
        tmp_path,
        day=day,
        start_unix=978_307_200,
        egg_ids=(1,),
        rows=[["0"], [""]],
    )
    raw = load_raw_day(path)
    assert raw.trial_sums[0, 0] == 0.0
    assert np.isnan(raw.trial_sums[1, 0])
    assert raw.null_count == 1


def test_parse_invalid_filename_raises(tmp_path: Path) -> None:
    bad = tmp_path / "not-a-basketdata-file.csv"
    bad.write_text("13,0,,100\n")
    with pytest.raises(ValueError, match="basketdata"):
        load_raw_day(bad)


def test_parse_missing_type12_raises(tmp_path: Path) -> None:
    path = tmp_path / "basketdata-2001-01-02.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,978393600,"Start time"',
                '11,3,978393600,"End time"',
                '11,4,1,"Seconds of data"',
                "13,978393600,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="type-12"):
        load_raw_day(path)


@pytest.mark.parametrize("missing_field", [1, 2, 3, 4])
def test_parse_missing_required_type11_field_names_that_field(
    tmp_path: Path, missing_field: int
) -> None:
    """Each of type-11 fields 1-4 is required, and the message names the absent one.

    ``load_raw_day`` documents ``ValueError`` "if a required record (type-11
    fields 1-4 ...) is missing", but no fixture in the suite had a truncated
    header, so the ``for required_field in (1, 2, 3, 4)`` check was never
    evaluated against an absent field. Any single entry could have been dropped
    from that tuple and the only symptom would have been a ``KeyError``
    traceback out of ``_to_int`` a few lines later instead of the documented
    ``ValueError`` — the file would still be rejected, but for the wrong reason
    and with no indication of which header field is missing.
    """
    header = {
        1: '11,1,1,"Eggs reporting"',
        2: '11,2,978307200,"Start time"',
        3: '11,3,978307200,"End time"',
        4: '11,4,1,"Seconds of data"',
    }
    path = tmp_path / "basketdata-2001-01-01.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                *[line for field, line in sorted(header.items()) if field != missing_field],
                '12,"gmtime",,1',
                "13,978307200,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match=f"missing type-11 field {missing_field}"):
        load_raw_day(path)


def test_parse_type11_record_without_its_description_column_is_accepted(tmp_path: Path) -> None:
    """``11,<field>,<value>`` — three columns — is the shortest legal type-11 record.

    The parser reads only columns 2 and 3 of a type-11 line; the quoted
    description ("Eggs reporting", ...) is a human comment it never looks at.
    Every basket file in the suite (including the 1998-08-21 archive fixture,
    whose type-11 lines carry 4 or 5 columns) sat well clear of that boundary,
    so the ``len(row) < 3`` guard could have been widened to ``< 4`` — rejecting
    a legal record as truncated — with nothing to notice.
    """
    path = tmp_path / "basketdata-2001-01-07.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                "11,1,1",
                "11,2,978825600",
                "11,3,978825601",
                "11,4,2",
                '12,"gmtime",,1',
                "13,978825600,,100",
                "13,978825601,,99",
                "",
            ]
        )
    )
    raw = load_raw_day(path)
    assert raw.egg_ids == (1,)
    assert raw.seconds_of_data == 2
    assert raw.start_unix == 978_825_600
    assert raw.end_unix == 978_825_601


def test_parse_type11_record_missing_its_value_column_raises(tmp_path: Path) -> None:
    """Two columns is one short of legal: ``11,4`` carries a field number but no value.

    The tightest violating case for the same guard the previous test pins from
    the legal side.
    """
    path = tmp_path / "basketdata-2001-01-08.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,978912000,"Start time"',
                '11,3,978912000,"End time"',
                "11,4",
                '12,"gmtime",,1',
                "13,978912000,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="type-11 record has fewer than 3 columns"):
        load_raw_day(path)


def test_parse_type13_row_of_empty_cells_is_all_null(tmp_path: Path) -> None:
    """A null second is FULL-WIDTH empty cells — not a truncated row.

    Rewritten 2026-09-09 (review finding I5). This test asserted that ``13,<epoch>,`` —
    three columns, no trial fields at all — parses as an all-null second, on the reading
    that §4.2's "Empty fields denote null trials" licenses padding a short row. Measured
    against the one real archive day, that is not a shape the archive produces: **all
    86,400 type-13 rows are exactly 7 columns** (3 + 4 eggs), and the day's 28,650 nulls
    are empty CELLS inside full-width rows. There are zero short rows and zero all-null
    rows.

    So the two cases are different facts and are now asserted separately: an empty cell is
    a null trial (§4.2, unchanged), and a row narrower than the declared egg count is a
    format violation. Leniency in the second let a whole day of 3-column lines read as a
    legitimate 86,400-second day of pure nulls, which §4.2 would then treat as a network
    outage rather than a malformed file.
    """
    path = tmp_path / "basketdata-2001-01-09.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,2,"Eggs reporting"',
                '11,2,978998400,"Start time"',
                '11,3,978998401,"End time"',
                '11,4,2,"Seconds of data"',
                '12,"gmtime",,1,28',
                "13,978998400,,100,99",
                "13,978998401,,,",  # full width, both cells empty = both eggs null
                "",
            ]
        )
    )
    raw = load_raw_day(path)
    assert raw.trial_sums.shape == (2, 2)
    np.testing.assert_array_equal(raw.trial_sums[0], np.array([100.0, 99.0], dtype=np.float32))
    assert np.isnan(raw.trial_sums[1]).all(), "empty cells must still read as null trials"
    assert raw.null_count == 2


def test_parse_type13_row_narrower_than_the_egg_count_is_rejected(tmp_path: Path) -> None:
    """The other half of I5: a MISSING field is not an empty one.

    The archive never writes a short type-13 row (measured: 86,400 of 86,400 at full
    width), so a narrow row is a malformed file, not a null second. Both directions are
    checked — the pad direction turned unread data into the §4.2 null stratum, and the
    slice direction dropped a whole egg's column for the day with no diagnostic.
    """
    header = [
        '10,4,200,"Trial size"',
        '11,1,2,"Eggs reporting"',
        '11,2,978998400,"Start time"',
        '11,3,978998400,"End time"',
        '11,4,1,"Seconds of data"',
        '12,"gmtime",,1,28',
    ]
    narrow = tmp_path / "basketdata-2001-01-09.csv"
    narrow.write_text("\n".join([*header, "13,978998400,", ""]))
    with pytest.raises(ValueError, match="trial value"):
        load_raw_day(narrow)

    wide = tmp_path / "basketdata-2001-01-10.csv"
    wide.write_text("\n".join([*header, "13,978998400,,100,99,900", ""]))
    with pytest.raises(ValueError, match="trial value"):
        load_raw_day(wide)


def test_parse_type13_row_without_the_human_timestamp_column_raises(tmp_path: Path) -> None:
    """``13,<epoch>`` — two columns — is short of the three the format guarantees."""
    path = tmp_path / "basketdata-2001-01-10.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,979084800,"Start time"',
                '11,3,979084800,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979084800",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="type-13 record has fewer than 3 columns"):
        load_raw_day(path)


@pytest.mark.parametrize(
    ("skew_seconds", "accepted"),
    [(-2, False), (-1, True), (0, True), (1, True), (2, False)],
)
def test_parse_human_readable_timestamp_tolerance_is_exactly_one_second(
    tmp_path: Path, skew_seconds: int, accepted: bool
) -> None:
    """Column 3 may disagree with the epoch by one second in either direction, not two.

    ``load_raw_day`` documents rejection "by more than one second". The only
    disagreeing fixture in the suite was a *positive* one-hour skew, which
    locates neither end of the tolerance: the bound could have moved to 0 or 2
    seconds unnoticed, and the ``abs()`` that makes the check two-sided could
    have been dropped, because no fixture put column 3 *behind* the epoch.
    """
    epoch = 1_234_567_890
    human = datetime.fromtimestamp(epoch + skew_seconds, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    path = tmp_path / "basketdata-2009-02-16.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                f'11,2,{epoch},"Start time"',
                f'11,3,{epoch},"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                f'13,{epoch},"{human}",100',
                "",
            ]
        )
    )
    if accepted:
        raw = load_raw_day(path)
        assert int(raw.timestamps[0]) == epoch
        assert raw.trial_sums[0, 0] == 100.0
    else:
        with pytest.raises(ValueError, match="disagrees with epoch"):
            load_raw_day(path)


def test_parse_eggs_reporting_mismatch_raises(tmp_path: Path) -> None:
    path = tmp_path / "basketdata-2001-01-03.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,3,"Eggs reporting"',  # claims 3
                '11,2,978480000,"Start time"',
                '11,3,978480000,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1,28',  # but only 2 listed
                "13,978480000,,100,99",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="eggs reporting"):
        load_raw_day(path)


def test_parse_egg_ids_start_at_column_four_not_column_three(tmp_path: Path) -> None:
    """The type-12 egg list begins at column 4; column 3 is never an egg ID.

    ``docs/phase1_acquisition_spec.md`` §4 states the layout positionally —
    "columns 4 onward are the egg IDs" — so the offset is fixed by the format,
    not by column 3 happening to be blank. Every real file we hold leaves it
    blank, and the ``cell != ""`` filter downstream means a one-column slice
    error would be invisible on all of them. This probes the offset directly
    with a *numeric* column 3, which the filter cannot absorb: reading from
    column 3 would silently prepend 99 to the egg list, and every type-13 row
    would then be attributed to the wrong egg.
    """
    path = tmp_path / "basketdata-2001-01-05.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,2,"Eggs reporting"',
                '11,2,978652800,"Start time"',
                '11,3,978652800,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",99,1,28',  # column 3 populated, not an egg ID
                "13,978652800,,100,99",
                "",
            ]
        )
    )
    assert load_raw_day(path).egg_ids == (1, 28)


def test_parse_inconsistent_seconds_of_data_raises(tmp_path: Path) -> None:
    path = tmp_path / "basketdata-2001-01-04.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,978566400,"Start time"',
                '11,3,978566401,"End time"',
                '11,4,5,"Seconds of data"',  # claims 5 but only 2 records follow
                '12,"gmtime",,1',
                "13,978566400,,100",
                "13,978566401,,98",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="seconds of data"):
        load_raw_day(path)


def test_parse_unexpected_trial_size_raises(tmp_path: Path) -> None:
    """A type-10 ``Trial size`` other than 200 is rejected and names the file."""
    path = _write_synthetic_day(
        tmp_path,
        day=date(2001, 1, 6),
        start_unix=978_739_200,
        egg_ids=(1,),
        rows=[["100"]],
        trial_size=199,
    )
    with pytest.raises(ValueError, match="trial size is 199") as excinfo:
        load_raw_day(path)
    assert str(path) in str(excinfo.value)


def test_parse_human_readable_timestamp_matches_epoch(tmp_path: Path) -> None:
    """Newer-format type-13 lines parse cleanly when column 3 agrees with column 2."""
    path = _write_synthetic_day(
        tmp_path,
        day=date(2009, 2, 13),
        start_unix=1_234_567_890,
        egg_ids=(1, 28),
        rows=[["100", "97"], ["99", "103"]],
        include_human_ts=True,
    )
    raw = load_raw_day(path)
    assert raw.n_seconds == 2
    assert int(raw.timestamps[0]) == 1_234_567_890
    assert raw.trial_sums[1, 1] == 103.0


def test_parse_human_readable_timestamp_mismatch_raises(tmp_path: Path) -> None:
    """A type-13 column-3 timestamp that disagrees with the epoch is rejected."""
    path = tmp_path / "basketdata-2009-02-14.csv"
    # Epoch 1_234_567_890 is "2009-02-13 23:31:30" UTC; column 3 here is one
    # hour ahead, well beyond the one-second tolerance.
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,1234567890,"Start time"',
                '11,3,1234567890,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                '13,1234567890,"2009-02-14 00:31:30",100',
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="disagrees with epoch"):
        load_raw_day(path)


def test_parse_human_readable_timestamp_malformed_raises(tmp_path: Path) -> None:
    """A non-empty column 3 that cannot be parsed as ``YYYY-MM-DD HH:MM:SS`` is rejected."""
    path = tmp_path / "basketdata-2009-02-15.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,1234567890,"Start time"',
                '11,3,1234567890,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                '13,1234567890,"not a timestamp",100',
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="does not match"):
        load_raw_day(path)


def test_parse_non_integer_trial_sum_raises(tmp_path: Path) -> None:
    path = tmp_path / "basketdata-2001-01-05.csv"
    path.write_text(
        "\n".join(
            [
                '11,1,1,"Eggs reporting"',
                '11,2,978652800,"Start time"',
                '11,3,978652800,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,978652800,,abc",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="non-integer trial sum"):
        load_raw_day(path)


# ---------------------------------------------------------------------------
# .csv.gz input — parser transparently decompresses (Phase 1 download policy)
# ---------------------------------------------------------------------------


def test_parse_synthetic_gzipped_input_round_trips(tmp_path: Path) -> None:
    """A ``basketdata-YYYY-MM-DD.csv.gz`` file decompresses cleanly through ``load_raw_day``."""
    text = "\n".join(
        [
            '10,4,200,"Trial size"',
            '11,1,2,"Eggs reporting"',
            '11,2,1577836800,"Start time"',
            '11,3,1577836801,"End time"',
            '11,4,2,"Seconds of data"',
            '12,"gmtime",,1,28',
            "13,1577836800,,100,99",
            "13,1577836801,,98,",
            "",
        ]
    )
    target = tmp_path / "basketdata-2020-01-01.csv.gz"
    with gzip.open(target, "wt", encoding="utf-8", newline="") as fh:
        fh.write(text)

    raw = load_raw_day(target)
    assert raw.day == date(2020, 1, 1)
    assert raw.n_eggs == 2
    assert raw.n_seconds == 2
    assert raw.day_type == "short"  # 2 seconds, well below 86,400
    np.testing.assert_array_equal(raw.trial_sums[0], np.array([100.0, 99.0], dtype=np.float32))
    assert raw.trial_sums[1, 0] == 98.0
    assert np.isnan(raw.trial_sums[1, 1])
    assert raw.null_count == 1


def test_parse_type10_record_without_its_description_column_still_validates_trial_size(
    tmp_path: Path,
) -> None:
    """``10,4,199`` — three columns — is the shortest legal type-10 record, and it is still checked.

    The type-11 and type-13 versions of this boundary are pinned above; the
    type-10 one was not, and it is the one that matters most. Every basket file
    in the suite — the 1998-08-21 archive fixture included — writes type-10 with
    four columns (``10,4,200,"Trial size"``), so the ``len(row) < 3`` early
    return in ``_check_format_meta`` never fired and could be widened to
    ``<= 3`` or ``< 4`` with nothing to notice. Widened, a file whose type-10
    line omits the human-readable label skips the ``TRIAL_SIZE`` check
    altogether — and 200 bits per trial is exactly what licenses the mean of
    100 and variance of 50 that every Phase-1 z-score divides by. A silently
    unvalidated trial size is a silently wrong cumulative Z.
    """
    path = tmp_path / "basketdata-2001-01-10.csv"
    path.write_text(
        "\n".join(
            [
                "10,4,199",  # three columns: field number, value, no label
                '11,1,1,"Eggs reporting"',
                '11,2,979084800,"Start time"',
                '11,3,979084800,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979084800,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="trial size is 199"):
        load_raw_day(path)


def test_parse_type10_trial_size_record_without_a_value_raises(tmp_path: Path) -> None:
    """``10,4`` carries the trial-size field number and no value — that must NOT pass.

    This test previously asserted the opposite, and its own docstring shows how: it argued
    that because "other type-10 fields are accepted-and-ignored", a truncated **field-4**
    line must be too. Those are different claims. Fields 1-3 carry nothing the parser
    depends on; field 4 carries the ``200``-trial fold that ``(x - 100)/sqrt(50)`` assumes,
    and a line omitting it is exactly the case where the constant cannot be checked.
    Accepting it silently skipped the only validation of ``TRIAL_SIZE`` in the codebase
    (review finding F13, 2026-08-25).

    The ``IndexError`` the old guard protected against is still handled — see
    ``test_parse_truncated_non_trial_size_type10_field_is_ignored``, which keeps that
    leniency where it belongs.
    """
    path = tmp_path / "basketdata-2001-01-11.csv"
    path.write_text(
        "\n".join(
            [
                "10,4",  # the trial-size field number, with nothing to validate
                '11,1,1,"Eggs reporting"',
                '11,2,979171200,"Start time"',
                '11,3,979171200,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979171200,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError):
        load_raw_day(path)


def test_parse_truncated_trial_size_line_raises_even_when_a_good_one_exists(
    tmp_path: Path,
) -> None:
    """Discriminates the field-4 length guard from the missing-record guard.

    Both raise ``ValueError``, so a test that merely asserts the type cannot tell them
    apart — measured: bypassing the field-4 length check left every test in this file
    green, because the missing-record check fired instead and raised the same class
    (``docs/testing_instructions.md`` §2.6, the third instance this round).

    The discriminator is structural, not textual: a **valid** ``10,4,200`` line is present,
    so ``saw_trial_size`` is already true and the missing-record guard cannot fire. If the
    truncated line is still rejected, it is the field-4 length guard doing it.
    """
    path = tmp_path / "basketdata-2001-01-13.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',  # valid — the missing-record guard cannot fire
                "10,4",  # truncated: no value to check
                '11,1,1,"Eggs reporting"',
                '11,2,979344000,"Start time"',
                '11,3,979344000,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979344000,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError):
        load_raw_day(path)


def test_parse_type10_record_with_no_field_number_raises(tmp_path: Path) -> None:
    """A one-column ``10`` line: the ``len(row) < 2`` guard, which nothing else reaches.

    Its sibling :func:`_consume_day_meta` raises on the same condition for type-11; this
    parser used to ``return`` instead, so a malformed type-10 line was silently accepted
    while every other malformed field raises with ``{path}:{line_no}`` context.
    """
    path = tmp_path / "basketdata-2001-01-14.csv"
    path.write_text(
        "\n".join(
            [
                "10",  # no field number at all
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,979430400,"Start time"',
                '11,3,979430400,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979430400,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError):
        load_raw_day(path)


def test_parse_file_with_no_trial_size_record_at_all_raises(tmp_path: Path) -> None:
    """Nothing required a type-10 trial-size record to exist.

    So the constant the entire z-scale rests on could go unasserted simply by being absent,
    while ``load_raw_day``'s own docstring lists "if the type-10 Trial size field is not
    200" among its ``ValueError`` conditions and type-11 fields 1-4 are already required.
    On a file with a different fold width, ``z_score``'s hard-coded ``(x - 100)/sqrt(50)``
    would mis-scale every z, network average and signature for that day with no diagnostic.
    """
    path = tmp_path / "basketdata-2001-01-15.csv"
    path.write_text(
        "\n".join(
            [
                '10,1,10,"Samples per record"',  # type-10 present, but never field 4
                '11,1,1,"Eggs reporting"',
                '11,2,979516800,"Start time"',
                '11,3,979516800,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979516800,,100",
                "",
            ]
        )
    )
    with pytest.raises(ValueError):
        load_raw_day(path)


def test_parse_truncated_non_trial_size_type10_field_is_ignored(tmp_path: Path) -> None:
    """The leniency the old test was reaching for, kept where it is correct.

    ``10,3`` is a truncated *Records per packet* line — nothing downstream reads it, and it
    must not raise ``IndexError`` off the end of the row. A well-formed field-4 record is
    present, so the trial size is still verified.
    """
    path = tmp_path / "basketdata-2001-01-12.csv"
    path.write_text(
        "\n".join(
            [
                "10,3",  # truncated, but not the field anything depends on
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                '11,2,979257600,"Start time"',
                '11,3,979257600,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1',
                "13,979257600,,100",
                "",
            ]
        )
    )
    raw = load_raw_day(path)
    assert raw.egg_ids == (1,)
    assert raw.seconds_of_data == 1


class TestRawDayDataIdentity:
    """``frozen=True, eq=False`` left ``object.__eq__`` in place (review finding F7).

    The same shape as :class:`gcpsig.paths.window.Window`: the generated ``__eq__`` would
    raise on the array fields' truth value, ``eq=False`` stopped that, and equality silently
    became identity — so two byte-identical parses of the same file compared unequal and any
    memo keyed on one would never hit. No PRODUCTION module compares a ``RawDayData``; this closes
    the trap rather than a live defect.
    """

    @staticmethod
    def _day(**over: object) -> RawDayData:
        sums = np.full((3, 2), 100.0, dtype=np.float32)
        sums[1, 0] = np.nan
        base: dict[str, object] = {
            "day": date(2020, 1, 1),
            "start_unix": 1_577_836_800,
            "end_unix": 1_577_836_802,
            "seconds_of_data": 3,
            "egg_ids": (1, 2),
            "timestamps": np.arange(1_577_836_800, 1_577_836_803, dtype=np.int64),
            "trial_sums": sums,
            "day_type": "short",
            "null_count": 1,
        }
        base.update(over)
        return RawDayData(**base)  # type: ignore[arg-type]

    def test_equal_content_compares_equal_and_hashes_together(self) -> None:
        a, b = self._day(), self._day()
        assert a == b
        assert hash(a) == hash(b)
        assert len({a, b}) == 1

    def test_differing_content_compares_unequal(self) -> None:
        """Including a difference only in the arrays, which the metadata hash cannot see."""
        other = np.full((3, 2), 100.0, dtype=np.float32)
        other[1, 0] = np.nan
        other[0, 0] = 99.0
        assert self._day() != self._day(trial_sums=other)
        assert self._day() != self._day(day_type="full")
        assert self._day() != "not a day"


def test_duplicate_egg_ids_in_the_type12_header_are_rejected(tmp_path: Path) -> None:
    """I8 — the chunk-1 `egg_ids` defect at its origin.

    `load_raw_day`'s count check compares type-11 field 1 against `len(egg_ids)`, a
    DUPLICATE-RETAINING tuple length, so a header listing egg 28 twice with `11,1,2`
    satisfied it. Measured downstream: `clean._build_day_table` emitted two parquet rows per
    (timestamp, egg_id); `total_egg_seconds` counted 8 for four seconds while `active_eggs`
    — a set — counted one egg; and `build_window`'s pivot silently discarded one of the two
    value columns with no diagnostic. Two reported counters over the same day disagreed by
    the duplication factor.
    """
    path = tmp_path / "basketdata-2001-01-09.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,2,"Eggs reporting"',
                '11,2,978998400,"Start time"',
                '11,3,978998400,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,28,28',
                "13,978998400,,110,190",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="duplicate egg ID"):
        load_raw_day(path)


def test_distinct_egg_ids_are_still_accepted(tmp_path: Path) -> None:
    """The oracle: the uniqueness check must not reject an ordinary header."""
    path = tmp_path / "basketdata-2001-01-10.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,2,"Eggs reporting"',
                '11,2,978998400,"Start time"',
                '11,3,978998400,"End time"',
                '11,4,1,"Seconds of data"',
                '12,"gmtime",,1,28',
                "13,978998400,,110,190",
                "",
            ]
        )
    )
    assert load_raw_day(path).egg_ids == (1, 28)


def test_non_monotone_epochs_are_rejected(tmp_path: Path) -> None:
    """S3 — `timestamps` promised only dtype and shape; `clean` asserted sortedness as fact.

    Measured before the fix: a day with one second DUPLICATED and one MISSING parsed
    cleanly and wrote 120 parquet rows carrying only 118 distinct (timestamp, egg_id)
    keys, because `pivot_table(aggfunc="first")` drops one of each pair. The sidecar then
    said `total_egg_seconds = 120` while the window saw 118 and coverage read 0.9833 for a
    day everything upstream called complete — and that coverage is what §4.5 criterion 5
    matches on.
    """
    base = 978998400
    header = [
        '10,4,200,"Trial size"',
        '11,1,1,"Eggs reporting"',
        f'11,2,{base},"Start time"',
        f'11,3,{base + 3},"End time"',
        '11,4,4,"Seconds of data"',
        '12,"gmtime",,1',
    ]
    # second 1 duplicated, second 2 missing — count and endpoints all still agree
    dupe = tmp_path / "basketdata-2001-01-09.csv"
    dupe.write_text(
        "\n".join(
            [
                *header,
                f"13,{base},,100",
                f"13,{base + 1},,101",
                f"13,{base + 1},,102",
                f"13,{base + 3},,103",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        load_raw_day(dupe)

    # a reversed middle block — the case that made clean.py's sortedness sentence false
    rev = tmp_path / "basketdata-2001-01-10.csv"
    rev.write_text(
        "\n".join(
            [
                *header,
                f"13,{base},,100",
                f"13,{base + 2},,102",
                f"13,{base + 1},,101",
                f"13,{base + 3},,103",
                "",
            ]
        )
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        load_raw_day(rev)


def test_a_contiguous_day_is_still_accepted(tmp_path: Path) -> None:
    """The oracle: the monotonicity check must not reject an ordinary day."""
    base = 978998400
    path = tmp_path / "basketdata-2001-01-11.csv"
    path.write_text(
        "\n".join(
            [
                '10,4,200,"Trial size"',
                '11,1,1,"Eggs reporting"',
                f'11,2,{base},"Start time"',
                f'11,3,{base + 3},"End time"',
                '11,4,4,"Seconds of data"',
                '12,"gmtime",,1',
                *[f"13,{base + i},,10{i}" for i in range(4)],
                "",
            ]
        )
    )
    assert load_raw_day(path).seconds_of_data == 4


def test_a_gz_named_file_that_is_not_gzip_raises_the_documented_type(tmp_path: Path) -> None:
    """R5 — "is this gzip?" was answered twice, by different evidence.

    `download._looks_like_gzip` checks the magic bytes; `_open_basket_file` dispatched on
    the `.gz` SUFFIX. Round 4 hardened the producer and left the consumer — and the
    consumer's copy is the direction that stays reachable, because `download_archive` has
    no production caller and `download.py`'s own docstring names the `wget` protocol GCP
    publishes as the operator's route, which deposits files the producer never sees.

    Before the fix this raised `gzip.BadGzipFile` from three frames down — a type outside
    `load_raw_day`'s documented set, caught by nobody, aborting a whole cleaning run on one
    bad day. It is now the documented `ValueError`, which a caller can branch on.
    """
    path = tmp_path / "basketdata-2010-01-01.csv.gz"
    path.write_bytes(b"<html><body>Archive under repair</body></html>")
    with pytest.raises(ValueError, match="gzip magic number"):
        load_raw_day(path)


def test_a_real_gzip_file_is_still_read(tmp_path: Path) -> None:
    """The oracle: the content check must not reject an ordinary gzipped day."""
    import gzip

    base = 978998400
    body = "\n".join(
        [
            '10,4,200,"Trial size"',
            '11,1,1,"Eggs reporting"',
            f'11,2,{base},"Start time"',
            f'11,3,{base},"End time"',
            '11,4,1,"Seconds of data"',
            '12,"gmtime",,1',
            f"13,{base},,100",
            "",
        ]
    )
    path = tmp_path / "basketdata-2001-01-09.csv.gz"
    path.write_bytes(gzip.compress(body.encode()))
    assert load_raw_day(path).seconds_of_data == 1


# ---------------------------------------------------------------------------
# UTC leap seconds (§4.1 as amended 2026-10-08, sixth entry)
# ---------------------------------------------------------------------------


def _write_day_end(
    tmp_path: Path, day: date, records: list[tuple[int, str, str]], *, name_day: date | None = None
) -> Path:
    """Write the last seconds of ``day`` as ``(epoch, human_ts, value)`` records, one egg.

    The header is derived from the records as written, so the file is format-consistent and
    only the leap-second rule decides whether it parses.
    """
    epochs = [epoch for epoch, _, _ in records]
    lines = [
        '10,4,200,"Trial size"',
        '11,1,1,"Eggs reporting"',
        f'11,2,{epochs[0]},"Start time"',
        f'11,3,{epochs[-1]},"End time"',
        f'11,4,{len(records)},"Seconds of data"',
        '12,"gmtime",,1',
        *[f'13,{epoch},"{human}",{value}' for epoch, human, value in records],
    ]
    path = tmp_path / f"basketdata-{(name_day or day).isoformat()}.csv"
    path.write_text("\n".join(lines) + "\n")
    return path


def _last_seconds(day: date, n: int) -> list[tuple[int, str, str]]:
    """The final ``n`` ordinary seconds of ``day``, valued 100, 101, ..."""
    end = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc)
    out = []
    for k in range(n):
        moment = end - timedelta(seconds=n - 1 - k)
        out.append((int(moment.timestamp()), moment.strftime("%Y-%m-%d %H:%M:%S"), str(100 + k)))
    return out


_LEAP_DAY = date(2012, 6, 30)


class TestLeapSeconds:
    """A leap second's record is dropped in either form, on a leap-second date only.

    Before 2026-10-08 both forms raised, and the first one in the span (1998-12-31) aborted
    every later year of a cleaning run (registry ``s1-leap-second-representation``).
    """

    def test_a_utc_labelled_leap_second_is_dropped(self, tmp_path: Path) -> None:
        records = _last_seconds(_LEAP_DAY, 5)
        last_epoch = records[-1][0]
        records.append((last_epoch + 1, f"{_LEAP_DAY.isoformat()} 23:59:60", "199"))
        raw = load_raw_day(_write_day_end(tmp_path, _LEAP_DAY, records))
        assert raw.leap_seconds_dropped == 1
        assert raw.seconds_of_data == 5
        assert raw.end_unix == last_epoch == int(raw.timestamps[-1])
        assert raw.trial_sums[:, 0].tolist() == [100.0, 101.0, 102.0, 103.0, 104.0]

    def test_a_repeated_posix_second_is_dropped(self, tmp_path: Path) -> None:
        records = _last_seconds(_LEAP_DAY, 5)
        epoch, human, _ = records[-1]
        records.append((epoch, human, "199"))
        raw = load_raw_day(_write_day_end(tmp_path, _LEAP_DAY, records))
        assert raw.leap_seconds_dropped == 1
        assert raw.timestamps.tolist() == [r[0] for r in records[:-1]]
        assert 199.0 not in raw.trial_sums

    def test_an_ordinary_day_end_drops_nothing(self, tmp_path: Path) -> None:
        raw = load_raw_day(_write_day_end(tmp_path, _LEAP_DAY, _last_seconds(_LEAP_DAY, 5)))
        assert (raw.leap_seconds_dropped, raw.seconds_of_data) == (0, 5)

    def test_neither_form_is_accepted_on_another_day(self, tmp_path: Path) -> None:
        other = date(2012, 6, 29)
        labelled = _last_seconds(other, 3)
        labelled.append((labelled[-1][0] + 1, f"{other.isoformat()} 23:59:60", "199"))
        with pytest.raises(ValueError):
            load_raw_day(_write_day_end(tmp_path, other, labelled))
        repeated = _last_seconds(other, 3)
        repeated.append(repeated[-1])
        with pytest.raises(ValueError):
            load_raw_day(_write_day_end(tmp_path, other, repeated))

    def test_two_leap_records_are_refused(self, tmp_path: Path) -> None:
        records = _last_seconds(_LEAP_DAY, 3)
        last_epoch = records[-1][0]
        records += [
            (last_epoch + 1, f"{_LEAP_DAY.isoformat()} 23:59:60", "198"),
            (last_epoch + 2, f"{_LEAP_DAY.isoformat()} 23:59:60", "199"),
        ]
        with pytest.raises(ValueError):
            load_raw_day(_write_day_end(tmp_path, _LEAP_DAY, records))

    def test_a_repeat_before_the_last_second_is_still_corruption(self, tmp_path: Path) -> None:
        records = _last_seconds(_LEAP_DAY, 5)
        records.insert(2, records[1])
        with pytest.raises(ValueError):
            load_raw_day(_write_day_end(tmp_path, _LEAP_DAY, records))
