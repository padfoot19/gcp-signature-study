r"""Score-level fields for the §6.8.5(a) Phase-4 enrichment control (amendment 2026-09-26).

§6.8.5(a) resolves the §6.6 aggregate's Type-I at score level, on the scan's exact geometry, because
a full-archive replicate through the real scan costs about 560 core-hours and the arm needs 9,900
(``docs/phase4_diagnostics.md`` 2026-09-26, third entry). *(This said 24–58, the extrapolation that
entry's cluster measurement superseded the same day, until 2026-10-30: the ``controls/`` round, chunk
2, lens 1, K5.)* This module builds the fields those replicates read:

- :class:`ControlGrid` — the 300-s window grid of an archive span, whole days from a UTC midnight.
- :func:`null_substrate_scores` — (a-i)'s stationary field. Each window's score is the normalised sum
  of its three 300-s blocks, so neighbouring windows correlate at 2/3 and 1/3, the fractions of
  seconds the scan's windows share, and at nothing beyond. The real scan's kNN score answers the
  shared blocks less than linearly and reads 0.593 and 0.265, which (a-iv) reports
  (``docs/phase4_diagnostics.md`` 2026-10-07; amendment 2026-10-30, fifth entry: this said "as the
  scan's windows share seconds", which §6.8 item 5 read as the scan's own correlation). It is the
  gapped-grid construction of ``scripts/study1_phase4_gapped_grid.py``.
- :func:`production_keep_mask` — which windows the scan scores: every window that fits in the span,
  less a uniform 10% holdout drawn as :func:`gcpsig.anomaly.scan.fit_holdout_scorer` draws it. The
  last two grid positions do not fit and are never scored.
- :class:`StructureModel`, :data:`STRUCTURED_MODELS` and :func:`structure_covariates` — (a-ii)'s
  seven models, ported from the adoption measurement's archive builder
  (``scripts/study1_phase4_targeted_power.py``, ``build_structure``;
  ``scripts/study1_phase4_seasonal_fixes.py``, ``extra_multiplier``). Each gives every window three
  covariates in units of the GCP-scale excess: its variance multiplier's departure from 1 over A_W,
  its mean shift over μ_Z, and its lag-1 correlation over ρ_T.
- :class:`RealisedStructure`, :func:`realise_structure` and :func:`covariates_from` — one draw of a
  model, read both by the covariates here and by the per-second kNN archives of
  :mod:`gcpsig.controls.phase4_knn_archives`, so the two routes see the same structure.
- :func:`structured_scores` — the null field plus the kNN score's response to each covariate, a
  second-order :class:`StructureResponse` regressed on kNN archives. It is separable by
  construction; the kNN cross-check (a-iii) reads what that misses.

Nothing here reads an event label, and nothing is random except through the generator passed in.

References
----------
- ``docs/pre_registration.md`` §6.8 item 5 (a), as amended 2026-09-26; §6.6.
- ``docs/amendments.md`` 2026-09-26 (the split into (a-i) and (a-ii)); 2026-10-02 (the main set's
  grid); 2026-10-21, third entry (the seven models at 1× the GCP-scale excess); 2026-10-22, second
  entry (the unit fixed at 0.334, and the composite's bursts); 2026-10-30, fourth entry (the single
  structures' shapes registered).
- ``docs/phase4_diagnostics.md`` 2026-09-20 (the kNN archives and their structure models),
  2026-09-25 (second entry: the gapped grid), 2026-09-26 (why a score-level arm carries the
  resolution).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.anomaly.scan import HOLDOUT_FRACTION, STRIDE_SECONDS, WINDOW_SECONDS

F64 = npt.NDArray[np.float64]

SECONDS_PER_DAY: Final[int] = 86_400
WINDOWS_PER_DAY: Final[int] = SECONDS_PER_DAY // STRIDE_SECONDS
BLOCKS_PER_WINDOW: Final[int] = WINDOW_SECONDS // STRIDE_SECONDS

#: The z the GCP-scale unit puts in one 900-s window, fixed at the design measurements' 0.334. It is
#: not read from §6.8.7's anchor (``gcpsig.controls.anchor.GCP_ANCHOR_Z0``), so an amendment of Z₀
#: does not resize the (a-ii) structures (§6.8 item 5; amendment 2026-10-22, second entry).
STRUCTURE_Z0: Final[float] = 0.334
#: The GCP-scale excess in per-second network variance: a 900-s window whose variance is raised by
#: A_W reads STRUCTURE_Z0 on the linear standardisation (χ² − T)/√(2T) of its energy statistic, and
#: 0.332 on the GCP's event Z, the χ²'s normal score (§6.8 item 5, amendment 2026-10-30, fourth
#: entry). The adoption measurement's structure amplitudes are multiples of it.
A_W: Final[float] = STRUCTURE_Z0 * math.sqrt(2.0 / WINDOW_SECONDS)
#: The GCP-scale per-second mean shift: a 900-s window's mean reads STRUCTURE_Z0.
MU_Z: Final[float] = STRUCTURE_Z0 / math.sqrt(WINDOW_SECONDS)
#: The GCP-scale lag-1 correlation: a 900-s window's lag-1 statistic reads STRUCTURE_Z0.
RHO_T: Final[float] = STRUCTURE_Z0 / math.sqrt(WINDOW_SECONDS - 1)

#: Bursts of the composite model: a Poisson rate, exponential durations, and a variance excess,
#: carried once where two overlap (§6.8 item 5; amendment 2026-10-22, second entry).
BURST_RATE_PER_DAY: Final[float] = 1.0 / 30.0
BURST_MEAN_SECONDS: Final[float] = 6.0 * 3600.0
BURST_EXCESS: Final[float] = 10.0 * A_W

#: Day of year of the seasonal peaks: 355 (the adoption's; 21 December, 20 December in a leap year)
#: and 80 (21 March, 20 March in a leap year), about a quarter-year later (89°).
DECEMBER_PEAK_DOY: Final[int] = 355
MARCH_PEAK_DOY: Final[int] = 80
#: Days within this many of 1 January carry the New-Year feature: 29 December – 4 January.
NEW_YEAR_HALF_WIDTH_DAYS: Final[int] = 3
#: The weekly multiplier's day values: weekends raised, weekdays lowered, in units of the amplitude.
WEEKEND_VALUE: Final[float] = 1.0
WEEKDAY_VALUE: Final[float] = -0.4
#: Mean year length for the seasonal cosines, as the adoption measurement used.
SEASONAL_YEAR_DAYS: Final[float] = 365.25


@dataclass(frozen=True)
class ControlGrid:
    """The 300-s window grid of an archive span: ``n_days`` whole days from a UTC midnight.

    Attributes
    ----------
    start
        UTC-aware midnight the span begins at.
    n_days
        Whole days in the span; at least 2, the grid's own arithmetic. §6.6's whole-week shift null
        needs at least 8 for one shift (amendment 2026-10-10); a shorter grid reads p = 1. *(This
        said 2 was what the shift null needs, true of the whole-day null it replaced, until the
        ``controls/`` round, chunk 2, lens 2, C5.)*

    Raises
    ------
    ValueError
        If ``start`` is naive, not UTC, or not a midnight, or ``n_days < 2``.
    """

    start: datetime
    n_days: int

    def __post_init__(self) -> None:
        """Validate the span."""
        if self.start.tzinfo is None or self.start.utcoffset() != timedelta(0):
            raise ValueError(f"start must be UTC-aware; got {self.start!r}")
        if (self.start.hour, self.start.minute, self.start.second, self.start.microsecond) != (
            0,
            0,
            0,
            0,
        ):
            raise ValueError(f"start must be a UTC midnight; got {self.start.isoformat()}")
        if self.n_days < 2:
            raise ValueError(f"n_days must be at least 2; got {self.n_days}")
        # A zone reading UTC at ``start`` is held as UTC: its own clock moved ``end`` by an hour in
        # summer, where the windows do not move (the ``controls/`` round, chunk 2, lens 3, I8).
        object.__setattr__(self, "start", self.start.astimezone(timezone.utc))

    @property
    def end(self) -> datetime:
        """The span's exclusive end."""
        return self.start + timedelta(days=self.n_days)

    @property
    def n_windows(self) -> int:
        """Grid positions, including the two final ones whose windows overrun the span."""
        return self.n_days * WINDOWS_PER_DAY

    def window_starts(self) -> pd.DatetimeIndex:
        """Every grid position's start, UTC."""
        return pd.date_range(
            self.start.astimezone(timezone.utc),
            periods=self.n_windows,
            freq=f"{STRIDE_SECONDS}s",
        )


def null_substrate_scores(n_windows: int, rng: np.random.Generator) -> F64:
    """(a-i)'s stationary field: each window the normalised sum of its three 300-s blocks.

    Parameters
    ----------
    n_windows
        Grid positions to score.
    rng
        Source of the iid unit blocks; ``n_windows + 2`` normals are drawn.

    Returns
    -------
    np.ndarray
        Unit-variance scores whose lag-ℓ correlation is (3 − ℓ)/3 for ℓ ≤ 2 and 0 beyond — the
        shared-seconds correlation of 900-s windows at a 300-s stride.
    """
    if n_windows < 1:
        raise ValueError(f"n_windows must be positive; got {n_windows}")
    blocks = rng.standard_normal(n_windows + BLOCKS_PER_WINDOW - 1)
    total = np.zeros(n_windows)
    for offset in range(BLOCKS_PER_WINDOW):
        total += blocks[offset : offset + n_windows]
    out: F64 = total / math.sqrt(BLOCKS_PER_WINDOW)
    return out


def production_keep_mask(
    n_windows: int, rng: np.random.Generator, *, holdout_fraction: float = HOLDOUT_FRACTION
) -> npt.NDArray[np.bool_]:
    """Which grid positions the scan scores: the windows that fit, less the holdout.

    Mirrors :func:`gcpsig.anomaly.scan.fit_holdout_scorer`: the windows that fit are the grid less
    its last ``BLOCKS_PER_WINDOW - 1`` positions, and the holdout is the first
    ``max(1, round(n_fit · fraction))`` of a uniform permutation of them. Holdout windows are fit-only
    and never scored (amendment 2026-09-25, seventh entry). Given
    ``SeedSequence(RNG_SEED)`` it is the scan's own draw; a control replicate draws its own from the
    same distribution (amendment 2026-10-30, sixth entry; ``docs/phase4_diagnostics.md`` 2026-10-30).
    """
    n_fit = n_windows - (BLOCKS_PER_WINDOW - 1)
    if n_fit < 1:
        raise ValueError(f"no window fits in {n_windows} grid positions")
    if not 0.0 < holdout_fraction < 1.0:
        raise ValueError(f"holdout_fraction must be in (0, 1); got {holdout_fraction}")
    keep = np.zeros(n_windows, dtype=bool)
    keep[:n_fit] = True
    n_holdout = max(1, round(n_fit * holdout_fraction))
    keep[rng.permutation(n_fit)[:n_holdout]] = False
    return keep


def score_frame(grid: ControlGrid, scores: F64, keep: npt.NDArray[np.bool_]) -> pd.DataFrame:
    """Build the ``(window_start, score)`` frame of the kept positions, as the scan emits it."""
    if scores.shape != (grid.n_windows,) or keep.shape != (grid.n_windows,):
        raise ValueError(
            f"scores and keep must have shape ({grid.n_windows},); got {scores.shape}, {keep.shape}"
        )
    starts = grid.window_starts()
    return pd.DataFrame({"window_start": starts[keep], "score": scores[keep]})


# ---------------------------------------------------------------------------------- structure


#: UTC offsets of the three longitude clusters a diurnal-composition network's eggs fall in —
#: the Americas, Europe, East Asia — and the local hours each egg is offline, its local night.
DIURNAL_CLUSTER_OFFSETS_HOURS: Final[tuple[int, ...]] = (-5, 1, 8)
DIURNAL_OFFLINE_LOCAL_HOURS: Final[tuple[int, int]] = (2, 6)


def diurnal_offline_mask(n_eggs: int) -> npt.NDArray[np.bool_]:
    """Build a ``(86,400, n_eggs)`` offline mask that gives the network a diurnal composition.

    Egg ``i`` sits in cluster ``i mod 3`` and is offline over 02:00–06:00 of its cluster's local
    time, every day. The three nights fall at 07–11, 01–05 and 18–22 UTC and never overlap, so the
    number of reporting eggs dips three times a UTC day by about a third.
    Fed to :class:`gcpsig.controls.synthetic.PseudoArchiveEmitter` for §6.8.5 (a-iv)'s real-scan
    replicates, on which (c) is read (amendment 2026-09-26).

    Raises
    ------
    ValueError
        If ``n_eggs < 3``: every cluster needs an egg for the composition to be the one described.
    """
    if n_eggs < len(DIURNAL_CLUSTER_OFFSETS_HOURS):
        raise ValueError(f"a diurnal network needs at least 3 eggs; got {n_eggs}")
    utc_hour = np.arange(SECONDS_PER_DAY) // 3600
    lo, hi = DIURNAL_OFFLINE_LOCAL_HOURS
    mask = np.zeros((SECONDS_PER_DAY, n_eggs), dtype=bool)
    for egg in range(n_eggs):
        offset = DIURNAL_CLUSTER_OFFSETS_HOURS[egg % len(DIURNAL_CLUSTER_OFFSETS_HOURS)]
        local = (utc_hour + offset) % 24
        mask[:, egg] = (local >= lo) & (local < hi)
    return mask


@dataclass(frozen=True)
class StructureModel:
    """One (a-ii) archive structure; amplitudes are multiples of the GCP-scale excess.

    Attributes
    ----------
    label
        Name used in verdicts and seeds.
    era
        Per-calendar-year drift of the variance, mean and lag-1 correlation, each an independent
        standard normal times the amplitude and its GCP-scale unit.
    diurnal
        A 24-h cosine on the per-second variance, peaking at 00:00 UTC.
    weekly
        Weekends raised by the amplitude, weekdays lowered by 0.4 of it, on the variance.
    seasonal
        An annual cosine on the variance peaking on day 355 (21 December; 20 in a leap year).
    seasonal_march
        An annual cosine on the variance peaking on day 80 (21 March; 20 in a leap year).
    newyear
        The variance raised by the amplitude on 29 December – 4 January.
    bursts
        Poisson bursts (one per 30 days, mean 6 h) raising the variance by ten GCP-scale units.
    """

    label: str
    era: float = 0.0
    diurnal: float = 0.0
    weekly: float = 0.0
    seasonal: float = 0.0
    seasonal_march: float = 0.0
    newyear: float = 0.0
    bursts: bool = False


#: The seven (a-ii) models (amendment 2026-09-26). Each single structure is at 1× the GCP-scale
#: excess, as §6.8 item 5 registers (amendment 2026-10-21, third entry); the composite carries all
#: of them together, with bursts. (This said "the size the adoption measurement read (2026-09-20 to
#: 2026-09-25)": those runs read era and the New-Year feature alone at 1×, December seasonality
#: alone only at 0.3×, weekly and diurnal only inside their composite, and March not at all, whose
#: 1× is 2026-09-19 (second entry)'s. The ``scripts/`` round, chunk 2, lens 2, C2. Their composite,
#: ``mix_1``, had neither March-peaked seasonality nor the New-Year feature, so ``all_1`` was not
#: read either; lens 8, L2.)
STRUCTURED_MODELS: Final[tuple[StructureModel, ...]] = (
    StructureModel("era_1", era=1.0),
    StructureModel("seasonal_december_1", seasonal=1.0),
    StructureModel("seasonal_march_1", seasonal_march=1.0),
    StructureModel("newyear_1", newyear=1.0),
    StructureModel("weekly_1", weekly=1.0),
    StructureModel("diurnal_1", diurnal=1.0),
    StructureModel(
        "all_1",
        era=1.0,
        diurnal=1.0,
        weekly=1.0,
        seasonal=1.0,
        seasonal_march=1.0,
        newyear=1.0,
        bursts=True,
    ),
)


@dataclass(frozen=True)
class StructureCovariates:
    """Per-window structure covariates, each in units of its GCP-scale excess.

    Attributes
    ----------
    variance
        (window mean of the per-second variance multiplier − 1) / A_W.
    mean
        Window mean of the per-second mean shift / μ_Z.
    lag
        Window mean of the per-second lag-1 correlation / ρ_T.
    """

    variance: F64
    mean: F64
    lag: F64


@dataclass(frozen=True, kw_only=True)
class StructureResponse:
    """The kNN score's normal-score shift as a second-order function of each covariate.

    Second order because a label-free kNN score is close to sign-blind for a mean or lag shift: a
    window whose mean is lowered sits as far from the corpus bulk as one whose mean is raised, so
    both score higher and a linear term alone would read near zero (linear terms 0.0009 and 0.0007
    against squares 0.008 and 0.005). A variance change it answers mostly linearly (0.164 against
    0.002), a lowered variance scoring lower (``docs/phase4_diagnostics.md`` 2026-10-06). *(This
    gave the variance as its sign-blind example until the ``controls/`` round, chunk 2, lens 2,
    C4.)* The shift of a window with covariates (v, μ, ρ) is
    ``variance·v + variance_sq·v² + mean·μ + mean_sq·μ² + lag·ρ + lag_sq·ρ²``. Regressed on designed
    kNN archives (:mod:`gcpsig.controls.phase4_knn_archives`), never assumed; the kNN cross-check
    reads what a separable second-order response misses. Every coefficient is required.
    """

    variance: float
    variance_sq: float
    mean: float
    mean_sq: float
    lag: float
    lag_sq: float


def _day_info(grid: ControlGrid) -> tuple[npt.NDArray[np.int64], ...]:
    """Calendar year, weekday, day of year and year length for each day of the span."""
    days = [grid.start + timedelta(days=d) for d in range(grid.n_days)]
    year = np.array([d.year for d in days], dtype=np.int64)
    weekday = np.array([d.weekday() for d in days], dtype=np.int64)
    doy = np.array([d.timetuple().tm_yday for d in days], dtype=np.int64)
    leap = (year % 4 == 0) & ((year % 100 != 0) | (year % 400 == 0))
    length = np.where(leap, 366, 365).astype(np.int64)
    return year, weekday, doy, length


def _window_day_mean(day_values: F64) -> F64:
    """Each window's time-weighted mean of a per-day value; the last windows wrap to day 0.

    A window starting in the final 600 s of a day spends part of its 900 s in the next day. The
    span's last two positions overrun it and are never scored; they wrap here only so the array is
    whole.
    """
    this_day = np.repeat(day_values, WINDOWS_PER_DAY)
    next_day = np.roll(this_day, -WINDOWS_PER_DAY)
    offset = np.tile(np.arange(WINDOWS_PER_DAY), day_values.size)
    # 300-s blocks of the window that fall in the next day: 0 for most, 1 or 2 for the last two.
    spill = np.clip(offset + BLOCKS_PER_WINDOW - WINDOWS_PER_DAY, 0, BLOCKS_PER_WINDOW)
    out: F64 = ((BLOCKS_PER_WINDOW - spill) * this_day + spill * next_day) / BLOCKS_PER_WINDOW
    return out


def _diurnal_window_mean(n_windows: int) -> F64:
    """Each window's mean of cos(2π t / 86,400) over its 900 s, t the second of day."""
    start = (np.arange(n_windows) % WINDOWS_PER_DAY) * STRIDE_SECONDS
    omega = 2.0 * np.pi / SECONDS_PER_DAY
    # Mean over the window's seconds s = start .. start + 899 of cos(ω s), summed exactly.
    k = np.arange(WINDOW_SECONDS)
    phase = omega * k
    c, s = np.cos(phase).sum(), np.sin(phase).sum()
    out: F64 = (np.cos(omega * start) * c - np.sin(omega * start) * s) / WINDOW_SECONDS
    return out


_NO_BURSTS: Final[npt.NDArray[np.int64]] = np.empty(0, dtype=np.int64)


def _draw_bursts(
    grid: ControlGrid, rng: np.random.Generator
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Poisson burst starts over the span and their exponential ends, clipped to it."""
    horizon = grid.n_days * SECONDS_PER_DAY
    n = int(rng.poisson(grid.n_days * BURST_RATE_PER_DAY))
    starts = np.sort(rng.integers(0, horizon, size=n)).astype(np.int64)
    durations = rng.exponential(BURST_MEAN_SECONDS, size=n).astype(np.int64) + 1
    return starts, np.minimum(starts + durations, horizon).astype(np.int64)


def _burst_window_fraction(
    grid: ControlGrid, starts: npt.NDArray[np.int64], ends: npt.NDArray[np.int64]
) -> F64:
    """Each window's fraction of seconds inside a burst."""
    horizon = grid.n_days * SECONDS_PER_DAY
    covered = np.zeros(horizon + 1, dtype=np.int64)
    np.add.at(covered, starts, 1)
    np.add.at(covered, ends, -1)
    in_burst = (np.cumsum(covered)[:horizon] > 0).astype(np.float64)
    prefix = np.concatenate([[0.0], np.cumsum(in_burst)])
    w0 = np.arange(grid.n_windows) * STRIDE_SECONDS
    w1 = np.minimum(w0 + WINDOW_SECONDS, horizon)
    out: F64 = (prefix[w1] - prefix[w0]) / WINDOW_SECONDS
    return out


@dataclass(frozen=True, eq=False)
class RealisedStructure:
    """One draw of a structure on a grid — what the per-second kNN archive and the covariates share.

    Attributes
    ----------
    grid
        The span.
    var_day
        Each day's variance multiplier: era × weekly × seasonal × March seasonal × New Year.
    mean_day, lag_day
        Each day's mean shift and lag-1 correlation, in units of μ_Z and ρ_T.
    diurnal
        The 24-h cosine's amplitude on the variance, in units of A_W (0 for none).
    burst_starts, burst_ends
        Burst intervals in seconds from the span's start, half-open; the variance is raised by
        :data:`BURST_EXCESS` inside them.
    """

    grid: ControlGrid
    var_day: F64
    mean_day: F64
    lag_day: F64
    diurnal: float
    burst_starts: npt.NDArray[np.int64]
    burst_ends: npt.NDArray[np.int64]


def realise_structure(
    grid: ControlGrid, model: StructureModel, rng: np.random.Generator
) -> RealisedStructure:
    """Draw one replicate of ``model`` on ``grid``.

    Ported from the adoption measurement's archive builder. The per-second network variance is the
    product of the era, weekly, December- and March-peaked seasonal, New-Year, diurnal and burst
    multipliers, each
    ``1 + amplitude · A_W · shape``; the per-second mean is the era's mean shift; and the per-second
    lag-1 correlation is the era's. The era draws one independent standard normal per calendar year
    of the span for each of the three; bursts are then drawn if the model has them.

    One departure from the port's source: a second covered by two bursts carries the burst excess
    once here, where the adoption measurement's builder (``scripts/study1_phase4_targeted_power.py``)
    multiplied it once per burst. Overlaps cover about 3.3e-5 of archive seconds; no recorded figure
    reads the difference (the ``scripts/`` round, chunk 2, lens 4, S4).

    Raises
    ------
    ValueError
        If ``model`` has a negative or non-finite amplitude.
    """
    amps = (
        model.era,
        model.diurnal,
        model.weekly,
        model.seasonal,
        model.seasonal_march,
        model.newyear,
    )
    if not all(math.isfinite(a) and a >= 0 for a in amps):
        raise ValueError(f"amplitudes must be finite and non-negative; got {model!r}")
    year, weekday, doy, length = _day_info(grid)
    years = np.unique(year)
    index = np.searchsorted(years, year)
    e_v, e_mu, e_rho = (rng.standard_normal(years.size) for _ in range(3))

    doyf = doy.astype(np.float64)
    var_day = (
        (1.0 + model.era * A_W * e_v[index])
        * (1.0 + model.weekly * A_W * np.where(weekday >= 5, WEEKEND_VALUE, WEEKDAY_VALUE))
        * (
            1.0
            + model.seasonal
            * A_W
            * np.cos(2 * np.pi * (doyf - DECEMBER_PEAK_DOY) / SEASONAL_YEAR_DAYS)
        )
        * (
            1.0
            + model.seasonal_march
            * A_W
            * np.cos(2 * np.pi * (doyf - MARCH_PEAK_DOY) / SEASONAL_YEAR_DAYS)
        )
    )
    distance = np.minimum(doy - 1, length - doy + 1)
    var_day = var_day * np.where(
        distance <= NEW_YEAR_HALF_WIDTH_DAYS, 1.0 + model.newyear * A_W, 1.0
    )
    starts, ends = _draw_bursts(grid, rng) if model.bursts else (_NO_BURSTS, _NO_BURSTS)
    return RealisedStructure(
        grid=grid,
        var_day=var_day,
        mean_day=model.era * e_mu[index],
        lag_day=model.era * e_rho[index],
        diurnal=float(model.diurnal),
        burst_starts=starts,
        burst_ends=ends,
    )


def covariates_from(realised: RealisedStructure) -> StructureCovariates:
    """Each window's covariates: the realised structure averaged over its 900 s.

    Where two multipliers vary inside one window (a day boundary under a diurnal or burst term)
    the window mean of their product is taken as the product of their window means, which differs
    at order A_W².
    """
    grid = realised.grid
    var_w = _window_day_mean(realised.var_day)
    if realised.diurnal:
        var_w = var_w * (1.0 + realised.diurnal * A_W * _diurnal_window_mean(grid.n_windows))
    if realised.burst_starts.size:
        fraction = _burst_window_fraction(grid, realised.burst_starts, realised.burst_ends)
        var_w = var_w * (1.0 + BURST_EXCESS * fraction)
    return StructureCovariates(
        variance=(var_w - 1.0) / A_W,
        mean=_window_day_mean(realised.mean_day),
        lag=_window_day_mean(realised.lag_day),
    )


def structure_covariates(
    grid: ControlGrid, model: StructureModel, rng: np.random.Generator
) -> StructureCovariates:
    """One replicate of ``model``'s per-window covariates on ``grid``."""
    return covariates_from(realise_structure(grid, model, rng))


def structured_scores(
    null_scores: F64, covariates: StructureCovariates, response: StructureResponse
) -> F64:
    """Add the kNN score's second-order response to each covariate to the null field."""
    for name in ("variance", "mean", "lag"):
        if getattr(covariates, name).shape != null_scores.shape:
            raise ValueError(f"covariates.{name} does not match the scores' shape")
    v, m, g = covariates.variance, covariates.mean, covariates.lag
    out: F64 = (
        null_scores
        + response.variance * v
        + response.variance_sq * v * v
        + response.mean * m
        + response.mean_sq * m * m
        + response.lag * g
        + response.lag_sq * g * g
    )
    return out
