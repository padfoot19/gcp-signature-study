r"""§9.4's battery calibration, measured at two geometries before anything is decided.

The owner's decisions of 2026-11-20: build §9.4's injection generators and its harness, run them
on synthetic data at the tuning set's geometry, as §9.4 is written, and at the main set's, and
bring the power of each test and the cost before any amendment. This driver is that harness. It
reads no archive file: every trial is drawn.

**What a replicate is.** One geometry's events, each with its roster of eggs, a category, and ten
baseline windows on the same roster, all 900 s. Every egg-window is drawn from the binomial null
unless the cell injects it, when it is drawn from the Gaussian construction of the generator, as
the production calibration does (``gcpsig.controls.synthetic``). The whole primary battery runs
on it through the production functions: §6.9.1 (``device_family.family_contrasts``, the stratified
test), §6.9.2 (``population_density``, units an egg at a site, HC3), §6.9.3
(``event_category.category_contrasts``), §6.9.4 (``timing_archive``, B = 10,000), and §7.7's
rules on their verdicts for a base Outcome 1. The stratified tests run in all four bootstrap
readings on the same draws, the text's being the verdict (the owner, 2026-11-20).

**The cells** (the owner's readings of §9.4's injections, 2026-11-20):

- ``null``: nothing injected; the joint false-positive rate is read here.
- ``family:<F>``: generator (iii), each egg of family F in an event window at variance scale
  1 + m, the others null (§6.9.1).
- ``population``: generator (iii), each egg in an event window at variance scale 1 + m·xᵢ, with
  xᵢ its unit's log₁₀ population within 100 km; an egg with no site is not injected (§6.9.2).
- ``category:<c>``: generator (ii) at ρ = m in the event windows of category c (§6.9.3).
- ``missing_cell`` and ``missing_outage``: §6.9.4's two arms in the event windows, each trial
  cell knocked out with probability m, or each egg silent for the window with probability m and
  kept on the roster. They are applied to the ``Window``, so Test A sees them, and §6.9.4 reads
  them through production's ``timing_archive.from_window``.

**Sizing** (§9.4: each injection at the magnitude that reproduces the §9.2 threshold). The
magnitude m is searched so the median over :data:`SIZING_REPLICATES` replicates of the cell's
target statistic equals :data:`THRESHOLD`, at c = :data:`C_PHI`, by the plan's ``sizing`` rule
(:func:`sizing_rule`):

- ``"headline"``, §9.4's since amendment 2026-11-22 (first entry), and what :func:`build_plan`
  writes: the network's statistic for every cell, so each mechanism alone brings the headline
  to the threshold.
- ``"stratum"``, the 2026-11-20 run's, and what a plan without the key reads, so that run
  reproduces as it ran: the family's own Test A MMD² for ``family``, the category's for
  ``category``, the network's for the rest.

The replicates are the same at every m (common random numbers), so the median moves smoothly
with m. A cell whose stratum cannot reach the minimum of contributing events in the geometry is
not sized: the test is underpowered there by construction, and that is recorded.

**Model choices, stated** (none is the protocol's; each is reported with the result):

1. A baseline window carries its event's roster and start time, for the family and site read.
2. Rosters come from the egg-host periods (``gcpsig.alternatives.egghosts``, the snapshot of
   2026-11-20 and its draft mapping): every egg with a period open at the event's start, which
   is an upper bound since end dates are mostly absent. The thinned geometry keeps, for each year,
   a random subset of that year's eggs of the size ``--network-size`` gives (the owner,
   2026-11-20: both geometries as cells).
3. Categories are assigned at random in the proportions :data:`CATEGORY_SPLIT`, fixed per
   geometry: the raters' coding does not exist yet.
4. Null windows carry no missingness; real ones do. So outside §6.9.4's two arms every window's
   three data-handling metrics are zero, §6.9.4 reads not supported by construction and is not
   run (:func:`artefact_free`), and the joint false-positive rate holds no §6.9.4 false positive.

Seeds: :data:`SEED`, spread by ``SeedSequence([SEED, geometry, cell, replicate, event, window])``
so a replicate does not depend on the task that holds it, nor on the magnitude.

**The follow-up** (the owner's decisions of 2026-11-21, after the run above; fixed here before
any replicate). On :data:`FOLLOWUP_GEOMETRY`, the geometry §9.4's gates read since amendment
2026-11-21 (second entry), the base plan's geometries kept whole so every seed is the same:

- *The curve* (decision 2): §6.9.1's three family cells and §6.9.3's category cell at each of
  :data:`FOLLOWUP_MULTIPLES` times the sized magnitude, :data:`CURVE_REPLICATES` replicates a
  point, on the base cell's draws. Each replicate also records every pair's Δ and bootstrap
  interval and the injected stratum's own Test A (:func:`target_test_a`, B =
  :data:`TARGET_B`), so the shortfall can be read as the stratum's (its own Test A misses the
  effect too) or the contrast's (it finds it, and the pairs' intervals do not).
- *The missing-data nulls* (decision 3): §6.9.4's two arms, each at :data:`NULL_MISSING_RATES`,
  applied alike to events and baselines with nothing injected, :data:`NULL_MISSING_REPLICATES`
  replicates a rate. A baseline the arm leaves no complete sub-path is left out, as matching
  would; an event, as admission would.

The lines, fixed before replicates:

1. *Common draws.* Every ×1 replicate equals the base run's on every key both carry but the
   processor time (:func:`crn_check`). A failure stops the reading until it is explained.
2. *§6.9.4's level.* On each missing-data null, its rejections pass a one-sided exact binomial
   test against Binomial(n, 0.05) at :data:`LEVEL_TAIL`.
3. *The joint rate with §6.9.4 live.* Each null's rate of a mechanism named, against §9.4's
   target of :data:`JOINT_FP_TARGET`.
4. *The curve.* Reported, with no line: the multiple where power reaches 0.80 by §6.8.7's rule
   for ρ* (:func:`crossing`), or none on the grid; the same for the stratum's own Test A; and
   whether the curve is monotone by §6.8's rule. It is the input to the owner's choice between
   demoting the test and re-sizing its injection.

**The replication** (the owner's decision of 2026-11-22, fixed here before any replicate). At
2,000 resamples §6.9.4 rejected 0.0645 of the outage null at 0.01 against line 2's 0.05, upper
tail 0.002, with no mechanism found (``docs/alternatives_diagnostics.md`` 2026-11-22, second
entry). The three outage nulls run 2,000 more each, at replicate numbers 2,000 to 3,999: new
seeds under the same scheme, independent of the first 2,000, which stand as recorded. The
reading: if the fresh 2,000 of the outage null at 0.01 pass line 2, the excess is read as not
replicated; if they fail it, as replicated, and §6.9.4's level under light outage goes to the
owner as a calibration finding. The other two rates' fresh 2,000 and all three's 4,000 are
reported beside it.

Usage::

    plan     --registry R --snapshot S --raster G --network-size Y --out plan.json
    size     --plan plan.json --geometry g --cell c --out sized/      (one sizing search)
    task     --plan plan.json --sized sized/ --task k --out records/   (one block of replicates)
    compose  --plan plan.json --sized sized/ --records records/ --out battery.json
    followup --plan plan.json --out plan_followup.json               (the follow-up's plan)
    followup --plan plan.json --part nulls --null-replicates 2000 --out plan_nulls.json
    followup --plan plan.json --part nulls --null-replicates 4000 --null-kinds missing_null_outage
             --out plan_outage.json                                   (the replication)
    resize   --plan plan.json --out plan_resize.json    (the cells re-sized on the headline)
    compose  --plan plan_followup.json --sized sized/ --records records/ --base-records base/
             --out followup.json

References
----------
- ``docs/pre_registration.md`` §9.4, §6.9.1-§6.9.4, §7.7, §9.2 (the threshold), §10.
- ``docs/amendments.md`` 2026-11-20, second to fourth entries (rule 4, the egg-host file and
  §6.9.2's unit, HC3).
- ``docs/alternatives_diagnostics.md`` 2026-11-21 (the record of the run) and
  ``docs/simulation_assumptions_register.md`` R28.
- ``docs/amendments.md`` 2026-11-21, second and third entries (the gating geometry; a slope with
  no interval).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import multiprocessing
import resource
import statistics
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Executor, ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

import gcpsig.alternatives.device_family as df
import gcpsig.alternatives.event_category as ec
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.timing_archive as ta
from gcpsig.alternatives.attribution import (
    ALPHA,
    FALLBACK_DIVISOR,
    BatteryVerdicts,
    Coordinate,
    attribute,
)
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.stratified import StratumContrast, run_stratified_test, stratum_mmd2
from gcpsig.controls.runners.event_set_calibration import (
    fast_linear_level_permutation_test,
    wilson_ci,
)
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import _resolve_rng
from gcpsig.paths.features import (
    N_CHANNELS,
    SUBPATH_TAU_HEADLINE,
    NoCompleteSubpathError,
    stack_window_features,
    window_feature,
)
from gcpsig.paths.signature import HEADLINE_DEPTH, _level_offsets
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised.outcome import BaseOutcome

F64 = npt.NDArray[np.float64]

SEED: Final[int] = 2026112030
#: The levels a record reads every primary test at: §9.4's α and §7.7's fallback α/4
#: (amendment 2026-11-30, second entry), so the fallback's power and joint rate are read off the
#: same replicates.
LEVELS: Final[tuple[float, float]] = (ALPHA, ALPHA / FALLBACK_DIVISOR)
T_SECONDS: Final[int] = 900
TAU: Final[int] = SUBPATH_TAU_HEADLINE
DEPTH: Final[int] = HEADLINE_DEPTH
#: §9.1's provisional selection, the c §9.2's threshold was read at (pre_registration §9.1).
C_PHI: Final[float] = 0.5
#: §9.2 (c), provisional pre-lock: the median set-level MMD² at ρ* (pre_registration §9.2).
THRESHOLD: Final[float] = 2.59e-4
#: §9.2 (b), provisional pre-lock.
RHO_STAR: Final[float] = 4.11e-4
BASELINES_PER_EVENT: Final[int] = 10
#: The values a step reads, set from the plan it runs under when it starts (:func:`configure`):
#: the calibration's c, §9.2's threshold and the seed every draw is spread from. A design plan
#: holds the constants above, so it runs as it ran; §9.4's lock-in plan
#: (``scripts/study1_battery_lockin.py``) holds the locked values and ``RNG_SEED``.
RUN: dict[str, float] = {"c_phi": C_PHI, "threshold": THRESHOLD, "seed": SEED}


def configure(plan: Mapping[str, Any]) -> None:
    """Set :data:`RUN` from ``plan``'s ``c_phi``, ``threshold`` and ``seed``, or the constants."""
    RUN["c_phi"] = float(plan.get("c_phi", C_PHI))
    RUN["threshold"] = float(plan.get("threshold", THRESHOLD))
    RUN["seed"] = int(plan.get("seed", SEED))


SIZING_REPLICATES: Final[int] = 100
#: The first sizing replicate's number: above every power replicate's.
SIZING_BASE: Final[int] = 1_000_000
#: The search stops within this relative distance of the threshold, or after the steps.
SIZING_TOLERANCE: Final[float] = 0.03
SIZING_STEPS: Final[int] = 14
N_BOOT: Final[int] = 5_000
B_TIMING: Final[int] = 10_000
#: The permutations of a curve cell's diagnostic: its injected stratum's own Test A.
TARGET_B: Final[int] = 10_000
#: §6.9.3's categories, in proportions: thirds (model choice 3).
CATEGORY_SPLIT: Final[Mapping[str, float]] = dict.fromkeys(ec.CATEGORIES, 1.0 / 3.0)
#: The bootstrap's four readings; the first is the text's, the verdict's.
READINGS: Final[tuple[tuple[str, bool], ...]] = (
    ("matched", False),
    ("matched", True),
    ("fixed", False),
    ("fixed", True),
)
#: The radii §6.9.2 reports, and the one its verdict and the population injection read.
RADII_KM: Final[tuple[float, ...]] = pd_.ROBUSTNESS_RADII_KM
_TRIAL_MEAN, _TRIAL_SD = 100.0, math.sqrt(50.0)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EventSpec:
    """One event of a geometry: its roster, each egg's family and site, and its category."""

    event_id: int
    t_start: datetime
    eggs: tuple[int, ...]
    families: tuple[str, ...]
    units: tuple[EggSite | None, ...]
    category: str


@dataclass(frozen=True)
class Geometry:
    """A geometry's events, and each unit's log₁₀ population by radius."""

    name: str
    events: tuple[EventSpec, ...]
    #: Radius (km) → unit → log₁₀ population within it; a unit with nobody within is absent.
    log_population: Mapping[float, Mapping[EggSite, float]]

    def family_of(self) -> df.FamilyOf:
        """§6.9.1's lookup for this geometry: an egg's family at an event's start."""
        table = {
            (egg, e.t_start): family
            for e in self.events
            for egg, family in zip(e.eggs, e.families, strict=True)
        }
        return lambda egg, when: table.get((egg, when), df.OTHER)

    def site_of(self) -> pd_.SiteOf:
        """§6.9.2's lookup for this geometry: an egg's unit at an event's start."""
        table = {
            (egg, e.t_start): unit
            for e in self.events
            for egg, unit in zip(e.eggs, e.units, strict=True)
        }
        return lambda egg, when: table.get((egg, when))


@dataclass(frozen=True)
class Cell:
    """One injection: its kind, the stratum it targets, and a follow-up's scale, if any.

    ``multiple`` scales a sized injection's magnitude (the follow-up's curve, ``~x2``); ``rate``
    is a missing-data null's fixed rate (``~r0.05``). A cell with either draws its base cell's
    numbers, so a curve's points share every draw (common random numbers).
    """

    kind: str
    stratum: str | None = None
    multiple: float | None = None
    rate: float | None = None

    @property
    def base(self) -> Cell:
        """The cell without its scale: the one whose seeds and sized magnitude it reads."""
        return Cell(self.kind, self.stratum)

    @property
    def name(self) -> str:
        """The cell's name, as ``kind``, ``kind:stratum``, and ``~x<k>`` or ``~r<rate>``."""
        out = self.kind if self.stratum is None else f"{self.kind}:{self.stratum}"
        if self.multiple is not None:
            out += f"~x{self.multiple:g}"
        if self.rate is not None:
            out += f"~r{self.rate:g}"
        return out

    @staticmethod
    def parse(name: str) -> Cell:
        """Read a cell's name back."""
        head, _, scale = name.partition("~")
        kind, _, stratum = head.partition(":")
        multiple = float(scale[1:]) if scale.startswith("x") else None
        rate = float(scale[1:]) if scale.startswith("r") else None
        return Cell(kind, stratum or None, multiple, rate)


CELL_KINDS: Final[tuple[str, ...]] = (
    "null",
    "family",
    "population",
    "category",
    "missing_cell",
    "missing_outage",
)
#: The follow-up's missing-data nulls: §6.9.4's two arms at one rate in events and baselines
#: alike, nothing injected (the owner's decision of 2026-11-21). Their seed slots follow the
#: original cells', which keep theirs.
NULL_MISSING_KINDS: Final[tuple[str, ...]] = ("missing_null_cell", "missing_null_outage")
#: Which of §6.9.4's arms each missing-data kind applies.
ARM: Final[Mapping[str, str]] = {
    "missing_cell": "cell",
    "missing_outage": "outage",
    "missing_null_cell": "cell",
    "missing_null_outage": "outage",
}


def cells() -> tuple[Cell, ...]:
    """Return every cell: the null, one per family, the population, one category, two arms.

    The categories are split in thirds at random (model choice 3), so they are exchangeable and
    one category's cell stands for all three.
    """
    return (
        Cell("null"),
        *(Cell("family", f) for f in df.FAMILIES),
        Cell("population"),
        Cell("category", "diffuse_onset"),
        Cell("missing_cell"),
        Cell("missing_outage"),
    )


#: §6.9.3's other categories as power cells of their own, for §9.4's lock-in run (amendment
#: 2026-12-04: a power cell per category). The design runs had ``diffuse_onset`` stand for all three.
EXTRA_CATEGORY_CELLS: Final[tuple[Cell, ...]] = tuple(
    Cell("category", c) for c in ec.CATEGORIES if c != "diffuse_onset"
)


def cell_slot(cell: Cell) -> int:
    """Return the seed's cell coordinate: its base cell's place in :func:`cells`.

    A follow-up's missing-data null takes a place after them, and §9.4's extra category cells after
    those, so no original cell's moves.
    """
    names = [
        *(c.name for c in cells()),
        *NULL_MISSING_KINDS,
        *(c.name for c in EXTRA_CATEGORY_CELLS),
    ]
    return names.index(cell.base.name)


def assign_categories(event_ids: Sequence[int], seed: int) -> dict[int, str]:
    """Assign each event a category, in :data:`CATEGORY_SPLIT`'s proportions, at random.

    The counts are the proportions times the events, rounded down, with the remainder given in
    the categories' order.
    """
    n = len(event_ids)
    counts = {c: math.floor(p * n) for c, p in CATEGORY_SPLIT.items()}
    for c in list(CATEGORY_SPLIT)[: n - sum(counts.values())]:
        counts[c] += 1
    labels = [c for c, k in counts.items() for _ in range(k)]
    order = np.random.default_rng(seed).permutation(n)
    return {event_ids[int(i)]: labels[j] for j, i in enumerate(order)}


def thin_rosters(
    rosters: Mapping[int, tuple[int, ...]],
    years: Mapping[int, int],
    sizes: Mapping[int, int],
    seed: int,
) -> dict[int, tuple[int, ...]]:
    """Keep, for each year, a random subset of that year's eggs of the size ``sizes`` gives.

    A year's eggs are those on any of its events' rosters. A year with no size, or with fewer
    eggs than its size, keeps them all. An event keeps the eggs of its roster in its year's
    subset.
    """
    by_year: dict[int, set[int]] = {}
    for event, roster in rosters.items():
        by_year.setdefault(years[event], set()).update(roster)
    rng = np.random.default_rng(seed)
    kept: dict[int, set[int]] = {}
    for year in sorted(by_year):
        eggs = sorted(by_year[year])
        size = sizes.get(year)
        if size is None or size >= len(eggs):
            kept[year] = set(eggs)
        else:
            kept[year] = {eggs[int(i)] for i in rng.choice(len(eggs), size=size, replace=False)}
    return {e: tuple(g for g in roster if g in kept[years[e]]) for e, roster in rosters.items()}


# ---------------------------------------------------------------------------
# One replicate
# ---------------------------------------------------------------------------


def _seed(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([int(RUN["seed"]), *parts])


def _child(seq: np.random.SeedSequence, index: int) -> np.random.SeedSequence:
    """Return ``seq``'s child ``index`` without advancing it, as ``spawn`` would.

    ``SeedSequence.spawn`` counts the children it has given, so a second call on one object
    draws new ones. This derives the child from the spawn key alone, so a function given the same
    sequence twice draws the same numbers.
    """
    return np.random.SeedSequence(
        seq.entropy, spawn_key=(*seq.spawn_key, index), pool_size=seq.pool_size
    )


def event_trials(
    spec: EventSpec,
    cell: Cell,
    magnitude: float,
    x100: Sequence[float],
    seq: np.random.SeedSequence,
    t_seconds: int = T_SECONDS,
) -> npt.NDArray[np.float32]:
    """Draw an event window's trial sums under the cell's injection at ``magnitude``.

    ``x100`` is each egg's log₁₀ population within 100 km, 0 where it has none. Every stream is
    drawn whatever the magnitude, so a replicate's draws do not depend on it.
    """
    n = len(spec.eggs)
    binomial, gaussian, common = (np.random.default_rng(_child(seq, i)) for i in range(3))
    sums = binomial.binomial(200, 0.5, size=(t_seconds, n)).astype(np.float32)
    eps = gaussian.standard_normal((t_seconds, n))
    shared = common.standard_normal((t_seconds, 1))
    if cell.kind == "family":
        cols = np.asarray([f == cell.stratum for f in spec.families], dtype=bool)
        z = math.sqrt(1.0 + magnitude) * eps[:, cols]
        sums[:, cols] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    elif cell.kind == "population":
        x = np.asarray(x100, dtype=np.float64)
        cols = x > 0.0
        z = np.sqrt(1.0 + magnitude * x[cols]) * eps[:, cols]
        sums[:, cols] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    elif cell.kind == "category" and spec.category == cell.stratum:
        z = math.sqrt(magnitude) * shared + math.sqrt(1.0 - magnitude) * eps
        sums[:, :] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    return sums


def make_window(
    spec: EventSpec, sums: npt.NDArray[np.float32], t_seconds: int = T_SECONDS
) -> Window:
    """Wrap trial sums as the event's all-valid window, its roster the event's."""
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=spec.t_start,
        duration_seconds=t_seconds,
        egg_ids=spec.eggs,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=spec.eggs,
    )


def mask_window(window: Window, cell: Cell, rate: float, seq: np.random.SeedSequence) -> Window:
    """Apply §6.9.4's arm to an event window: knocked-out cells, or silent eggs kept on roster.

    The arms are ``timing_archive.inject_event_correlated_missingness``'s, applied to the
    ``Window`` so Test A reads them too. The uniform draws are taken whatever the rate.
    """
    rng = np.random.default_rng(seq)
    n = window.trial_sums.shape[1]
    # A tuple size selects numpy's ndarray overload; the scalar form is typed float.
    arm = ARM[cell.kind]
    silent = rng.random((n,)) < (rate if arm == "outage" else 0.0)
    knock = rng.random(window.trial_sums.shape) < (rate if arm == "cell" else 0.0)
    keep = ~silent
    valid = ~knock[:, keep]
    sums = np.where(valid, window.trial_sums[:, keep], np.nan).astype(np.float32)
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=tuple(e for e, k in zip(window.egg_ids, keep, strict=True) if k),
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=window.roster_egg_ids,
    )


@dataclass
class ReplicateData:
    """What a replicate's battery reads, gathered event by event."""

    event_ids: list[int]
    baseline_owners: list[int]
    network_events: list[F64]
    network_baselines: list[F64]
    families: dict[str, dict[str, list[Any]]]
    squares: list[tuple[str, datetime, dict[int, float]]]
    artefact_events: list[ta.ArtefactWindow]
    artefact_baselines: list[ta.ArtefactWindow]
    #: Events left out because an arm left their window no complete sub-path, as admission would.
    dropped: list[int]
    #: Baselines a missing-data null left no complete sub-path, left out as matching would.
    baselines_dropped: int = 0


def simulate(
    geometry: Geometry,
    geometry_slot: int,
    cell: Cell,
    magnitude: float,
    replicate: int,
    *,
    views: frozenset[str] = frozenset({"network", "families", "squares", "artefacts"}),
    t_seconds: int = T_SECONDS,
    min_family_eggs: int = df.MIN_FAMILY_EGGS,
) -> ReplicateData:
    """Draw one replicate and keep what ``views`` names, one event at a time.

    ``min_family_eggs`` is §6.9.1's eggs a family an event, raised by §9.4's ladder (amendment
    2026-11-30, second entry).
    """
    family_of = geometry.family_of()
    x_map = geometry.log_population.get(100.0, {})
    data = ReplicateData(
        [],
        [],
        [],
        [],
        {f: {"ids": [], "ev": [], "own": [], "bl": []} for f in df.FAMILIES},
        [],
        [],
        [],
        [],
    )
    slot = cell_slot(cell)
    for k, spec in enumerate(geometry.events):
        x100 = [x_map.get(u, 0.0) if u is not None else 0.0 for u in spec.units]
        windows = []
        for w in range(1 + BASELINES_PER_EVENT):
            seq = _seed(geometry_slot, slot, replicate, k, w)
            draw, mask = _child(seq, 0), _child(seq, 1)
            if w == 0:
                sums = event_trials(spec, cell, magnitude, x100, draw, t_seconds)
                window = make_window(spec, sums, t_seconds)
                if cell.kind in ARM:
                    window = mask_window(window, cell, magnitude, mask)
            else:
                sums = event_trials(spec, Cell("null"), 0.0, x100, draw, t_seconds)
                window = make_window(spec, sums, t_seconds)
                if cell.kind in NULL_MISSING_KINDS:
                    # The same arm at the same rate as the event's: nothing event-correlated.
                    window = mask_window(window, cell, magnitude, mask)
            windows.append(window)
        event, baselines = windows[0], windows[1:]
        if cell.kind in NULL_MISSING_KINDS:
            kept = [b for b in baselines if has_subpath(b)]
            data.baselines_dropped += len(baselines) - len(kept)
            baselines = kept
            windows = [event, *baselines]
        if cell.kind in ARM and (not has_subpath(event) or not baselines):
            # Admission leaves out an event whose window has no complete sub-path, before any
            # test reads it (gcpsig.eventset.admission); an arm can make one so. An event left
            # no baseline has nothing to be contrasted with.
            data.dropped.append(spec.event_id)
            continue
        data.event_ids.append(spec.event_id)
        data.baseline_owners.extend([spec.event_id] * len(baselines))
        if "network" in views:
            features = stack_window_features(windows, tau=TAU, depth=DEPTH)
            data.network_events.append(features[0])
            data.network_baselines.extend(list(features[1:]))
        if "families" in views:
            contrasts, _ = df.family_contrasts(
                [(spec.event_id, event)],
                [(spec.event_id, b) for b in baselines],
                family_of,
                tau=TAU,
                depth=DEPTH,
                min_eggs=min_family_eggs,
            )
            for c in contrasts:
                held = data.families[c.name]
                held["ids"].extend(c.event_ids)
                held["ev"].extend(list(c.events))
                held["own"].extend(c.baseline_event_ids)
                held["bl"].extend(list(c.baselines))
        if "squares" in views:
            data.squares.append(("event", spec.t_start, pd_.window_mean_squares(event)))
            data.squares.extend(
                ("baseline", spec.t_start, pd_.window_mean_squares(b)) for b in baselines
            )
        if "artefacts" in views:
            data.artefact_events.append(ta.from_window(event))
            data.artefact_baselines.extend(ta.from_window(b) for b in baselines)
    return data


def has_subpath(window: Window) -> bool:
    """Whether a window has a complete sub-path, so §5.1 gives it a feature."""
    try:
        window_feature(window, tau=TAU, depth=DEPTH)
    except NoCompleteSubpathError:
        return False
    return True


def _matrix(rows: Sequence[F64]) -> F64:
    dim = sum(4**n for n in range(1, DEPTH + 1))
    return np.asarray(rows, dtype=np.float64).reshape(-1, dim)


def family_strata(data: ReplicateData) -> list[StratumContrast]:
    """Return each family's contrast from a replicate's gathered rows."""
    return [
        StratumContrast(
            name=f,
            event_ids=tuple(data.families[f]["ids"]),
            baseline_event_ids=tuple(data.families[f]["own"]),
            events=_matrix(data.families[f]["ev"]),
            baselines=_matrix(data.families[f]["bl"]),
        )
        for f in df.FAMILIES
    ]


def network_stratum(data: ReplicateData) -> StratumContrast:
    """Return the headline contrast as one stratum."""
    return StratumContrast(
        name="network",
        event_ids=tuple(data.event_ids),
        baseline_event_ids=tuple(data.baseline_owners),
        events=_matrix(data.network_events),
        baselines=_matrix(data.network_baselines),
    )


def category_strata(data: ReplicateData, geometry: Geometry) -> list[StratumContrast]:
    """Return each category's contrast from the replicate's network rows."""
    coding = {e.event_id: e.category for e in geometry.events}
    contrasts, _ = ec.category_contrasts(
        data.event_ids,
        data.baseline_owners,
        _matrix(data.network_events),
        _matrix(data.network_baselines),
        coding,
    )
    return contrasts


SIZING_RULES: Final[tuple[str, ...]] = ("stratum", "headline")


def sizing_rule(plan: Mapping[str, Any]) -> str:
    """Return a plan's sizing rule: ``"stratum"`` where it names none, as the 2026-11-20 run's.

    Raises
    ------
    ValueError
        If the plan names a rule that is not one of :data:`SIZING_RULES`.
    """
    rule = str(plan.get("sizing", "stratum"))
    if rule not in SIZING_RULES:
        raise ValueError(f"sizing is one of {SIZING_RULES}; got {rule!r}")
    return rule


def target_statistic(
    data: ReplicateData, geometry: Geometry, cell: Cell, rule: str = "stratum"
) -> float | None:
    """Return the statistic a cell is sized on, at the run's c, by ``rule`` (:func:`sizing_rule`).

    ``"headline"``: the network's Test A MMD² for every cell. ``"stratum"``: the family's or the
    category's own for those cells, the network's for the rest.
    """
    if rule == "headline":
        stratum = network_stratum(data)
    elif cell.kind == "family":
        stratum = next(s for s in family_strata(data) if s.name == cell.stratum)
    elif cell.kind == "category":
        stratum = next(s for s in category_strata(data, geometry) if s.name == cell.stratum)
    else:
        stratum = network_stratum(data)
    if len(stratum.event_ids) < 2 or stratum.baselines.shape[0] < 2:
        return None
    return stratum_mmd2(stratum, depth=DEPTH, c_phi=RUN["c_phi"])


def artefact_free(data: ReplicateData) -> bool:
    """Whether no window of a replicate misses a trial, flags one or loses a roster egg."""
    return all(
        bool(w.valid_mask.all())
        and not w.out_of_bound.any()
        and w.valid_mask.shape[1] == w.roster_width
        for w in (*data.artefact_events, *data.artefact_baselines)
    )


def timing_joint_linear_p(
    events: Sequence[ta.ArtefactWindow],
    baselines: Sequence[ta.ArtefactWindow],
    *,
    seed: int,
    B: int = B_TIMING,  # noqa: N803 — pre-reg symbol
) -> float:
    """Return §6.9.4's verdict-deciding p: its joint linear MMD on the pooled-standardised metrics.

    ``timing_archive.run_timing_archive_test`` decides on this p alone (``rejected`` is its
    ``joint_linear_p < alpha``); its RBF and per-metric tests are reported beside it. Those run
    :func:`gcpsig.mmd.permutation_test`, which rebuilds an n² Gram on every permutation, and at the
    main set's 5,148 windows did not finish 200 permutations in 20 minutes. This computes the same
    statistic from group sums, on the same features, seeds and permutation stream as that run (the
    first of its five child seeds, the stream ``permutation_test`` draws), so its p equals the
    production one up to exact ties, which the tests check against it.
    """
    event = np.array([ta.data_handling_feature(w) for w in events], dtype=np.float64)
    baseline = np.array([ta.data_handling_feature(w) for w in baselines], dtype=np.float64)
    x, y = ta._standardise_pooled(event, baseline)
    n, m = x.shape[0], y.shape[0]
    pooled = np.vstack([x, y])
    observed = float(linear_mmd_squared(x, y))
    rng = _resolve_rng(ta._child_seeds(seed, 5)[0], n, m)
    total, squares = pooled.sum(axis=0), (pooled**2).sum(axis=1)
    squares_total = float(squares.sum())
    indices = np.arange(n + m)
    at_least = 0
    for _ in range(B):
        rng.shuffle(indices)
        chosen = indices[:n]
        sx = pooled[chosen].sum(axis=0)
        qx = float(squares[chosen].sum())
        sy, qy = total - sx, squares_total - qx
        stat = (
            (float(sx @ sx) - qx) / (n * (n - 1))
            + (float(sy @ sy) - qy) / (m * (m - 1))
            - 2.0 * float(sx @ sy) / (n * m)
        )
        at_least += stat >= observed
    return (1 + at_least) / (B + 1)


def _coordinate(verdict: str) -> Coordinate:
    return {
        "consistent": Coordinate.CONSISTENT,
        "not_supported": Coordinate.NOT_SUPPORTED,
        "underpowered": Coordinate.UNDERPOWERED,
    }[verdict]


def target_test_a(stratum: StratumContrast, seed: int, B: int) -> dict[str, float | None]:  # noqa: N803
    """Return a stratum's own Test A: its unbiased linear MMD² at the run's c, and permutation p.

    The engine's level permutation test, which reproduces ``gcpsig.mmd.permutation_test`` on the
    c-scaled features permutation by permutation (``event_set_calibration``). ``None`` where the
    stratum has under two events or baselines.
    """
    if stratum.events.shape[0] < 2 or stratum.baselines.shape[0] < 2:
        return {"p": None, "mmd2": None}
    lev = fast_linear_level_permutation_test(
        stratum.events,
        stratum.baselines,
        offsets=_level_offsets(N_CHANNELS, DEPTH),
        B=B,
        seed=seed,
    )
    c = RUN["c_phi"]
    return {"p": float(lev.p_value_at_c(c)), "mmd2": float(lev.statistic_at_c(c))}


def evaluate(
    data: ReplicateData,
    geometry: Geometry,
    seed_parts: Sequence[int],
    *,
    target: tuple[str, str] | None = None,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run the whole primary battery and §7.7's rules on a replicate, and return its record.

    ``target`` (a test and a stratum) adds that stratum's own Test A to the record, the
    follow-up's diagnostic of whether a stratified test's shortfall is the stratum's or the
    contrast's. ``minimums`` are §9.4's, the provisional ones unless a ladder step raises them
    (registered.yaml's names; ``eggs_per_family_per_event`` reaches the draw, :func:`simulate`).
    ``levels`` records each primary test's verdict at each of :data:`LEVELS` on the registered
    reading, the matched baselines.
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    boot_seed = int(_seed(*seed_parts, 1).generate_state(1)[0])
    record: dict[str, Any] = {
        "network_mmd2": stratum_mmd2(network_stratum(data), depth=DEPTH, c_phi=RUN["c_phi"]),
        "events_dropped": len(data.dropped),
        "baselines_dropped": data.baselines_dropped,
    }
    for name, strata in (
        ("device_family", family_strata(data)),
        ("event_category", category_strata(data, geometry)),
    ):
        if target is not None and target[0] == name:
            own = next(s for s in strata if s.name == target[1])
            seed = int(_seed(*seed_parts, 3).generate_state(1)[0])
            record["target"] = {"stratum": target[1], **target_test_a(own, seed, TARGET_B)}
        readings = {}
        for baselines, corrected in READINGS:
            result = run_stratified_test(
                strata,
                data.event_ids,
                control_id=df.CONTROL_ID if name == "device_family" else ec.CONTROL_ID,
                depth=DEPTH,
                c_phi=RUN["c_phi"],
                seed=boot_seed,
                n_boot=N_BOOT,
                baselines=baselines,  # type: ignore[arg-type]
                tie_corrected=corrected,
                min_events=mins[
                    "events_per_family" if name == "device_family" else "events_per_category"
                ],
            )
            readings[f"{baselines}{'_corrected' if corrected else ''}"] = result.verdict
            if (baselines, corrected) == READINGS[0]:
                record[f"{name}_mmd2"] = dict(result.mmd2)
                record[f"{name}_events"] = dict(result.contributing_events)
                record[f"{name}_pairs"] = [
                    [
                        q.first,
                        q.second,
                        q.delta,
                        None if q.interval is None else list(q.interval),
                        q.status,
                    ]
                    for q in result.pairs
                ]
        record[name] = readings
    effects, unsited = pd_.site_effects_from_squares(data.squares, geometry.site_of())
    population = pd_.run_population_density_test(
        effects,
        geometry.log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
    )
    record["population_density"] = population.verdict
    record["population_slope"] = None if population.slope is None else population.slope.beta
    record["population_units"] = len(population.contributing_eggs)
    record["population_unsited"] = sum(unsited.values())
    if artefact_free(data):
        # Every window delivers every trial of its roster and flags none: each window's three
        # metrics are zero, every permutation ties, and p = 1 (model choice 4).
        record["timing_archive"], record["timing_p"] = "not_supported", 1.0
    else:
        p = timing_joint_linear_p(
            data.artefact_events,
            data.artefact_baselines,
            seed=int(_seed(*seed_parts, 2).generate_state(1)[0]),
        )
        record["timing_archive"] = "consistent" if p < ta.DEFAULT_ALPHA else "not_supported"
        record["timing_p"] = p
    record["minimums"] = mins
    record["levels"] = {
        str(LEVELS[0]): {
            "device_family": record["device_family"]["matched"],
            "population_density": record["population_density"],
            "event_category": record["event_category"]["matched"],
            "timing_archive": record["timing_archive"],
        }
    }
    fallback = LEVELS[1]
    at_fallback = {}
    for name, strata in (
        ("device_family", family_strata(data)),
        ("event_category", category_strata(data, geometry)),
    ):
        at_fallback[name] = run_stratified_test(
            strata,
            data.event_ids,
            control_id=df.CONTROL_ID if name == "device_family" else ec.CONTROL_ID,
            depth=DEPTH,
            c_phi=RUN["c_phi"],
            seed=boot_seed,
            n_boot=N_BOOT,
            baselines=READINGS[0][0],  # type: ignore[arg-type]
            tie_corrected=READINGS[0][1],
            min_events=mins[
                "events_per_family" if name == "device_family" else "events_per_category"
            ],
            alpha=fallback,
        ).verdict
    at_fallback["population_density"] = pd_.run_population_density_test(
        effects,
        geometry.log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
        alpha=fallback,
    ).verdict
    at_fallback["timing_archive"] = (
        "consistent" if float(record["timing_p"]) < fallback else "not_supported"
    )
    record["levels"][str(fallback)] = at_fallback
    verdicts = BatteryVerdicts(
        _coordinate(record["device_family"]["matched"]),
        _coordinate(record["population_density"]),
        _coordinate(record["event_category"]["matched"]),
        _coordinate(record["timing_archive"]),
    )
    attribution = attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
    record["attribution"] = {
        "rule": attribution.rule,
        "outcome": attribution.outcome,
        "mechanism": attribution.mechanism,
    }
    return record


# ---------------------------------------------------------------------------
# Sizing
# ---------------------------------------------------------------------------

#: Each kind's magnitude: its lower bound, its first guess, and its upper bound.
MAGNITUDE_RANGE: Final[dict[str, tuple[float, float, float]]] = {
    "family": (0.0, 0.01, 4.0),
    "population": (0.0, 0.002, 1.0),
    "category": (0.0, RHO_STAR, 0.5),
    "missing_cell": (0.0, 0.01, 0.95),
    "missing_outage": (0.0, 0.05, 0.95),
}


def size(
    median_at: Callable[[float], float | None],
    kind: str,
    *,
    threshold: float | None = None,
    tolerance: float = SIZING_TOLERANCE,
    steps: int = SIZING_STEPS,
) -> dict[str, Any]:
    """Search the magnitude whose median target statistic is the threshold, the run's by default.

    ``median_at`` returns the median at a magnitude, or ``None`` where the stratum cannot be read.
    The search doubles from the kind's first guess until the median passes the threshold, then
    bisects on the logarithm of the magnitude. It reports the path it took, and
    ``"unreachable"`` where even the upper bound's median stays under the threshold.
    """
    if threshold is None:
        threshold = RUN["threshold"]
    low, guess, high = MAGNITUDE_RANGE[kind]
    path: list[tuple[float, float | None]] = []

    def at(m: float) -> float | None:
        value = median_at(m)
        path.append((m, value))
        return value

    first = at(guess)
    if first is None:
        return {"status": "unreadable", "magnitude": None, "path": path}
    lo, hi = (low, guess) if first >= threshold else (guess, None)
    m = guess
    while hi is None and len(path) < steps:
        m = min(2.0 * m, high)
        value = at(m)
        if value is not None and value >= threshold:
            hi = m
        elif m >= high:
            return {"status": "unreachable", "magnitude": high, "path": path}
        else:
            lo = m
    if hi is None:
        return {"status": "unreachable", "magnitude": m, "path": path}
    best = min(
        ((p, v) for p, v in path if v is not None), key=lambda pv: abs(pv[1] / threshold - 1)
    )
    while abs(best[1] / threshold - 1.0) > tolerance and len(path) < steps:
        mid = math.sqrt(lo * hi) if lo > 0.0 else hi / 2.0
        value = at(mid)
        if value is None:
            break
        if value >= threshold:
            hi = mid
        else:
            lo = mid
        if abs(value / threshold - 1.0) < abs(best[1] / threshold - 1.0):
            best = (mid, value)
    return {
        "status": "sized" if abs(best[1] / threshold - 1.0) <= tolerance else "closest",
        "magnitude": best[0],
        "median": best[1],
        "path": path,
    }


def sizing_value(
    geometry: Geometry, slot: int, cell: Cell, magnitude: float, r: int, rule: str = "stratum"
) -> float | None:
    """Return sizing replicate ``r``'s target statistic.

    Sizing replicates are drawn at replicate numbers from :data:`SIZING_BASE`, which no power task
    reaches, so the two never share a draw. (They were numbered -1, -2, … until a test found that
    ``SeedSequence`` refuses a negative entropy.)
    """
    views = frozenset({"families"} if cell.kind == "family" and rule == "stratum" else {"network"})
    data = simulate(geometry, slot, cell, magnitude, SIZING_BASE + r, views=views)
    return target_statistic(data, geometry, cell, rule)


_WORKER: dict[str, Any] = {}


def _init_worker(geometry: Geometry, slot: int, rule: str = "stratum") -> None:
    _WORKER["geometry"], _WORKER["slot"], _WORKER["rule"] = geometry, slot, rule


def _worker_value(job: tuple[str, float, int]) -> float | None:
    name, magnitude, r = job
    return sizing_value(
        _WORKER["geometry"], _WORKER["slot"], Cell.parse(name), magnitude, r, _WORKER["rule"]
    )


def sizing_median(
    geometry: Geometry,
    slot: int,
    cell: Cell,
    magnitude: float,
    n: int,
    executor: Executor | None = None,
    rule: str = "stratum",
) -> float | None:
    """Return the median target statistic over the first ``n`` sizing replicates.

    With ``executor``, a pool whose workers :func:`_init_worker` gave this geometry and rule, the
    replicates are drawn in parallel; each is its seed's, so the median is the same either way.
    """
    if executor is None:
        values = [sizing_value(geometry, slot, cell, magnitude, r, rule) for r in range(n)]
    else:
        values = list(executor.map(_worker_value, [(cell.name, magnitude, r) for r in range(n)]))
    if any(v is None for v in values):
        return None
    return float(statistics.median(v for v in values if v is not None))


def size_cell(
    geometry: Geometry, slot: int, cell: Cell, n: int, workers: int, rule: str = "stratum"
) -> dict[str, Any]:
    """Run one cell's sizing search by ``rule``, its replicates over ``workers`` processes.

    The pool is made once and its workers never recycled (``max_tasks_per_child`` hangs on
    Python 3.11 after workers × N tasks).
    """
    if workers <= 1:
        return size(lambda m: sizing_median(geometry, slot, cell, m, n, rule=rule), cell.kind)
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=context,
        initializer=_init_worker,
        initargs=(geometry, slot, rule),
    ) as pool:
        return size(lambda m: sizing_median(geometry, slot, cell, m, n, pool, rule), cell.kind)


# ---------------------------------------------------------------------------
# The plan, the tasks and the composition
# ---------------------------------------------------------------------------


def geometry_to_json(g: Geometry) -> dict[str, Any]:
    """Serialise a geometry."""
    return {
        "name": g.name,
        "events": [
            {
                "event_id": e.event_id,
                "t_start": e.t_start.isoformat(),
                "eggs": list(e.eggs),
                "families": list(e.families),
                "units": [None if u is None else list(u) for u in e.units],
                "category": e.category,
            }
            for e in g.events
        ],
        "log_population": {
            f"{r:g}": [[*u, v] for u, v in sorted(m.items())] for r, m in g.log_population.items()
        },
    }


def geometry_from_json(raw: Mapping[str, Any]) -> Geometry:
    """Read a geometry back."""
    events = tuple(
        EventSpec(
            event_id=int(e["event_id"]),
            t_start=datetime.fromisoformat(e["t_start"]),
            eggs=tuple(int(x) for x in e["eggs"]),
            families=tuple(e["families"]),
            units=tuple(
                None if u is None else (int(u[0]), float(u[1]), float(u[2])) for u in e["units"]
            ),
            category=str(e["category"]),
        )
        for e in raw["events"]
    )
    log_population = {
        float(r): {(int(a), float(b), float(c)): float(v) for a, b, c, v in rows}
        for r, rows in raw["log_population"].items()
    }
    return Geometry(name=str(raw["name"]), events=events, log_population=log_population)


def build_plan(args: argparse.Namespace) -> dict[str, Any]:
    """Read the registry, the egg-host periods and the raster into the geometries.

    ``args.seed`` thins the rosters and splits the categories, and every draw is spread from it;
    without one, the design runs' :data:`SEED`.
    """
    seed = int(getattr(args, "seed", SEED))
    import rasterio

    from gcpsig.acquisition.registry import load_event_registry
    from gcpsig.alternatives import egghosts as eh
    from gcpsig.eventset.plan import plan_event_windows

    mapping = eh.load_mapping(
        Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml"
    )
    if eh.snapshot_sha256(args.snapshot) != mapping.snapshot_sha256:
        raise SystemExit("the snapshot is not the one the mapping was written for")
    periods = eh.build_periods(eh.parse_markers(args.snapshot.read_text(encoding="utf-8")), mapping)
    family_of, site_of = eh.family_of(periods), eh.site_of(periods)
    plan = plan_event_windows(load_event_registry(args.registry))
    sizes = (
        {int(k): int(v) for k, v in json.loads(args.network_size).items()}
        if args.network_size
        else {}
    )
    geometries = []
    units: set[EggSite] = set()
    for g_name, sample_set in (
        ("tuning", "tuning"),
        ("main_upper", "main"),
        ("main_thinned", "main"),
    ):
        windows = plan.of("tuning" if sample_set == "tuning" else "main", T_SECONDS)
        starts = {w.event_id: w.t_start for w in windows}
        rosters = {
            e: tuple(sorted({p.egg_id for p in periods if p.covers(t)})) for e, t in starts.items()
        }
        if g_name == "main_thinned":
            rosters = thin_rosters(rosters, {e: t.year for e, t in starts.items()}, sizes, seed + 7)
        categories = assign_categories(sorted(starts), seed + 11)
        events = []
        for e in sorted(starts):
            t = starts[e]
            eggs = rosters[e]
            spec_units = tuple(site_of(g, t) for g in eggs)
            units.update(u for u in spec_units if u is not None)
            events.append(
                EventSpec(
                    e, t, eggs, tuple(family_of(g, t) for g in eggs), spec_units, categories[e]
                )
            )
        geometries.append((g_name, tuple(events)))
    log_population: dict[float, dict[EggSite, float]] = {r: {} for r in RADII_KM}
    with rasterio.open(args.raster) as dataset:
        for u in sorted(units):
            for r in RADII_KM:
                pop = pd_.population_within(dataset, u[1], u[2], r)
                if pop > 0.0:
                    log_population[r][u] = math.log10(pop)
    out = {
        "seed": seed,
        "replicates": {"null": args.null_replicates, "power": args.power_replicates},
        "block": args.block,
        "threshold": THRESHOLD,
        "c_phi": C_PHI,
        "network_size": sizes,
        "snapshot_sha256": mapping.snapshot_sha256,
        "geometries": [geometry_to_json(Geometry(n, ev, log_population)) for n, ev in geometries],
        "cells": [c.name for c in cells()],
        "sizing": "headline",
    }
    return out


def tasks(
    plan: Mapping[str, Any],
    replicates: Mapping[str, int] | None = None,
    block: int | None = None,
) -> list[dict[str, Any]]:
    """Return the power tasks: every geometry and cell, its replicates cut into blocks.

    The counts and the block are the plan's unless given.

    Raises
    ------
    ValueError
        If a cell would reach :data:`SIZING_BASE` replicates, where the sizing draws begin.
    """
    replicates = plan["replicates"] if replicates is None else replicates
    block = int(plan["block"]) if block is None else block
    # A follow-up plan names its own counts and geometries; a plan without them runs every cell
    # of every geometry at the null's and the power cells' counts.
    by_cell: Mapping[str, int] = plan.get("replicates_by_cell", {})
    only = plan.get("task_geometries")
    # A ladder step's plan names the minimums every task runs at (amendment 2026-11-30, second
    # entry; scripts/study1_battery_lockin.py); any other runs at the provisional ones.
    minimums: Mapping[str, int] | None = plan.get("minimums")

    def count(c: str) -> int:
        return int(by_cell.get(c, replicates["null"] if c == "null" else replicates["power"]))

    if max(count(c) for c in plan["cells"]) >= SIZING_BASE:
        raise ValueError(f"a cell's replicates reach {SIZING_BASE}, the sizing draws' numbers")
    out = []
    for g in plan["geometries"]:
        if only is not None and g["name"] not in only:
            continue
        for c in plan["cells"]:
            n = count(c)
            for first in range(0, n, block):
                task = {
                    "geometry": g["name"],
                    "cell": c,
                    "first": first,
                    "last": min(first + block, n),
                }
                if minimums is not None:
                    task["minimums"] = dict(minimums)
                out.append(task)
    return out


def cell_magnitude(
    magnitudes: Mapping[str, Any], geometry: str, cell: Cell
) -> tuple[float, str | None]:
    """Return a cell's magnitude and its sizing status.

    A missing-data null's is its rate (status ``"fixed"``); a curve point's is its multiple of
    its base cell's sized magnitude, with the base's status; any other cell's is its own sizing.
    """
    if cell.rate is not None:
        return cell.rate, "fixed"
    sized = magnitudes.get(f"{geometry}|{cell.base.name}", {"magnitude": 0.0, "status": "null"})
    scale = 1.0 if cell.multiple is None else cell.multiple
    return float(sized.get("magnitude") or 0.0) * scale, sized.get("status")


def run_block(
    plan: Mapping[str, Any], magnitudes: Mapping[str, Any], task: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Run one block of replicates and return their records."""
    names = [g["name"] for g in plan["geometries"]]
    slot = names.index(task["geometry"])
    geometry = geometry_from_json(plan["geometries"][slot])
    cell = Cell.parse(task["cell"])
    magnitude, status = cell_magnitude(magnitudes, task["geometry"], cell)
    if cell.kind != "null" and status not in ("sized", "closest", "unreachable", "fixed"):
        return [{"replicate": r, "skipped": status} for r in range(task["first"], task["last"])]
    target = None
    if cell.multiple is not None and cell.stratum is not None:
        target = ("device_family" if cell.kind == "family" else "event_category", cell.stratum)
    minimums = task.get("minimums")
    min_family_eggs = (
        df.MIN_FAMILY_EGGS if minimums is None else int(minimums["eggs_per_family_per_event"])
    )
    out = []
    for r in range(task["first"], task["last"]):
        start = time.process_time()
        data = simulate(geometry, slot, cell, magnitude, r, min_family_eggs=min_family_eggs)
        record = evaluate(
            data, geometry, (slot, cell_slot(cell), r), target=target, minimums=minimums
        )
        record |= {
            "replicate": r,
            "cpu_seconds": time.process_time() - start,
            "c_phi": RUN["c_phi"],
        }
        out.append(record)
    return out


def _reads(test: str, reading: str) -> Callable[[dict[str, Any]], bool]:
    """Return whether a record's test read ``consistent`` in a bootstrap reading."""

    def read(record: dict[str, Any]) -> bool:
        return bool(record[test][reading] == "consistent")

    return read


def compose(
    plan: Mapping[str, Any],
    magnitudes: Mapping[str, Any],
    records: Mapping[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Return each cell's power for each test, and each geometry's joint false-positive rate.

    A cell's power for a test is the share of its replicates whose verdict reads ``consistent``
    (§6.9.1-§6.9.3 in the text's bootstrap reading, and each other reading beside it); the joint
    false-positive rate is the share of the null cell's replicates in which a rule of §7.7 names
    a mechanism.
    """
    out: dict[str, Any] = {}
    for key, rows in sorted(records.items()):
        rows = [r for r in rows if "skipped" not in r]
        if not rows:
            out[key] = {"replicates": 0, "sizing": magnitudes.get(key)}
            continue
        n = len(rows)

        def share(
            pred: Callable[[dict[str, Any]], bool],
            rows: list[dict[str, Any]] = rows,
            n: int = n,
        ) -> float:
            return sum(pred(r) for r in rows) / n

        entry: dict[str, Any] = {
            "replicates": n,
            "sizing": magnitudes.get(key),
            "consistent": {
                "device_family": {
                    k: share(_reads("device_family", k)) for k in rows[0]["device_family"]
                },
                "event_category": {
                    k: share(_reads("event_category", k)) for k in rows[0]["event_category"]
                },
                "population_density": share(lambda r: r["population_density"] == "consistent"),
                "timing_archive": share(lambda r: r["timing_archive"] == "consistent"),
            },
            "underpowered": {
                "device_family": share(lambda r: r["device_family"]["matched"] == "underpowered"),
                "event_category": share(lambda r: r["event_category"]["matched"] == "underpowered"),
                "population_density": share(lambda r: r["population_density"] == "underpowered"),
            },
            "mechanism_asserted": share(lambda r: r["attribution"]["mechanism"] is not None),
            "median_network_mmd2": float(statistics.median(r["network_mmd2"] for r in rows)),
            "cpu_seconds_mean": float(statistics.fmean(r["cpu_seconds"] for r in rows)),
        }
        out[key] = entry
    return out


# ---------------------------------------------------------------------------
# The follow-up (the owner's decisions of 2026-11-21)
# ---------------------------------------------------------------------------

#: The geometry §9.4's gates read since amendment 2026-11-21 (second entry).
FOLLOWUP_GEOMETRY: Final[str] = "main_thinned"
#: The curve's multiples of each base cell's sized magnitude.
FOLLOWUP_MULTIPLES: Final[tuple[float, ...]] = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0)
#: The cells short of 80% at the sizing: §6.9.1's families and §6.9.3's category.
CURVE_BASES: Final[tuple[Cell, ...]] = (
    *(Cell("family", f) for f in df.FAMILIES),
    Cell("category", "diffuse_onset"),
)
CURVE_REPLICATES: Final[int] = 300
#: The missing-data nulls' rates, the same in events and baselines.
NULL_MISSING_RATES: Final[tuple[float, ...]] = (0.01, 0.05, 0.20)
NULL_MISSING_REPLICATES: Final[int] = 1_000
#: The power the curve's crossing is read at, and a step down it tolerates (§6.8 item 3).
CURVE_TARGET: Final[float] = 0.80
MONOTONE_SLACK: Final[float] = 0.05
#: The level line: §6.9.4's rejections against Binomial(n, α) by an upper tail at this level.
LEVEL_TAIL: Final[float] = 0.01
JOINT_FP_TARGET: Final[float] = 0.10
#: §6.1's α, at which a stratum's own Test A is read.
OWN_TEST_A_ALPHA: Final[float] = 0.05


def followup_cells() -> tuple[Cell, ...]:
    """Return the follow-up's cells: each curve base at every multiple, then the nulls."""
    return (
        *(Cell(b.kind, b.stratum, multiple=k) for b in CURVE_BASES for k in FOLLOWUP_MULTIPLES),
        *(Cell(kind, rate=r) for kind in NULL_MISSING_KINDS for r in NULL_MISSING_RATES),
    )


def build_followup_plan(
    base: Mapping[str, Any],
    base_sha256: str,
    *,
    part: str = "all",
    null_replicates: int = NULL_MISSING_REPLICATES,
    null_kinds: Sequence[str] = NULL_MISSING_KINDS,
) -> dict[str, Any]:
    """Return the follow-up's plan: the base plan's geometries, unchanged, and its own cells.

    The geometries are kept whole and in order, since a geometry's place is a seed coordinate;
    ``task_geometries`` limits the tasks to the gating one. ``part`` is ``"all"``, ``"curve"`` or
    ``"nulls"``; the nulls' extension to §9.4's 2,000 (amendment 2026-11-22, second entry) is
    ``part="nulls", null_replicates=2000``, whose first 1,000 are the follow-up's own draws.
    ``null_kinds`` keeps the nulls of those arms only: the replication of 2026-11-22 is
    ``part="nulls", null_replicates=4000, null_kinds=("missing_null_outage",)``.

    Raises
    ------
    ValueError
        If ``part`` is none of the three, or ``null_kinds`` names a kind that is not a null's.
    """
    if part not in ("all", "curve", "nulls"):
        raise ValueError(f"part is 'all', 'curve' or 'nulls'; got {part!r}")
    if not set(null_kinds) <= set(NULL_MISSING_KINDS):
        raise ValueError(f"null kinds are among {NULL_MISSING_KINDS}; got {tuple(null_kinds)}")
    chosen = tuple(
        c
        for c in followup_cells()
        if (part == "all" or (part == "curve") == (c.multiple is not None))
        and (c.multiple is not None or c.kind in null_kinds)
    )
    return {
        **base,
        "cells": [c.name for c in chosen],
        "replicates_by_cell": {
            c.name: CURVE_REPLICATES if c.multiple is not None else null_replicates for c in chosen
        },
        "task_geometries": [FOLLOWUP_GEOMETRY],
        "followup": {
            "base_plan_sha256": base_sha256,
            "multiples": list(FOLLOWUP_MULTIPLES),
            "rates": list(NULL_MISSING_RATES),
            "target_b": TARGET_B,
        },
    }


#: The geometries the re-sized cells run on: the gating one, and the unthinned one reported.
RESIZE_GEOMETRIES: Final[tuple[str, ...]] = ("main_thinned", "main_upper")


def build_resize_plan(base: Mapping[str, Any], base_sha256: str) -> dict[str, Any]:
    """Return the re-run of the cells amendment 2026-11-22 (first entry) re-sized.

    §6.9.1's three family cells and §6.9.3's category cell, sized on the headline statistic and
    run at the base plan's power count, on :data:`RESIZE_GEOMETRIES`. The base plan's geometries
    are kept whole, so each cell draws its 2026-11-20 replicates' numbers at its new magnitude.
    """
    return {
        **base,
        "cells": [c.name for c in CURVE_BASES],
        "sizing": "headline",
        "task_geometries": list(RESIZE_GEOMETRIES),
        "resize": {"base_plan_sha256": base_sha256, "amendment": "2026-11-22, first entry"},
    }


def crossing(points: Sequence[tuple[float, float]], target: float = CURVE_TARGET) -> float | None:
    """Return where a curve reaches ``target``, by §6.8.7's rule for ρ*.

    The first interval whose upper point reaches it, interpolated linearly in log₁₀ of the
    scale; the grid's floor if the first point already does; ``None`` if no point does.
    """
    pts = sorted(points)
    if not pts:
        return None
    if pts[0][1] >= target:
        return pts[0][0]
    for (x0, y0), (x1, y1) in itertools.pairwise(pts):
        if y1 >= target:
            lx0, lx1 = math.log10(x0), math.log10(x1)
            return float(10.0 ** (lx0 + (target - y0) / (y1 - y0) * (lx1 - lx0)))
    return None


def _rate(count: int, n: int) -> dict[str, Any]:
    if n == 0:
        return {"count": 0, "n": 0, "rate": None, "wilson": None}
    return {"count": count, "n": n, "rate": count / n, "wilson": list(wilson_ci(count, n))}


def compose_followup(records: Mapping[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Return the follow-up's curves and the missing-data nulls' level and joint rate."""
    from scipy.stats import binom

    g = FOLLOWUP_GEOMETRY
    curves: dict[str, Any] = {}
    for base in CURVE_BASES:
        test = "device_family" if base.kind == "family" else "event_category"
        points: list[dict[str, Any]] = []
        for k in FOLLOWUP_MULTIPLES:
            name = Cell(base.kind, base.stratum, multiple=k).name
            rows = [r for r in records.get(f"{g}|{name}", []) if "skipped" not in r]
            if not rows:
                continue
            n = len(rows)
            stats = [r[f"{test}_mmd2"][base.stratum] for r in rows]
            own = [r["target"]["p"] for r in rows if r["target"]["p"] is not None]
            pairs = [
                (abs(q[2]), (q[3][1] - q[3][0]) / 2.0)
                for r in rows
                for q in r[f"{test}_pairs"]
                if base.stratum in (q[0], q[1]) and q[3] is not None
            ]
            points.append(
                {
                    "multiple": k,
                    "n": n,
                    "power": _rate(sum(r[test]["matched"] == "consistent" for r in rows), n),
                    "readings": {
                        reading: sum(r[test][reading] == "consistent" for r in rows) / n
                        for reading in rows[0][test]
                    },
                    "median_statistic_over_threshold": float(
                        statistics.median(s for s in stats if s is not None) / RUN["threshold"]
                    ),
                    "own_test_a_power": _rate(sum(p < OWN_TEST_A_ALPHA for p in own), len(own)),
                    "median_abs_delta_over_threshold": float(
                        statistics.median(d for d, _ in pairs) / RUN["threshold"]
                    ),
                    "median_half_width_over_threshold": float(
                        statistics.median(h for _, h in pairs) / RUN["threshold"]
                    ),
                }
            )
        power = [(p["multiple"], p["power"]["rate"]) for p in points]
        own_power = [
            (p["multiple"], p["own_test_a_power"]["rate"])
            for p in points
            if p["own_test_a_power"]["rate"] is not None
        ]
        curves[base.name] = {
            "points": points,
            "k80": crossing(power),
            "own_test_a_k80": crossing(own_power),
            "monotone": all(b[1] >= a[1] - MONOTONE_SLACK for a, b in itertools.pairwise(power)),
        }
    nulls: dict[str, Any] = {}
    for kind in NULL_MISSING_KINDS:
        for rate in NULL_MISSING_RATES:
            name = Cell(kind, rate=rate).name
            rows = [r for r in records.get(f"{g}|{name}", []) if "skipped" not in r]
            if not rows:
                continue
            n = len(rows)
            k = sum(r["timing_archive"] == "consistent" for r in rows)
            upper = float(binom.sf(k - 1, n, ta.DEFAULT_ALPHA))
            named = sum(r["attribution"]["mechanism"] is not None for r in rows)
            nulls[name] = {
                "n": n,
                "timing_archive": _rate(k, n),
                "upper_tail": upper,
                "level_held": upper >= LEVEL_TAIL,
                "joint_false_positive": _rate(named, n),
                "joint_fp_held": named / n <= JOINT_FP_TARGET,
                "mechanisms": {
                    str(m): sum(r["attribution"]["mechanism"] == m for r in rows)
                    for m in sorted({str(r["attribution"]["mechanism"]) for r in rows})
                    if m != "None"
                },
                "consistent": {
                    "device_family": sum(
                        r["device_family"]["matched"] == "consistent" for r in rows
                    )
                    / n,
                    "event_category": sum(
                        r["event_category"]["matched"] == "consistent" for r in rows
                    )
                    / n,
                    "population_density": sum(r["population_density"] == "consistent" for r in rows)
                    / n,
                },
                "events_dropped": sum(r["events_dropped"] for r in rows),
                "baselines_dropped": sum(r["baselines_dropped"] for r in rows),
            }
    return {"curves": curves, "null_missing": nulls}


def crn_check(
    records: Mapping[str, list[dict[str, Any]]], base: Mapping[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Compare each curve's ×1 replicates with the base run's, on every key both carry but time.

    The follow-up draws its base cells' numbers, so its ×1 point must reproduce the base run's
    records exactly; the follow-up's added keys (the pairs, the stratum's own Test A, the
    baselines dropped) are not in the base records and are not compared.
    """
    g = FOLLOWUP_GEOMETRY
    out: dict[str, Any] = {}
    for b in CURVE_BASES:
        new = {
            r["replicate"]: r for r in records.get(f"{g}|{Cell(b.kind, b.stratum, 1.0).name}", [])
        }
        old = {r["replicate"]: r for r in base.get(f"{g}|{b.name}", [])}
        shared = sorted(set(new) & set(old))
        differ = [
            rep
            for rep in shared
            if any(
                new[rep][key] != old[rep][key]
                for key in set(new[rep]) & set(old[rep])
                if key != "cpu_seconds"
            )
        ]
        out[b.name] = {
            "compared": len(shared),
            "differ": differ,
            "held": bool(shared) and not differ,
        }
    return out


def _cpu_seconds() -> float:
    """Return the processor time of this process and of its finished workers."""
    own = resource.getrusage(resource.RUSAGE_SELF)
    workers = resource.getrusage(resource.RUSAGE_CHILDREN)
    return own.ru_utime + own.ru_stime + workers.ru_utime + workers.ru_stime


def main() -> None:
    """Dispatch the subcommands."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--raster", type=Path, required=True)
    p.add_argument("--network-size", default="", help='JSON {"year": eggs}; empty keeps every egg')
    p.add_argument("--null-replicates", type=int, default=2_000)
    p.add_argument("--power-replicates", type=int, default=500)
    p.add_argument("--block", type=int, default=10)
    p.add_argument(
        "--seed",
        type=int,
        default=SEED,
        help="the plan's seed: the design runs' own by default; §9.4's lock run names RNG_SEED's",
    )
    p.add_argument("--out", type=Path, required=True)
    n = sub.add_parser("count")
    n.add_argument("--plan", type=Path, required=True)
    s = sub.add_parser("size")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--geometry", required=True)
    s.add_argument("--cell", required=True)
    s.add_argument("--replicates", type=int, default=SIZING_REPLICATES)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--sized", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compose")
    c.add_argument("--plan", type=Path, required=True)
    c.add_argument("--sized", type=Path, required=True)
    c.add_argument("--records", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--base-records", type=Path, help="the base run's records, for the x1 check")
    f = sub.add_parser("followup")
    f.add_argument("--plan", type=Path, required=True)
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--part", choices=("all", "curve", "nulls"), default="all")
    f.add_argument("--null-replicates", type=int, default=NULL_MISSING_REPLICATES)
    f.add_argument("--null-kinds", nargs="+", default=list(NULL_MISSING_KINDS))
    rz = sub.add_parser("resize")
    rz.add_argument("--plan", type=Path, required=True)
    rz.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        args.out.write_text(json.dumps(build_plan(args)) + "\n", encoding="utf-8")
        return
    raw = args.plan.read_bytes()
    plan = json.loads(raw.decode("utf-8"))
    configure(plan)
    if args.command == "followup":
        out = build_followup_plan(
            plan,
            hashlib.sha256(raw).hexdigest(),
            part=args.part,
            null_replicates=args.null_replicates,
            null_kinds=args.null_kinds,
        )
        args.out.write_text(json.dumps(out) + "\n", encoding="utf-8")
        return
    if args.command == "resize":
        out = build_resize_plan(plan, hashlib.sha256(raw).hexdigest())
        args.out.write_text(json.dumps(out) + "\n", encoding="utf-8")
        return
    if args.command == "count":
        print(len(tasks(plan)))
        return
    if args.command == "size":
        names = [g["name"] for g in plan["geometries"]]
        slot = names.index(args.geometry)
        geometry = geometry_from_json(plan["geometries"][slot])
        cell = Cell.parse(args.cell)
        start = _cpu_seconds()
        result = size_cell(geometry, slot, cell, args.replicates, args.workers, sizing_rule(plan))
        result |= {
            "sizing": sizing_rule(plan),
            "geometry": args.geometry,
            "cell": args.cell,
            "replicates": args.replicates,
            "cpu_seconds": _cpu_seconds() - start,
            "finished": datetime.now(UTC).isoformat(),
        }
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{args.geometry}__{args.cell.replace(':', '-')}.json").write_text(
            json.dumps(result, indent=1) + "\n", encoding="utf-8"
        )
        return
    magnitudes = {}
    for f in sorted(args.sized.glob("*.json")):
        row = json.loads(f.read_text(encoding="utf-8"))
        magnitudes[f"{row['geometry']}|{row['cell']}"] = row
    if args.command == "task":
        task = tasks(plan)[args.index]
        name = f"{task['geometry']}__{task['cell'].replace(':', '-')}__{task['first']:05d}.json"
        target = args.out / name
        if target.exists():
            return  # a pack run again skips what it has recorded
        rows = run_block(plan, magnitudes, task)
        args.out.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        partial.write_text(json.dumps(rows) + "\n", encoding="utf-8")
        partial.rename(target)
        return
    records = read_records(args.records)
    composed: dict[str, Any] = compose(plan, magnitudes, records)
    if "followup" in plan:
        composed["followup"] = compose_followup(records)
        if args.base_records is not None:
            composed["followup"]["crn"] = crn_check(records, read_records(args.base_records))
    args.out.write_text(json.dumps(composed, indent=1) + "\n", encoding="utf-8")


def read_records(directory: Path) -> dict[str, list[dict[str, Any]]]:
    """Return a records directory's rows by ``geometry|cell``, as the task files name them."""
    records: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(directory.glob("*.json")):
        g, c, _ = f.stem.split("__")
        records.setdefault(f"{g}|{c.replace('-', ':', 1)}", []).extend(
            json.loads(f.read_text(encoding="utf-8"))
        )
    return records


if __name__ == "__main__":
    main()
