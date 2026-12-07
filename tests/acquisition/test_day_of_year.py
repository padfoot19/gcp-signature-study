"""§6.6's day-of-year diagnostic (``s1-phase4-day-of-year-diagnostic``).

Oracles:

- **The planted size.** A synthetic main set's days, each day's sum of ``Z_net²`` drawn exactly as
  its law under the fixed-date model: ``(1 + s·A_W)·χ²_n`` on the window's days and ``χ²_n`` on the
  others, ``n`` the day's reported seconds. The estimate must recover the planted ``s``, and its
  interval cover it at its nominal rate.
- **§6.6's window by its words**, "29 December – 4 January (within three days of 1 January, by
  calendar date)", across leap and common years.
- **A hand computation** of a day's statistic from the raw values written into GCP's daily format:
  ``z = (x − 100)/√50``, ``Z_net = Σ z / √N`` over the reporting eggs §4.2 keeps, summed squared over
  the seconds some egg reports, for the reader run on ``clean_archive``'s output.
- **The design measurements' unit**: ``A_W = Z0·√(2/900)`` with ``Z0`` the anchor's
  (``scripts/study1_phase4_targeted_power.py``), read here from ``gcpsig.controls.anchor``. Tests are
  outside §7.8-D3's quarantine; the module under test takes the unit as an argument.
"""

from __future__ import annotations

import ast
import math
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.acquisition import day_of_year as doy
from gcpsig.acquisition.clean import clean_archive
from gcpsig.acquisition.day_of_year import DayStatistic
from gcpsig.anomaly.enrichment import NEW_YEAR_EXCLUSION_DATES
from gcpsig.config import MAIN_SET
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.controls.phase4_fields import ControlGrid, StructureModel, realise_structure
from tests.controls.gcp_days import write_gcp_day

A_W = GCP_ANCHOR_Z0 * math.sqrt(2.0 / 900.0)
_ROOT = Path(__file__).resolve().parents[2]
_MODULE = _ROOT / "src" / "gcpsig" / "acquisition" / "day_of_year.py"


def _main_set_days() -> list[date]:
    first, last = MAIN_SET
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


DAYS = _main_set_days()
IN_WINDOW = np.array([doy.in_new_year_window(d) for d in DAYS])


def _synthetic(
    rng: np.random.Generator,
    planted: float,
    *,
    replicates: int,
    n_seconds: int = 86_400,
    day_jitter: float = 0.0,
) -> np.ndarray:
    """Each replicate's day sums of ``Z_net²``, shape ``(replicates, days)``.

    ``day_jitter`` multiplies every day's variance by ``exp(N(0, jitter²))``, structure shared by a
    day's seconds that the window does not carry.
    """
    chi = rng.chisquare(n_seconds, size=(replicates, len(DAYS)))
    scale = np.where(IN_WINDOW, 1.0 + planted * A_W, 1.0)
    if day_jitter:
        scale = scale * np.exp(day_jitter * rng.standard_normal((replicates, len(DAYS))))
    return np.asarray(chi * scale)


def _stats(sums: np.ndarray, n_seconds: int = 86_400) -> list[DayStatistic]:
    return [DayStatistic(d, float(s), n_seconds) for d, s in zip(DAYS, sums, strict=True)]


class TestTheWindow:
    @pytest.mark.parametrize(
        ("day", "inside"),
        [
            (date(2005, 12, 28), False),
            (date(2005, 12, 29), True),
            (date(2006, 1, 1), True),
            (date(2006, 1, 4), True),
            (date(2006, 1, 5), False),
            (date(2004, 12, 28), False),  # a leap year: day 363 of 366
            (date(2004, 12, 29), True),
            (date(2004, 12, 31), True),
            (date(2004, 2, 29), False),
        ],
    )
    def test_twenty_ninth_december_to_fourth_january(self, day: date, inside: bool) -> None:
        assert doy.in_new_year_window(day) is inside

    def test_seven_days_a_season_on_the_main_set(self) -> None:
        """2000-01-01..04 and 2015-12-29..31 are the span's partial seasons, and the New Years
        of 2001 to 2015 its fifteen whole ones: 4 + 15 × 7 + 3."""
        assert int(IN_WINDOW.sum()) == 4 + 15 * 7 + 3

    def test_the_window_is_the_headline_exclusion_and_the_fixed_date_model_on_every_day(
        self,
    ) -> None:
        """§6.6's window is written three times, and the three are one window (review round 11,
        O-R1 = F-R2): :func:`~gcpsig.acquisition.day_of_year.in_new_year_window`, this diagnostic's; the
        headline exclusion's seven dates (``anomaly.enrichment.NEW_YEAR_EXCLUSION_DATES``,
        Appendix A "Phase-4 headline event exclusion"), the window the diagnostic reports on; and
        the days ``phase4_fields.realise_structure`` raises under the New-Year model alone, the
        bump whose size, A_W, is the diagnostic's unit. An amendment that moves one copy fails
        here until it moves the others.

        Oracle: each copy read through its own reader, on every day from 1998 to 2026, leap and
        common years alike; and §6.6's count, 4 days of 1998's season, 28 whole seasons of 7, and 3
        days of 2027's, so the three cannot agree by all being empty."""
        first, last = date(1998, 1, 1), date(2026, 12, 31)
        days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        diagnostic = np.array([doy.in_new_year_window(d) for d in days])
        headline = np.array([(d.month, d.day) in NEW_YEAR_EXCLUSION_DATES for d in days])
        grid = ControlGrid(datetime(1998, 1, 1, tzinfo=timezone.utc), len(days))
        model = StructureModel("new_year_alone", newyear=1.0)
        raised = realise_structure(grid, model, np.random.default_rng(0)).var_day != 1.0
        assert int(diagnostic.sum()) == 4 + 28 * 7 + 3
        assert np.array_equal(diagnostic, headline)
        assert np.array_equal(diagnostic, raised)


class TestThePlantedBump:
    @pytest.mark.parametrize("planted", [0.0, 0.3, 1.0, 3.0])
    def test_the_estimate_recovers_the_planted_size(self, planted: float) -> None:
        """Mean of 200 replicates within four of its standard errors of the planted ``s``."""
        sums = _synthetic(np.random.default_rng([11, int(planted * 10)]), planted, replicates=200)
        estimates = []
        for row in sums:
            estimates.append(doy.new_year_departure(_stats(row), fixed_date_unit=A_W).estimate)
        values = np.array(estimates)
        assert abs(values.mean() - planted) < 4 * values.std(ddof=1) / math.sqrt(len(values))
        # The design's resolution: one replicate's SE is near √(2/n_W)/A_W.
        n_window = int(IN_WINDOW.sum()) * 86_400
        assert values.std(ddof=1) == pytest.approx(math.sqrt(2 / n_window) / A_W, rel=0.15)

    @pytest.mark.parametrize("jitter", [0.0, 0.01])
    def test_the_interval_covers_at_its_nominal_rate(self, jitter: float) -> None:
        """Day-level structure the window does not carry: the day-clustered interval still covers.

        Three hundred replicates at 0.95: covering 270 or fewer is below the nominal rate at about
        p = 0.01 (binomial), and 299 or more is suspiciously wide.
        """
        planted = 0.5
        sums = _synthetic(
            np.random.default_rng([12, int(jitter * 1000)]),
            planted,
            replicates=300,
            day_jitter=jitter,
        )
        covered = 0
        for row in sums:
            lo, hi = doy.new_year_departure(_stats(row), fixed_date_unit=A_W).interval
            covered += lo <= planted <= hi
        assert 270 < covered < 299

    def test_the_interval_counts_the_baseline_s_own_noise(self) -> None:
        """A baseline as small as the window (8–14 January each year): the ratio's noise is half
        the baseline's, so an interval that left it out would cover about 83%, not 95%."""
        window = [d for d in DAYS if doy.in_new_year_window(d)]
        baseline = [d for d in DAYS if d.month == 1 and 8 <= d.day <= 14]
        days = window + baseline
        planted, n = 0.5, 86_400
        rng = np.random.default_rng(20)
        chi = rng.chisquare(n, size=(300, len(days)))
        sums = chi * np.array([1.0 + planted * A_W] * len(window) + [1.0] * len(baseline))
        covered = 0
        for row in sums:
            stats = [DayStatistic(d, float(s), n) for d, s in zip(days, row, strict=True)]
            lo, hi = doy.new_year_departure(stats, fixed_date_unit=A_W).interval
            covered += lo <= planted <= hi
        assert 270 < covered < 299

    def test_seconds_as_the_unit_would_under_cover_the_same_structure(self) -> None:
        """Power for the day cluster: the per-second interval, √(2/n) a side, misses the jittered
        replicates far more often than its 5%."""
        planted = 0.5
        sums = _synthetic(np.random.default_rng(13), planted, replicates=300, day_jitter=0.01)
        n_w, n_r = int(IN_WINDOW.sum()) * 86_400, int((~IN_WINDOW).sum()) * 86_400
        naive_se = math.sqrt(2 / n_w + 2 / n_r) / A_W
        covered = 0
        for row in sums:
            estimate = doy.new_year_departure(_stats(row), fixed_date_unit=A_W).estimate
            covered += abs(estimate - planted) <= 1.96 * naive_se
        assert covered < 240

    def test_a_season_is_read_on_its_own_days(self) -> None:
        """A bump planted in one season alone shows in that season's reading and no other's."""
        rng = np.random.default_rng(14)
        chi = rng.chisquare(86_400, size=len(DAYS))
        # A window day's season is the year of the 1 January it is nearest.
        season_2008 = np.array(
            [doy.in_new_year_window(d) and d.year + (d.month == 12) == 2008 for d in DAYS]
        )
        sums = chi * np.where(season_2008, 1.0 + 30.0 * A_W, 1.0)
        result = doy.new_year_departure(_stats(sums), fixed_date_unit=A_W)
        assert result.by_season[2008] == pytest.approx(30.0, abs=1.5)
        others = [v for season, v in result.by_season.items() if season != 2008]
        assert max(abs(v) for v in others) < 1.5
        assert sorted(result.by_season) == list(range(2000, 2017))


class TestTheReading:
    @pytest.mark.parametrize(
        ("interval", "reading"),
        [
            ((-0.05, 0.05), "within"),
            ((0.15, 0.25), "beyond"),
            ((-0.25, -0.15), "beyond"),
            ((0.05, 0.15), "unresolved"),
            ((-0.15, 0.05), "unresolved"),
        ],
    )
    def test_the_interval_against_a_tolerance_of_a_tenth(
        self, interval: tuple[float, float], reading: str
    ) -> None:
        assert doy.read_against(interval, 0.1) == reading

    def test_the_design_tolerances(self) -> None:
        assert dict(doy.TOLERANCES) == {"full_rule_2026_09_20": 0.3, "all_events_2026_09_23": 0.1}

    def test_a_bump_of_one_unit_is_beyond_both_and_none_within_both(self) -> None:
        rng = np.random.default_rng(15)
        big = doy.new_year_departure(
            _stats(_synthetic(rng, 1.0, replicates=1)[0]), fixed_date_unit=A_W
        )
        assert set(big.readings.values()) == {"beyond"}
        none = doy.new_year_departure(
            _stats(_synthetic(rng, 0.0, replicates=1)[0]), fixed_date_unit=A_W
        )
        assert set(none.readings.values()) == {"within"}

    @pytest.mark.parametrize(
        ("name", "value"),
        [("BASELINE", "flanking_weeks"), ("CLUSTER", "second"), ("READING", "point")],
    )
    def test_another_choice_is_refused_by_the_entry_point(
        self, monkeypatch: pytest.MonkeyPatch, name: str, value: str
    ) -> None:
        monkeypatch.setattr(doy, name, value)
        sums = _synthetic(np.random.default_rng(16), 0.0, replicates=1)[0]
        with pytest.raises(ValueError):
            doy.new_year_departure(_stats(sums), fixed_date_unit=A_W)

    @pytest.mark.parametrize("unit", [0.0, -A_W, math.inf, math.nan])
    def test_a_unit_that_is_not_positive_and_finite_is_refused(self, unit: float) -> None:
        sums = _synthetic(np.random.default_rng(17), 0.0, replicates=1)[0]
        with pytest.raises(ValueError):
            doy.new_year_departure(_stats(sums), fixed_date_unit=unit)

    def test_a_side_with_one_day_is_refused(self) -> None:
        days = [DayStatistic(date(2005, 1, 1), 86_400.0, 86_400)]
        days += [DayStatistic(date(2005, 6, d), 86_400.0, 86_400) for d in range(1, 10)]
        with pytest.raises(ValueError):
            doy.new_year_departure(days, fixed_date_unit=A_W)

    def test_days_without_a_reported_second_are_left_out(self) -> None:
        sums = _synthetic(np.random.default_rng(18), 0.0, replicates=1)[0]
        stats = _stats(sums)
        base = doy.new_year_departure(stats, fixed_date_unit=A_W)
        padded = [*stats, DayStatistic(date(2016, 1, 1), 0.0, 0)]
        again = doy.new_year_departure(padded, fixed_date_unit=A_W)
        assert (again.estimate, again.window_days) == (base.estimate, base.window_days)


class TestTheReader:
    """The archive's days, written in GCP's format, cleaned, and read back."""

    EGGS = (1, 2, 100)  # 100 is among §4.2's unsynchronised eggs

    def _archive(self, tmp_path: Path) -> tuple[Path, dict[date, np.ndarray]]:
        rng = np.random.default_rng(19)
        raw, written = tmp_path / "raw", {}
        seconds = list(range(0, 3_000)) + list(range(5_000, 6_000))
        for day in (date(2003, 12, 31), date(2004, 1, 1)):
            values = rng.binomial(200, 0.5, size=(len(seconds), len(self.EGGS))).astype(float)
            values[rng.random(values.shape) < 0.1] = np.nan
            values[100:110, :2] = np.nan  # ten seconds only the unsynchronised egg reports
            write_gcp_day(raw, day, seconds, values, self.EGGS)
            written[day] = values
        spec = tmp_path / "no_rotten.json"
        spec.write_text("[]\n", encoding="utf-8")
        out = tmp_path / "archive"
        clean_archive(raw, out, rotten_egg_spec=spec)
        return out, written

    def test_each_day_is_its_hand_computed_sum(self, tmp_path: Path) -> None:
        archive, written = self._archive(tmp_path)
        read = doy.archive_day_statistics(archive, date(2003, 12, 31), date(2004, 1, 1))
        assert [s.day for s in read] == [date(2003, 12, 31), date(2004, 1, 1)]
        for stat in read:
            kept = written[stat.day][:, :2]  # egg 100 excluded
            z = (kept - 100.0) / math.sqrt(50.0)
            n = np.sum(~np.isnan(z), axis=1)
            net = np.nansum(z, axis=1)[n > 0] / np.sqrt(n[n > 0])
            assert stat.n_seconds == int(np.sum(n > 0))
            assert np.all(n[100:110] == 0)  # the seconds only egg 100 reported are not counted
            assert stat.sum_sq == pytest.approx(float(np.dot(net, net)), rel=1e-12)

    def test_a_span_that_ends_before_it_starts_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            doy.archive_day_statistics(tmp_path, date(2004, 1, 2), date(2004, 1, 1))


def test_the_profile_pools_a_date_across_years() -> None:
    days = [
        DayStatistic(date(2001, 3, 1), 10.0, 5),
        DayStatistic(date(2002, 3, 1), 30.0, 15),
        DayStatistic(date(2004, 2, 29), 4.0, 4),
        DayStatistic(date(2005, 3, 2), 0.0, 0),
    ]
    assert doy.calendar_profile(days) == {(2, 29): (1.0, 4, 1), (3, 1): (2.0, 20, 2)}


def test_the_module_reads_no_event_label_and_no_anchor() -> None:
    """Label-free (§6.6) and outside §7.8-D3's anchor: neither the registry nor the anchor is
    imported by it, directly or transitively."""
    tree = ast.parse(_MODULE.read_text(encoding="utf-8"))
    direct = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert not {m for m in direct if "registry" in m or "anchor" in m or "eventset" in m}
    probe = (
        "import sys, gcpsig.acquisition.day_of_year; "
        "bad = [m for m in sys.modules if m.startswith('gcpsig') and "
        "('registry' in m or 'anchor' in m or 'eventset' in m or 'enrichment' in m)]; "
        "sys.exit(1 if bad else 0)"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr
