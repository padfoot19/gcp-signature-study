"""§6.9.2 population-density proximity: the per-egg effect, the population sum, the slope, the verdict.

Oracles, by part:

- **⟨z²⟩ and Δ_egg**: trial sums chosen so the squares are whole numbers, worked by hand.
- **The population within a radius**: every cell of a small raster visited in turn, its centre's
  haversine distance taken with ``math``, and the counts summed.
- **The slope and its interval**: ``scipy.stats.linregress`` and Student's t quantile.
- **The verdict**: §6.9.2's three clauses on effects built to a known slope.
- **The frozen raster**: its SHA-256 as the provenance record gives it, typed here.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from scipy.stats import linregress
from scipy.stats import t as student_t

from gcpsig.alternatives import population_density as pd_
from gcpsig.paths.window import Window

T0 = datetime(2005, 3, 1, tzinfo=timezone.utc)
_RASTER = (
    Path(__file__).parents[2]
    / "data"
    / "auxiliary"
    / "gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11_2015_2pt5_min.tif"
)
_MAIN_RASTER = Path("/home/prayas/projects/gcp-signature-reanalysis") / _RASTER.relative_to(
    Path(__file__).parents[2]
)


def _window(columns: dict[int, list[float | None]]) -> Window:
    eggs = tuple(sorted(columns))
    rows = len(next(iter(columns.values())))
    sums = np.asarray(
        [[np.nan if columns[e][r] is None else columns[e][r] for e in eggs] for r in range(rows)],
        dtype=np.float32,
    )
    return Window(
        t_start=T0,
        duration_seconds=rows,
        egg_ids=eggs,
        trial_sums=sums,
        valid_mask=~np.isnan(sums),
    )


def test_the_constants_are_section_6_9_2_s() -> None:
    assert pd_.CONTROL_ID == "§6.9.2"
    assert (pd_.RADIUS_KM, pd_.ROBUSTNESS_RADII_KM) == (100.0, (50.0, 100.0, 200.0))
    assert (pd_.MIN_EVENTS, pd_.MIN_EGGS, pd_.ALPHA) == (30, 20, 0.05)
    # docs/auxiliary/gpw_v4_2015_unwpp_provenance.md, "Frozen file".
    assert pd_.GPW_SHA256 == "c5cfb61df2b783ef320e54c9ec2cccec9b023c245210e6b2d7d187e61f35ec96"


def test_an_egg_s_mean_squared_z_is_over_the_seconds_it_reported() -> None:
    # (110 − 100)² / 50 = 2 and (95 − 100)² / 50 = 0.5; egg 2's second second is missing.
    window = _window({1: [110.0, 95.0], 2: [90.0, None], 3: [None, None]})
    assert pd_.window_mean_squares(window) == {1: 1.25, 2: 2.0}


def test_an_egg_that_moved_is_one_unit_at_each_site_and_an_uncertain_site_is_counted_out() -> None:
    def at(when: datetime, columns: dict[int, list[float | None]]) -> Window:
        window = _window(columns)
        return Window(
            t_start=when,
            duration_seconds=window.duration_seconds,
            egg_ids=window.egg_ids,
            trial_sums=window.trial_sums,
            valid_mask=window.valid_mask,
        )

    early, late = (
        datetime(2003, 1, 1, tzinfo=timezone.utc),
        datetime(2008, 1, 1, tzinfo=timezone.utc),
    )
    here, there = (1, 10.0, 20.0), (1, 30.0, 40.0)

    def site_of(egg: int, when: datetime) -> tuple[int, float, float] | None:
        # Egg 1 moved on 2005-01-01; egg 2's site is never known.
        if egg == 2:
            return None
        return here if when < datetime(2005, 1, 1, tzinfo=timezone.utc) else there

    events = [at(early, {1: [110.0], 2: [110.0]}), at(late, {1: [100.0]})]
    baselines = [at(early, {1: [95.0], 2: [95.0]}), at(late, {1: [110.0]}), at(late, {1: [100.0]})]
    effects, unsited = pd_.egg_site_effects(events, baselines, site_of)
    # Here: event 2, baseline 0.5. There: event 0, baselines 2 and 0. Egg 2: two windows out.
    assert effects == {
        here: pd_.EggEffect(1, 1.5, 1, 1, site=here),
        there: pd_.EggEffect(1, -1.0, 1, 2, site=there),
    }
    assert unsited == {2: 2}


def _raster(
    path: Path,
    values: np.ndarray,
    *,
    west: float,
    north: float,
    cell: float,
    nodata: float = -9999.0,
) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(west, north, cell, cell),
        nodata=nodata,
    ) as out:
        out.write(values.astype(np.float32), 1)
    return path


def _by_every_cell(
    values: np.ndarray,
    west: float,
    north: float,
    cell: float,
    lat: float,
    lon: float,
    radius: float,
) -> float:
    total = 0.0
    for row in range(values.shape[0]):
        for col in range(values.shape[1]):
            value = float(values[row, col])
            if value < 0.0:
                continue
            phi = math.radians(north - (row + 0.5) * cell)
            lam = math.radians(west + (col + 0.5) * cell)
            a = (
                math.sin((phi - math.radians(lat)) / 2) ** 2
                + math.cos(math.radians(lat))
                * math.cos(phi)
                * math.sin((lam - math.radians(lon)) / 2) ** 2
            )
            if 2 * 6371.0088 * math.asin(math.sqrt(a)) <= radius:
                total += value
    return total


@pytest.fixture(scope="module")
def globe(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, np.ndarray]:
    rng = np.random.default_rng(3)
    values = rng.integers(0, 1_000, size=(90, 180)).astype(np.float64)
    values[rng.random(values.shape) < 0.05] = -9999.0
    values[rng.random(values.shape) < 0.03] = -5.0  # a negative count that is not the no-data value
    path = _raster(
        tmp_path_factory.mktemp("raster") / "globe.tif", values, west=-180.0, north=90.0, cell=2.0
    )
    return path, values


@pytest.mark.parametrize(
    ("lat", "lon", "radius"),
    [
        (40.35, -74.66, 500.0),
        (1.3, 103.8, 1_500.0),
        (-33.9, 151.2, 700.0),
        (75.0, 20.0, 900.0),  # high latitude: the circle is wide in longitude
        (10.0, 179.5, 800.0),  # across the antimeridian
        (-45.0, -179.9, 1_200.0),
        (89.0, 0.0, 400.0),  # the pole is inside the circle
        (0.0, 0.0, 30.0),  # smaller than a cell
    ],
)
def test_the_population_within_a_radius_is_the_sum_over_every_cell_inside_it(
    globe: tuple[Path, np.ndarray], lat: float, lon: float, radius: float
) -> None:
    path, values = globe
    with rasterio.open(path) as dataset:
        got = pd_.population_within(dataset, lat, lon, radius)
    assert got == pytest.approx(
        _by_every_cell(values, -180.0, 90.0, 2.0, lat, lon, radius), rel=1e-12
    )


def test_a_regional_raster_is_read_to_its_edge_and_no_further(tmp_path: Path) -> None:
    values = np.arange(1.0, 101.0).reshape(10, 10)
    path = _raster(tmp_path / "region.tif", values, west=0.0, north=10.0, cell=1.0)
    with rasterio.open(path) as dataset:
        near_edge = pd_.population_within(dataset, 5.0, 0.2, 300.0)
        outside = pd_.population_within(dataset, 5.0, -40.0, 300.0)
        far_north = pd_.population_within(dataset, 60.0, 5.0, 300.0)
    assert near_edge == pytest.approx(_by_every_cell(values, 0.0, 10.0, 1.0, 5.0, 0.2, 300.0))
    assert near_edge > 0.0 and outside == 0.0 and far_north == 0.0


def test_a_cell_holding_the_no_data_value_holds_no_population_whatever_its_sign(
    tmp_path: Path,
) -> None:
    values = np.full((10, 10), 7.0)
    values[4, 4] = 65_535.0  # the declared no-data value, a positive one
    path = _raster(
        tmp_path / "positive.tif", values, west=0.0, north=10.0, cell=1.0, nodata=65_535.0
    )
    with rasterio.open(path) as dataset:
        got = pd_.population_within(dataset, 5.5, 4.5, 2_000.0)
    assert got == 7.0 * 99


def test_a_point_off_the_globe_or_a_radius_of_nothing_is_refused(
    globe: tuple[Path, np.ndarray],
) -> None:
    with rasterio.open(globe[0]) as dataset:
        for lat, lon, radius in ((91.0, 0.0, 100.0), (0.0, 181.0, 100.0), (0.0, 0.0, 0.0)):
            with pytest.raises(ValueError):
                pd_.population_within(dataset, lat, lon, radius)


def test_the_classical_slope_and_its_interval_are_scipy_s() -> None:
    rng = np.random.default_rng(5)
    x = rng.uniform(4.0, 7.5, size=37)
    y = 0.02 * x + rng.standard_normal(37) * 0.01
    got = pd_.ols_slope(x, y, interval="classical")
    fit = linregress(x, y)
    half = float(student_t.ppf(0.975, 35)) * float(fit.stderr)
    assert got.beta == pytest.approx(float(fit.slope), rel=1e-10)
    assert got.intercept == pytest.approx(float(fit.intercept), rel=1e-9)
    assert got.interval == pytest.approx(
        (float(fit.slope) - half, float(fit.slope) + half), rel=1e-9
    )
    assert got.n_eggs == 37
    with pytest.raises(ValueError):
        pd_.ols_slope(x[:2], y[:2])
    with pytest.raises(ValueError):
        pd_.ols_slope(np.ones(5), y[:5])


def test_the_hc3_interval_is_the_matrix_sandwich_and_the_default() -> None:
    # The oracle: (X'X)⁻¹ X' diag(eᵢ² / (1 − hᵢ)²) X (X'X)⁻¹ in matrix form, hᵢ the diagonal of
    # the hat matrix, against the module's scalar form. Noise growing with x makes them differ
    # from the classical interval.
    rng = np.random.default_rng(6)
    x = rng.uniform(4.0, 7.5, size=41)
    y = 0.01 * x + rng.standard_normal(41) * 0.004 * (x - 3.0) ** 2
    design = np.column_stack([np.ones_like(x), x])
    inverse = np.linalg.inv(design.T @ design)
    coef = inverse @ design.T @ y
    resid = y - design @ coef
    hat = np.einsum("ij,jk,ik->i", design, inverse, design)
    meat = design.T @ (design * (resid**2 / (1.0 - hat) ** 2)[:, None])
    se = math.sqrt((inverse @ meat @ inverse)[1, 1])
    half = float(student_t.ppf(0.975, 39)) * se
    got = pd_.ols_slope(x, y)
    assert got.beta == pytest.approx(coef[1], rel=1e-10)
    assert got.interval == pytest.approx((coef[1] - half, coef[1] + half), rel=1e-9)
    assert pd_.ols_slope(x, y, interval="hc3") == got
    classical = pd_.ols_slope(x, y, interval="classical")
    assert abs((got.interval[1] - got.beta) / (classical.interval[1] - classical.beta) - 1) > 0.05


def test_hc3_refuses_a_point_with_leverage_one() -> None:
    # x = (0, 0, 1): the third point's leverage is 1/3 + (2/3)² / (2/3) = 1.
    x, y = np.asarray([0.0, 0.0, 1.0]), np.asarray([0.0, 1.0, 5.0])
    with pytest.raises(ValueError):
        pd_.ols_slope(x, y)
    assert pd_.ols_slope(x, y, interval="classical").beta == pytest.approx(4.5)


def _effects(
    slope: float, n: int, *, seed: int = 7, events: int = 40
) -> tuple[dict[int, pd_.EggEffect], dict[int, float]]:
    rng = np.random.default_rng(seed)
    population = {egg: float(rng.uniform(4.0, 7.5)) for egg in range(n)}
    effects = {
        egg: pd_.EggEffect(
            egg, slope * population[egg] + float(rng.standard_normal()) * 0.01, events, 400
        )
        for egg in range(n)
    }
    return effects, population


def test_the_verdict_follows_section_6_9_2_s_three_clauses() -> None:
    effects, population = _effects(0.05, 30)
    steep = pd_.run_population_density_test(effects, {100.0: population})
    assert steep.verdict == "consistent" and steep.rejected is True
    assert steep.slope is not None and steep.slope.interval[0] > 0.0 and steep.slope.n_eggs == 30
    flat_effects, flat_population = _effects(0.0, 30)
    flat = pd_.run_population_density_test(flat_effects, {100.0: flat_population})
    assert flat.verdict == "not_supported" and flat.rejected is False
    assert flat.slope is not None and flat.slope.interval[0] < 0.0 < flat.slope.interval[1]
    # Nineteen eggs on a steep line: under the minimum, whatever the interval reads.
    few_effects, few_population = _effects(0.05, 19)
    few = pd_.run_population_density_test(few_effects, {100.0: few_population})
    assert few.verdict == "underpowered" and few.slope is not None and few.slope.interval[0] > 0.0
    assert pd_.run_population_density_test(
        few_effects, {100.0: few_population}, min_eggs=19
    ).verdict == ("consistent")


def test_a_slope_interval_with_an_endpoint_at_zero_contains_it_and_reads_not_supported() -> None:
    """§6.9.2's rule: ``consistent`` where the slope's 95% interval *excludes* zero, and an
    endpoint at zero does not. The degenerate input that reaches the boundary exactly: eggs that
    report the expected value every second, whose mean squared z is 0 at the events and the
    baselines alike, so every Δ is exactly 0. Oracle: twenty units at Δ = 0 lie on the line
    Δ = 0, so β̂ = 0 with every residual 0, HC3's variance 0, and the interval is exactly
    (0.0, 0.0): it holds zero at both ends (end mutation campaign, ``population_density.py:676``,
    both clauses)."""
    effects = {egg: pd_.EggEffect(egg, 0.0, 40, 80) for egg in range(1, 21)}
    population = {egg: 3.0 + 0.1 * egg for egg in range(1, 21)}
    result = pd_.run_population_density_test(effects, {100.0: population})
    assert result.slope is not None and result.slope.n_eggs == 20
    assert (result.slope.beta, result.slope.interval) == (0.0, (0.0, 0.0))
    assert (result.verdict, result.rejected) == ("not_supported", False)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_one_effect_that_is_not_finite_is_refused_and_not_read_as_a_verdict(bad: float) -> None:
    """One unit's Δ not finite makes the slope and its interval NaN, and an interval of NaN excludes
    nothing: until 2026-12-15 the test read ``not_supported`` from effects that read ``consistent``
    without it. Oracle: the same thirty units, asserted ``consistent`` first, so the refusal is the
    one value's. The slope and §7.7's residual refuse it too, in either argument."""
    effects, population = _effects(0.05, 30)
    assert pd_.run_population_density_test(effects, {100.0: population}).verdict == "consistent"
    effects[4] = replace(effects[4], delta=bad)
    with pytest.raises(ValueError):
        pd_.run_population_density_test(effects, {100.0: population})
    x = np.arange(5.0)
    y = np.array([0.0, 1.0, 1.5, 3.5, 4.0])
    broken = np.array([0.0, 1.0, bad, 3.5, 4.0])
    for fit in (pd_.ols_slope, pd_.residual_fraction):
        fit(x, y)
        with pytest.raises(ValueError):
            fit(x, broken)
        with pytest.raises(ValueError):
            fit(broken, y)


@pytest.mark.parametrize("alpha", [math.nan, -0.1, 0.0, 1.0, 1.7])
def test_a_level_off_0_1_is_refused(alpha: float) -> None:
    """Level 1.7 reversed the interval, whose ends then each lay past zero, until 2026-12-15.
    Through the verdict's entry, on units it reads ``not_supported`` at the registered level."""
    effects, population = _effects(0.0, 30)
    assert pd_.run_population_density_test(effects, {100.0: population}).verdict == "not_supported"
    with pytest.raises(ValueError):
        pd_.run_population_density_test(effects, {100.0: population}, alpha=alpha)


def test_eggs_with_too_few_events_or_no_regressor_are_left_out_and_named() -> None:
    effects, population = _effects(0.0, 26)
    effects[0] = pd_.EggEffect(0, 9.0, 29, 400)  # one event short
    population[1] = -math.inf  # no one within the radius
    del population[2]  # no coordinates
    result = pd_.run_population_density_test(effects, {100.0: population})
    assert result.contributing_eggs == tuple(range(3, 26))
    assert result.excluded_eggs == {"too_few_events": (0,), "no_regressor": (1, 2)}
    assert result.slope is not None and result.slope.n_eggs == 23 and abs(result.slope.beta) < 0.01


def test_every_radius_is_reported_and_the_verdict_reads_its_own() -> None:
    effects, population = _effects(0.05, 30)
    noise = {
        egg: float(v) for egg, v in enumerate(np.random.default_rng(1).uniform(4, 7.5, size=30))
    }
    result = pd_.run_population_density_test(
        effects, {50.0: noise, 100.0: population, 200.0: population}
    )
    assert list(result.robustness) == ["50", "100", "200"]
    assert result.robustness["100"] == result.slope == result.robustness["200"]
    assert result.robustness["50"] != result.slope and result.radius_km == 100.0
    with pytest.raises(ValueError):
        pd_.run_population_density_test(effects, {50.0: noise})
    assert result.verdict == "consistent"
    assert result.slope is not None and result.slope.n_eggs == 30


@pytest.mark.skipif(
    not _MAIN_RASTER.exists(), reason="the frozen GPW raster is held out of the tree"
)
def test_the_frozen_raster_reads_as_the_world_s_population() -> None:
    assert hashlib.sha256(_MAIN_RASTER.read_bytes()).hexdigest() == pd_.GPW_SHA256
    with rasterio.open(_MAIN_RASTER) as dataset:
        tokyo = pd_.population_within(dataset, 35.68, 139.77, 100.0)
        pacific = pd_.population_within(dataset, -40.0, -130.0, 100.0)
        new_york_far = pd_.population_within(dataset, 40.71, -74.01, 200.0)
        new_york_near = pd_.population_within(dataset, 40.71, -74.01, 50.0)
    # Greater Tokyo holds over thirty million people within 100 km of its centre.
    assert 30e6 < tokyo < 45e6
    assert pacific == 0.0
    assert 10e6 < new_york_near < new_york_far < 40e6


def test_squares_taken_ahead_give_the_same_effects_and_a_stranger_arm_is_refused() -> None:
    def site_of(egg: int, when: datetime) -> tuple[int, float, float] | None:
        return (egg, 1.0, 2.0)

    events = [_window({1: [110.0], 2: [100.0]}), _window({1: [100.0]})]
    baselines = [_window({1: [95.0], 2: [110.0]})]
    squares = [("event", w.t_start, pd_.window_mean_squares(w)) for w in events] + [
        ("baseline", w.t_start, pd_.window_mean_squares(w)) for w in baselines
    ]
    assert pd_.site_effects_from_squares(squares, site_of) == pd_.egg_site_effects(
        events, baselines, site_of
    )
    with pytest.raises(ValueError):
        pd_.site_effects_from_squares([("evnt", T0, {1: 1.0})], site_of)


def test_a_slope_whose_interval_is_undefined_is_no_slope_and_reads_underpowered() -> None:
    # Three units, two at one regressor: the third has leverage one, so HC3 is undefined.
    effects = {e: pd_.EggEffect(e, d, 40, 400) for e, d in ((1, 0.1), (2, 0.3), (3, 0.9))}
    population = {1: 5.0, 2: 5.0, 3: 6.0}
    result = pd_.run_population_density_test(effects, {100.0: population}, min_eggs=3)
    assert result.slope is None and result.verdict == "underpowered"
    # A regressor that does not vary is no slope either, as ols_slope refuses it.
    flat = pd_.run_population_density_test(
        effects, {100.0: dict.fromkeys(population, 5.0)}, min_eggs=3
    )
    assert flat.slope is None and flat.verdict == "underpowered"
    # Three units at three values have a slope.
    ok = pd_.run_population_density_test(effects, {100.0: {1: 4.0, 2: 5.0, 3: 6.0}}, min_eggs=3)
    assert ok.slope is not None
    # The cause is typed, and a subclass of the ValueError both raised before.
    for x in ((5.0, 5.0, 6.0), (5.0, 5.0, 5.0)):
        with pytest.raises(pd_.SlopeUndefinedError):
            pd_.ols_slope(np.asarray(x), np.asarray([0.1, 0.3, 0.9]))
    assert issubclass(pd_.SlopeUndefinedError, ValueError)
    # Too few points is not that error, and _regress never reaches it there.
    with pytest.raises(ValueError) as short:
        pd_.ols_slope(np.asarray([1.0, 2.0]), np.asarray([0.1, 0.3]))
    assert short.type is ValueError
