"""Tests for ``gcpsig.acquisition.days_not_held`` — §4.1's record of the days not held.

Oracles: the amendment's text (2026-12-08, first entry), quoted where a test turns on it; the
measurement the record starts from, ``docs/phase1_diagnostics.md`` 2026-11-07, read from the entry
as written; ``hashlib`` for the digest. Each malformed record is refused by type, never read in
part. What a listed day does to the Phase-1 fetch's completeness report is tested through
``completeness_report`` in ``test_phase1_run.py`` (``TestTheRecordOfTheDaysNotHeld``), and what it
does to check 2 through ``check_pipeline_against_published`` in ``test_reproduction.py``
(``TestCheck2sThreeReasons``).
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from gcpsig.acquisition import days_not_held
from gcpsig.acquisition._gcp_format import ARCHIVE_END, ARCHIVE_START
from gcpsig.acquisition.days_not_held import (
    ABSENT,
    COLUMNS,
    DAYS_NOT_HELD_PATH,
    UNREADABLE,
    DayNotHeld,
    DaysNotHeldError,
    load_days_not_held,
    parse_days_not_held,
)

_ROOT = Path(__file__).resolve().parents[2]
_HEADER = "day,outcome,seen,evidence\n"


def _diagnostics_entry() -> str:
    text = (_ROOT / "docs" / "phase1_diagnostics.md").read_text(encoding="utf-8")
    start = text.index("## 2026-11-07 — The daily files are served again")
    return text[start : text.index("\n## ", start + 1)]


class TestTheCommittedRecord:
    """The amendment: "It starts with the 31 days of the span the server did not serve on
    2026-11-07 and 2014-01-01, served that day at 46 bytes"."""

    def test_it_is_where_section_4_1_puts_it(self) -> None:
        assert DAYS_NOT_HELD_PATH == _ROOT / "docs" / "archive_days_not_held.csv"
        assert days_not_held.DAYS_NOT_HELD_REL == "docs/archive_days_not_held.csv"

    def test_its_absent_days_are_the_31_the_measurement_lists(self) -> None:
        """Read from the bullet as written, ranges ("1998-08-01 to 04") expanded."""
        entry = _diagnostics_entry()
        bullet = entry[entry.index("**Study 1's missing days.**") :]
        bullet = bullet[: bullet.index("\n- None of them")]
        expected: set[date] = set()
        for year, month, day, to in re.findall(r"(\d{4})-(\d{2})-(\d{2})(?: to (\d{2}))?", bullet):
            first = date(int(year), int(month), int(day))
            last = first.replace(day=int(to)) if to else first
            expected.update(first + timedelta(days=i) for i in range((last - first).days + 1))
        record = load_days_not_held()
        absent = {d for d, row in record.days.items() if row.outcome == ABSENT}
        assert absent == expected and len(absent) == 31
        assert {record.days[d].evidence for d in absent} == {"HTTP 404"}
        assert {record.days[d].seen for d in absent} == {date(2026, 11, 7)}

    def test_its_unreadable_days_are_the_46_byte_file_and_the_two_headers(self) -> None:
        """The two headers: amendment 2026-12-26, whose days ``controls.days_left_out`` leaves out."""
        entry = _diagnostics_entry()
        assert "`basketdata-2014-01-01.csv.gz` is served at 46 bytes" in entry
        record = load_days_not_held()
        unreadable = [row for row in record.days.values() if row.outcome == UNREADABLE]
        header = "header trial size 32 not 200"
        assert unreadable == [
            DayNotHeld(date(2012, 11, 12), UNREADABLE, date(2026, 12, 26), header),
            DayNotHeld(date(2012, 11, 13), UNREADABLE, date(2026, 12, 26), header),
            DayNotHeld(date(2014, 1, 1), UNREADABLE, date(2026, 11, 7), "46 bytes"),
        ]
        assert [row.body_bytes for row in unreadable] == [None, None, 46]

    def test_every_listed_day_lies_in_the_span(self) -> None:
        assert all(ARCHIVE_START <= d <= ARCHIVE_END for d in load_days_not_held().listed())

    def test_it_is_cited_by_the_sha256_of_its_bytes(self) -> None:
        record = load_days_not_held()
        digest = hashlib.sha256(DAYS_NOT_HELD_PATH.read_bytes()).hexdigest()
        assert record.sha256 == digest
        assert record.citation() == {
            "path": "docs/archive_days_not_held.csv",
            "sha256": digest,
            "n_days": 34,
        }


class TestTheForm:
    def test_a_record_reads_each_row(self) -> None:
        record = parse_days_not_held(
            (
                _HEADER
                + "2003-06-11,unreadable,2026-12-01,a gzip cut short\n"
                + "2003-06-10, absent ,2026-11-07,HTTP 404\n"
            ).encode()
        )
        assert list(record.days) == [date(2003, 6, 10), date(2003, 6, 11)]  # ascending
        assert record.days[date(2003, 6, 10)] == DayNotHeld(
            date(2003, 6, 10), ABSENT, date(2026, 11, 7), "HTTP 404"
        )
        assert record.listed() == frozenset({date(2003, 6, 10), date(2003, 6, 11)})

    def test_a_record_listing_no_day_is_a_record(self) -> None:
        record = parse_days_not_held(_HEADER.encode())
        assert record.listed() == frozenset()
        assert record.sha256 == hashlib.sha256(_HEADER.encode()).hexdigest()

    def test_the_days_cannot_be_changed_once_read(self) -> None:
        record = parse_days_not_held(f"{_HEADER}2003-06-10,absent,2026-11-07,HTTP 404\n".encode())
        with pytest.raises(TypeError):
            record.days[date(2003, 6, 11)] = record.days[date(2003, 6, 10)]  # type: ignore[index]

    @pytest.mark.parametrize(
        "content",
        [
            b"",
            b"day,outcome,seen\n2003-06-10,absent,2026-11-07\n",
            b"date,outcome,seen,evidence\n",
            (_HEADER + "2003-06-10,absent,2026-11-07,HTTP 404,extra\n").encode(),
            (_HEADER + "2003-06-10,absent,2026-11-07\n").encode(),
            (_HEADER + "2003-06-31,absent,2026-11-07,HTTP 404\n").encode(),
            (_HEADER + "10 June 2003,absent,2026-11-07,HTTP 404\n").encode(),
            (_HEADER + "2003-06-10,absent,last week,HTTP 404\n").encode(),
            (_HEADER + "2003-06-10,lost,2026-11-07,HTTP 404\n").encode(),
            (_HEADER + "2003-06-10,Absent,2026-11-07,HTTP 404\n").encode(),
            (_HEADER + "2003-06-10,absent,2026-11-07,  \n").encode(),
            (_HEADER + "2003-06-10,absent,2026-11-07,a\n2003-06-10,absent,2026-11-08,b\n").encode(),
            (_HEADER + "2003-06-10,absent,2026-11-07,HTTP 404\n").encode("utf-16"),
        ],
        ids=[
            "empty",
            "three_columns",
            "another_header",
            "a_cell_more",
            "a_cell_fewer",
            "not_a_day",
            "not_iso",
            "seen_not_a_date",
            "unknown_outcome",
            "outcome_in_capitals",
            "no_evidence",
            "a_day_twice",
            "not_utf8",
        ],
    )
    def test_a_record_of_another_form_is_refused_whole(self, content: bytes) -> None:
        """ "A day ... is added to the file by an amendment ...; it is never added by a change to
        the code": the reader decides which gaps the cleaning accepts, so it reads the file's form
        or nothing."""
        with pytest.raises(DaysNotHeldError):
            parse_days_not_held(content)

    def test_the_refusal_is_a_value_error(self) -> None:
        assert issubclass(DaysNotHeldError, ValueError)

    def test_the_header_is_the_four_columns(self) -> None:
        assert COLUMNS == ("day", "outcome", "seen", "evidence")


class TestTheEvidence:
    """The evidence "is read for one thing only: where it gives the size of the body served, as
    ``<N> bytes``" (the module's docstring, carrying round 11's F-S-D = F-I1)."""

    @pytest.mark.parametrize(
        ("evidence", "size"),
        [
            ("46 bytes", 46),
            ("0 bytes", 0),
            ("HTTP 404", None),
            ("a 46 bytes body", None),
            ("46 bytes, twice", None),
            ("46 byte", None),
            ("a gzip cut short", None),
        ],
    )
    def test_a_body_size_is_read_only_from_the_whole_cell(
        self, evidence: str, size: int | None
    ) -> None:
        row = DayNotHeld(date(2014, 1, 1), UNREADABLE, date(2026, 11, 7), evidence)
        assert row.body_bytes == size


class TestTheLoader:
    def test_it_reads_the_file_it_is_given(self, tmp_path: Path) -> None:
        path = tmp_path / "record.csv"
        path.write_text(f"{_HEADER}2003-06-10,absent,2026-11-07,HTTP 404\n")
        record = load_days_not_held(path)
        assert record.listed() == frozenset({date(2003, 6, 10)})
        assert record.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()

    def test_a_missing_record_is_a_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_days_not_held(tmp_path / "absent.csv")
