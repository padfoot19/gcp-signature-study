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
target statistic equals :data:`THRESHOLD`: the family's own Test A MMD² for ``family``, the
category's for ``category``, the network's for the rest, all at c = :data:`C_PHI`. The replicates
are the same at every m (common random numbers), so the median moves smoothly with m. A cell
whose stratum cannot reach the minimum of contributing events in the geometry is not sized:
the test is underpowered there by construction, and that is recorded.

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

Usage::

    plan     --registry R --snapshot S --raster G --network-size Y --out plan.json
    size     --plan plan.json --geometry g --cell c --out sized/      (one sizing search)
    task     --plan plan.json --sized sized/ --task k --out records/   (one block of replicates)
    compose  --plan plan.json --sized sized/ --records records/ --out battery.json

References
----------
- ``docs/pre_registration.md`` §9.4, §6.9.1-§6.9.4, §7.7, §9.2 (the threshold), §10.
- ``docs/amendments.md`` 2026-11-20, second to fourth entries (rule 4, the egg-host file and
  §6.9.2's unit, HC3).
- ``docs/alternatives_diagnostics.md`` 2026-11-21 (the record of the run) and
  ``docs/simulation_assumptions_register.md`` R28.
"""

from __future__ import annotations

import argparse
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
from gcpsig.alternatives.attribution import BatteryVerdicts, Coordinate, attribute
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.stratified import StratumContrast, run_stratified_test, stratum_mmd2
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import _resolve_rng
from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    NoCompleteSubpathError,
    stack_window_features,
    window_feature,
)
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window
from gcpsig.supervised.outcome import BaseOutcome

F64 = npt.NDArray[np.float64]

SEED: Final[int] = 2026112030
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
SIZING_REPLICATES: Final[int] = 100
#: The first sizing replicate's number: above every power replicate's.
SIZING_BASE: Final[int] = 1_000_000
#: The search stops within this relative distance of the threshold, or after the steps.
SIZING_TOLERANCE: Final[float] = 0.03
SIZING_STEPS: Final[int] = 14
N_BOOT: Final[int] = 5_000
B_TIMING: Final[int] = 10_000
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
    """One injection: its kind and the stratum it targets, if any."""

    kind: str
    stratum: str | None = None

    @property
    def name(self) -> str:
        """The cell's name, as ``kind`` or ``kind:stratum``."""
        return self.kind if self.stratum is None else f"{self.kind}:{self.stratum}"

    @staticmethod
    def parse(name: str) -> Cell:
        """Read a cell's name back."""
        kind, _, stratum = name.partition(":")
        return Cell(kind, stratum or None)


CELL_KINDS: Final[tuple[str, ...]] = (
    "null",
    "family",
    "population",
    "category",
    "missing_cell",
    "missing_outage",
)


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


def cell_slot(cell: Cell) -> int:
    """Return the cell's place in :func:`cells`, the seed's cell coordinate."""
    return [c.name for c in cells()].index(cell.name)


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
    return np.random.SeedSequence([SEED, *parts])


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
    silent = rng.random((n,)) < (rate if cell.kind == "missing_outage" else 0.0)
    knock = rng.random(window.trial_sums.shape) < (rate if cell.kind == "missing_cell" else 0.0)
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


def simulate(
    geometry: Geometry,
    geometry_slot: int,
    cell: Cell,
    magnitude: float,
    replicate: int,
    *,
    views: frozenset[str] = frozenset({"network", "families", "squares", "artefacts"}),
    t_seconds: int = T_SECONDS,
) -> ReplicateData:
    """Draw one replicate and keep what ``views`` names, one event at a time."""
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
                if cell.kind.startswith("missing"):
                    window = mask_window(window, cell, magnitude, mask)
            else:
                sums = event_trials(spec, Cell("null"), 0.0, x100, draw, t_seconds)
                window = make_window(spec, sums, t_seconds)
            windows.append(window)
        event, baselines = windows[0], windows[1:]
        if cell.kind.startswith("missing") and not has_subpath(event):
            # Admission leaves out an event whose window has no complete sub-path, before any
            # test reads it (gcpsig.eventset.admission); an arm can make one so.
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


def target_statistic(data: ReplicateData, geometry: Geometry, cell: Cell) -> float | None:
    """Return the statistic a cell is sized on: its stratum's Test A MMD² at c = 0.5."""
    if cell.kind == "family":
        stratum = next(s for s in family_strata(data) if s.name == cell.stratum)
    elif cell.kind == "category":
        stratum = next(s for s in category_strata(data, geometry) if s.name == cell.stratum)
    else:
        stratum = network_stratum(data)
    if len(stratum.event_ids) < 2 or stratum.baselines.shape[0] < 2:
        return None
    return stratum_mmd2(stratum, depth=DEPTH, c_phi=C_PHI)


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


def evaluate(data: ReplicateData, geometry: Geometry, seed_parts: Sequence[int]) -> dict[str, Any]:
    """Run the whole primary battery and §7.7's rules on a replicate, and return its record."""
    boot_seed = int(_seed(*seed_parts, 1).generate_state(1)[0])
    record: dict[str, Any] = {
        "network_mmd2": stratum_mmd2(network_stratum(data), depth=DEPTH, c_phi=C_PHI),
        "events_dropped": len(data.dropped),
    }
    for name, strata in (
        ("device_family", family_strata(data)),
        ("event_category", category_strata(data, geometry)),
    ):
        readings = {}
        for baselines, corrected in READINGS:
            result = run_stratified_test(
                strata,
                data.event_ids,
                control_id=df.CONTROL_ID if name == "device_family" else ec.CONTROL_ID,
                depth=DEPTH,
                c_phi=C_PHI,
                seed=boot_seed,
                n_boot=N_BOOT,
                baselines=baselines,  # type: ignore[arg-type]
                tie_corrected=corrected,
            )
            readings[f"{baselines}{'_corrected' if corrected else ''}"] = result.verdict
            if (baselines, corrected) == READINGS[0]:
                record[f"{name}_mmd2"] = dict(result.mmd2)
                record[f"{name}_events"] = dict(result.contributing_events)
        record[name] = readings
    effects, unsited = pd_.site_effects_from_squares(data.squares, geometry.site_of())
    population = pd_.run_population_density_test(effects, geometry.log_population)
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
    threshold: float = THRESHOLD,
    tolerance: float = SIZING_TOLERANCE,
    steps: int = SIZING_STEPS,
) -> dict[str, Any]:
    """Search the magnitude whose median target statistic is the threshold.

    ``median_at`` returns the median at a magnitude, or ``None`` where the stratum cannot be read.
    The search doubles from the kind's first guess until the median passes the threshold, then
    bisects on the logarithm of the magnitude. It reports the path it took, and
    ``"unreachable"`` where even the upper bound's median stays under the threshold.
    """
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
    geometry: Geometry, slot: int, cell: Cell, magnitude: float, r: int
) -> float | None:
    """Return sizing replicate ``r``'s target statistic.

    Sizing replicates are drawn at replicate numbers from :data:`SIZING_BASE`, which no power task
    reaches, so the two never share a draw. (They were numbered -1, -2, … until a test found that
    ``SeedSequence`` refuses a negative entropy.)
    """
    views = frozenset({"families"} if cell.kind == "family" else {"network"})
    data = simulate(geometry, slot, cell, magnitude, SIZING_BASE + r, views=views)
    return target_statistic(data, geometry, cell)


_WORKER: dict[str, Any] = {}


def _init_worker(geometry: Geometry, slot: int) -> None:
    _WORKER["geometry"], _WORKER["slot"] = geometry, slot


def _worker_value(job: tuple[str, float, int]) -> float | None:
    name, magnitude, r = job
    return sizing_value(_WORKER["geometry"], _WORKER["slot"], Cell.parse(name), magnitude, r)


def sizing_median(
    geometry: Geometry,
    slot: int,
    cell: Cell,
    magnitude: float,
    n: int,
    executor: Executor | None = None,
) -> float | None:
    """Return the median target statistic over the first ``n`` sizing replicates.

    With ``executor``, a pool whose workers :func:`_init_worker` gave this geometry, the
    replicates are drawn in parallel; each is its seed's, so the median is the same either way.
    """
    if executor is None:
        values = [sizing_value(geometry, slot, cell, magnitude, r) for r in range(n)]
    else:
        values = list(executor.map(_worker_value, [(cell.name, magnitude, r) for r in range(n)]))
    if any(v is None for v in values):
        return None
    return float(statistics.median(v for v in values if v is not None))


def size_cell(geometry: Geometry, slot: int, cell: Cell, n: int, workers: int) -> dict[str, Any]:
    """Run one cell's sizing search, its replicates over ``workers`` processes.

    The pool is made once and its workers never recycled (``max_tasks_per_child`` hangs on
    Python 3.11 after workers × N tasks).
    """
    if workers <= 1:
        return size(lambda m: sizing_median(geometry, slot, cell, m, n), cell.kind)
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=context, initializer=_init_worker, initargs=(geometry, slot)
    ) as pool:
        return size(lambda m: sizing_median(geometry, slot, cell, m, n, pool), cell.kind)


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
    """Read the registry, the egg-host periods and the raster into the geometries."""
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
            rosters = thin_rosters(rosters, {e: t.year for e, t in starts.items()}, sizes, SEED + 7)
        categories = assign_categories(sorted(starts), SEED + 11)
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
        "seed": SEED,
        "replicates": {"null": args.null_replicates, "power": args.power_replicates},
        "block": args.block,
        "threshold": THRESHOLD,
        "c_phi": C_PHI,
        "network_size": sizes,
        "snapshot_sha256": mapping.snapshot_sha256,
        "geometries": [geometry_to_json(Geometry(n, ev, log_population)) for n, ev in geometries],
        "cells": [c.name for c in cells()],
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
    if max(replicates.values()) >= SIZING_BASE:
        raise ValueError(f"a cell's replicates reach {SIZING_BASE}, the sizing draws' numbers")
    out = []
    for g in plan["geometries"]:
        for c in plan["cells"]:
            n = replicates["null"] if c == "null" else replicates["power"]
            for first in range(0, n, block):
                out.append(
                    {
                        "geometry": g["name"],
                        "cell": c,
                        "first": first,
                        "last": min(first + block, n),
                    }
                )
    return out


def run_block(
    plan: Mapping[str, Any], magnitudes: Mapping[str, Any], task: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Run one block of replicates and return their records."""
    names = [g["name"] for g in plan["geometries"]]
    slot = names.index(task["geometry"])
    geometry = geometry_from_json(plan["geometries"][slot])
    cell = Cell.parse(task["cell"])
    sized = magnitudes.get(
        f"{task['geometry']}|{task['cell']}", {"magnitude": 0.0, "status": "null"}
    )
    if cell.kind != "null" and sized.get("status") not in ("sized", "closest", "unreachable"):
        return [
            {"replicate": r, "skipped": sized.get("status")}
            for r in range(task["first"], task["last"])
        ]
    out = []
    for r in range(task["first"], task["last"]):
        start = time.process_time()
        data = simulate(geometry, slot, cell, float(sized["magnitude"] or 0.0), r)
        record = evaluate(data, geometry, (slot, cell_slot(cell), r))
        record |= {"replicate": r, "cpu_seconds": time.process_time() - start}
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
    args = parser.parse_args()
    if args.command == "plan":
        args.out.write_text(json.dumps(build_plan(args)) + "\n", encoding="utf-8")
        return
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if args.command == "count":
        print(len(tasks(plan)))
        return
    if args.command == "size":
        names = [g["name"] for g in plan["geometries"]]
        slot = names.index(args.geometry)
        geometry = geometry_from_json(plan["geometries"][slot])
        cell = Cell.parse(args.cell)
        start = _cpu_seconds()
        result = size_cell(geometry, slot, cell, args.replicates, args.workers)
        result |= {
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
    records: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(args.records.glob("*.json")):
        g, c, _ = f.stem.split("__")
        records.setdefault(f"{g}|{c.replace('-', ':', 1)}", []).extend(
            json.loads(f.read_text(encoding="utf-8"))
        )
    args.out.write_text(
        json.dumps(compose(plan, magnitudes, records), indent=1) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
