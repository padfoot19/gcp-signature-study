"""Tests for ``gcpsig.controls.phase4_fields`` — the §6.8.5(a) score-level fields.

Oracles, named per test: the shared-seconds overlap correlation (3 − ℓ)/3, the explicit block sum,
the scan's own ``build_window_starts`` for which windows fit, direct calendar arithmetic for each
structure's shape, a per-second average for the diurnal and midnight cases, and the product rule for
the composite.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from gcpsig.anomaly.enrichment import build_aggregate_score_field
from gcpsig.anomaly.scan import build_window_starts
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_EXCESS,
    SECONDS_PER_DAY,
    STRUCTURED_MODELS,
    WINDOWS_PER_DAY,
    ControlGrid,
    StructureCovariates,
    StructureModel,
    StructureResponse,
    _burst_window_fraction,
    _day_info,
    _draw_bursts,
    diurnal_offline_mask,
    null_substrate_scores,
    production_keep_mask,
    realise_structure,
    score_frame,
    structure_covariates,
    structured_scores,
)

UTC = timezone.utc


def _grid(first: date, n_days: int) -> ControlGrid:
    return ControlGrid(datetime(first.year, first.month, first.day, tzinfo=UTC), n_days)


def _window_index(grid: ControlGrid, when: datetime) -> int:
    return int((when - grid.start).total_seconds()) // 300


# ------------------------------------------------------------------------------ the null field


class TestNullSubstrate:
    def test_each_window_is_the_normalised_sum_of_its_three_blocks(self) -> None:
        """Oracle: the blocks drawn directly from an identical generator."""
        n = 50
        blocks = np.random.default_rng(3).standard_normal(n + 2)
        expected = (blocks[:-2] + blocks[1:-1] + blocks[2:]) / math.sqrt(3.0)
        got = null_substrate_scores(n, np.random.default_rng(3))
        np.testing.assert_allclose(got, expected, rtol=0, atol=1e-15)

    def test_overlap_correlation_is_the_shared_seconds_fraction(self) -> None:
        """Lag ℓ shares (3 − ℓ) of three blocks: 2/3, 1/3, then nothing."""
        x = null_substrate_scores(400_000, np.random.default_rng(1))
        se = 1.0 / math.sqrt(x.size)
        assert abs(x.var() - 1.0) < 6 * math.sqrt(2.0) * se
        for lag, rho in ((1, 2 / 3), (2, 1 / 3), (3, 0.0), (7, 0.0)):
            r = float(np.corrcoef(x[:-lag], x[lag:])[0, 1])
            assert abs(r - rho) < 6 * se, (lag, r)

    def test_rejects_an_empty_field(self) -> None:
        with pytest.raises(ValueError):
            null_substrate_scores(0, np.random.default_rng(0))


class TestProductionKeepMask:
    def test_the_windows_that_fit_are_the_scans(self) -> None:
        """Oracle: the scan's own ``build_window_starts`` over the same span."""
        grid = _grid(date(2001, 3, 1), 3)
        n_fit = len(build_window_starts(grid.start, grid.end))
        keep = production_keep_mask(grid.n_windows, np.random.default_rng(0))
        assert n_fit == grid.n_windows - 2
        assert not keep[n_fit:].any()
        assert int((~keep[:n_fit]).sum()) == round(0.10 * n_fit)

    def test_the_holdout_is_the_head_of_a_uniform_permutation(self) -> None:
        """The scan's rule: the first round(n_fit · fraction) of a permutation of the fitting windows."""
        n = 1_000
        keep = production_keep_mask(n, np.random.default_rng(9), holdout_fraction=0.2)
        head = np.random.default_rng(9).permutation(n - 2)[: round(0.2 * (n - 2))]
        assert set(np.flatnonzero(~keep[: n - 2])) == set(head.tolist())

    @pytest.mark.parametrize("fraction", [0.0, 1.0, -0.1])
    def test_rejects_a_degenerate_fraction(self, fraction: float) -> None:
        with pytest.raises(ValueError):
            production_keep_mask(100, np.random.default_rng(0), holdout_fraction=fraction)

    def test_rejects_a_grid_no_window_fits(self) -> None:
        with pytest.raises(ValueError):
            production_keep_mask(2, np.random.default_rng(0))


class TestControlGrid:
    def test_positions_and_span(self) -> None:
        grid = _grid(date(2001, 3, 1), 4)
        starts = grid.window_starts()
        assert grid.n_windows == 4 * 288 == len(starts)
        assert starts[0] == grid.start and starts[-1] == grid.end - timedelta(seconds=300)

    @pytest.mark.parametrize(
        "start",
        [
            datetime(2001, 3, 1),
            datetime(2001, 3, 1, tzinfo=timezone(timedelta(hours=8))),
            datetime(2001, 3, 1, 6, tzinfo=UTC),
        ],
    )
    def test_rejects_a_start_that_is_not_a_utc_midnight(self, start: datetime) -> None:
        with pytest.raises(ValueError):
            ControlGrid(start, 4)

    def test_a_zone_reading_utc_at_the_start_keeps_its_days_in_utc(self) -> None:
        """Oracle: §6.8 item 5, "Days are UTC dates". Europe/London reads UTC on 1 January and
        moved ``end`` an hour short of the windows in July (the ``controls/`` round, chunk 2, lens
        3, I8)."""
        grid = ControlGrid(datetime(2000, 1, 1, tzinfo=ZoneInfo("Europe/London")), 200)
        assert grid.end == datetime(2000, 7, 19, tzinfo=UTC)
        assert grid.end.utcoffset() == timedelta(0)
        scores = np.zeros(grid.n_windows)
        keep = np.ones(grid.n_windows, dtype=bool)
        field_ = build_aggregate_score_field(
            score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
        )
        assert field_.n_days == 200

    def test_rejects_a_single_day(self) -> None:
        with pytest.raises(ValueError):
            ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 1)

    def test_score_frame_keeps_the_kept(self) -> None:
        grid = _grid(date(2001, 3, 1), 2)
        scores = np.arange(grid.n_windows, dtype=np.float64)
        keep = np.zeros(grid.n_windows, dtype=bool)
        keep[[5, 17]] = True
        frame = score_frame(grid, scores, keep)
        assert frame["score"].tolist() == [5.0, 17.0]
        assert frame["window_start"].iloc[1] == grid.start + timedelta(seconds=17 * 300)
        with pytest.raises(ValueError):
            score_frame(grid, scores[:-1], keep)


# ------------------------------------------------------------------------------- structure


def _model(label: str, **amplitudes: Any) -> StructureModel:
    return StructureModel(label, **amplitudes)


def _variance(model: StructureModel, grid: ControlGrid, seed: int = 0) -> np.ndarray:
    return structure_covariates(grid, model, np.random.default_rng(seed)).variance


class TestStructureShapes:
    """Each single structure against its calendar definition, on windows inside one day.

    Oracle: the shapes §6.8 item 5 registers (amendment 2026-10-30, fourth entry), through the
    runner's entry point. Their provenance, the adoption measurement's source, is pinned in
    ``test_phase4_port_provenance.py``.
    """

    GRID = _grid(date(2003, 12, 20), 400)

    def _at(self, cov: np.ndarray, day: date, hour: int = 12) -> float:
        when = datetime(day.year, day.month, day.day, hour, tzinfo=UTC)
        return float(cov[_window_index(self.GRID, when)])

    def test_a_model_with_nothing_has_no_structure(self) -> None:
        cov = structure_covariates(self.GRID, StructureModel("none"), np.random.default_rng(0))
        for name in ("variance", "mean", "lag"):
            np.testing.assert_allclose(getattr(cov, name), 0.0, atol=1e-12)

    @pytest.mark.parametrize(("field", "peak"), [("seasonal", 355), ("seasonal_march", 80)])
    def test_seasonal_cosines(self, field: str, peak: int) -> None:
        cov = _variance(_model("s", **{field: 1.0}), self.GRID)
        for day in (date(2004, 2, 10), date(2004, 6, 21), date(2004, 9, 1)):
            doy = day.timetuple().tm_yday
            expected = math.cos(2 * math.pi * (doy - peak) / 365.25)
            assert self._at(cov, day) == pytest.approx(expected, abs=1e-9), day

    def test_new_year_window_is_29_december_to_4_january_in_a_leap_year(self) -> None:
        """2004 is a leap year: its 29 December is day 364 of 366, still three from 1 January."""
        cov = _variance(StructureModel("ny", newyear=1.0), self.GRID)
        inside = (date(2003, 12, 29), date(2004, 1, 4), date(2004, 12, 29), date(2005, 1, 4))
        outside = (date(2003, 12, 28), date(2004, 1, 5), date(2004, 12, 28))
        for day in inside:
            assert self._at(cov, day) == pytest.approx(1.0, abs=1e-12), day
        for day in outside:
            assert self._at(cov, day) == pytest.approx(0.0, abs=1e-12), day

    def test_weekly(self) -> None:
        """Saturday and Sunday at 1, the five other days at −0.4, over one whole week."""
        cov = _variance(StructureModel("w", weekly=1.0), self.GRID)
        week = [date(2004, 3, 6) + timedelta(days=i) for i in range(7)]  # Saturday to Friday
        assert [d.strftime("%a") for d in week[:2]] == ["Sat", "Sun"]
        for day in week:
            expected = 1.0 if day.weekday() >= 5 else -0.4
            assert self._at(cov, day) == pytest.approx(expected), day

    def test_diurnal_is_the_window_mean_of_the_per_second_cosine(self) -> None:
        """Oracle: the per-second cosine averaged over the window's 900 seconds."""
        cov = _variance(StructureModel("d", diurnal=1.0), self.GRID)
        omega = 2 * math.pi / 86_400
        for offset in (0, 47, 150, 287):
            seconds = offset * 300 + np.arange(900)
            expected = float(np.cos(omega * seconds).mean())
            assert float(cov[40 * WINDOWS_PER_DAY + offset]) == pytest.approx(expected, abs=1e-12)

    def test_a_window_across_midnight_is_time_weighted(self) -> None:
        """23:55 on 28 December spends 300 s outside the New-Year window and 600 s inside it."""
        cov = _variance(StructureModel("ny", newyear=1.0), self.GRID)
        at = _window_index(self.GRID, datetime(2004, 12, 28, 23, 55, tzinfo=UTC))
        assert float(cov[at]) == pytest.approx(600 / 900, abs=1e-12)
        at = _window_index(self.GRID, datetime(2004, 12, 28, 23, 50, tzinfo=UTC))
        assert float(cov[at]) == pytest.approx(300 / 900, abs=1e-12)

    def test_negative_amplitude_raises(self) -> None:
        with pytest.raises(ValueError):
            _variance(StructureModel("bad", seasonal=-1.0), self.GRID)

    @pytest.mark.parametrize("amplitude", [math.nan, math.inf])
    def test_a_non_finite_amplitude_raises(self, amplitude: float) -> None:
        """The ``controls/`` round, chunk 2, lens 3, I6: both passed ``a < 0``."""
        with pytest.raises(ValueError):
            _variance(StructureModel("bad", era=amplitude), self.GRID)


class TestEra:
    GRID = _grid(date(2003, 12, 20), 400)

    def test_constant_within_a_calendar_year_and_drawn_per_year(self) -> None:
        cov = structure_covariates(
            self.GRID, StructureModel("e", era=1.0), np.random.default_rng(4)
        )
        noon = np.arange(self.GRID.n_days) * WINDOWS_PER_DAY + 144
        years = np.array([(self.GRID.start + timedelta(days=int(d))).year for d in range(400)])
        for name in ("variance", "mean", "lag"):
            values = getattr(cov, name)[noon]
            levels = {int(y): np.unique(np.round(values[years == y], 12)) for y in np.unique(years)}
            assert all(v.size == 1 for v in levels.values()), (name, levels)
            assert len({float(v[0]) for v in levels.values()}) == len(levels), name

    def test_the_three_drifts_are_independent_draws(self) -> None:
        """The era moves variance, mean and lag by separate normals, not one shared draw.

        Over 20 calendar years the three yearly level vectors differ; one draw reused would make two
        of them equal.
        """
        grid = _grid(date(2000, 1, 1), 7_305)
        cov = structure_covariates(grid, StructureModel("e", era=1.0), np.random.default_rng(8))
        first_noon = np.array(
            [_window_index(grid, datetime(y, 1, 1, 12, tzinfo=UTC)) for y in range(2000, 2020)]
        )
        levels = {name: getattr(cov, name)[first_noon] for name in ("variance", "mean", "lag")}
        for a, b in (("variance", "mean"), ("variance", "lag"), ("mean", "lag")):
            assert not np.allclose(levels[a], levels[b]), (a, b)
            assert abs(float(np.corrcoef(levels[a], levels[b])[0, 1])) < 0.95, (a, b)

    def test_amplitude_scales_the_covariates(self) -> None:
        """Same generator, twice the amplitude: every covariate doubles."""
        one = structure_covariates(
            self.GRID, StructureModel("e", era=1.0), np.random.default_rng(4)
        )
        two = structure_covariates(
            self.GRID, StructureModel("e", era=2.0), np.random.default_rng(4)
        )
        for name in ("variance", "mean", "lag"):
            np.testing.assert_allclose(getattr(two, name), 2 * getattr(one, name), atol=1e-12)


class TestBursts:
    def test_burst_windows_carry_up_to_the_full_excess(self) -> None:
        grid = _grid(date(2001, 1, 1), 3_000)
        cov = _variance(StructureModel("b", bursts=True), grid, seed=11)
        full = BURST_EXCESS / A_W
        assert cov.min() == pytest.approx(0.0, abs=1e-12)
        assert cov.max() == pytest.approx(full)
        # The expected fraction of time in a burst: one per 30 days, 6 h long, is 1/120.
        assert 0.4 / 120 < float(cov.mean()) / full < 2.5 / 120

    def test_bursts_cover_a_hundred_and_twentieth_of_the_time(self) -> None:
        """Oracle: one burst per 30 days, exponential with mean 6 h, covers 1/120 of the time in
        expectation. Over 40,000 days the summed duration's SD is √(2/λ) of its mean, λ = 40,000/30
        bursts, so 4 SD is ±0.155. The band above admitted a halved mean (the `scripts/` round, chunk
        2, lens 7, V4); the summed duration, not the union, keeps overlaps out of it."""
        grid = _grid(date(2001, 1, 1), 40_000)
        starts, ends = _draw_bursts(grid, np.random.default_rng(11))
        share = float((ends - starts).sum()) / (grid.n_days * SECONDS_PER_DAY) * 120
        assert abs(share - 1.0) < 4 * math.sqrt(2 / (40_000 / 30))


class TestComposite:
    def test_multipliers_compose_by_product(self) -> None:
        """Oracle: the singles' multipliers (1 + A_W · v) multiplied, for the non-random structures."""
        grid = _grid(date(2003, 12, 20), 400)
        parts = ("seasonal", "seasonal_march", "newyear", "weekly", "diurnal")
        product = np.ones(grid.n_windows)
        for field in parts:
            product *= 1.0 + A_W * _variance(_model(field, **{field: 1.0}), grid)
        together = _variance(_model("all", **dict.fromkeys(parts, 1.0)), grid)
        oracle = (product - 1.0) / A_W
        # Inside one day the product of window means is exact. The two windows that straddle
        # midnight average the day-level product, which differs from it at order A_W².
        inside = np.tile(np.arange(WINDOWS_PER_DAY) < WINDOWS_PER_DAY - 2, grid.n_days)
        np.testing.assert_allclose(together[inside], oracle[inside], atol=1e-9)
        assert float(np.abs(together - oracle)[~inside].max()) < 10 * A_W

    def test_the_registered_seven(self) -> None:
        """Oracle: docs/amendments.md 2026-10-21, third entry — six single structures at 1x, and all of them."""
        by_label = {m.label: m for m in STRUCTURED_MODELS}
        assert len(STRUCTURED_MODELS) == 7 == len(by_label)
        amps = ("era", "diurnal", "weekly", "seasonal", "seasonal_march", "newyear")
        singles = [m for m in STRUCTURED_MODELS if m.label != "all_1"]
        assert sorted(next(a for a in amps if getattr(m, a)) for m in singles) == sorted(amps)
        for m in singles:
            assert sorted(getattr(m, a) for a in amps) == [0, 0, 0, 0, 0, 1.0]
            assert not m.bursts
        composite = by_label["all_1"]
        assert all(getattr(composite, a) == 1.0 for a in amps) and composite.bursts


class TestStructuredScores:
    def test_second_order_in_each_covariate(self) -> None:
        """Oracle: β·x + β₂·x² per covariate, summed — written out for v = 2, μ = −1, ρ = 0.5."""
        n = 20
        null = np.random.default_rng(0).standard_normal(n)
        cov = StructureCovariates(np.full(n, 2.0), np.full(n, -1.0), np.full(n, 0.5))
        response = StructureResponse(
            variance=0.1, variance_sq=0.01, mean=0.2, mean_sq=0.03, lag=-0.4, lag_sq=0.08
        )
        expected = 0.1 * 2 + 0.01 * 4 + 0.2 * -1 + 0.03 * 1 - 0.4 * 0.5 + 0.08 * 0.25
        np.testing.assert_allclose(structured_scores(null, cov, response), null + expected)

    def test_a_sign_blind_response_raises_both_signs(self) -> None:
        """A pure quadratic response scores a lowered and a raised variance alike."""
        cov = StructureCovariates(np.array([-1.5, 1.5]), np.zeros(2), np.zeros(2))
        response = StructureResponse(
            variance=0.0, variance_sq=0.2, mean=0.0, mean_sq=0.0, lag=0.0, lag_sq=0.0
        )
        got = structured_scores(np.zeros(2), cov, response)
        assert got[0] == got[1] > 0

    def test_rejects_mismatched_covariates(self) -> None:
        """A broadcastable shape, so the refusal is the guard's: with (4,) numpy's own broadcast
        error raised the same type with the guard deleted (lens 7, V8)."""
        cov = StructureCovariates(np.zeros(5), np.zeros(5), np.zeros(1))
        zero = StructureResponse(
            variance=0.0, variance_sq=0.0, mean=0.0, mean_sq=0.0, lag=0.0, lag_sq=0.0
        )
        with pytest.raises(ValueError):
            structured_scores(np.zeros(5), cov, zero)


class TestTheUnit:
    def test_a_w_puts_the_linear_standardisation_at_0334_and_the_event_z_near_it(self) -> None:
        """§6.8 item 5 names the statistic (amendment 2026-10-30, fourth entry; K4).

        A window whose per-second network variance is 1 + A_W has χ² = (1 + A_W)·χ²₉₀₀ in
        expectation. Oracle 1: the linear standardisation (χ² − T)/√(2T), which reads exactly
        0.334. Oracle 2: the GCP's event Z, the normal score of the χ²'s tail (Bancel & Nelson
        2008 p. 10), E[Φ⁻¹(F₉₀₀(s·x))] by quadrature, 0.332, within 1% but not equal.
        """
        from scipy import integrate, stats

        t = 900
        assert A_W * t / math.sqrt(2 * t) == pytest.approx(0.334, rel=1e-14)
        s = 1.0 + A_W
        lo, hi = stats.chi2.ppf([1e-12, 1.0 - 1e-12], t)
        event_z, _ = integrate.quad(
            lambda x: stats.norm.ppf(stats.chi2.cdf(s * x, t)) * stats.chi2.pdf(x, t),
            lo,
            hi,
            limit=400,
        )
        assert event_z == pytest.approx(0.334, rel=0.01)
        assert event_z < 0.334 * (1 - 1e-3)


class TestTheCampaignCells:
    """The mutation campaign's survivors (the controls/ round, 2026-11-03)."""

    def test_the_null_scores_leave_the_generator_where_their_blocks_do(self) -> None:
        """Oracle: n + 2 normals, the blocks of n windows of 3. A longer draw gives the same field,
        but the holdout, structure and placement read this generator next, so one more draw moved
        every replicate's. The campaign called that a stream's prefix (lens 8, L2)."""
        rng, reference = np.random.default_rng(3), np.random.default_rng(3)
        null_substrate_scores(50, rng)
        reference.standard_normal(52)
        np.testing.assert_array_equal(rng.standard_normal(4), reference.standard_normal(4))

    @pytest.mark.parametrize(
        ("year", "length"), [(1900, 365), (2000, 366), (2003, 365), (2004, 366), (2100, 365)]
    )
    def test_a_year_s_length_is_the_gregorian_rule(self, year: int, length: int) -> None:
        """Oracle: the calendar. The main set starts in 2000, a 400-year leap year, so the New-Year
        window's distance from 31 December read its length; no test reached a century year."""
        grid = ControlGrid(datetime(year, 12, 30, tzinfo=UTC), 2)
        _, _, doy, lengths = _day_info(grid)
        assert lengths.tolist() == [length, length]
        assert doy.tolist() == [length - 1, length]

    def test_one_window_of_null_scores(self) -> None:
        assert null_substrate_scores(1, np.random.default_rng(0)).shape == (1,)

    def test_one_fitting_window_is_held_out_whole(self) -> None:
        """Oracle: the stated bound, one window that fits, of which the holdout is one."""
        assert not production_keep_mask(3, np.random.default_rng(0)).any()

    def test_a_holdout_that_rounds_to_none_holds_out_one(self) -> None:
        """Oracle: "max(1, round(n_fit · fraction))": four that fit at a tenth hold out one."""
        keep = production_keep_mask(6, np.random.default_rng(0), holdout_fraction=0.1)
        assert int((~keep[:4]).sum()) == 1

    def test_three_eggs_make_a_diurnal_network(self) -> None:
        """Oracle: "at least 3 eggs", one a cluster."""
        assert diurnal_offline_mask(3).shape == (SECONDS_PER_DAY, 3)

    def test_a_burst_running_to_the_span_s_end(self) -> None:
        """Oracle: an end clipped to the horizon is a valid end."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 2)
        horizon = 2 * SECONDS_PER_DAY
        fraction = _burst_window_fraction(
            grid, np.array([horizon - 600], dtype=np.int64), np.array([horizon], dtype=np.int64)
        )
        assert fraction[-3] == pytest.approx(600 / 900)

    def test_the_era_draws_are_the_model_s(self) -> None:
        """Oracle: §6.8 item 5's era term, worked from the same draws: one standard normal per
        calendar year for each of variance, mean and lag-1, scaled by the amplitude."""
        grid = ControlGrid(datetime(2001, 12, 30, tzinfo=UTC), 4)
        model = StructureModel(label="era_2", era=2.0)
        realised = realise_structure(grid, model, np.random.default_rng(7))
        draws = np.random.default_rng(7)
        e_v, e_mu, e_rho = (draws.standard_normal(2) for _ in range(3))
        index = np.array([0, 0, 1, 1])
        np.testing.assert_allclose(realised.var_day, 1.0 + 2.0 * A_W * e_v[index], rtol=1e-14)
        np.testing.assert_allclose(realised.mean_day, 2.0 * e_mu[index], rtol=1e-14)
        np.testing.assert_allclose(realised.lag_day, 2.0 * e_rho[index], rtol=1e-14)
