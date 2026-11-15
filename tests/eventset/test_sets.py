"""Tests for ``gcpsig.eventset.sets`` — which §4.3 sets a window reads.

Oracle: §4.3's date ranges, written out here by hand, and each window's first and last UTC day.
The ranges are two since amendment 2026-11-15: 2015, the replication set until then, is the main
set's last year.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from gcpsig.eventset.sets import OUTSIDE, SPLIT_SETS, sets_read

UTC = timezone.utc


def test_the_sets_are_section_4_3s() -> None:
    assert [(name, lo.isoformat(), hi.isoformat()) for name, (lo, hi) in SPLIT_SETS] == [
        ("tuning", "1998-08-01", "1999-12-31"),
        ("main", "2000-01-01", "2015-12-31"),
    ]


@pytest.mark.parametrize(
    ("start", "seconds", "expected"),
    [
        (datetime(2005, 6, 1, 12, tzinfo=UTC), 900, {"main"}),
        (datetime(1999, 12, 31, 23, 59, 59, tzinfo=UTC), 2, {"tuning", "main"}),
        (datetime(1999, 12, 31, 23, 59, 59, tzinfo=UTC), 1, {"tuning"}),
        # The boundary amendment 2026-11-15 removed: the last hour of 2014 into 2015 is one set.
        (datetime(2014, 12, 31, 23, 45, tzinfo=UTC), 3600, {"main"}),
        (datetime(2015, 12, 31, 23, 59, 59, tzinfo=UTC), 1, {"main"}),
        (datetime(1998, 7, 31, 23, 0, tzinfo=UTC), 7200, {OUTSIDE, "tuning"}),
        (datetime(1998, 7, 1, tzinfo=UTC), 60, {OUTSIDE}),
        (datetime(2015, 12, 31, 23, 30, tzinfo=UTC), 3600, {"main", OUTSIDE}),
        (datetime(2016, 1, 1, tzinfo=UTC), 60, {OUTSIDE}),
    ],
)
def test_a_window_reads_the_sets_of_its_first_and_last_days(
    start: datetime, seconds: int, expected: set[str]
) -> None:
    assert sets_read(start, seconds) == frozenset(expected)


def test_days_are_utc_days() -> None:
    """00:30 on 1 January 2000 at UTC+8 is 16:30 on 31 December 1999 in UTC."""
    plus8 = timezone(timedelta(hours=8))
    assert sets_read(datetime(2000, 1, 1, 0, 30, tzinfo=plus8), 60) == frozenset({"tuning"})
