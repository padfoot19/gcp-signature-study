"""Direct tests for the frozen GCP format constants.

`_gcp_format.py` had **no mirrored test file** until 2026-09-09 (review finding K7,
chunk 2). Its live constants turn out to be adequately pinned indirectly — mutating the
§4.2 bounds `145 → 146` / `55 → 54` is killed by `test_clean.py` in about two seconds —
so "exercised only indirectly" was true and, for those, sufficient.

What was missing is different: two constants transcribe **published GCP facts** and are
read by nothing, so the transcription is unchecked in either direction. This file makes
them cross-checks instead of dead weight, which is what the finding recommended over
deleting them: a transcribed published fact is worth more as a check than as a removal.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from gcpsig.acquisition._gcp_format import (
    ARCHIVE_END,
    ARCHIVE_START,
    BAD_DAYS_REMOVED,
    BAD_DAYS_SHORT,
    HEADER_LINE_COUNT,
    OUT_OF_BOUND_HIGH,
    OUT_OF_BOUND_LOW,
    RECORD_TRIAL,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "basketdata-1998-08-21.csv"


class TestConstantsAgainstTheRealFile:
    """The one job real bytes do here (`CLAUDE.md`, "The one real-data fixture")."""

    def test_header_line_count_matches_the_real_archive_file(self) -> None:
        """`HEADER_LINE_COUNT` is read by nothing; this makes it a claim about the format.

        It is *correct* — measured, the fixture's record-type histogram is
        {10: 4, 11: 4, 12: 1, 13: 86400} and the first type-13 line is line 10, so nine
        header lines precede it. But nothing checked that, so a format change would have
        left the constant silently wrong.
        """
        with FIXTURE.open(newline="") as fh:
            for line_no, row in enumerate(csv.reader(fh), start=1):
                if row and row[0].strip() == str(RECORD_TRIAL):
                    assert line_no - 1 == HEADER_LINE_COUNT
                    return
        raise AssertionError("no type-13 record found in the real fixture")

    def test_the_fixture_day_is_a_complete_utc_day(self) -> None:
        with FIXTURE.open(newline="") as fh:
            n_trials = sum(
                1 for row in csv.reader(fh) if row and row[0].strip() == str(RECORD_TRIAL)
            )
        assert n_trials == SECONDS_PER_DAY


class TestPublishedListsAreDisjointAndInSpan:
    """`BAD_DAYS_SHORT` is transcribed from GCP and read by NOTHING.

    Its own docstring points at an override channel that is inert: `clean.py` states that
    the `"short"` key "is accepted but unused — short-day detection is data-driven
    (`seconds_of_data < 86400`)". So the published list is transcribed, never read, and
    never cross-checked against the detector that replaced it. These are the checks that
    can be made without the archive; the data-driven confirmation is archive-gated.
    """

    def test_the_two_published_lists_are_disjoint(self) -> None:
        """A day cannot be both removed entirely and retained-but-short."""
        assert not (BAD_DAYS_REMOVED & BAD_DAYS_SHORT)

    def test_both_lists_lie_inside_the_pre_registered_span(self) -> None:
        for day in BAD_DAYS_REMOVED | BAD_DAYS_SHORT:
            assert ARCHIVE_START <= day <= ARCHIVE_END, day

    def test_the_removed_list_is_the_four_published_1998_days(self) -> None:
        assert BAD_DAYS_REMOVED == {
            date(1998, 8, 5),
            date(1998, 8, 6),
            date(1998, 8, 7),
            date(1998, 8, 8),
        }

    def test_the_real_fixture_is_in_neither_list(self) -> None:
        """The fixture is a clean day, so the parser tests are not reading an excluded one."""
        assert date(1998, 8, 21) not in BAD_DAYS_REMOVED | BAD_DAYS_SHORT


class TestTrialMomentsAreTheBinomialFold:
    """The chain from the archive's own bytes to the z-score denominator, at this end.

    `tests/acquisition/test_validate.py` anchors these against `TRIAL_SIZE`; this file is
    where they live, so the check belongs here too and costs nothing.
    """

    def test_moments_follow_from_trial_size(self) -> None:
        assert TRIAL_THEORETICAL_MEAN == TRIAL_SIZE * 0.5
        assert TRIAL_THEORETICAL_VARIANCE == TRIAL_SIZE * 0.5 * 0.5

    def test_out_of_bound_bounds_are_symmetric_about_the_mean(self) -> None:
        """§4.2: "deviating from the theoretical mean of 100 by 45 or more"."""
        assert OUT_OF_BOUND_HIGH - TRIAL_THEORETICAL_MEAN == 45
        assert TRIAL_THEORETICAL_MEAN - OUT_OF_BOUND_LOW == 45
