r"""§9.4's battery calibration on the period rule's windows, for a rejection the period rule carries.

Amendment 2026-11-26 (second entry) has §6.9.1–§6.9.4 stratify Test A's carrying reading, and §9.4
measure each test's power and the battery's joint false-positive rate for each reading. The central
window's reading was measured by ``scripts/study1_battery_calibration.py``
(``docs/alternatives_diagnostics.md`` 2026-11-21 to 2026-11-22). This driver measures the period
rule's, with the owner's decisions of 2026-11-26: each injection sized to the sign-keeping half's
floor, 250 replicates a cell, and the joint false-positive rate in amendment 2026-11-26 (third
entry)'s two stages. It reads no archive file: every trial is drawn.

**The geometry.** The central calibration's ``main_thinned`` (its plan of 2026-11-22, the gating
geometry of amendment 2026-11-21, second entry): each event's roster of at most 65 eggs a year with
their families and sites, and its category, split in thirds at random. Of its 468 events, the 465
of the main set's calendar enter, each with the period rule's tiles, ``max(1, ⌊L/900⌋)`` a
registered window, 23,291 in all, and five shadow schedules of the same tiles on the same roster.
Every tile of every schedule carries the event's start, so the geometry's family and site
lookups read it, as the central calibration's baselines carry their event's.

**A replicate.** Every tile is drawn from the binomial null unless the cell injects it, through
the central calibration's own draws (``event_trials``, ``make_window``, ``mask_window``), so the
injections are its: generator (iii) on one family's eggs, or on each egg by its log-population;
generator (ii) in one category's events; §6.9.4's two missingness arms. A cell injects its
events' tiles only. The battery runs through production's period readings
(``gcpsig.alternatives.period_battery``): §6.9.1 and §6.9.3 by the paired bootstrap over blocks,
§6.9.2 by §6.9.2's own regression, §6.9.4 under the block null at B = 10,000; then §7.7's rules
on the four verdicts for a base Outcome 1. The stratified tests read the sign-keeping half, the
half the sign-free injections carry and the half they are sized on.

**Shared shadows.** The five shadow schedules are pure null in every power cell and in the plain
null, so one replicate draws them once and every such cell reads them beside its own event tiles.
The cells of a replicate are therefore paired, as stage 1 of the period rule's measurement
paired its families' cells; each cell's rates are what shadows of its own would give. The six
missing-data nulls mask events and shadows alike (§9.4), so each draws every tile, its trials the
shared shadows' and its masks its own.

**Sizing** (§9.4, amendment 2026-11-22, first entry, read on the period rule: the owner's decision
of 2026-11-26). Each power cell's magnitude is the one at which the median, over
:data:`SIZING_REPLICATES` replicates, of the all-egg sign-keeping statistic equals the half's floor
:data:`KEEP_FLOOR`. Each sizing replicate evaluates every cell at the :data:`GRID_POINTS` points
of its range (:data:`GRID_RANGE`, log-spaced) on one draw of its tiles, the event draws the same
at every magnitude, and the magnitude is read off the medians by log-log interpolation between the
bracketing points. A cell whose median stays below the floor at the top of its range is
unreachable, and its power is measured there (§9.4).

**The lines, fixed here before any replicate.**

1. *Power.* At its sized magnitude each power cell's own test reads ``consistent`` in at least
   :data:`POWER_TARGET` of its replicates: §6.9.1 on each family's cell, §6.9.2 on the population
   cell, §6.9.3 on the category cell, §6.9.4 on each missingness arm.
2. *The joint false-positive rate* (amendment 2026-11-26, third entry). On each of the seven nulls,
   the share of replicates in which §7.7's rules name a mechanism. A null with
   :data:`STAGE_ONE_PASS` or fewer of 250 is within target at 250; any other runs to 2,000, and the
   joint rate is the largest of the seven at their counts, against :data:`JOINT_FP_TARGET`.

Reported, with no line: every test's rate in every cell; §6.9.4's rejection rate on the six
missing-data nulls; the underpowered rates; each cell's median sign-keeping statistic beside the
floor, the sizing's own check; the sizing medians at every grid point.

**Model choices, stated.** The central calibration's (its docstring's 1 to 4), and: a tile carries
its event's start; the sign-keeping half is the half read; the provisional floor at c = 0.5 and
N = 30 stands for the period reading's threshold; a position whose event tile an arm leaves with no
complete sub-path leaves its block, as §5.3's rule would.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    plan     --central-plan plan_resize.json --calendar calendar.json --out plan.json
    count    --plan plan.json --part size|main
    task     --plan plan.json --part size --index k --out sizing/
    size     --plan plan.json --records sizing/ --out sized.json
    task     --plan plan.json --part main --sized sized.json --index k --out records/
    compose  --plan plan.json --sized sized.json --records records/ --out battery.json

References
----------
- ``docs/pre_registration.md`` §6.9, §6.9.1–§6.9.4, §7.7, §9.4.
- ``docs/amendments.md`` 2026-11-26, second and third entries; 2026-11-22, first and second.
- ``scripts/study1_battery_calibration.py``, the central reading's calibration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_period_rule as period_driver

import gcpsig.alternatives.event_category as ec
import gcpsig.alternatives.population_density as pd_
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.attribution import BatteryVerdicts, Coordinate, attribute
from gcpsig.alternatives.device_family import FAMILIES, MIN_FAMILY_EGGS
from gcpsig.controls.phase4_control_run import load_main_set_calendar, run_provenance, start_state
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.outcome import BaseOutcome

F64 = npt.NDArray[np.float64]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112650
GEOMETRY: Final[str] = "main_thinned"
C_PHI: Final[float] = 0.5
TAU: Final[int] = 3
DEPTH: Final[int] = 5
#: The sign-keeping half's provisional floor (``docs/phase3_diagnostics.md`` 2026-11-23, third
#: entry), the period reading's §9.2 threshold; and the half read.
KEEP_FLOOR: Final[float] = 4.528e-6
HALF: Final[pr.Half] = "keep"
N_BOOT: Final[int] = 5_000
B_TIMING: Final[int] = 10_000
SIZING_REPLICATES: Final[int] = 100
SIZING_BASE: Final[int] = 1_000_000
GRID_POINTS: Final[int] = 12
#: Each kind's sizing range, log-spaced: the central calibration's upper bounds.
GRID_RANGE: Final[Mapping[str, tuple[float, float]]] = {
    "family": (1e-3, 4.0),
    "population": (2e-4, 1.0),
    "category": (1e-6, 0.5),
    "missing_cell": (1e-3, 0.95),
    "missing_outage": (5e-3, 0.95),
}
POWER_REPLICATES: Final[int] = 250
NULL_STAGES: Final[tuple[int, int]] = (250, 2_000)
NULL_RATES: Final[tuple[float, ...]] = (0.01, 0.05, 0.20)
POWER_TARGET: Final[float] = 0.80
JOINT_FP_TARGET: Final[float] = 0.10
STAGE_BOUND: Final[float] = 0.99
SHADOW_SLOT: Final[int] = 99
SIZING_SLOT: Final[int] = 98

POWER_CELLS: Final[tuple[cal.Cell, ...]] = tuple(c for c in cal.cells() if c.kind != "null")
NULL_CELLS: Final[tuple[cal.Cell, ...]] = (
    cal.Cell("null"),
    *(cal.Cell(kind, rate=r) for kind in cal.NULL_MISSING_KINDS for r in NULL_RATES),
)
ALL_CELLS: Final[tuple[cal.Cell, ...]] = (*POWER_CELLS, *NULL_CELLS)
#: Every cell a design may name, in seed-slot order: the design runs' cells, then §9.4's extra
#: category cells (amendment 2026-12-04), so no design-run cell's seed moves.
SLOTTED_CELLS: Final[tuple[cal.Cell, ...]] = (*ALL_CELLS, *cal.EXTRA_CATEGORY_CELLS)
#: The cells a step runs, set from its design (:func:`configure`); the design runs' by default.
CELLS: dict[str, tuple[cal.Cell, ...]] = {"power": POWER_CELLS, "null": NULL_CELLS}


def cells_of(names: Sequence[str]) -> dict[str, tuple[cal.Cell, ...]]:
    """Return a design's cell names as its power and null cells.

    Raises
    ------
    ValueError
        If a name is no cell a design may run.
    """
    known = {c.name: c for c in SLOTTED_CELLS}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError(f"no such cells: {unknown}")
    chosen = [known[n] for n in names]
    return {
        "power": tuple(c for c in chosen if c not in NULL_CELLS),
        "null": tuple(c for c in chosen if c in NULL_CELLS),
    }


#: Each power cell's own test, which its line reads.
OWN_TEST: Final[Mapping[str, str]] = {
    "family": "device_family",
    "population": "population_density",
    "category": "event_category",
    "missing_cell": "timing_archive",
    "missing_outage": "timing_archive",
}


def stage_one_pass(n: int = NULL_STAGES[0], target: float = JOINT_FP_TARGET) -> int:
    """Return the largest count of n whose exact one-sided 99% upper bound lies below the target."""
    return max(k for k in range(n + 1) if upper_bound(k, n) < target)


def upper_bound(k: int, n: int, confidence: float = STAGE_BOUND) -> float:
    """Return the exact (Clopper–Pearson) one-sided upper bound on a rate of k in n."""
    return 1.0 if k >= n else float(beta.ppf(confidence, k + 1, n - k))


STAGE_ONE_PASS: Final[int] = 14


def slot(cell: cal.Cell) -> int:
    """Return a cell's seed coordinate: its place in :data:`SLOTTED_CELLS`."""
    return [c.name for c in SLOTTED_CELLS].index(cell.name)


#: The values a step reads, set from the design it runs under when it starts (:func:`configure`):
#: the calibration's c, the sign-keeping half's floor the cells are sized to, and the seed every
#: draw is spread from. A design run's design holds the constants above, so it runs as it ran;
#: §9.4's lock-in design (``scripts/study1_battery_lockin.py``) holds the locked values and
#: ``RNG_SEED``.
RUN: dict[str, float] = {"c_phi": C_PHI, "keep_floor": KEEP_FLOOR, "seed": SEED}


def configure(design: Mapping[str, Any]) -> None:
    """Set :data:`RUN` from ``design``'s ``c_phi``, ``keep_floor`` and ``seed``."""
    RUN["c_phi"] = float(design["c_phi"])
    RUN["keep_floor"] = float(design["keep_floor"])
    RUN["seed"] = int(design["seed"])
    CELLS.update(cells_of(design["cells"]))


def _seed(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([int(RUN["seed"]), *parts])


# --- the geometry ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PeriodGeometry:
    """The central geometry's events in the period rule, each with its tiles."""

    geometry: cal.Geometry
    tiles: tuple[int, ...]

    @property
    def events(self) -> tuple[cal.EventSpec, ...]:
        """The events, in the calendar's order of event numbers."""
        return self.geometry.events


def period_geometry(central: Mapping[str, Any], tiles_of: Mapping[int, int]) -> PeriodGeometry:
    """Return the central plan's gating geometry restricted to the calendar's events.

    Raises
    ------
    ValueError
        If the plan has no :data:`GEOMETRY`, or a calendar event is not in it.
    """
    raw = next((g for g in central["geometries"] if g["name"] == GEOMETRY), None)
    if raw is None:
        raise ValueError(f"the central plan has no geometry {GEOMETRY!r}")
    geometry = cal.geometry_from_json(raw)
    by_id = {e.event_id: e for e in geometry.events}
    missing = sorted(set(tiles_of) - set(by_id))
    if missing:
        raise ValueError(f"calendar events {missing[:5]} are not in the central geometry")
    events = tuple(by_id[e] for e in sorted(tiles_of))
    return PeriodGeometry(
        geometry=cal.Geometry(GEOMETRY, events, geometry.log_population),
        tiles=tuple(int(tiles_of[e.event_id]) for e in events),
    )


# --- tiles -------------------------------------------------------------------------------------


def tile_window(
    spec: cal.EventSpec,
    cell: cal.Cell,
    magnitude: float,
    x100: Sequence[float],
    seq: np.random.SeedSequence,
    *,
    mask: np.random.SeedSequence | None = None,
) -> Window:
    """Draw one tile: the central calibration's trials under the cell, masked by its arm.

    ``magnitude`` is the injection's, or a missing-data null's rate. The mask's draws are
    ``mask``'s, by default the tile's own second stream.
    """
    sums = cal.event_trials(spec, cell, magnitude, x100, cal._child(seq, 0))
    window = cal.make_window(spec, sums)
    if cell.kind in cal.ARM:
        window = cal.mask_window(
            window, cell, magnitude, cal._child(seq, 1) if mask is None else mask
        )
    return window


def _x100(geometry: PeriodGeometry, spec: cal.EventSpec) -> list[float]:
    x_map = geometry.geometry.log_population.get(100.0, {})
    return [x_map.get(u, 0.0) if u is not None else 0.0 for u in spec.units]


def _reader(
    geometry: PeriodGeometry, *, battery: bool, min_eggs: int = MIN_FAMILY_EGGS
) -> Callable[[Window], pb.TileReading]:
    family_of = geometry.geometry.family_of()
    families = FAMILIES if battery else ()

    def read(window: Window) -> pb.TileReading:
        return pb.read_tile(
            window,
            family_of,
            tau=TAU,
            depth=DEPTH,
            families=families,
            battery=battery,
            min_eggs=min_eggs,
        )

    return read


def magnitude_of(cell: cal.Cell, magnitudes: Mapping[str, float]) -> float:
    """Return a cell's magnitude: its sized one, a null's 0, or a missing-data null's rate."""
    if cell.rate is not None:
        return float(cell.rate)
    if cell.kind == "null":
        return 0.0
    return float(magnitudes[cell.name])


# --- one replicate -----------------------------------------------------------------------------


def evaluate(
    acc: pb.PeriodAccumulator,
    geometry: PeriodGeometry,
    seed_parts: Sequence[int],
    *,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run the period battery and §7.7's rules on one cell's accumulated replicate.

    ``minimums`` are §9.4's, the provisional ones unless a ladder step raises them
    (registered.yaml's names; ``eggs_per_family_per_event`` reaches the tiles' reading,
    :func:`_reader`). ``levels`` records each primary test's verdict at each of the central
    driver's :data:`study1_battery_calibration.LEVELS`, α and §7.7's α/4 (amendment 2026-11-30,
    second entry).
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    boot_seed = int(_seed(*seed_parts, 1).generate_state(1)[0])
    timing_seed = int(_seed(*seed_parts, 2).generate_state(1)[0])
    network = acc.network(RUN["c_phi"])
    n = len(acc.event_ids)
    keep = pb.period_stratum_statistic(
        pb.PeriodStratum("network", tuple(range(n)), network), HALF, depth=DEPTH
    )
    families, _ = acc.family_strata(RUN["c_phi"])
    coding = {e.event_id: e.category for e in geometry.events}
    categories = pb.category_period_strata(acc.event_ids, network, coding, ec.CATEGORIES)
    effects, unsited = acc.site_effects()

    def stratified(strata: Any, control: str, minimum: str, alpha: float) -> Any:
        return pb.run_period_stratified_test(
            strata,
            n,
            control_id=control,
            half=HALF,
            c_phi=RUN["c_phi"],
            seed=boot_seed,
            n_boot=N_BOOT,
            min_events=mins[minimum],
            alpha=alpha,
        )

    def population_at(alpha: float) -> Any:
        return pd_.run_population_density_test(
            effects,
            geometry.geometry.log_population,
            min_events=mins["events_per_egg"],
            min_eggs=mins["contributing_eggs"],
            alpha=alpha,
        )

    alpha, fallback = cal.LEVELS
    device = stratified(families, "§6.9.1", "events_per_family", alpha)
    category = stratified(categories, "§6.9.3", "events_per_category", alpha)
    population = population_at(alpha)
    timing = pb.run_period_timing_test(
        acc.timing_vectors(), n_permutations=B_TIMING, seed=timing_seed
    )
    timing_verdict = "consistent" if timing.rejected else "not_supported"
    verdicts = BatteryVerdicts(
        cal._coordinate(device.verdict),
        cal._coordinate(population.verdict),
        cal._coordinate(category.verdict),
        Coordinate.CONSISTENT if timing.rejected else Coordinate.NOT_SUPPORTED,
    )
    attribution = attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
    levels = {
        str(alpha): {
            "device_family": device.verdict,
            "population_density": population.verdict,
            "event_category": category.verdict,
            "timing_archive": timing_verdict,
        },
        str(fallback): {
            "device_family": stratified(families, "§6.9.1", "events_per_family", fallback).verdict,
            "population_density": population_at(fallback).verdict,
            "event_category": stratified(
                categories, "§6.9.3", "events_per_category", fallback
            ).verdict,
            "timing_archive": "consistent" if timing.joint_p < fallback else "not_supported",
        },
    }
    return {
        "minimums": mins,
        "levels": levels,
        "blocks": n,
        "events_left": len(acc.left),
        "network_keep": keep,
        "device_family": device.verdict,
        "device_family_events": dict(device.contributing_events),
        "event_category": category.verdict,
        "population_density": population.verdict,
        "population_units": len(population.contributing_eggs),
        "population_unsited": sum(unsited.values()),
        "timing_archive": timing_verdict,
        "timing_p": timing.joint_p,
        "attribution": {
            "rule": attribution.rule,
            "outcome": attribution.outcome,
            "mechanism": attribution.mechanism,
        },
    }


def run_shared(
    geometry: PeriodGeometry,
    magnitudes: Mapping[str, float],
    replicate: int,
    *,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run one replicate of the power cells and the plain null, on one draw of shadows.

    ``minimums`` are a ladder step's (amendment 2026-11-30, second entry), the provisional ones
    unless given.
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    read = _reader(geometry, battery=True, min_eggs=mins["eggs_per_family_per_event"])
    site_of = geometry.geometry.site_of()
    cells = (*CELLS["power"], cal.Cell("null"))
    accs = {c.name: pb.PeriodAccumulator(site_of=site_of) for c in cells}
    null = cal.Cell("null")
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = _x100(geometry, spec)
        shadows = [
            [
                read(tile_window(spec, null, 0.0, x100, _seed(SHADOW_SLOT, replicate, k, i, j)))
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        for cell in cells:
            m = magnitude_of(cell, magnitudes)
            events = [
                read(tile_window(spec, cell, m, x100, _seed(slot(cell), replicate, k, i, 0)))
                for i in range(n)
            ]
            accs[cell.name].add_block(spec.event_id, [[events[i], *shadows[i]] for i in range(n)])
    return {
        c.name: evaluate(accs[c.name], geometry, (slot(c), replicate), minimums=mins) for c in cells
    }


def run_missing(
    geometry: PeriodGeometry,
    cell: cal.Cell,
    replicate: int,
    *,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run one replicate of a missing-data null: its arm at its rate on every tile alike.

    The shadows' trials are the shared shadows' draws, and their masks the cell's own.
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    read = _reader(geometry, battery=True, min_eggs=mins["eggs_per_family_per_event"])
    acc = pb.PeriodAccumulator(site_of=geometry.geometry.site_of())
    rate = magnitude_of(cell, {})
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = _x100(geometry, spec)
        positions = []
        for i in range(n):
            event = read(tile_window(spec, cell, rate, x100, _seed(slot(cell), replicate, k, i, 0)))
            shadows = [
                read(
                    tile_window(
                        spec,
                        cell,
                        rate,
                        x100,
                        _seed(SHADOW_SLOT, replicate, k, i, j),
                        mask=_seed(slot(cell), replicate, k, i, j, 1),
                    )
                )
                for j in range(1, 6)
            ]
            positions.append([event, *shadows])
        acc.add_block(spec.event_id, positions)
    return {cell.name: evaluate(acc, geometry, (slot(cell), replicate), minimums=mins)}


def grid(kind: str) -> list[float]:
    """Return a kind's sizing grid: :data:`GRID_POINTS` log-spaced points of its range."""
    lo, hi = GRID_RANGE[kind]
    return [float(v) for v in np.geomspace(lo, hi, GRID_POINTS)]


def run_sizing(geometry: PeriodGeometry, replicate: int) -> dict[str, list[float | None]]:
    """Return each power cell's all-egg sign-keeping statistic at every point of its grid.

    One draw of every tile serves every point (the event draws do not depend on the magnitude)
    and every cell (the shadows are shared).
    """
    read = _reader(geometry, battery=False)
    r = SIZING_BASE + replicate
    null = cal.Cell("null")
    accs = {
        (c.name, g): pb.PeriodAccumulator(families=())
        for c in CELLS["power"]
        for g in range(GRID_POINTS)
    }
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = _x100(geometry, spec)
        shadows = [
            [
                read(tile_window(spec, null, 0.0, x100, _seed(SHADOW_SLOT, r, k, i, j)))
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        for cell in CELLS["power"]:
            for g, m in enumerate(grid(cell.kind)):
                events = [
                    read(tile_window(spec, cell, m, x100, _seed(slot(cell), r, k, i, 0)))
                    for i in range(n)
                ]
                accs[(cell.name, g)].add_block(
                    spec.event_id, [[events[i], *shadows[i]] for i in range(n)]
                )
    out: dict[str, list[float | None]] = {}
    for cell in CELLS["power"]:
        values: list[float | None] = []
        for g in range(GRID_POINTS):
            acc = accs[(cell.name, g)]
            network = acc.network(RUN["c_phi"])
            values.append(
                pb.period_stratum_statistic(
                    pb.PeriodStratum("network", tuple(range(len(acc.event_ids))), network),
                    HALF,
                    depth=DEPTH,
                )
            )
        out[cell.name] = values
    return out


# --- sizing ------------------------------------------------------------------------------------


def size_from_medians(points: Sequence[float], medians: Sequence[float | None]) -> dict[str, Any]:
    """Return the magnitude at which the medians reach the floor, by interpolation.

    Log-log between the bracketing points where both medians are positive, linear otherwise. A
    cell whose medians stay below the floor is unreachable, and its magnitude is the range's top;
    one already at the floor at the bottom takes the bottom.
    """
    floor = RUN["keep_floor"]
    med = [-math.inf if v is None else float(v) for v in medians]
    if med[-1] < floor:
        return {"magnitude": points[-1], "status": "unreachable", "bracket": None}
    if med[0] >= floor:
        return {"magnitude": points[0], "status": "at_or_below_range", "bracket": None}
    i = max(j for j in range(len(med) - 1) if med[j] < floor)
    lo, hi = points[i], points[i + 1]
    a, b = med[i], med[i + 1]
    if a > 0.0 and b > 0.0:
        t = (math.log(floor) - math.log(a)) / (math.log(b) - math.log(a))
        m = math.exp(math.log(lo) + t * (math.log(hi) - math.log(lo)))
    else:
        t = (floor - a) / (b - a)
        m = lo + t * (hi - lo)
    return {"magnitude": m, "status": "sized", "bracket": [lo, hi, a, b]}


def compose_sizing(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return each power cell's sized magnitude from the sizing records' medians."""
    out: dict[str, Any] = {}
    for cell in CELLS["power"]:
        points = grid(cell.kind)
        columns = list(zip(*(r["values"][cell.name] for r in records), strict=True))
        medians = [
            float(statistics.median(v for v in col if v is not None))
            if any(v is not None for v in col)
            else None
            for col in columns
        ]
        out[cell.name] = {**size_from_medians(points, medians), "grid": points, "medians": medians}
    return out


# --- the plan and its tasks --------------------------------------------------------------------


@dataclass(frozen=True)
class Task:
    """One task: a sizing replicate, a replicate of the shared cells, or of one missing null."""

    part: str
    replicate: int
    cell: str | None = None

    @property
    def name(self) -> str:
        """The record's file stem."""
        tail = "" if self.cell is None else "_" + self.cell.replace(":", "-").replace("~", "-")
        return f"{self.part}_r{self.replicate:04d}{tail}"


def tasks(design: Mapping[str, Any], part: str) -> list[Task]:
    """Return a part's task table: sizing, or the shared replicates then each missing null's."""
    if part == "size":
        return [Task("size", r) for r in range(int(design["sizing_replicates"]))]
    if part == "main":
        n_power, n_null = int(design["power_replicates"]), int(design["null_replicates"])
        shared = [Task("shared", r) for r in range(max(n_power, n_null))]
        missing = [
            Task("missing", r, c.name)
            for c in CELLS["null"]
            if c.kind != "null"
            for r in range(n_null)
        ]
        return shared + missing
    raise ValueError(f"a part is 'size' or 'main'; got {part!r}")


def design_record(
    geometry: PeriodGeometry,
    *,
    central_sha256: str,
    calendar_sha256: str | None,
    sizing_replicates: int = SIZING_REPLICATES,
    power_replicates: int = POWER_REPLICATES,
    null_replicates: int = NULL_STAGES[0],
    seed: int = SEED,
    c_phi: float = C_PHI,
    keep_floor: float = KEEP_FLOOR,
    minimums: Mapping[str, int] | None = None,
    cells: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Return what every record is computed under, as JSON reads it.

    ``seed``, ``c_phi`` and ``keep_floor`` are the design run's constants unless §9.4's lock-in
    design names the locked values (``scripts/study1_battery_lockin.py``). ``minimums`` are a
    ladder step's (amendment 2026-11-30, second entry), which every replicate then runs at; a
    design without them runs at the provisional ones and carries no such key.
    """
    record = {
        "seed": seed,
        "geometry": cal.geometry_to_json(geometry.geometry),
        "tiles": list(geometry.tiles),
        "central_plan_sha256": central_sha256,
        "calendar_sha256": calendar_sha256,
        "c_phi": c_phi,
        "tau": TAU,
        "depth": DEPTH,
        "keep_floor": keep_floor,
        "half": HALF,
        "n_boot": N_BOOT,
        "b_timing": B_TIMING,
        "grid_points": GRID_POINTS,
        "grid_range": dict(GRID_RANGE),
        "sizing_replicates": sizing_replicates,
        "power_replicates": power_replicates,
        "null_replicates": null_replicates,
        "null_stages": list(NULL_STAGES),
        "cells": [c.name for c in ALL_CELLS] if cells is None else list(cells),
    }
    if minimums is not None:
        record["minimums"] = dict(minimums)
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(design: Mapping[str, Any]) -> PeriodGeometry:
    """Return a plan's geometry, refusing a plan this code did not write at this seed.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own geometry.
    """
    try:
        geometry = PeriodGeometry(
            cal.geometry_from_json(design["geometry"]), tuple(int(n) for n in design["tiles"])
        )
        expected = design_record(
            geometry,
            central_sha256=design["central_plan_sha256"],
            calendar_sha256=design["calendar_sha256"],
            sizing_replicates=int(design["sizing_replicates"]),
            power_replicates=int(design["power_replicates"]),
            null_replicates=int(design["null_replicates"]),
            seed=int(design["seed"]),
            c_phi=float(design["c_phi"]),
            keep_floor=float(design["keep_floor"]),
            minimums=design.get("minimums"),
            cells=design["cells"],
        )
        cells_of(design["cells"])
    except (KeyError, TypeError, ValueError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design):
        raise ValueError("the plan was not written by this code")
    return geometry


def sized_magnitudes(sized: Mapping[str, Any]) -> dict[str, float]:
    """Return each power cell's magnitude from a sizing composition.

    Raises
    ------
    ValueError
        If a power cell has no magnitude.
    """
    missing = [c.name for c in CELLS["power"] if c.name not in sized.get("cells", {})]
    if missing:
        raise ValueError(f"the sizing lacks {missing}")
    return {c.name: float(sized["cells"][c.name]["magnitude"]) for c in CELLS["power"]}


def run_task(
    task: Task,
    design: Mapping[str, Any],
    sized: Mapping[str, Any] | None,
    *,
    git_head: str | None = None,
) -> dict[str, Any]:
    """Run one task and return its record.

    Raises
    ------
    ValueError
        If the task is not one of the plan's, or a main task has no sizing.
    """
    geometry = read_design(design)
    part = "size" if task.part == "size" else "main"
    if task not in tasks(design, part):
        raise ValueError(f"{task.name} is not a task of this plan")
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    if task.part == "size":
        body: dict[str, Any] = {"values": run_sizing(geometry, task.replicate)}
        sized_sha = None
    else:
        if sized is None:
            raise ValueError("a main task reads the sizing's magnitudes")
        magnitudes = sized_magnitudes(sized)
        sized_sha = design_digest(sized)
        minimums = design.get("minimums")
        if task.part == "shared":
            body = {"cells": run_shared(geometry, magnitudes, task.replicate, minimums=minimums)}
        else:
            cell = cal.Cell.parse(str(task.cell))
            body = {"cells": run_missing(geometry, cell, task.replicate, minimums=minimums)}
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "sized_sha256": sized_sha,
        **body,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(
    records: Path,
    design: Mapping[str, Any],
    part: str,
    sized: Mapping[str, Any] | None,
    *,
    complete: bool = True,
) -> tuple[list[dict[str, Any]], str]:
    """Return a part's records in table order and the one commit they name.

    ``complete=False`` reads the tasks recorded so far and passes over the rest: §9.4's lock-in
    run fixes a design's counts and records a stage at a time
    (``scripts/study1_battery_lockin.py``). Every other check holds.

    Raises
    ------
    ValueError
        If a task has no record (unless ``complete`` is false), a record is off the table or ran
        under another design or sizing, or the records name more than one commit.
    """
    table = tasks(design, part)
    names = {t.name for t in table}
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing and complete:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    if missing:
        absent = set(missing)
        table = [t for t in table if t.name not in absent]
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    digest = design_digest(design)
    sized_sha = None if sized is None else design_digest(sized)
    out = []
    commits = set()
    for t in table:
        doc = json.loads((records / f"{t.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(t) or doc.get("design_sha256") != digest:
            raise ValueError(f"{t.name} ran under another task or design")
        if part == "main" and doc.get("sized_sha256") != sized_sha:
            raise ValueError(f"{t.name} ran under another sizing")
        out.append(doc)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return out, str(commits.pop())


def _rate(count: int, n: int) -> dict[str, Any]:
    return {"count": count, "n": n, "rate": count / n if n else None}


def compose(
    records: Sequence[Mapping[str, Any]], design: Mapping[str, Any], sized: Mapping[str, Any]
) -> dict[str, Any]:
    """Compose the main records into every cell's rates and the two lines."""
    n_power, n_null = int(design["power_replicates"]), int(design["null_replicates"])
    every = (*CELLS["power"], *CELLS["null"])
    rows: dict[str, list[Mapping[str, Any]]] = {c.name: [] for c in every}
    for doc in records:
        r = int(doc["task"]["replicate"])
        for name, row in doc["cells"].items():
            cell = cal.Cell.parse(name)
            limit = n_null if cell in CELLS["null"] else n_power
            if r < limit:
                rows[name].append(row)
    tests = ("device_family", "population_density", "event_category", "timing_archive")
    cells: dict[str, Any] = {}
    for cell in every:
        held = rows[cell.name]
        n = len(held)
        cells[cell.name] = {
            "replicates": n,
            "consistent": {t: _rate(sum(r[t] == "consistent" for r in held), n) for t in tests},
            "underpowered": {
                t: _rate(sum(r[t] == "underpowered" for r in held), n) for t in tests[:3]
            },
            "mechanism_asserted": _rate(
                sum(r["attribution"]["mechanism"] is not None for r in held), n
            ),
            "median_network_keep": float(
                statistics.median(r["network_keep"] for r in held if r["network_keep"] is not None)
            )
            if held
            else None,
        }
    power = {}
    for cell in CELLS["power"]:
        test = OWN_TEST[cell.kind]
        rate = cells[cell.name]["consistent"][test]["rate"]
        power[cell.name] = {
            "test": test,
            "rate": rate,
            "held": rate is not None and rate >= POWER_TARGET,
            "sizing": sized["cells"][cell.name]["status"],
        }
    nulls = {}
    for cell in CELLS["null"]:
        asserted = cells[cell.name]["mechanism_asserted"]
        k, n = asserted["count"], asserted["n"]
        nulls[cell.name] = {
            **asserted,
            "upper_99": upper_bound(k, n),
            "stage": "within target at 250"
            if n == NULL_STAGES[0] and k <= STAGE_ONE_PASS
            else ("runs to 2,000" if n < NULL_STAGES[1] else "read at 2,000"),
        }
    finished = all(v["stage"] != "runs to 2,000" for v in nulls.values())
    joint = max(v["rate"] for v in nulls.values())
    return {
        "power": power,
        "nulls": nulls,
        "joint_false_positive": {
            "rate": joint,
            "final": finished,
            "held": finished and joint <= JOINT_FP_TARGET,
        },
        "cells": cells,
        "sizing": sized["cells"],
    }


# --- the command line --------------------------------------------------------------------------


def main() -> int:
    """Write the plan, count a part's tasks, run one, compose the sizing, or compose the run."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--central-plan", type=Path, required=True)
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    count.add_argument("--part", choices=("size", "main"), required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--part", choices=("size", "main"), required=True)
    task.add_argument("--sized", type=Path, default=None)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    size = steps.add_parser("size")
    size.add_argument("--plan", type=Path, required=True)
    size.add_argument("--records", type=Path, required=True)
    size.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, required=True)
    composed.add_argument("--sized", type=Path, required=True)
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        central_bytes = args.central_plan.read_bytes()
        try:
            calendar = load_main_set_calendar(args.calendar)
            tiles_of = {s.event_id: s.n_tiles for s in period_driver.schedules(calendar)}
            geometry = period_geometry(json.loads(central_bytes), tiles_of)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        counts = (
            {}
            if args.pilot is None
            else {
                "sizing_replicates": args.pilot,
                "power_replicates": args.pilot,
                "null_replicates": args.pilot,
            }
        )
        design = design_record(
            geometry,
            central_sha256=hashlib.sha256(central_bytes).hexdigest(),
            calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
            **counts,
        )
        write_exclusive(args.out, json.dumps(design).encode("utf-8"))
        print(
            f"{len(tasks(design, 'size'))} sizing and {len(tasks(design, 'main'))} main tasks, "
            f"design {design_digest(design)} -> {args.out}"
        )
        return 0

    design = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        read_design(design)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    configure(design)
    if args.step == "count":
        print(len(tasks(design, args.part)))
        return 0
    if args.step == "size":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        try:
            docs, commit = read_records(args.records, design, "size", None)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        sizing = compose_sizing(docs)
        out = {"commit": commit, "design_sha256": design_digest(design), "cells": sizing}
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print({k: (v["status"], v["magnitude"]) for k, v in sizing.items()})
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        sized = json.loads(args.sized.read_text(encoding="utf-8"))
        try:
            docs, commit = read_records(args.records, design, "main", sized)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        doc = {
            "commit": commit,
            "design_sha256": design_digest(design),
            **compose(docs, design, sized),
        }
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(json.dumps({"power": doc["power"], "joint": doc["joint_false_positive"]}, indent=1))
        return 0

    table = tasks(design, args.part)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    sized = None if args.sized is None else json.loads(args.sized.read_text(encoding="utf-8"))
    drivers = (Path(__file__), Path(cal.__file__), Path(period_driver.__file__))
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the drivers name commits {sorted(commits)}")
        head = commits.pop()
        doc = run_task(target, design, sized, git_head=head)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"{target.name}: {doc['provenance']['wall_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
