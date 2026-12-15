"""Tests for ``gcpsig.acquisition.rotten_list`` and the §4.2 exclusion it feeds.

**Oracle:** the primary-source documents, ``global-mind.org/rotteneggs/`` and
``global-mind.org/errors.html``, read by hand on 2026-11-05. The expected rows below are typed from
them, not computed by the module. The limit of that oracle (``docs/testing_instructions.md`` §1):
it shows the list was transcribed as read, not that GCP's list is right.

The ``clean_archive`` tests drive the real entry point with its default argument, because a spec
nothing reads is a guard nothing calls (§2.5).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.clean import (
    DEFAULT_ROTTEN_EGG_SPEC,
    RottenEggPeriod,
    _load_rotten_egg_spec,
    clean_archive,
)
from gcpsig.acquisition.rotten_list import (
    ARCHIVE_CLOSE,
    PROSE_ADDITIONS,
    PROSE_ARM_SPEC_PATH,
    SOURCE_PATH,
    SOURCE_SHA256,
    headline_spec_text,
    parse_error_list,
    prose_arm_spec_text,
    read_source,
    write_specs,
)
from gcpsig.paths.window import build_window

_UTC = timezone.utc


def _at(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=_UTC)  # type: ignore[arg-type,misc]


def _row(start: str, end: str, egg: int = 7) -> str:
    return f"47,{start},{end},{egg}"


def _periods() -> tuple[RottenEggPeriod, ...]:
    return parse_error_list(read_source())


def _rows_for(egg: int) -> list[RottenEggPeriod]:
    return [p for p in _periods() if p.egg_id == egg]


def _covered(periods: tuple[RottenEggPeriod, ...], egg: int, when: datetime) -> bool:
    return any(p.egg_id == egg and p.start_utc <= when < p.end_utc for p in periods)


class TestSnapshot:
    def test_the_snapshot_holds_the_bytes_recorded_on_the_day_it_was_fetched(self) -> None:
        """Typed here as well as in the module, so changing both takes a visible edit."""
        digest = hashlib.sha256(SOURCE_PATH.read_bytes()).hexdigest()
        assert digest == "d02c214d90dfec5a11a9dd27f76d6a867d6e4b79eef28f6f849d41a462e1cfb4"
        assert SOURCE_SHA256 == digest

    def test_every_data_row_of_the_list_is_parsed(self) -> None:
        """The count comes from the raw lines, not through the parser's own row pattern."""
        raw = [line for line in SOURCE_PATH.read_text().splitlines() if line.startswith("47,")]
        assert len(raw) == 76
        assert len(_periods()) == 76

    def test_the_commented_out_debugging_rows_do_not_enter(self) -> None:
        """The list's ``;47,...,8888`` and ``;47,...,37`` rows are comments."""
        text = SOURCE_PATH.read_text()
        assert ";47,2000-01-01 00:00:00,2005-12-31 23:59:59,8888" in text
        eggs = {p.egg_id for p in _periods()}
        assert 8888 not in eggs
        assert 37 not in eggs

    def test_other_bytes_are_refused(self, tmp_path: Path) -> None:
        altered = tmp_path / "altered.txt"
        altered.write_bytes(
            SOURCE_PATH.read_bytes() + b"47,2020-01-01 00:00:00,2020-01-01 23:59:59,9\n"
        )
        with pytest.raises(ValueError):
            read_source(altered)

    def test_the_pinned_bytes_are_read(self, tmp_path: Path) -> None:
        """The mirror of the refusal, through a copy, so a guard refusing everything fails."""
        copy = tmp_path / "copy.txt"
        shutil.copyfile(SOURCE_PATH, copy)
        assert read_source(copy) == SOURCE_PATH.read_text()


class TestReadingRules:
    def test_a_whole_day_row_covers_that_day_and_stops_at_midnight(self) -> None:
        """``47,2001-12-25 00:00:00,2001-12-25 23:59:59,1101``."""
        only = _rows_for(1101)
        assert len(only) == 1
        assert only[0].start_utc == _at(2001, 12, 25)
        assert only[0].end_utc == _at(2001, 12, 26)

    def test_a_sub_day_row_keeps_its_seconds(self) -> None:
        """``47,2003-12-09 02:30:00,2003-12-09 02:44:59,115``."""
        match = [p for p in _rows_for(115) if p.start_utc == _at(2003, 12, 9, 2, 30)]
        assert len(match) == 1
        assert match[0].end_utc == _at(2003, 12, 9, 2, 45)

    def test_a_row_ending_on_a_named_second_includes_that_second(self) -> None:
        """``47,2002-10-31 00:00:00,2002-11-03 21:25:00,1005``. The uniform rule costs one good second."""
        match = [p for p in _rows_for(1005) if p.start_utc == _at(2002, 10, 31)]
        assert len(match) == 1
        assert match[0].end_utc == _at(2002, 11, 3, 21, 25, 1)

    @pytest.mark.parametrize(
        ("egg", "start", "end"),
        [
            (2222, _at(2000, 1, 1), _at(2001, 7, 1)),  # 2001-06-31
            (1092, _at(2008, 4, 25), _at(2008, 5, 1)),  # 2008-04-55
            (224, _at(2012, 11, 12), ARCHIVE_CLOSE),  # current--*
            (1251, _at(2014, 3, 14), ARCHIVE_CLOSE),
            (2006, _at(2014, 7, 19), ARCHIVE_CLOSE),
        ],
    )
    def test_each_malformed_row_reads_as_the_rule_states(
        self, egg: int, start: datetime, end: datetime
    ) -> None:
        only = _rows_for(egg)
        assert len(only) == 1
        assert (only[0].start_utc, only[0].end_utc) == (start, end)

    def test_egg_2222s_reading_agrees_with_the_page(self) -> None:
        """``errors.html``: "return to the reliable list as of July 1, 2001"."""
        periods = _periods()
        assert _covered(periods, 2222, _at(2001, 6, 30, 23, 59, 59))
        assert not _covered(periods, 2222, _at(2001, 7, 1))

    def test_the_archive_close_is_the_end_of_its_last_day(self) -> None:
        """``docs/freeze_provenance.md`` §2 puts the failure on 2026-04-03."""
        assert ARCHIVE_CLOSE == _at(2026, 4, 4)

    def test_exactly_five_rows_needed_a_rule(self) -> None:
        """A sixth means a row was repaired that should have raised."""
        assert sum("; " in p.reason for p in _periods()) == 5

    def test_each_row_is_carried_verbatim_in_its_reason(self) -> None:
        raw = [line for line in SOURCE_PATH.read_text().splitlines() if line.startswith("47,")]
        for line, period in zip(raw, _periods(), strict=True):
            assert period.reason.startswith(f"rotteneggs row: {line.strip()}")

    @pytest.mark.parametrize(
        ("end", "expected"),
        [
            ("2000-01-31 12:00:00", _at(2000, 1, 31, 12, 0, 1)),  # the last real day is left alone
            ("2004-02-30 23:59:59", _at(2004, 3, 1)),  # leap year: read as the 29th
            ("2003-02-29 23:59:59", _at(2003, 3, 1)),  # common year: read as the 28th
        ],
    )
    def test_the_month_end_rule_reads_the_calendar(self, end: str, expected: datetime) -> None:
        only = parse_error_list(_row("2000-01-01 00:00:00", end))
        assert only[0].end_utc == expected

    @pytest.mark.parametrize(
        "line",
        [
            _row("2001-01-01 00:00:00", "2008-13-01 23:59:59"),  # no month 13
            _row("2001-01-01 00:00:00", "2008-00-10 23:59:59"),  # no month 0
            _row("2001-01-01 00:00:00", "2008-04-00 23:59:59"),  # no day 0
            _row("2001-01-01 00:00:00", "2008-04-10 25:00:00"),  # no hour 25
            _row("2001-01-01 00:00:00", "soon"),
            _row("2001-01-01 00:00:00", "current"),  # not the list's spelling
            _row("2001-06-31 00:00:00", "2001-07-02 23:59:59"),  # a start is never repaired
            _row("current--* 23:59:59", "2001-07-02 23:59:59"),
            _row("2001-01-02 00:00:00", "2001-01-01 23:59:59"),  # ends before it starts
            "48,2001-01-01 00:00:00,2001-01-01 23:59:59,7",  # another record type
            "47,2001-01-01 00:00:00,2001-01-01 23:59:59,seven",
            "47,2001-01-01 00:00:00,2001-01-01 23:59:59",
        ],
    )
    def test_anything_outside_the_rules_is_refused(self, line: str) -> None:
        with pytest.raises(ValueError):
            parse_error_list(line)


class TestTheBindingTextAgrees:
    """The protocol states these values and the code holds them; only this ties the two."""

    PROTOCOL = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"

    def _appendix_row(self, name: str) -> str:
        rows = [ln for ln in self.PROTOCOL.read_text().splitlines() if ln.startswith(f"| {name} |")]
        assert len(rows) == 1
        return rows[0]

    def test_appendix_a_pins_the_digest_the_code_checks(self) -> None:
        assert SOURCE_SHA256 in self._appendix_row("Rotten-egg list")

    def test_appendix_a_names_the_eggs_the_code_excludes(self) -> None:
        row = self._appendix_row("Eggs excluded from Phases 3\u20135")
        braces = re.search(r"\{([^}]*)\}", row)
        assert braces is not None
        assert {int(egg) for egg in braces[1].split(",")} == UNSYNCHRONISED_EGGS

    def test_section_4_2_pins_the_same_digest(self) -> None:
        text = self.PROTOCOL.read_text()
        section = text[text.index("### 4.2 Inclusion and exclusion") : text.index("### 4.3")]
        assert SOURCE_SHA256 in section
        for egg in sorted(UNSYNCHRONISED_EGGS):
            assert str(egg) in section


class TestCommittedSpecs:
    def test_the_committed_headline_spec_is_generated_from_the_snapshot(self) -> None:
        """A change-detector: it catches a hand edit, and says nothing about whether a row is right."""
        assert DEFAULT_ROTTEN_EGG_SPEC.read_text() == headline_spec_text()

    def test_the_committed_arm_spec_is_generated_from_the_snapshot(self) -> None:
        """A change-detector, as above."""
        assert PROSE_ARM_SPEC_PATH.read_text() == prose_arm_spec_text()

    def test_write_specs_writes_what_is_committed(self, tmp_path: Path) -> None:
        headline, arm = tmp_path / "h.json", tmp_path / "a.json"
        write_specs(headline, arm)
        assert headline.read_bytes() == DEFAULT_ROTTEN_EGG_SPEC.read_bytes()
        assert arm.read_bytes() == PROSE_ARM_SPEC_PATH.read_bytes()

    def test_the_cleaning_loader_reads_back_the_list_it_was_transcribed_from(self) -> None:
        """Through the JSON and ``clean``'s own loader: the format is the seam between the two."""
        assert tuple(_load_rotten_egg_spec(DEFAULT_ROTTEN_EGG_SPEC)) == _periods()


class TestProseArm:
    #: Typed from ``errors.html``: (egg, a second inside the addition and outside every list row).
    WIDENINGS = (
        (223, _at(1999, 1, 1)),  # "All data": the list starts at 2000-01-01
        (223, _at(2006, 1, 1)),  # and stops at 2005-12-31
        (1000, _at(2002, 3, 6)),  # "continuing to date": the list stops at 2002-03-05
        (2235, _at(2003, 7, 1)),  # "all days beginning 2003-06-23": the list names some
        (2236, _at(2003, 12, 1)),  # "until further notice": the list stops at 2003-11-30
        (111, _at(2000, 6, 22, 21, 43, 16)),  # the four out-of-range events
        (115, _at(2000, 12, 9, 13, 57, 48)),
        (118, _at(2001, 2, 27, 1, 33, 4)),
        (106, _at(2001, 3, 16, 21, 43, 16)),
    )

    def test_the_additions_are_the_eight_the_page_states(self) -> None:
        assert [(a.egg_id, a.first_day, a.last_day) for a in PROSE_ADDITIONS] == [
            (223, date(1998, 8, 1), None),
            (1000, date(2002, 2, 27), None),
            (2235, date(2003, 6, 23), None),
            (2236, date(2003, 11, 9), None),
            (111, date(2000, 6, 22), date(2000, 6, 22)),
            (115, date(2000, 12, 9), date(2000, 12, 9)),
            (118, date(2001, 2, 27), date(2001, 2, 27)),
            (106, date(2001, 3, 16), date(2001, 3, 16)),
        ]

    def test_the_arm_holds_the_whole_list_and_only_adds(self) -> None:
        headline = json.loads(DEFAULT_ROTTEN_EGG_SPEC.read_text())
        arm = json.loads(PROSE_ARM_SPEC_PATH.read_text())
        assert arm[: len(headline)] == headline
        assert len(arm) == len(headline) + 8

    @pytest.mark.parametrize(("egg", "when"), WIDENINGS)
    def test_each_addition_widens_the_list(self, egg: int, when: datetime) -> None:
        """If the list already covered this second, the addition would be saying nothing."""
        assert not _covered(_periods(), egg, when)
        assert _covered(tuple(_load_rotten_egg_spec(PROSE_ARM_SPEC_PATH)), egg, when)

    def test_a_single_day_addition_stops_at_its_midnight(self) -> None:
        arm = tuple(_load_rotten_egg_spec(PROSE_ARM_SPEC_PATH))
        assert _covered(arm, 111, _at(2000, 6, 22, 23, 59, 59))
        assert not _covered(arm, 111, _at(2000, 6, 23))


# ---------------------------------------------------------------------------
# Through the real entry point (a minimal daily CSV, as in test_clean)
# ---------------------------------------------------------------------------


def _write_day(
    raw_dir: Path, day: date, start: datetime, eggs: tuple[int, ...], rows: list[list[str]]
) -> None:
    start_unix = int(start.timestamp())
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(eggs)},"Eggs reporting"',
        f'11,2,{start_unix},"Start time"',
        f'11,3,{start_unix + len(rows) - 1},"End time"',
        f'11,4,{len(rows)},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(e) for e in eggs),
    ]
    lines += [f"13,{start_unix + i},," + ",".join(cells) for i, cells in enumerate(rows)]
    (raw_dir / f"basketdata-{day.isoformat()}.csv").write_text("\n".join(lines) + "\n")


def _read(out: Path, year: int) -> pd.DataFrame:
    return pq.read_table(out / f"{year}.parquet").to_pandas()


def _meta(out: Path, year: int) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((out / f"{year}.metadata.json").read_text())
    return loaded


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    directory = tmp_path / "raw"
    directory.mkdir()
    return directory


class TestThroughCleanArchive:
    def test_the_default_call_masks_a_listed_egg_and_leaves_the_others(
        self, raw: Path, tmp_path: Path
    ) -> None:
        """Egg 1101 on 2001-12-25: "Mean is ~15 or 16", flagged by no rule but the list's masking."""
        _write_day(raw, date(2001, 12, 25), _at(2001, 12, 25), (1101, 999), [["15", "100"]] * 3)
        report = clean_archive(raw, tmp_path / "out")
        df = _read(tmp_path / "out", 2001)
        listed = df[df["egg_id"] == 1101]
        assert listed["trial_sum"].isna().all()
        assert listed["rotten"].all()
        # §4.2's retention keeps the flag; the mask is what removes the value.
        assert listed["out_of_bound"].all()
        other = df[df["egg_id"] == 999]
        assert (other["trial_sum"] == 100).all()
        assert not other["rotten"].any()
        assert report.rotten_egg_seconds == 3

    def test_a_defect_inside_the_bounds_is_caught_only_by_the_list(
        self, raw: Path, tmp_path: Path
    ) -> None:
        """Egg 1022 on 2003-02-24: "all high trials, ranging from 110 to 124, mean 118.121"."""
        _write_day(raw, date(2003, 2, 24), _at(2003, 2, 24), (1022,), [["118"]] * 2)
        clean_archive(raw, tmp_path / "masked")
        clean_archive(raw, tmp_path / "unmasked", rotten_egg_spec=None)
        masked, unmasked = _read(tmp_path / "masked", 2003), _read(tmp_path / "unmasked", 2003)
        assert not unmasked["out_of_bound"].any()
        assert (unmasked["trial_sum"] == 118).all()
        assert masked["trial_sum"].isna().all()

    def test_the_mask_stops_at_the_days_last_second(self, raw: Path, tmp_path: Path) -> None:
        _write_day(raw, date(2001, 12, 25), _at(2001, 12, 25, 23, 59, 59), (1101,), [["15"]])
        _write_day(raw, date(2001, 12, 26), _at(2001, 12, 26), (1101,), [["100"]])
        df = _read_after_clean(raw, tmp_path / "out", 2001)
        assert df["rotten"].tolist() == [True, False]
        assert df["trial_sum"].isna().tolist() == [True, False]

    def test_the_sidecar_names_the_spec_by_its_digest(self, raw: Path, tmp_path: Path) -> None:
        _write_day(raw, date(2001, 1, 1), _at(2001, 1, 1), (999,), [["100"]])
        clean_archive(raw, tmp_path / "out")
        digest = hashlib.sha256(DEFAULT_ROTTEN_EGG_SPEC.read_bytes()).hexdigest()[:16]
        assert (
            _meta(tmp_path / "out", 2001)["rotten_egg_spec"] == f"rotten_eggs.json:sha256={digest}"
        )

    def test_an_explicit_none_masks_nothing_and_says_so(self, raw: Path, tmp_path: Path) -> None:
        _write_day(raw, date(2001, 12, 25), _at(2001, 12, 25), (1101,), [["15"]])
        report = clean_archive(raw, tmp_path / "out", rotten_egg_spec=None)
        assert report.rotten_egg_seconds == 0
        assert _meta(tmp_path / "out", 2001)["rotten_egg_spec"] is None
        assert (_read(tmp_path / "out", 2001)["trial_sum"] == 15).all()

    def test_a_missing_spec_stops_the_run(self, raw: Path, tmp_path: Path) -> None:
        """The exclusion cannot go quietly off because the file is absent."""
        _write_day(raw, date(2001, 1, 1), _at(2001, 1, 1), (999,), [["100"]])
        with pytest.raises(FileNotFoundError):
            clean_archive(raw, tmp_path / "out", rotten_egg_spec=tmp_path / "absent.json")

    def test_the_arm_masks_what_the_headline_leaves(self, raw: Path, tmp_path: Path) -> None:
        """Egg 223 in 1999 is in "All data" and before the list's first row for it."""
        _write_day(raw, date(1999, 1, 1), _at(1999, 1, 1), (223,), [["100"]])
        clean_archive(raw, tmp_path / "headline")
        clean_archive(raw, tmp_path / "arm", rotten_egg_spec=PROSE_ARM_SPEC_PATH)
        assert not _read(tmp_path / "headline", 1999)["rotten"].any()
        assert _read(tmp_path / "arm", 1999)["rotten"].all()
        specs = {_meta(tmp_path / d, 1999)["rotten_egg_spec"] for d in ("headline", "arm")}
        assert len(specs) == 2

    def test_a_masked_egg_leaves_the_windows_columns_and_stays_on_its_roster(
        self, raw: Path, tmp_path: Path
    ) -> None:
        """It is null, not unknown: §6.9.4 reads the masked cells as missing."""
        _write_day(raw, date(2001, 12, 25), _at(2001, 12, 25), (1101, 999), [["15", "100"]] * 2)
        clean_archive(raw, tmp_path / "out")
        window = build_window(tmp_path / "out", _at(2001, 12, 25), 2)
        assert window.egg_ids == (999,)
        assert window.roster_egg_ids == (999, 1101)


def _read_after_clean(raw: Path, out: Path, year: int) -> pd.DataFrame:
    clean_archive(raw, out)
    return _read(out, year).sort_values("timestamp").reset_index(drop=True)


class TestUnsynchronisedSeconds:
    def test_the_sidecar_counts_their_non_null_trials(self, raw: Path, tmp_path: Path) -> None:
        """Counted by hand: egg 100 delivers 2 of 3, egg 1026 1 of 3, egg 999 is not named."""
        _write_day(
            raw,
            date(2020, 1, 1),
            _at(2020, 1, 1),
            (100, 999, 1026),
            [["100", "100", "100"], ["", "100", ""], ["100", "100", ""]],
        )
        report = clean_archive(raw, tmp_path / "out")
        assert report.unsynchronised_egg_seconds == 3
        assert _meta(tmp_path / "out", 2020)["unsynchronised_egg_seconds"] == 3

    def test_a_masked_trial_is_not_counted(self, raw: Path, tmp_path: Path) -> None:
        """Egg 100's row, ``2003-12-11``: masked first, so the share reads what the mask leaves."""
        _write_day(raw, date(2003, 12, 11), _at(2003, 12, 11), (100,), [["100"]])
        assert clean_archive(raw, tmp_path / "out").unsynchronised_egg_seconds == 0


@pytest.mark.network
class TestAgainstTheLivePages:
    """Run at lock-in: a list GCP has changed since the snapshot must be noticed, and decided."""

    @staticmethod
    def _fetch(url: str) -> bytes:
        request = urllib.request.Request(url, headers={"User-Agent": "research-client/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body: bytes = response.read()
        return body

    def test_the_live_list_is_the_snapshot(self) -> None:
        live = self._fetch("https://global-mind.org/rotteneggs/")
        assert hashlib.sha256(live).hexdigest() == SOURCE_SHA256

    def test_every_addition_is_still_quoted_on_the_page(self) -> None:
        page = self._fetch("https://global-mind.org/errors.html").decode("latin-1")
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", page))
        for addition in PROSE_ADDITIONS:
            assert addition.quote in text
