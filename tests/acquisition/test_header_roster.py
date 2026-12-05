"""§7.8-D2's roster source: a daily file's header roster, read without one trial value.

Oracles:

- **the fixture's bytes:** ``tests/fixtures/basketdata-1998-08-21.csv``'s ninth line, split on
  commas by hand here (``12,"gmtime",,1,28,37,1003``), and the eggs the full parser reports for the
  day (:func:`gcpsig.acquisition.parse.load_raw_day`), which reads every line;
- **where the reader stops:** a file whose lines after the ninth no parser can read (the full
  parser refuses it, the positive control) still gives its roster;
- **the amendment's words** (2026-12-05, second entry) for the roster: the listed eggs, less §4.2's
  unsynchronised eggs and the eggs GCP's list removes for the whole day; a listed egg counts whether
  or not it reports;
- **interval arithmetic by hand** for a whole day's removal.
"""

from __future__ import annotations

import gzip
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.clean import RottenEggPeriod
from gcpsig.acquisition.header_roster import day_roster, read_header_roster, whole_day_removals
from gcpsig.acquisition.parse import load_raw_day

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "basketdata-1998-08-21.csv"
DAY = date(2001, 3, 4)


def _header(eggs: tuple[int, ...], *, declared: int | None = None) -> list[str]:
    n = len(eggs) if declared is None else declared
    return [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{n},"Eggs reporting"',
        '11,2,983664000,"Start time"',
        '11,3,983750399,"End time"',
        '11,4,86400,"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(e) for e in eggs),
    ]


def _write(path: Path, lines: list[str], *, gz: bool = True) -> Path:
    data = ("\n".join(lines) + "\n").encode("utf-8")
    if gz:
        path.write_bytes(gzip.compress(data, mtime=0))
    else:
        path.write_bytes(data)
    return path


#: Lines no parser reads: a trial record whose time and values are not numbers, many times over.
UNREADABLE_TRIALS = ["13,not-a-time,,x,y,z"] * 5_000


class TestTheRosterIsTheHeaders:
    def test_the_fixture_s_roster_is_its_ninth_line(self) -> None:
        ninth = _FIXTURE.read_text(encoding="utf-8").split("\n")[8]
        by_hand = tuple(int(f) for f in ninth.split(",")[3:])
        assert by_hand == (1, 28, 37, 1003)
        assert read_header_roster(_FIXTURE) == by_hand

    def test_the_fixture_s_roster_is_the_full_parser_s_eggs(self) -> None:
        """The full parser reads all 86,400 trial lines; the header reader nine, and agrees."""
        full = load_raw_day(_FIXTURE)
        assert set(read_header_roster(_FIXTURE)) == set(full.egg_ids)

    def test_the_reader_stops_at_the_header(self, tmp_path: Path) -> None:
        eggs = (1, 37, 228)
        path = _write(
            tmp_path / "basketdata-2001-03-04.csv.gz", [*_header(eggs), *UNREADABLE_TRIALS]
        )
        with pytest.raises(ValueError):
            load_raw_day(path)  # the positive control: the lines past the header do not read
        assert read_header_roster(path) == eggs

    def test_plain_and_gzipped_read_alike(self, tmp_path: Path) -> None:
        eggs = (5, 6, 7)
        lines = [*_header(eggs), "13,983664000,,100,101,99"]
        plain = _write(tmp_path / "a.csv", lines, gz=False)
        packed = _write(tmp_path / "a.csv.gz", lines)
        assert read_header_roster(plain) == read_header_roster(packed) == eggs


class TestAHeaderThatIsNotOneIsRefused:
    def test_a_trial_line_inside_the_header(self, tmp_path: Path) -> None:
        lines = _header((1, 2))
        lines.insert(5, "13,983664000,,100,101")
        with pytest.raises(ValueError):
            read_header_roster(_write(tmp_path / "t.csv.gz", lines))

    def test_no_egg_list(self, tmp_path: Path) -> None:
        lines = [*_header((1, 2))[:-1], '10,5,1,"Padding"']
        with pytest.raises(ValueError):
            read_header_roster(_write(tmp_path / "t.csv.gz", lines))

    def test_two_egg_lists(self, tmp_path: Path) -> None:
        lines = _header((1, 2))
        lines[3] = '12,"gmtime",,1,2'
        with pytest.raises(ValueError):
            read_header_roster(_write(tmp_path / "t.csv.gz", lines))

    def test_a_count_that_disagrees_with_the_list(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            read_header_roster(_write(tmp_path / "t.csv.gz", _header((1, 2), declared=3)))

    def test_an_unknown_record_code(self, tmp_path: Path) -> None:
        lines = _header((1, 2))
        lines[2] = '99,1,1,"?"'
        with pytest.raises(ValueError):
            read_header_roster(_write(tmp_path / "t.csv.gz", lines))

    def test_no_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            read_header_roster(tmp_path / "basketdata-2001-03-04.csv.gz")


def _at(day: date, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=UTC)


def _period(egg: int, start: datetime, end: datetime) -> RottenEggPeriod:
    return RottenEggPeriod(egg_id=egg, start_utc=start, end_utc=end, reason="test")


class TestAWholeDaysRemoval:
    def test_one_period_over_the_day(self) -> None:
        periods = [_period(7, _at(DAY) - timedelta(days=3), _at(DAY) + timedelta(days=1))]
        assert whole_day_removals(periods, DAY) == {7}

    def test_two_abutting_pieces_cover_it(self) -> None:
        periods = [
            _period(7, _at(DAY, 12), _at(DAY) + timedelta(days=1)),
            _period(7, _at(DAY), _at(DAY, 12)),
        ]
        assert whole_day_removals(periods, DAY) == {7}

    def test_a_second_s_gap_keeps_the_egg(self) -> None:
        periods = [
            _period(7, _at(DAY), _at(DAY, 12)),
            _period(7, _at(DAY, 12, 0, 1), _at(DAY) + timedelta(days=1)),
        ]
        assert whole_day_removals(periods, DAY) == frozenset()

    def test_a_period_ending_at_the_day_s_first_second_keeps_the_egg(self) -> None:
        """Half-open: ``[start, end)`` ending at 00:00 covers none of the day."""
        periods = [_period(7, _at(DAY) - timedelta(days=1), _at(DAY))]
        assert whole_day_removals(periods, DAY) == frozenset()

    def test_a_period_ending_a_second_early_keeps_the_egg(self) -> None:
        periods = [_period(7, _at(DAY), _at(DAY) + timedelta(days=1, seconds=-1))]
        assert whole_day_removals(periods, DAY) == frozenset()

    def test_another_egg_s_period_does_not_cover_this_one(self) -> None:
        periods = [
            _period(7, _at(DAY), _at(DAY, 12)),
            _period(8, _at(DAY, 12), _at(DAY) + timedelta(days=1)),
        ]
        assert whole_day_removals(periods, DAY) == frozenset()


class TestTheDaysRoster:
    def test_the_listed_eggs_less_both_removals(self) -> None:
        unsynchronised = min(UNSYNCHRONISED_EGGS)
        listed = (1, 2, 3, unsynchronised)
        periods = [
            _period(2, _at(DAY) - timedelta(days=1), _at(DAY) + timedelta(days=2)),
            _period(3, _at(DAY, 6), _at(DAY, 7)),  # part of the day: 3 stays
        ]
        assert day_roster(listed, DAY, periods=periods) == {1, 3}

    def test_no_period_and_no_unsynchronised_egg_leaves_the_list(self) -> None:
        assert day_roster((4, 9), DAY, periods=[]) == {4, 9}
