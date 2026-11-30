"""§6.9.2 population-density proximity: an egg's event-related change against population.

The candidate mechanism is electromagnetic interference from coordinated electrical activity,
for which population near an egg is the proxy. Its prediction is an event-related change in an
egg's variance that grows with the population around it.

**The statistic.**

1. *Per egg at a site.* Δ is the mean over the event windows in which the egg was active at the
   site of ⟨z²⟩, less the same mean over its baseline windows there. ⟨z²⟩ is the mean squared
   standardised trial of the egg over the seconds it reported in a window,
   z = (x − 100) / √50. An egg that moved is one unit at each site, and a window whose egg's site
   is uncertain leaves the test and is counted (amendment 2026-11-20, third entry;
   :func:`egg_site_effects`). :func:`egg_effects` keys by the egg alone, for a caller with no
   sites.
2. *Between units.* Ordinary least squares of Δ on log₁₀ of the population within 100 km of the
   site, over the units with at least 30 contributing events and a usable regressor. The slope β
   is the statistic.
3. *The verdict.* ``consistent`` where β's 95% interval excludes zero; ``not_supported`` where it
   contains zero with at least 20 eggs; ``underpowered`` with fewer than 20 eggs, whatever the
   interval reads.

**The interval.** §6.9.2 named none. Units rest on very different numbers of windows, so their Δ
differ in precision, and the classical interval, with one residual variance, covered 0.937 under
the null on the egg-host periods against HC3's 0.950 (``docs/alternatives_diagnostics.md``
2026-11-20, second entry). The owner chose HC3 (amendment 2026-11-20, fourth entry); the
classical one is kept as an option for comparison.

**The population.** The count within R km of a point is the sum of the raster's cells whose
centres lie within R km of it on the sphere, from the frozen GPW v4.11 UN-WPP-adjusted 2015
raster at 2.5 arc-minutes. Its bytes are pinned (:data:`GPW_SHA256`).

The real verdict reads each egg's site from the locked egg-host file
(:func:`gcpsig.alternatives.egghosts.site_of`), built once the owner has reviewed the mapping; the
statistic runs on any windows and regressor it is given.

References
----------
- ``docs/pre_registration.md`` §6.9.2, §7.7 (rule 2 reads this verdict with §6.9.3's), §9.4.
- ``docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`` (the raster's capture and its SHA-256).
- ``docs/amendments.md`` 2026-11-20, third entry (the unit, an egg at a site).
- MacKinnon, J. G. & White, H. (1985), Some heteroskedasticity-consistent covariance matrix
  estimators with improved finite sample properties, *Journal of Econometrics* 29(3), 305-325.
- CIESIN (2018), Gridded Population of the World, Version 4.11, UN WPP-Adjusted Population
  Count, DOI 10.7927/H4PN93PB.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Literal, TypeVar

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.windows import Window as RasterWindow
from scipy.stats import t as student_t

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN, TRIAL_THEORETICAL_VARIANCE
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.paths.window import Window

F64 = npt.NDArray[np.float64]

CONTROL_ID: Final[str] = "§6.9.2"
#: The primary radius, and the three the reporting clause asks for.
RADIUS_KM: Final[float] = 100.0
ROBUSTNESS_RADII_KM: Final[tuple[float, ...]] = (50.0, 100.0, 200.0)
#: §6.9.2's provisional minimums (§9.4 verifies them).
MIN_EVENTS: Final[int] = 30
MIN_EGGS: Final[int] = 20
ALPHA: Final[float] = 0.05
#: The frozen raster's SHA-256 (``docs/auxiliary/gpw_v4_2015_unwpp_provenance.md``).
GPW_SHA256: Final[str] = "c5cfb61df2b783ef320e54c9ec2cccec9b023c245210e6b2d7d187e61f35ec96"
#: The mean Earth radius of the IUGG, in km: the sphere distances are measured on.
EARTH_RADIUS_KM: Final[float] = 6371.0088
#: The slope's interval: HC3's, §6.9.2's since amendment 2026-11-20 (fourth entry), or the
#: classical one, kept for comparison.
SlopeInterval = Literal["hc3", "classical"]
#: A unit of the regression: an egg's number, or an egg at a site.
Unit = TypeVar("Unit", int, EggSite)
#: An egg's site at a time, or ``None`` where it is uncertain (:func:`gcpsig.alternatives.egghosts.site_of`).
SiteOf = Callable[[int, datetime], EggSite | None]
CONSISTENT: Final[str] = "consistent"
NOT_SUPPORTED: Final[str] = "not_supported"
UNDERPOWERED: Final[str] = "underpowered"


@dataclass(frozen=True)
class EggEffect:
    """One unit's event-minus-baseline difference in mean squared z, and what it rests on."""

    egg_id: int
    delta: float
    event_windows: int
    baseline_windows: int
    #: The site, where the unit is an egg at a site.
    site: EggSite | None = None


@dataclass(frozen=True)
class Slope:
    """An ordinary-least-squares slope with its interval."""

    beta: float
    intercept: float
    interval: tuple[float, float]
    n_eggs: int


@dataclass(frozen=True)
class PopulationDensityResult:
    """What §6.9.2 reports: the slope, its interval, the eggs behind it and the verdict.

    ``slope`` is ``None`` with fewer than three eggs, which a slope's interval needs. ``rejected``
    is ``True`` where the verdict is ``consistent``.
    """

    control_id: str
    verdict: str
    rejected: bool
    slope: Slope | None
    #: The slope at each robustness radius, by its radius in km.
    robustness: Mapping[str, Slope | None]
    #: The units behind the slope: egg numbers, or eggs at sites.
    contributing_eggs: tuple[Any, ...]
    #: Units left out, by reason: too few contributing events, no regressor.
    excluded_eggs: Mapping[str, tuple[Any, ...]]
    min_events: int
    min_eggs: int
    alpha: float
    radius_km: float
    criterion: Mapping[str, Any]


def window_mean_squares(window: Window) -> dict[int, float]:
    """Return ⟨z²⟩ for each of a window's active eggs, over the seconds the egg reported."""
    z2 = (window.trial_sums.astype(np.float64) - TRIAL_THEORETICAL_MEAN) ** 2 / float(
        TRIAL_THEORETICAL_VARIANCE
    )
    valid = window.valid_mask
    totals = np.where(valid, z2, 0.0).sum(axis=0)
    counts = valid.sum(axis=0)
    return {
        egg: float(totals[i] / counts[i]) for i, egg in enumerate(window.egg_ids) if counts[i] > 0
    }


def egg_effects(events: Iterable[Window], baselines: Iterable[Window]) -> dict[int, EggEffect]:
    """Return each egg's Δ over the headline contrast's windows, one window at a time.

    An egg's event mean is over the event windows it was active in and its baseline mean over
    the baseline windows it was active in, each window counted once. An egg active in no baseline
    window, or in no event window, has no Δ and is not returned.
    """
    sums: dict[str, dict[int, float]] = {"event": {}, "baseline": {}}
    counts: dict[str, dict[int, int]] = {"event": {}, "baseline": {}}
    for arm, windows in (("event", events), ("baseline", baselines)):
        for window in windows:
            for egg, value in window_mean_squares(window).items():
                sums[arm][egg] = sums[arm].get(egg, 0.0) + value
                counts[arm][egg] = counts[arm].get(egg, 0) + 1
    return {
        egg: EggEffect(
            egg_id=egg,
            delta=sums["event"][egg] / counts["event"][egg]
            - sums["baseline"][egg] / counts["baseline"][egg],
            event_windows=counts["event"][egg],
            baseline_windows=counts["baseline"][egg],
        )
        for egg in sorted(set(counts["event"]) & set(counts["baseline"]))
    }


def egg_site_effects(
    events: Iterable[Window], baselines: Iterable[Window], site_of: SiteOf
) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
    """Return each egg-at-a-site's Δ, and per egg the windows left out for an uncertain site.

    A window's egg is at the site ``site_of`` gives at the window's start. Means are taken as
    :func:`egg_effects` takes them, one unit at a time.
    """
    squares = [
        (arm, window.t_start, window_mean_squares(window))
        for arm, windows in (("event", events), ("baseline", baselines))
        for window in windows
    ]
    return site_effects_from_squares(squares, site_of)


def site_effects_from_squares(
    squares: Iterable[tuple[str, datetime, Mapping[int, float]]], site_of: SiteOf
) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
    """Return :func:`egg_site_effects`' result from each window's ⟨z²⟩ by egg, already taken.

    ``squares`` holds, per window, its arm (``"event"`` or ``"baseline"``), its start and
    :func:`window_mean_squares` of it, so a caller can stream windows and keep only these.

    Raises
    ------
    ValueError
        If an arm is neither ``"event"`` nor ``"baseline"``.
    """
    sums: dict[str, dict[EggSite, float]] = {"event": {}, "baseline": {}}
    counts: dict[str, dict[EggSite, int]] = {"event": {}, "baseline": {}}
    unsited: dict[int, int] = {}
    for arm, start, by_egg in squares:
        if arm not in sums:
            raise ValueError(f"a window's arm is 'event' or 'baseline'; got {arm!r}")
        for egg, value in by_egg.items():
            unit = site_of(egg, start)
            if unit is None:
                unsited[egg] = unsited.get(egg, 0) + 1
                continue
            sums[arm][unit] = sums[arm].get(unit, 0.0) + value
            counts[arm][unit] = counts[arm].get(unit, 0) + 1
    effects = {
        unit: EggEffect(
            egg_id=unit[0],
            delta=sums["event"][unit] / counts["event"][unit]
            - sums["baseline"][unit] / counts["baseline"][unit],
            event_windows=counts["event"][unit],
            baseline_windows=counts["baseline"][unit],
            site=unit,
        )
        for unit in sorted(set(counts["event"]) & set(counts["baseline"]))
    }
    return effects, dict(sorted(unsited.items()))


def verify_raster(path: Path) -> None:
    """Refuse a population raster whose bytes are not the frozen file's.

    Raises
    ------
    ValueError
        If the file's SHA-256 is not :data:`GPW_SHA256`.
    """
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest != GPW_SHA256:
        raise ValueError(f"{path} is not the frozen GPW raster: its SHA-256 is {digest}")


def population_within(
    dataset: rasterio.io.DatasetReader, latitude: float, longitude: float, radius_km: float
) -> float:
    """Return the population count within ``radius_km`` of a point, from a north-up raster.

    The sum of the cells whose centres lie within the radius on a sphere of
    :data:`EARTH_RADIUS_KM` (the haversine distance). Cells holding the raster's no-data value or
    a negative count hold no population. Columns wrap across the antimeridian on a raster that
    spans all 360°.

    Raises
    ------
    ValueError
        If the point is off the globe, the radius is not positive, or the raster is rotated.
    """
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0) or radius_km <= 0.0:
        raise ValueError(f"point ({latitude}, {longitude}) or radius {radius_km} km is not usable")
    transform = dataset.transform
    if transform.b != 0.0 or transform.d != 0.0 or transform.e >= 0.0:
        raise ValueError("the raster is not north-up")
    cell_lon, cell_lat = transform.a, -transform.e
    reach = math.degrees(radius_km / EARTH_RADIUS_KM)
    row_low = max(0, math.floor((transform.f - (latitude + reach)) / cell_lat))
    row_high = min(dataset.height, math.ceil((transform.f - (latitude - reach)) / cell_lat))
    if row_low >= row_high:
        return 0.0
    cos_edge = math.cos(math.radians(min(89.999, abs(latitude) + reach)))
    reach_lon = min(180.0, reach / cos_edge)
    col_low = math.floor((longitude - reach_lon - transform.c) / cell_lon)
    col_high = math.ceil((longitude + reach_lon - transform.c) / cell_lon)
    wraps = abs(cell_lon * dataset.width - 360.0) < 1e-6
    if not wraps:
        col_low, col_high = max(0, col_low), min(dataset.width, col_high)
    if col_low >= col_high:
        return 0.0
    columns = np.arange(col_low, min(col_high, col_low + dataset.width))
    rows = np.arange(row_low, row_high)
    read = columns % dataset.width if wraps else columns
    values = np.empty((rows.size, columns.size), dtype=np.float64)
    # A run of columns that crosses the raster's edge is read as two blocks.
    breaks = np.flatnonzero(np.diff(read) != 1) + 1
    for block in np.split(np.arange(columns.size), breaks):
        window = RasterWindow(int(read[block[0]]), int(row_low), int(block.size), int(rows.size))
        values[:, block] = dataset.read(1, window=window).astype(np.float64)
    cell_lats = np.radians(transform.f - (rows + 0.5) * cell_lat)[:, None]
    cell_lons = np.radians(transform.c + (columns + 0.5) * cell_lon)[None, :]
    lat0, lon0 = math.radians(latitude), math.radians(longitude)
    haversine = (
        np.sin((cell_lats - lat0) / 2.0) ** 2
        + math.cos(lat0) * np.cos(cell_lats) * np.sin((cell_lons - lon0) / 2.0) ** 2
    )
    distance = 2.0 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(haversine, 0.0, 1.0)))
    usable = np.isfinite(values) & (values >= 0.0)
    if dataset.nodata is not None:
        usable &= values != dataset.nodata
    return float(values[usable & (distance <= radius_km)].sum())


class SlopeUndefinedError(ValueError):
    """A slope with no interval: the regressor does not vary, or for HC3 a point has leverage one.

    A :class:`ValueError`, as both were before it had a type of its own (2026-11-21), so a caller
    that catches the wider class is unchanged; :func:`_regress` catches only this one.
    """


def ols_slope(x: F64, y: F64, *, alpha: float = ALPHA, interval: SlopeInterval = "hc3") -> Slope:
    """Return the least-squares slope of ``y`` on ``x`` with its 1 − α interval.

    ``"hc3"``, §6.9.2's (amendment 2026-11-20, fourth entry): β̂ ± t(n − 2) · SE, with
    SE² = Σ (xᵢ − x̄)² eᵢ² / (1 − hᵢ)² / (Σ(x − x̄)²)², eᵢ the residuals and
    hᵢ = 1/n + (xᵢ − x̄)² / Σ(x − x̄)² the leverages (MacKinnon & White 1985). ``"classical"``:
    SE² = RSS / (n − 2) / Σ(x − x̄)², one residual variance for every point.

    Raises
    ------
    ValueError
        If there are fewer than three points, or ``x`` and ``y`` differ in length.
    SlopeUndefinedError
        If ``x`` does not vary, or for HC3 a point has leverage one, where its variance is
        undefined.
    """
    n = x.size
    if n < 3 or y.size != n:
        raise ValueError(f"a slope's interval needs three points or more; got {n}")
    centred = x - x.mean()
    spread = float(centred @ centred)
    if spread == 0.0:
        raise SlopeUndefinedError("the regressor does not vary")
    beta = float(centred @ (y - y.mean())) / spread
    intercept = float(y.mean() - beta * x.mean())
    residual = y - intercept - beta * x
    if interval == "classical":
        error = math.sqrt(float(residual @ residual) / (n - 2) / spread)
    else:
        leverage = 1.0 / n + centred**2 / spread
        if np.any(leverage >= 1.0 - 1e-12):
            raise SlopeUndefinedError("a point has leverage one: HC3's variance is undefined")
        error = math.sqrt(float(np.sum((centred * residual / (1.0 - leverage)) ** 2))) / spread
    half = float(student_t.ppf(1.0 - alpha / 2.0, n - 2)) * error
    return Slope(beta=beta, intercept=intercept, interval=(beta - half, beta + half), n_eggs=n)


def _regress(
    effects: Mapping[Unit, EggEffect],
    log_population: Mapping[Unit, float],
    eggs: tuple[Unit, ...],
    *,
    alpha: float = ALPHA,
) -> Slope | None:
    """Return the slope over ``eggs``, or ``None`` where it has no interval.

    That is under three units, or where :func:`ols_slope` finds the slope undefined: a regressor
    that does not vary, or a unit of leverage one, where HC3's variance is undefined. Until
    2026-11-21 the second raised and ended the test; the §9.4 run found it (three replicates of
    the outage arm at 95% silencing left so few units that one stood alone at its regressor).
    Either way the slope cannot be read and the verdict is ``underpowered``, as §6.9.2's decision
    rule says since amendment 2026-11-21 (third entry). A leverage-one
    point needs every other unit at one regressor value, so in practice it arises only far below
    the 20-unit minimum, where the verdict is ``underpowered`` anyway.
    """
    if len(eggs) < 3:
        return None
    try:
        return ols_slope(
            np.asarray([log_population[egg] for egg in eggs], dtype=np.float64),
            np.asarray([effects[egg].delta for egg in eggs], dtype=np.float64),
            alpha=alpha,
        )
    except SlopeUndefinedError:
        return None


def run_population_density_test(
    effects: Mapping[Unit, EggEffect],
    log_population: Mapping[float, Mapping[Unit, float]],
    *,
    radius_km: float = RADIUS_KM,
    min_events: int = MIN_EVENTS,
    min_eggs: int = MIN_EGGS,
    alpha: float = ALPHA,
) -> PopulationDensityResult:
    """Run §6.9.2 and return its result.

    Parameters
    ----------
    effects
        Each unit's Δ and the windows behind it: :func:`egg_site_effects`, or :func:`egg_effects`
        for units that are eggs.
    log_population
        For each radius in km, each unit's log₁₀ of the population within it. A unit with no
        entry at a radius, or a non-finite one, has no usable regressor there.
    radius_km
        The radius the verdict reads. The others are reported as robustness.
    min_events, min_eggs
        The minimum of contributing events an egg, and of contributing eggs.
    alpha
        The slope interval's level, two-sided: 0.05, or α/4 = 0.0125 under §7.7's Bonferroni
        fallback (:func:`gcpsig.alternatives.attribution.per_test_alpha`).

    Raises
    ------
    ValueError
        If ``log_population`` lacks the verdict's radius.
    """
    if radius_km not in log_population:
        raise ValueError(f"no regressor at the verdict's radius of {radius_km} km")
    thin = tuple(egg for egg, effect in effects.items() if effect.event_windows < min_events)

    def usable(radius: float) -> tuple[Unit, ...]:
        regressor = log_population[radius]
        return tuple(
            egg
            for egg in sorted(effects)
            if egg not in thin and egg in regressor and math.isfinite(regressor[egg])
        )

    eggs = usable(radius_km)
    slope = _regress(effects, log_population[radius_km], eggs, alpha=alpha)
    if len(eggs) < min_eggs or slope is None:
        verdict = UNDERPOWERED
    elif slope.interval[0] > 0.0 or slope.interval[1] < 0.0:
        verdict = CONSISTENT
    else:
        verdict = NOT_SUPPORTED
    return PopulationDensityResult(
        control_id=CONTROL_ID,
        verdict=verdict,
        rejected=verdict == CONSISTENT,
        slope=slope,
        robustness={
            f"{radius:g}": _regress(effects, log_population[radius], usable(radius))
            for radius in sorted(log_population)
        },
        contributing_eggs=eggs,
        excluded_eggs={
            "too_few_events": tuple(sorted(thin)),
            "no_regressor": tuple(
                egg for egg in sorted(effects) if egg not in thin and egg not in eggs
            ),
        },
        min_events=min_events,
        min_eggs=min_eggs,
        alpha=alpha,
        radius_km=radius_km,
        criterion={
            "statistic": "OLS slope of the per-egg event-minus-baseline mean squared z on "
            "log10 population within the radius",
            "interval": "HC3, beta +/- t(n - 2) * SE, the sandwich variance with each residual "
            "divided by one less its leverage",
            "consistent": "the interval excludes zero, with at least the minimum of eggs",
            "underpowered": "fewer than the minimum of contributing eggs, or a slope with no "
            "interval (a regressor that does not vary, or a unit of leverage one)",
            "not_supported": "otherwise",
        },
    )


def write_population_density_verdict(
    result: PopulationDensityResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a §6.9.2 result as a verdict JSON file."""
    return write_verdict(
        result,
        path,
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )
