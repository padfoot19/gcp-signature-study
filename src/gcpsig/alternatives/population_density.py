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
   :func:`egg_site_effects`). The egg-only reading, ``egg_effects``, was removed on
   2026-12-06 (the owner's decision, unused-code census): nothing called it.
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

**§7.7's residual and fraction** (amendment 2026-12-06, fifth entry). On the same fit, at the
verdict's radius and over its units: the fitted line at the least-exposed unit, r = α̂ + β̂·x_min,
and the share of the units' mean Δ the slope accounts for between that unit and the mean exposure,
f = β̂·(x̄ − x_min)/Δ̄, each with a 95% interval from the fit's HC3 covariance
(:func:`residual_fraction`). They are computed wherever the slope has an interval; only an
Outcome-9 attribution reads them (:func:`gcpsig.alternatives.attribution.attributable_fraction`).

**The population.** The count within R km of a point is the sum of the raster's cells whose
centres lie within R km of it on the sphere, from the frozen GPW v4.11 UN-WPP-adjusted 2015
raster at 2.5 arc-minutes. Its bytes are pinned (:data:`GPW_SHA256`), and the battery's
archive runner refuses any other file through the auxiliary manifest
(:func:`gcpsig.alternatives.auxiliary.check`), whose raster entry is this digest.

The real verdict reads each egg's site from the locked egg-host file
(:func:`gcpsig.alternatives.egghosts.site_of`), built once the owner has reviewed the mapping; the
statistic runs on any windows and regressor it is given.

References
----------
- ``docs/pre_registration.md`` §6.9.2, §7.7 (rule 2 reads this verdict with §6.9.3's), §9.4.
- ``docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`` (the raster's capture and its SHA-256).
- ``docs/amendments.md`` 2026-11-20, third entry (the unit, an egg at a site); 2026-12-06, fifth
  entry (§7.7's residual and fraction).
- MacKinnon, J. G. & White, H. (1985), Some heteroskedasticity-consistent covariance matrix
  estimators with improved finite sample properties, *Journal of Econometrics* 29(3), 305-325.
- Long, J. S. & Ervin, L. H. (2000), Using heteroscedasticity consistent standard errors in the
  linear regression model, *The American Statistician* 54(3), 217-224: the form this interval
  uses, e²/(1 − h)², as Davidson & MacKinnon's (1993) approximation, cited there, to the
  jackknife MacKinnon & White named HC3 (amendment 2026-12-08, twenty-fifth entry). Davidson, R.
  & MacKinnon, J. G. (1993), *Estimation and Inference in Econometrics*, Oxford University
  Press, as Long & Ervin cite it.
- CIESIN (2018), Gridded Population of the World, Version 4.11, UN WPP-Adjusted Population
  Count, DOI 10.7927/H4PN93PB.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Literal, TypeVar

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.windows import Window as RasterWindow
from scipy.stats import t as student_t

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN, TRIAL_THEORETICAL_VARIANCE
from gcpsig.alternatives.attribution import Residual, residual_reading
from gcpsig.alternatives.egghosts import EggSite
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
#: §7.7's residual and fraction take 95% intervals whatever level the slope's verdict is read at:
#: the text names "95% intervals" and t₀.₉₇₅(n − 2) (amendment 2026-12-06, fifth entry).
RESIDUAL_ALPHA: Final[float] = 0.05
#: Why the fraction is undefined: the units' mean Δ, its denominator, is zero (§7.7).
FRACTION_UNDEFINED: Final[str] = (
    "the units' mean effect change Δ̄ is zero, so the fraction, a share of it, is undefined (§7.7)"
)
#: Why §6.9.2 gives no residual: its fit has no interval, so neither has the residual.
NO_FIT: Final[str] = (
    "§6.9.2's fit has no interval: fewer than three units, a regressor that does not vary, or a "
    "unit of leverage one, where HC3's variance is undefined"
)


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
    #: §7.7's residual at the least-exposed unit and attributable fraction on the verdict radius's
    #: fit over ``contributing_eggs`` (:func:`residual_fraction`); ``None`` exactly where ``slope``
    #: is, since the two read one fit. Whether it is estimable for an attribution is §7.7's
    #: (:func:`gcpsig.alternatives.attribution.attributable_fraction`).
    residual: ResidualFraction | None = None
    #: The fit's points at the verdict's radius, one per unit of ``contributing_eggs`` in its order:
    #: each unit's log₁₀ population and its Δ. §6.9.2's Reporting names "a scatter of Δ_egg
    #: against log-population with fitted line", which these and ``slope`` draw (review round 9's
    #: fixer, 2026-12-10). Empty only for a result built by hand without them.
    regressor: tuple[float, ...] = ()
    delta: tuple[float, ...] = ()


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


def window_squares(window: Window) -> tuple[datetime, dict[int, float]]:
    """Return a window's own start and its ⟨z²⟩ by egg: what §6.9.2 sites a window's eggs by.

    The one builder of what :func:`site_effects_from_squares` and the period route
    (:class:`gcpsig.alternatives.period_battery.PeriodAccumulator`) read, so every window, event or
    baseline, is sited at its own start: an egg's period in a window is its period's at the
    window's start (§6.9.1's rule, whose file §6.9.2 reads), and an egg that moved is one unit at
    each site (amendment 2026-11-20, third entry). Until 2026-12-08 the central route tagged each
    baseline with its event's start (round 8, K7). §9.4's geometry could not see it, since there
    every baseline shares its event's start and roster; on the archive §4.5's baselines lie in any
    year of the set, so a moved egg's baselines joined its site at the event, and an egg installed
    after the event lost its baselines as unsited.
    """
    return window.t_start, window_mean_squares(window)


def sited(
    start: datetime, by_egg: Mapping[int, float], site_of: SiteOf
) -> tuple[list[tuple[EggSite, float]], list[int]]:
    """Return a window's ⟨z²⟩ by unit, each egg sited at ``start``, and the eggs left unsited.

    ``start`` is the window's own (:func:`window_squares`). An egg ``site_of`` gives no site there
    is left out and listed, once a window.
    """
    units: list[tuple[EggSite, float]] = []
    unsited: list[int] = []
    for egg, value in by_egg.items():
        unit = site_of(egg, start)
        if unit is None:
            unsited.append(egg)
        else:
            units.append((unit, value))
    return units, unsited


def egg_site_effects(
    events: Iterable[Window], baselines: Iterable[Window], site_of: SiteOf
) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
    """Return each egg-at-a-site's Δ, and per egg the windows left out for an uncertain site.

    A window's egg is at the site ``site_of`` gives at the window's start (:func:`window_squares`).
    A unit's event mean is over the event windows it was active in and its baseline mean over the
    baseline windows it was active in, each window counted once; a unit active in no baseline
    window, or in no event window, has no Δ and is not returned.
    """
    squares = [
        (arm, *window_squares(window))
        for arm, windows in (("event", events), ("baseline", baselines))
        for window in windows
    ]
    return site_effects_from_squares(squares, site_of)


def site_effects_from_squares(
    squares: Iterable[tuple[str, datetime, Mapping[int, float]]], site_of: SiteOf
) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
    """Return :func:`egg_site_effects`' result from each window's ⟨z²⟩ by egg, already taken.

    ``squares`` holds, per window, its arm (``"event"`` or ``"baseline"``) and
    :func:`window_squares` of it, its own start and its ⟨z²⟩ by egg, so a caller can stream
    windows and keep only these.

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
        units, lost = sited(start, by_egg, site_of)
        for egg in lost:
            unsited[egg] = unsited.get(egg, 0) + 1
        for unit, value in units:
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


@dataclass(frozen=True, eq=False)
class _Fit:
    """One least-squares fit of ``y`` on ``x``: what the slope and §7.7's residual both read.

    ``eq=False`` because it carries arrays.
    """

    centred: F64
    spread: float
    beta: float
    intercept: float
    residual: F64
    leverage: F64


def _least_squares(x: F64, y: F64) -> _Fit:
    """Fit ``y`` on ``x`` by least squares, refusing a fit with no interval of any kind.

    The leverages are hᵢ = 1/n + (xᵢ − x̄)² / Σ(x − x̄)². :func:`ols_slope` and
    :func:`residual_fraction` read this one fit.

    Raises
    ------
    ValueError
        If there are fewer than three points, ``x`` and ``y`` differ in length, or a value of
        either is not finite. One such value makes every number of the fit NaN, and an interval
        of NaN excludes nothing, so §6.9.2 read ``not_supported`` from it until 2026-12-15.
    SlopeUndefinedError
        If ``x`` does not vary.
    """
    n = x.size
    if n < 3 or y.size != n:
        raise ValueError(f"a slope's interval needs three points or more; got {n}")
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("a slope's points must all be finite")
    centred = x - x.mean()
    spread = float(centred @ centred)
    if spread == 0.0:
        raise SlopeUndefinedError("the regressor does not vary")
    beta = float(centred @ (y - y.mean())) / spread
    intercept = float(y.mean() - beta * x.mean())
    return _Fit(
        centred=centred,
        spread=spread,
        beta=beta,
        intercept=intercept,
        residual=y - intercept - beta * x,
        leverage=1.0 / n + centred**2 / spread,
    )


def _hc3_room(fit: _Fit) -> F64:
    """Return each point's 1 − hᵢ, HC3's divisor, refusing a point of leverage one.

    Raises
    ------
    SlopeUndefinedError
        If a point has leverage one, where HC3's variance is undefined.
    """
    if np.any(fit.leverage >= 1.0 - 1e-12):
        raise SlopeUndefinedError("a point has leverage one: HC3's variance is undefined")
    return 1.0 - fit.leverage


def ols_slope(x: F64, y: F64, *, alpha: float = ALPHA, interval: SlopeInterval = "hc3") -> Slope:
    """Return the least-squares slope of ``y`` on ``x`` with its 1 − α interval.

    ``"hc3"``, §6.9.2's (amendment 2026-11-20, fourth entry): β̂ ± t(n − 2) · SE, with
    SE² = Σ (xᵢ − x̄)² eᵢ² / (1 − hᵢ)² / (Σ(x − x̄)²)², eᵢ the residuals and
    hᵢ = 1/n + (xᵢ − x̄)² / Σ(x − x̄)² the leverages: HC3 as Long & Ervin (2000) give it,
    Davidson & MacKinnon's (1993) approximation to the jackknife MacKinnon & White (1985) named
    HC3 (amendment 2026-12-08, twenty-fifth entry). ``"classical"``:
    SE² = RSS / (n − 2) / Σ(x − x̄)², one residual variance for every point.

    Raises
    ------
    ValueError
        If there are fewer than three points, ``x`` and ``y`` differ in length, a value of
        either is not finite, or ``alpha`` is not in (0, 1): above 1 the quantile is negative
        and the interval reversed.
    SlopeUndefinedError
        If ``x`` does not vary, or for HC3 a point has leverage one, where its variance is
        undefined.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    fit = _least_squares(x, y)
    n = x.size
    beta, spread = fit.beta, fit.spread
    if interval == "classical":
        error = math.sqrt(float(fit.residual @ fit.residual) / (n - 2) / spread)
    else:
        room = _hc3_room(fit)
        error = math.sqrt(float(np.sum((fit.centred * fit.residual / room) ** 2))) / spread
    half = float(student_t.ppf(1.0 - alpha / 2.0, n - 2)) * error
    return Slope(beta=beta, intercept=fit.intercept, interval=(beta - half, beta + half), n_eggs=n)


@dataclass(frozen=True)
class ResidualFraction:
    """§7.7's residual at the least-exposed unit and attributable fraction, on §6.9.2's fit.

    ``x_min`` and ``x_bar`` are the smallest and the mean regressor among the fit's units, and
    ``delta_bar`` (Δ̄) the units' mean Δ. ``beta`` and ``intercept`` are the fit's, the slope's
    own. Each interval is 95% (:data:`RESIDUAL_ALPHA`). ``fraction``, its standard error and its
    interval are ``None`` where Δ̄ is zero, with the reason in ``fraction_undefined``.
    """

    n: int
    x_min: float
    x_bar: float
    delta_bar: float
    beta: float
    intercept: float
    residual: float
    residual_se: float
    residual_interval: tuple[float, float]
    reading: Residual
    fraction: float | None
    fraction_se: float | None
    fraction_interval: tuple[float, float] | None
    fraction_undefined: str | None


def residual_fraction(x: F64, y: F64) -> ResidualFraction:
    """Return §7.7's residual and attributable fraction on the least-squares fit of ``y`` on ``x``.

    The fit is :func:`ols_slope`'s, so on §6.9.2's regression it is the slope's own: the residuals
    eᵢ, the leverages hᵢ and the same refusals. With x_min the smallest regressor and x̄ their
    mean, D = x̄ − x_min, and Δ̄ the units' mean Δ (amendment 2026-12-06, fifth entry):

    - the **residual** is the fitted line at the least-exposed unit, r = α̂ + β̂·x_min, computed as
      Δ̄ − β̂·D: the two agree in ℝ, since the line passes through (x̄, Δ̄), and this form does not
      pass through α̂, so it does not round twice;
    - the **fraction** is f = β̂·D / Δ̄ = 1 − r/Δ̄, undefined where Δ̄ is zero.

    **The intervals** come from the fit's HC3 covariance of (α̂, β̂),
    V = (XᵀX)⁻¹ Xᵀ diag(eᵢ²/(1 − hᵢ)²) X (XᵀX)⁻¹. Each quantity is written as Σ wᵢ yᵢ, or by the
    delta method to first order, so its variance under V is Σ (wᵢ eᵢ / (1 − hᵢ))², a sum of squares
    with no cancelling terms. For r, wᵢ = 1/n − D(xᵢ − x̄)/Σ(x − x̄)², the weights of
    (1, x_min)·(α̂, β̂). For f, the delta method's gradient of β·D/(α + β·x̄) at (α̂, β̂),
    (D/Δ̄²)·(−β̂, α̂), taken onto y: wᵢ = (D/Δ̄)·((xᵢ − x̄)/Σ(x − x̄)² − β̂/(n·Δ̄)). Both intervals
    are the estimate ± t₀.₉₇₅(n − 2)·SE, at the slope's own quantile: the residual's by the fifth
    entry, the fraction's by the seventh, the owner's decision that it comes "at the same quantile".

    **The reading** is :func:`gcpsig.alternatives.attribution.residual_reading`'s: substantial,
    no residual shown, or opposite sign, by where the residual's interval lies against Δ̄.

    Raises
    ------
    ValueError
        If there are fewer than three points, ``x`` and ``y`` differ in length, or a value of
        either is not finite.
    SlopeUndefinedError
        If ``x`` does not vary, or a point has leverage one, where HC3's variance is undefined.

    References
    ----------
    - ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction"; §6.9.2,
      Reporting.
    - ``docs/amendments.md`` 2026-12-06, fifth entry; seventh entry (the fraction's quantile).
    - MacKinnon, J. G. & White, H. (1985), *Journal of Econometrics* 29(3), 305-325 (HC3, the
      jackknife).
    - Long, J. S. & Ervin, L. H. (2000), *The American Statistician* 54(3), 217-224: the form used
      here, Davidson & MacKinnon's (1993) approximation as cited there (amendment 2026-12-08,
      twenty-fifth entry).
    - ``docs/alternatives_diagnostics.md`` 2026-12-06: both intervals' coverage on §6.9.2's
      geometry, and the fraction's two candidate quantiles (``scripts/study1_residual_coverage.py``).
    """
    fit = _least_squares(x, y)
    scaled = fit.residual / _hc3_room(fit)
    n = x.size
    x_bar, x_min = float(x.mean()), float(x.min())
    reach = x_bar - x_min
    delta_bar = float(y.mean())
    residual = delta_bar - fit.beta * reach
    weights = 1.0 / n - reach * fit.centred / fit.spread
    residual_se = math.sqrt(float(np.sum((weights * scaled) ** 2)))
    # One quantile for both intervals, β's (amendment 2026-12-06, fifth and seventh entries).
    quantile = float(student_t.ppf(1.0 - RESIDUAL_ALPHA / 2.0, n - 2))
    half = quantile * residual_se
    interval = (residual - half, residual + half)
    fraction: float | None = None
    fraction_se: float | None = None
    fraction_interval: tuple[float, float] | None = None
    undefined: str | None = FRACTION_UNDEFINED
    if delta_bar != 0.0:
        fraction = fit.beta * reach / delta_bar
        gradient = (reach / delta_bar) * (fit.centred / fit.spread - fit.beta / (n * delta_bar))
        fraction_se = math.sqrt(float(np.sum((gradient * scaled) ** 2)))
        margin = quantile * fraction_se
        fraction_interval = (fraction - margin, fraction + margin)
        undefined = None
    return ResidualFraction(
        n=n,
        x_min=x_min,
        x_bar=x_bar,
        delta_bar=delta_bar,
        beta=fit.beta,
        intercept=fit.intercept,
        residual=residual,
        residual_se=residual_se,
        residual_interval=interval,
        reading=residual_reading(interval, delta_bar),
        fraction=fraction,
        fraction_se=fraction_se,
        fraction_interval=fraction_interval,
        fraction_undefined=undefined,
    )


def residual_entry(result: PopulationDensityResult) -> dict[str, Any]:
    """Return §7.7's residual and fraction as the battery record writes them beside §6.9.2's result.

    Every key in every case. Where §6.9.2's fit has no interval (:attr:`PopulationDensityResult.
    residual` is ``None``) the reading is ``not_estimable``, with :data:`NO_FIT` and no numbers.
    The entry says nothing of the attribution: whether the fraction is estimable for it is
    :func:`gcpsig.alternatives.attribution.attributable_fraction`'s to read.
    """
    found = result.residual
    entry: dict[str, Any] = {
        "radius_km": result.radius_km,
        "confidence": 1.0 - RESIDUAL_ALPHA,
        "reading": Residual.NOT_ESTIMABLE.value if found is None else found.reading.value,
        "not_estimable": NO_FIT if found is None else None,
    }
    numbers = (
        "n",
        "x_min",
        "x_bar",
        "delta_bar",
        "beta",
        "intercept",
        "residual",
        "residual_se",
        "residual_interval",
        "fraction",
        "fraction_se",
        "fraction_interval",
        "fraction_undefined",
    )
    for name in numbers:
        value = None if found is None else getattr(found, name)
        entry[name] = list(value) if isinstance(value, tuple) else value
    return entry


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
        return ols_slope(*_xy(effects, log_population, eggs), alpha=alpha)
    except SlopeUndefinedError:
        return None


def _xy(
    effects: Mapping[Unit, EggEffect], log_population: Mapping[Unit, float], eggs: tuple[Unit, ...]
) -> tuple[F64, F64]:
    """Return the regression's points over ``eggs``: the regressor and Δ, unit by unit."""
    return (
        np.asarray([log_population[egg] for egg in eggs], dtype=np.float64),
        np.asarray([effects[egg].delta for egg in eggs], dtype=np.float64),
    )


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
        Each unit's Δ and the windows behind it: :func:`egg_site_effects`, or any mapping of
        units to :class:`EggEffect`.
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
        If ``log_population`` lacks the verdict's radius, a contributing unit's Δ is not finite,
        or ``alpha`` is not in (0, 1).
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
    x, y = _xy(effects, log_population[radius_km], eggs)
    slope = _regress(effects, log_population[radius_km], eggs, alpha=alpha)
    # §7.7's residual reads the slope's own fit, so it has an interval exactly where the slope has.
    residual = None if slope is None else residual_fraction(x, y)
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
        residual=residual,
        regressor=tuple(float(v) for v in x),
        delta=tuple(float(v) for v in y),
    )
