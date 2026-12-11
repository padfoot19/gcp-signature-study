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
on the four verdicts for a base Outcome 1. The stratified tests read the design's half: a design
run's the sign-keeping half, the half the sign-free injections carry and the half they are sized
on; §9.4's lock-in design's each half in turn (*The halves*, below).

**Shared shadows.** The five shadow schedules are pure null in every power cell and in the plain
null, so one replicate draws them once and every such cell reads them beside its own event tiles.
The cells of a replicate are therefore paired, as stage 1 of the period rule's measurement
paired its families' cells; each cell's rates are what shadows of its own would give. The six
missing-data nulls mask events and shadows alike (§9.4), so each draws every tile, its trials the
shared shadows' and its masks its own.

**Sizing** (§9.4, amendment 2026-11-22, first entry, read on the period rule: the owner's decision
of 2026-11-26). Each power cell's magnitude is the one at which the median, over
:data:`SIZING_REPLICATES` replicates, of the all-egg statistic on the half read equals that half's
floor (a design run's :data:`KEEP_FLOOR`, on the sign-keeping half). Each sizing replicate evaluates
every cell at the :data:`GRID_POINTS` points of its range (:func:`grid_range`, log-spaced) on one
draw of its tiles, the event draws the same at every magnitude, and the magnitude is read off the
medians by log-log interpolation between the bracketing points. A cell whose median stays below the
floor at the top of its range is unreachable, and its power is measured there (§9.4). §6.9.4's
per-cell arm's range ends where §4.2's bar, read on a tile's whole null share, the arm and the
design's cell background together, takes out the tile: (bar − b_cell)/(1 − b_cell), from the
design's own background (:func:`cell_top`; amendment 2026-12-11, second entry). That is 0.29/0.99,
about 0.2929, at the lock plan's 1%, and the bar itself, 0.30, for a design run, which has no
background.

**The lines, fixed here before any replicate.**

1. *Power.* At its sized magnitude each power cell's own test reads ``consistent`` in at least
   :data:`POWER_TARGET` of its replicates: §6.9.1 on each family's cell, §6.9.2 on the population
   cell, §6.9.3 on the category cell, §6.9.4 on each missingness arm.
2. *The joint false-positive rate* (amendment 2026-11-26, third entry). On each of the seven nulls,
   the share of replicates in which §7.7's rules name a mechanism. A null with
   :data:`STAGE_ONE_PASS` or fewer of 250 is within target at 250; any other runs to 2,000, and the
   joint rate is the largest of the seven at their counts, against :data:`JOINT_FP_TARGET`.

Reported, with no line: every test's rate in every cell; §6.9.4's rejection rate on each of the
seven nulls (§9.4, amendment 2026-12-09, tenth entry: under a design's background, *The
background* below, the plain null misses data too, so §6.9.4 can reject there); the underpowered
rates; each cell's median sign-keeping statistic beside the floor, the sizing's own check; the
sizing medians at every grid point.

**Model choices, stated.** The central calibration's (its docstring's 1 to 4), and: a tile carries
its event's start; a design run reads the sign-keeping half; the provisional floor at c = 0.5
and N = 30 stands for the period reading's threshold.

*The halves* (amendment 2026-12-09, first entry). Where the period rule carries, the
archive run reads the battery on the half that carries, so §9.4 calibrates each half on its own
statistic. A design naming the sign-flipping half's floor (``flip_floor``: §9.4's lock-in
design) reads both halves (:data:`HALVES`, :func:`halves_of`). One sizing draw serves both, each
half's statistic read on it and sized against its own floor. Each half's power cells are drawn
at its own magnitudes, in a shared task of their own on the same seeds and shadows. Every null is
drawn once and read on both halves: the plain null in the sign-keeping half's shared task, each
missing-data null in its own. A design naming no such floor reads the sign-keeping half alone,
its records as they were, so the design runs reproduce.

*The background* (the central calibration's model choice 4; the owner's decision of 2026-12-09,
option 1). Every tile, the event's and each shadow's, in every cell and in the sizing, carries
the design's background (``background``, :func:`background_of`), drawn on the tile's own third
stream with the arm's mechanisms (``study1_battery_calibration.window_missing``); a shared shadow's
background is shared with it. A design stating none is a design run's, and its tiles carry none,
so those runs reproduce. The period reading matches no baseline, so §4.5 does not enter it.

*The admission* (amendment 2026-12-09, fourth entry). A position is kept where every
schedule's tile there passes §5.3's data rules, §4.2's null bar and §5.1's complete sub-path, by
production's own reading of a block (:func:`kept_block`, ``period_rule.kept_positions``), and a
block left no position leaves the set. Until then a position whose tile had no complete sub-path
left its block and §4.2's bar was not read, so the per-cell arm above about 0.30 was read on tiles
the archive run takes out. A record drawn under a background counts each cell's positions taken
out (``positions_left_out``).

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
- The owner's decision of 2026-12-09, option 1 (the background), and amendment 2026-12-09, fourth
entry (the
  admission) and first entry (the halves) (``docs/drafts/amendments_2026-12-09_D.md``,
  branch ``s1-amend-drafts-final``).
- Amendment 2026-12-11, second entry (the per-cell arm's period top read on the tile's whole null
  share); its basis, ``docs/alternatives_diagnostics.md`` 2026-12-11.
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
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_period_rule as period_driver

import gcpsig.alternatives.battery_eval as be
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.device_family import FAMILIES, MIN_FAMILY_EGGS
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.eventset.index import WindowCells
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    feature_form_echo,
    require_feature_form,
)
from gcpsig.paths.window import NULL_FRACTION_BAR, Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr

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
#: The half a design run reads, and a design naming no sign-flipping floor: the sign-keeping half.
HALF: Final[pr.Half] = "keep"
#: The halves a design naming both floors reads, in this order: the first's shared tasks draw the
#: plain null, which every half reads (amendment 2026-12-09, first entry).
HALVES: Final[tuple[pr.Half, pr.Half]] = ("keep", "flip")
#: B_bs (Appendix A), read where the central harness and the archive run read it.
N_BOOT: Final[int] = cal.N_BOOT
B_TIMING: Final[int] = 10_000
SIZING_REPLICATES: Final[int] = 100
SIZING_BASE: Final[int] = 1_000_000
GRID_POINTS: Final[int] = 12
#: Each kind's sizing range, log-spaced, as a design run reads it, with no background: the central
#: calibration's upper bounds, but §6.9.4's per-cell arm's, which ends at §4.2's bar
#: (``gcpsig.paths.window.NULL_FRACTION_BAR``; amendment 2026-12-09, fifth entry; the range ended
#: at 0.95). The bar is read on a tile's whole null share, the arm and the design's cell background
#: together, so a step reads its ranges from its design's background (:func:`grid_range`), never from
#: this table alone: the arm's top is then :func:`cell_top`'s, (bar − b_cell)/(1 − b_cell), where
#: 1 − (1 − m)(1 − b_cell) reaches the bar, 0.29/0.99 at the lock plan's 1% (amendment 2026-12-11,
#: second entry; it was 0.30 under every background until then, where the archive run keeps almost
#: no tile of the arm: ``docs/alternatives_diagnostics.md`` 2026-12-11). Without a background the
#: top is the bar, as here. The outage arm's stands: a silent egg delivers no cell, so it never moves
#: a tile toward the bar, and this reading matches no baseline.
GRID_RANGE: Final[Mapping[str, tuple[float, float]]] = {
    "family": (1e-3, 4.0),
    "population": (2e-4, 1.0),
    "category": (1e-6, 0.5),
    "missing_cell": (1e-3, float(NULL_FRACTION_BAR)),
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
#: the calibration's c, the floor each half read is sized to (``keep_floor``, and ``flip_floor``
#: where the design names it, amendment 2026-12-09, first entry), and the seed every draw is spread
#: from. A design run's design holds the constants above, so it runs as it ran; §9.4's lock-in
#: design (``scripts/study1_battery_lockin.py``) holds the locked values and ``RNG_SEED``.
RUN: dict[str, float] = {"c_phi": C_PHI, "keep_floor": KEEP_FLOOR, "seed": SEED}
#: The form the tiles' §5.1 feature is computed in (amendment 2026-12-10, sixth entry), set from
#: the design by :func:`configure`. A design run's design states none and reads through
#: iisignature, as it ran; §9.4's lock-in design states the polynomial form
#: (``battery_lockin.FEATURE_FORM``), and every record it writes states the form and the map's
#: digest (:func:`run_task`).
FEATURE: dict[str, str] = {"form": FEATURE_FORM_IISIGNATURE}


def configure(design: Mapping[str, Any]) -> None:
    """Set :data:`RUN` from ``design``'s ``c_phi``, floors and ``seed``, and :data:`FEATURE`.

    ``flip_floor`` is set where the design names it, and cleared where it does not; the feature
    form is the design's, iisignature where it names none.

    Raises
    ------
    ValueError
        If the design's ``feature_form`` is not one of the two.
    """
    FEATURE["form"] = require_feature_form(
        str(design.get("feature_form", FEATURE_FORM_IISIGNATURE))
    )
    RUN["c_phi"] = float(design["c_phi"])
    RUN["keep_floor"] = float(design["keep_floor"])
    if design.get("flip_floor") is None:
        RUN.pop("flip_floor", None)
    else:
        RUN["flip_floor"] = float(design["flip_floor"])
    RUN["seed"] = int(design["seed"])
    CELLS.update(cells_of(design["cells"]))


def halves_of(design: Mapping[str, Any]) -> tuple[pr.Half, ...]:
    """Return the halves a design reads: :data:`HALVES` if it names them, else :data:`HALF`."""
    return HALVES if "halves" in design else (HALF,)


def cast_half(half: str) -> pr.Half:
    """Return ``half`` as a half of the period rule.

    Raises
    ------
    ValueError
        If it is neither.
    """
    if half == "keep":
        return "keep"
    if half == "flip":
        return "flip"
    raise ValueError(f"a half is 'keep' or 'flip'; got {half!r}")


def floor_of(half: pr.Half) -> float:
    """Return the floor ``half``'s cells are sized to, from :data:`RUN`.

    Raises
    ------
    ValueError
        If the design run under names no floor for ``half``.
    """
    floor = RUN.get(f"{half}_floor")
    if floor is None:
        raise ValueError(f"the design names no floor for the {half} half")
    return float(floor)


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


def period_geometry(
    central: Mapping[str, Any], tiles_of: Mapping[int, int], name: str = GEOMETRY
) -> PeriodGeometry:
    """Return the central plan's geometry ``name`` restricted to the calendar's events.

    The gating geometry, :data:`GEOMETRY`, by default. §9.4's lock-in reads its unthinned rosters
    too, ``main_upper``, "run on the same replicates, every power cell's 400 and each null's first
    250, none of them running a second stage, and reported beside it" (§9.4, Geometry, as amended
    2026-12-10, fifth entry): the same design at the same seed on that geometry
    (``scripts/study1_battery_lockin.py``; review round 9, K6).

    Raises
    ------
    ValueError
        If the plan has no geometry ``name``, or a calendar event is not in it.
    """
    raw = next((g for g in central["geometries"] if g["name"] == name), None)
    if raw is None:
        raise ValueError(f"the central plan has no geometry {name!r}")
    geometry = cal.geometry_from_json(raw)
    by_id = {e.event_id: e for e in geometry.events}
    missing = sorted(set(tiles_of) - set(by_id))
    if missing:
        raise ValueError(f"calendar events {missing[:5]} are not in the central geometry")
    events = tuple(by_id[e] for e in sorted(tiles_of))
    return PeriodGeometry(
        geometry=cal.Geometry(name, events, geometry.log_population),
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
    background: cal.Background = cal.NO_BACKGROUND,
) -> Window:
    """Draw one tile: the central calibration's trials under the cell, its arm and its background.

    ``magnitude`` is the injection's, or a missing-data null's rate. The arm's draws are
    ``mask``'s, by default the tile's own second stream; the background's (model choice 4 of the
    central calibration, the owner's decision of 2026-12-09) are the tile's own third stream,
    drawn on the whole roster as the arm's are, so neither moves the other or the trials.
    """
    sums = cal.event_trials(spec, cell, magnitude, x100, cal._child(seq, 0))
    window = cal.make_window(spec, sums)
    arm_seq = None
    if cell.kind in cal.ARM:
        arm_seq = cal._child(seq, 1) if mask is None else mask
    missing = cal.window_missing(
        window.trial_sums.shape,
        cell,
        magnitude,
        arm_seq=arm_seq,
        background=background,
        background_seq=cal._child(seq, 2),
    )
    return window if missing is None else cal.apply_missing(window, *missing)


#: A drawn tile as the battery reads it, beside its cells as the archive index reads them.
Tile = tuple[pb.TileReading, WindowCells]


def kept_block(positions: Sequence[Sequence[Tile]]) -> tuple[list[list[pb.TileReading]], int]:
    """Return a block's positions the archive run keeps, and how many it takes out.

    A position is kept where every schedule's tile there passes §5.3's data rules, §4.2's null
    bar and §5.1's complete sub-path, by production's own reading of a block
    (:func:`gcpsig.supervised.period_rule.kept_positions`, which ``prepare_period_blocks``
    applies on the archive index): one tile that fails takes its position out of every schedule
    (amendment 2026-12-09, fourth entry). Until then the accumulator alone kept a position
    on the sub-path, and §4.2's bar was not read.
    """
    keep = pr.kept_positions(
        [[p[j][1] for p in positions] for j in range(pr.SCHEDULES_PER_BLOCK)], tau=TAU
    )
    kept = [[r for r, _ in p] for p, k in zip(positions, keep, strict=True) if k]
    return kept, len(positions) - len(kept)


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
            feature_form=FEATURE["form"],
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
    half: pr.Half = HALF,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run the period battery and §7.7's rules on one cell's accumulated replicate, on ``half``.

    The battery is the shared one (:func:`gcpsig.alternatives.battery_eval.evaluate_period`), so
    §9.4 calibrates the battery the archive runs, on the half it reads (amendment 2026-12-09, first
    entry). ``minimums`` are §9.4's, the provisional ones unless a ladder step raises them
    (registered.yaml's names; ``eggs_per_family_per_event`` reaches the tiles' reading,
    :func:`_reader`).

    A replicate the admission leaves fewer than :data:`cal.TIMING_MIN_WINDOWS` blocks is not given
    to the battery, whose §6.9.4 refuses it (``period_battery.run_period_timing_test``): it is
    recorded unread (:func:`unread_record`).
    """
    if len(acc.timing_vectors()) < cal.TIMING_MIN_WINDOWS:
        return unread_record(acc, minimums)
    return be.evaluate_period(
        acc,
        coding={e.event_id: e.category for e in geometry.events},
        log_population=geometry.geometry.log_population,
        c_phi=RUN["c_phi"],
        boot_seed=int(_seed(*seed_parts, 1).generate_state(1)[0]),
        timing_seed=int(_seed(*seed_parts, 2).generate_state(1)[0]),
        half=half,
        depth=DEPTH,
        n_boot=N_BOOT,
        b_timing=B_TIMING,
        minimums=minimums,
    )


#: The primary tests a period record states a verdict for, as ``evaluate_period`` names them.
TESTS: Final[tuple[str, ...]] = (
    "device_family",
    "event_category",
    "population_density",
    "timing_archive",
)


def unread_record(
    acc: pb.PeriodAccumulator, minimums: Mapping[str, int] | None = None
) -> dict[str, Any]:
    """Return the record of a replicate §6.9.4 could not read: fewer than two blocks were kept.

    The archive run's battery refuses such a set (``period_battery.run_period_timing_test`` raises
    on fewer than two blocks), so the battery is not run, and the record states what was not read
    rather than a verdict: every test :data:`cal.UNREAD` at every level, no statistic, and an
    attribution naming nothing, with ``timing_unread`` marking the row. It has
    ``evaluate_period``'s keys, so every reader reads it: a power replicate so marked did not
    detect, and a null replicate so marked names no mechanism (the coordinator's ruling of
    2026-12-09, as :func:`study1_battery_calibration.mark_unread` has it for the central reading).
    With fewer than two events no stratified test reaches its minimum of events in any case.
    """
    return {
        "minimums": dict(PROVISIONAL_MINIMUMS if minimums is None else minimums),
        "levels": {str(level): dict.fromkeys(TESTS, cal.UNREAD) for level in be.LEVELS},
        "blocks": len(acc.event_ids),
        "events_left": len(acc.left),
        "network_keep": None,
        "device_family": cal.UNREAD,
        **_unread_stratified("device_family"),
        "device_family_exclusions": {},
        "event_category": cal.UNREAD,
        **_unread_stratified("event_category"),
        "depth_facets": be.PERIOD_DEPTH_FACETS,
        "population_density": cal.UNREAD,
        "population_slope": None,
        "population_units": None,
        "population_unsited": None,
        "population_residual": None,
        "population_interval": {str(level): None for level in be.LEVELS},
        "population_robustness": {},
        "population_excluded": {},
        "population_scatter": None,
        "timing_archive": cal.UNREAD,
        "timing_p": None,
        "timing_report": None,
        "attribution": {"rule": None, "outcome": None, "mechanism": None},
        "attributable_fraction": None,
        "timing_unread": True,
    }


def _unread_stratified(name: str) -> dict[str, Any]:
    """Return a stratified test's Reporting keys (``battery_eval.stratified_reporting``), empty."""
    return {
        f"{name}_mmd2": {},
        f"{name}_mmd2_interval": {},
        f"{name}_unreadable": {},
        f"{name}_events": {},
        f"{name}_pairs": [],
    }


def _tile(read: Callable[[Window], pb.TileReading], window: Window) -> Tile:
    return read(window), cal.window_cells(window)


def same_window(a: Window, b: Window) -> bool:
    """Return whether two windows hold the same bytes in every field, so one's reading is both's.

    Every dataclass field of :class:`~gcpsig.paths.window.Window` is compared: an array by its
    shape, dtype and bytes (so a NaN is equal to the same NaN), anything else by ``==``. A tile's
    reading (:func:`gcpsig.alternatives.period_battery.read_tile`, ``window_cells``) is a function of
    those fields alone, so two windows equal here read the same.
    """
    for f in fields(Window):
        x, y = getattr(a, f.name), getattr(b, f.name)
        if isinstance(x, np.ndarray) or isinstance(y, np.ndarray):
            if not (
                isinstance(x, np.ndarray)
                and isinstance(y, np.ndarray)
                and x.shape == y.shape
                and x.dtype == y.dtype
                and x.tobytes() == y.tobytes()
            ):
                return False
        elif x != y:
            return False
    return True


def run_shared(
    geometry: PeriodGeometry,
    magnitudes: Mapping[str, float],
    replicate: int,
    *,
    half: pr.Half = HALF,
    null_halves: Sequence[pr.Half] = (HALF,),
    minimums: Mapping[str, int] | None = None,
    background: cal.Background | None = None,
) -> dict[str, dict[str, Any]]:
    """Run one replicate of the power cells and the plain null, on one draw of shadows.

    Returns each half's records by cell: the power cells, drawn at ``magnitudes``, read on
    ``half``; the plain null, drawn where ``null_halves`` names a half, read on each of them from
    the one draw (amendment 2026-12-09, first entry). Every half's power cells draw the same seeds
    and shadows, so the halves' cells are paired as a replicate's cells are. ``minimums`` are a
    ladder step's (amendment 2026-11-30, second entry), the provisional ones unless given.
    ``background`` is the design's (:func:`background_of`): every tile, the event's and the
    shadows', carries it, and a design run's ``None`` carries none. Each block keeps the positions
    the archive run would (:func:`kept_block`); under a background, each cell's record counts the
    positions taken out (``positions_left_out``).
    """
    world = cal.NO_BACKGROUND if background is None else background
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    read = _reader(geometry, battery=True, min_eggs=mins["eggs_per_family_per_event"])
    site_of = geometry.geometry.site_of()
    cells = (*CELLS["power"], *((cal.Cell("null"),) if null_halves else ()))
    accs = {c.name: pb.PeriodAccumulator(site_of=site_of) for c in cells}
    left_out = dict.fromkeys((c.name for c in cells), 0)
    null = cal.Cell("null")
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = _x100(geometry, spec)
        shadows = [
            [
                _tile(
                    read,
                    tile_window(
                        spec,
                        null,
                        0.0,
                        x100,
                        _seed(SHADOW_SLOT, replicate, k, i, j),
                        background=world,
                    ),
                )
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        for cell in cells:
            m = magnitude_of(cell, magnitudes)
            events = [
                _tile(
                    read,
                    tile_window(
                        spec, cell, m, x100, _seed(slot(cell), replicate, k, i, 0), background=world
                    ),
                )
                for i in range(n)
            ]
            kept, out = kept_block([[events[i], *shadows[i]] for i in range(n)])
            left_out[cell.name] += out
            accs[cell.name].add_block(spec.event_id, kept)
    by_half: dict[str, dict[str, Any]] = {}
    for c in cells:
        for h in null_halves if c.kind == "null" else (half,):
            by_half.setdefault(h, {})[c.name] = _with_left_out(
                evaluate(accs[c.name], geometry, (slot(c), replicate), half=h, minimums=mins),
                left_out[c.name],
                background,
            )
    return by_half


def _with_left_out(
    record: dict[str, Any], left_out: int, background: cal.Background | None
) -> dict[str, Any]:
    """Add the positions the admission took out to a record drawn under a background."""
    return record if background is None else {**record, "positions_left_out": left_out}


def run_missing(
    geometry: PeriodGeometry,
    cell: cal.Cell,
    replicate: int,
    *,
    halves: Sequence[pr.Half] = (HALF,),
    minimums: Mapping[str, int] | None = None,
    background: cal.Background | None = None,
) -> dict[str, dict[str, Any]]:
    """Run one replicate of a missing-data null: its arm at its rate on every tile alike.

    Returns each half's record by cell: the null is drawn once and read on each of ``halves``
    (amendment 2026-12-09, first entry). The shadows' trials and backgrounds are the shared shadows'
    draws, and their arm's masks the cell's own. Each block keeps the positions the archive run
    would (:func:`kept_block`).
    """
    world = cal.NO_BACKGROUND if background is None else background
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    read = _reader(geometry, battery=True, min_eggs=mins["eggs_per_family_per_event"])
    acc = pb.PeriodAccumulator(site_of=geometry.geometry.site_of())
    rate = magnitude_of(cell, {})
    left_out = 0
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = _x100(geometry, spec)
        positions = []
        for i in range(n):
            event = _tile(
                read,
                tile_window(
                    spec, cell, rate, x100, _seed(slot(cell), replicate, k, i, 0), background=world
                ),
            )
            shadows = [
                _tile(
                    read,
                    tile_window(
                        spec,
                        cell,
                        rate,
                        x100,
                        _seed(SHADOW_SLOT, replicate, k, i, j),
                        mask=_seed(slot(cell), replicate, k, i, j, 1),
                        background=world,
                    ),
                )
                for j in range(1, 6)
            ]
            positions.append([event, *shadows])
        kept, out = kept_block(positions)
        left_out += out
        acc.add_block(spec.event_id, kept)
    return {
        h: {
            cell.name: _with_left_out(
                evaluate(acc, geometry, (slot(cell), replicate), half=h, minimums=mins),
                left_out,
                background,
            )
        }
        for h in halves
    }


def cell_top(background: cal.Background | None) -> float:
    """Return §6.9.4's per-cell arm's period top under ``background``: the most §4.2's bar admits.

    Under the arm at rate m and the background's cell rate b_cell, a tile's cells are null with
    probability 1 − (1 − m)(1 − b_cell). §4.2's bar takes out a tile with more than
    ``NULL_FRACTION_BAR`` of its cells null, so the largest m it admits is (bar − b_cell)/(1 − b_cell),
    where the tile's expected null share is the bar (amendment 2026-12-11, second entry): 0.29/0.99,
    about 0.2929, at the lock plan's 1%. Without a background, a design run's, it is the bar, 0.30,
    to the bit, as amendment 2026-12-09 (fifth entry) set it. The background's outage rate does not
    enter: a silent egg delivers no cell, so it never moves a tile toward the bar.
    """
    bar = float(NULL_FRACTION_BAR)
    b_cell = 0.0 if background is None else background.cell
    return (bar - b_cell) / (1.0 - b_cell)


def grid_range(background: cal.Background | None) -> dict[str, tuple[float, float]]:
    """Return each kind's sizing range under ``background``, the design's.

    :data:`GRID_RANGE`, but the per-cell arm's top, which is :func:`cell_top`'s (amendment
    2026-12-11, second entry). A design run's ``None`` gives :data:`GRID_RANGE` itself.

    Raises
    ------
    ValueError
        If the background's cell rate leaves the per-cell arm no range: its top at or below the
        range's bottom.
    """
    low, _ = GRID_RANGE["missing_cell"]
    top = cell_top(background)
    if not top > low:
        raise ValueError(
            f"the background {background!r} leaves §6.9.4's per-cell arm no range below §4.2's "
            f"bar: its top {top!r} is not above {low!r}"
        )
    return {**GRID_RANGE, "missing_cell": (low, top)}


def grid(kind: str, background: cal.Background | None) -> list[float]:
    """Return a kind's sizing grid: :data:`GRID_POINTS` log-spaced points of its range.

    The range is the one ``background``, the design's, gives (:func:`grid_range`): a design run's
    ``None`` reads :data:`GRID_RANGE`; under a background the per-cell arm ends at :func:`cell_top`
    (amendment 2026-12-11, second entry).
    """
    lo, hi = grid_range(background)[kind]
    return [float(v) for v in np.geomspace(lo, hi, GRID_POINTS)]


def run_sizing(
    geometry: PeriodGeometry,
    replicate: int,
    *,
    halves: Sequence[pr.Half] = (HALF,),
    background: cal.Background | None = None,
) -> dict[str, dict[str, list[float | None]]]:
    """Return, on each of ``halves``, each power cell's all-egg statistic at each grid point.

    One draw of every tile serves every point (the event draws do not depend on the magnitude),
    every cell (the shadows are shared) and every half (amendment 2026-12-09, first entry). Every
    tile carries the design's background, and each block keeps the positions the archive run would
    (:func:`kept_block`), as the power cells'. Each cell's points are its grid under that background
    (:func:`grid`), so the per-cell arm's top is the one the background leaves below §4.2's bar
    (amendment 2026-12-11, second entry).

    An event tile drawn the same, byte for byte, as at the cell's previous grid point is read once
    (:func:`same_window`): a cell injects only its events' tiles, so an event it does not inject (a
    category cell's other categories, a family cell's event holding none of the family's eggs) is
    drawn the same at every point, and was read again at each of them until 2026-12-10. Every
    statistic is what reading it again gives, to the byte (``docs/optimization_ledger.md`` row 30).
    """
    world = cal.NO_BACKGROUND if background is None else background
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
                _tile(
                    read,
                    tile_window(
                        spec, null, 0.0, x100, _seed(SHADOW_SLOT, r, k, i, j), background=world
                    ),
                )
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        for cell in CELLS["power"]:
            last: list[tuple[Window, Tile]] = []
            for g, m in enumerate(grid(cell.kind, background)):
                drawn = [
                    tile_window(
                        spec, cell, m, x100, _seed(slot(cell), r, k, i, 0), background=world
                    )
                    for i in range(n)
                ]
                events = [
                    last[i][1] if last and same_window(window, last[i][0]) else _tile(read, window)
                    for i, window in enumerate(drawn)
                ]
                last = list(zip(drawn, events, strict=True))
                kept, _ = kept_block([[events[i], *shadows[i]] for i in range(n)])
                accs[(cell.name, g)].add_block(spec.event_id, kept)
    out: dict[str, dict[str, list[float | None]]] = {h: {} for h in halves}
    for cell in CELLS["power"]:
        values: dict[str, list[float | None]] = {h: [] for h in halves}
        for g in range(GRID_POINTS):
            acc = accs[(cell.name, g)]
            stratum = pb.PeriodStratum(
                "network", tuple(range(len(acc.event_ids))), acc.network(RUN["c_phi"])
            )
            for h in halves:
                values[h].append(pb.period_stratum_statistic(stratum, h, depth=DEPTH))
        for h in halves:
            out[h][cell.name] = values[h]
    return out


# --- sizing ------------------------------------------------------------------------------------


def size_from_medians(
    points: Sequence[float], medians: Sequence[float | None], *, half: pr.Half = HALF
) -> dict[str, Any]:
    """Return the magnitude at which the medians reach ``half``'s floor, by interpolation.

    Log-log between the bracketing points where both medians are positive, linear otherwise. A
    cell whose medians stay below the floor is unreachable, and its magnitude is the range's top;
    one already at the floor at the bottom takes the bottom. The floor is the half's own
    (:func:`floor_of`; amendment 2026-12-09, first entry).
    """
    floor = floor_of(half)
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


def sizing_values(record: Mapping[str, Any], half: pr.Half = HALF) -> Mapping[str, Any]:
    """Return a sizing record's statistics on ``half``, by cell.

    A two-half design's record holds each half's (``values_by_half``); a one-half design's, the
    sign-keeping half's alone (``values``).

    Raises
    ------
    ValueError
        If a one-half record is asked for another half.
    """
    if "values_by_half" in record:
        by_half: Mapping[str, Any] = record["values_by_half"][half]
        return by_half
    if half != HALF:
        raise ValueError(f"a one-half sizing record holds no {half} statistic")
    values: Mapping[str, Any] = record["values"]
    return values


def compose_sizing(
    records: Sequence[Mapping[str, Any]],
    *,
    half: pr.Half = HALF,
    background: cal.Background | None,
) -> dict[str, Any]:
    """Return each power cell's sized magnitude on ``half`` from the sizing records' medians.

    ``background`` is the design's (:func:`background_of`), the one its records were drawn under:
    each cell's points are its grid under it (:func:`grid`), so a cell the medians do not bring to
    the floor is unreachable at the top its records were drawn to (amendment 2026-12-11, second
    entry). It has no default, so no caller reads a range its records were not drawn on.
    """
    out: dict[str, Any] = {}
    for cell in CELLS["power"]:
        points = grid(cell.kind, background)
        columns = list(zip(*(sizing_values(r, half)[cell.name] for r in records), strict=True))
        medians = [
            float(statistics.median(v for v in col if v is not None))
            if any(v is not None for v in col)
            else None
            for col in columns
        ]
        out[cell.name] = {
            **size_from_medians(points, medians, half=half),
            "grid": points,
            "medians": medians,
        }
    return out


# --- the plan and its tasks --------------------------------------------------------------------


@dataclass(frozen=True)
class Task:
    """One task: a sizing replicate, a replicate of the shared cells, or of one missing null.

    ``half`` is a two-half design's shared task's: the half its power cells are drawn and read
    on (amendment 2026-12-09, first entry); every other task's is ``None``.
    """

    part: str
    replicate: int
    cell: str | None = None
    half: str | None = None

    @property
    def name(self) -> str:
        """The record's file stem."""
        tail = "" if self.cell is None else "_" + self.cell.replace(":", "-").replace("~", "-")
        half = "" if self.half is None else f"_{self.half}"
        return f"{self.part}_r{self.replicate:04d}{tail}{half}"

    def as_json(self) -> dict[str, Any]:
        """Return the task as its record states it; one with no half states none, as before."""
        out = asdict(self)
        if self.half is None:
            del out["half"]
        return out


def tasks(design: Mapping[str, Any], part: str) -> list[Task]:
    """Return a part's task table: sizing, or the shared replicates then each missing null's.

    A two-half design's shared replicates are each half's (amendment 2026-12-09, first entry): the
    first half's to the larger of the power and null counts, since they draw the plain null every
    half reads, then the second's to the power count.
    """
    if part == "size":
        return [Task("size", r) for r in range(int(design["sizing_replicates"]))]
    if part == "main":
        n_power, n_null = int(design["power_replicates"]), int(design["null_replicates"])
        halves = halves_of(design)
        if len(halves) == 1:
            shared = [Task("shared", r) for r in range(max(n_power, n_null))]
        else:
            first, *rest = halves
            shared = [Task("shared", r, half=first) for r in range(max(n_power, n_null))]
            shared += [Task("shared", r, half=h) for h in rest for r in range(n_power)]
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
    flip_floor: float | None = None,
    minimums: Mapping[str, int] | None = None,
    cells: Sequence[str] | None = None,
    background: cal.Background | None = None,
    feature_form: str | None = None,
) -> dict[str, Any]:
    """Return what every record is computed under, as JSON reads it.

    ``feature_form`` is the form the tiles' §5.1 feature is computed in (amendment 2026-12-10,
    sixth entry), which §9.4's lock-in design names; a design without it is a design run's, read
    through iisignature, and carries no such key.

    ``flip_floor`` is the sign-flipping half's floor at the design's c (amendment 2026-12-09, first
    entry): a design naming it reads both halves (``halves``, :data:`HALVES`), each sized to its own
    floor; one without it reads the sign-keeping half alone (``half``), as the design runs did.

    ``seed``, ``c_phi`` and ``keep_floor`` are the design run's constants unless §9.4's lock-in
    design names the locked values (``scripts/study1_battery_lockin.py``). ``minimums`` are a
    ladder step's (amendment 2026-11-30, second entry), which every replicate then runs at; a
    design without them runs at the provisional ones and carries no such key. ``background`` is
    the central plan's (its model choice 4, the owner's decision of 2026-12-09), which every tile
    then carries; a design without one is a design run's, whose tiles carry none, and carries no
    such key (:func:`background_of`). ``grid_range`` states the ranges the sizing is drawn on under
    that background (:func:`grid_range`): the per-cell arm's top is :func:`cell_top`'s (amendment
    2026-12-11, second entry), and a design run's is :data:`GRID_RANGE`, as it was.

    Raises
    ------
    ValueError
        If the background leaves the per-cell arm no range (:func:`grid_range`), or the feature
        form is not one of the two.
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
        **({"half": HALF} if flip_floor is None else {"flip_floor": flip_floor, "halves": HALVES}),
        "n_boot": N_BOOT,
        "b_timing": B_TIMING,
        "grid_points": GRID_POINTS,
        # The ranges the design's tasks are drawn on, under its background (amendment 2026-12-11,
        # second entry): a design run's, with none, states GRID_RANGE as it always has.
        "grid_range": grid_range(background),
        "sizing_replicates": sizing_replicates,
        "power_replicates": power_replicates,
        "null_replicates": null_replicates,
        "null_stages": list(NULL_STAGES),
        "cells": [c.name for c in ALL_CELLS] if cells is None else list(cells),
    }
    if minimums is not None:
        record["minimums"] = dict(minimums)
    if background is not None:
        record["background"] = background.to_json()
    if feature_form is not None:
        record["feature_form"] = require_feature_form(feature_form)
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def background_of(design: Mapping[str, Any]) -> cal.Background | None:
    """Return the background a design's tiles carry, or ``None`` for a design run's.

    Raises
    ------
    ValueError
        If the design's background does not read (``Background.from_json``).
    """
    raw = design.get("background")
    return None if raw is None else cal.Background.from_json(raw)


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
            flip_floor=None if design.get("flip_floor") is None else float(design["flip_floor"]),
            minimums=design.get("minimums"),
            cells=design["cells"],
            background=background_of(design),
            feature_form=design.get("feature_form"),
        )
        cells_of(design["cells"])
    except (KeyError, TypeError, ValueError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design):
        raise ValueError("the plan was not written by this code")
    return geometry


def sized_cells(sized: Mapping[str, Any], half: pr.Half = HALF) -> Mapping[str, Any]:
    """Return a sizing composition's cells on ``half``.

    A two-half design's sizing holds each half's (``halves[half]["cells"]``, amendment 2026-12-09,
    first entry); a one-half design's, the sign-keeping half's (``cells``).

    Raises
    ------
    ValueError
        If the sizing holds no cells on ``half``.
    """
    if "halves" in sized:
        cells = (sized["halves"].get(half) or {}).get("cells")
    else:
        cells = sized.get("cells") if half == HALF else None
    if not isinstance(cells, Mapping):
        raise ValueError(f"the sizing holds no cells on the {half} half")
    return cells


def sized_magnitudes(sized: Mapping[str, Any], half: pr.Half = HALF) -> dict[str, float]:
    """Return each power cell's magnitude on ``half`` from a sizing composition.

    Raises
    ------
    ValueError
        If the sizing holds no cells on ``half``, or a power cell has no magnitude.
    """
    cells = sized_cells(sized, half)
    missing = [c.name for c in CELLS["power"] if c.name not in cells]
    if missing:
        raise ValueError(f"the sizing lacks {missing}")
    return {c.name: float(cells[c.name]["magnitude"]) for c in CELLS["power"]}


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
    background = background_of(design)
    halves = halves_of(design)
    # A one-half design's records hold its half's alone, as the design runs wrote them; a two-half
    # design's hold each half's (amendment 2026-12-09, first entry).
    one = len(halves) == 1
    if task.part == "size":
        values = run_sizing(geometry, task.replicate, halves=halves, background=background)
        body: dict[str, Any] = {"values": values[HALF]} if one else {"values_by_half": values}
        sized_sha = None
    else:
        if sized is None:
            raise ValueError("a main task reads the sizing's magnitudes")
        sized_sha = design_digest(sized)
        minimums = design.get("minimums")
        if task.part == "shared":
            half = HALF if task.half is None else cast_half(task.half)
            by_half = run_shared(
                geometry,
                sized_magnitudes(sized, half),
                task.replicate,
                half=half,
                null_halves=halves if half == halves[0] else (),
                minimums=minimums,
                background=background,
            )
        else:
            by_half = run_missing(
                geometry,
                cal.Cell.parse(str(task.cell)),
                task.replicate,
                halves=halves,
                minimums=minimums,
                background=background,
            )
        body = {"cells": by_half[HALF]} if one else {"halves": by_half}
    # The background the record was drawn under, which its design names too; a design run's
    # record carries no such key, as those runs wrote it.
    drawn_under: dict[str, Any] = {} if background is None else {"background": background.to_json()}
    if "feature_form" in design:
        # The form the record's tile features were computed in and the map's digest (amendment
        # 2026-12-10, sixth entry); a design run's record carries neither, as those runs wrote it.
        drawn_under |= feature_form_echo(FEATURE["form"], tau=TAU)
    return {
        "task": task.as_json(),
        "design_sha256": design_digest(design),
        "sized_sha256": sized_sha,
        **drawn_under,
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
        if doc.get("task") != t.as_json() or doc.get("design_sha256") != digest:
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
    records: Sequence[Mapping[str, Any]],
    design: Mapping[str, Any],
    sized: Mapping[str, Any],
    *,
    half: pr.Half = HALF,
) -> dict[str, Any]:
    """Compose the main records into every cell's rates and the two lines, on ``half``.

    A two-half design's records hold each half's rows (amendment 2026-12-09, first entry); a
    one-half design's, the sign-keeping half's.
    """
    n_power, n_null = int(design["power_replicates"]), int(design["null_replicates"])
    every = (*CELLS["power"], *CELLS["null"])
    rows: dict[str, list[Mapping[str, Any]]] = {c.name: [] for c in every}
    for doc in records:
        r = int(doc["task"]["replicate"])
        held = (doc["halves"].get(half) or {}) if "halves" in doc else doc["cells"]
        for name, row in held.items():
            cell = cal.Cell.parse(name)
            limit = n_null if cell in CELLS["null"] else n_power
            if r < limit:
                rows[name].append(row)
    tests = ("device_family", "population_density", "event_category", "timing_archive")
    cells: dict[str, Any] = {}
    for cell in every:
        held = rows[cell.name]
        n = len(held)
        keeps = [r["network_keep"] for r in held if r["network_keep"] is not None]
        cells[cell.name] = {
            "replicates": n,
            "consistent": {t: _rate(sum(r[t] == "consistent" for r in held), n) for t in tests},
            "underpowered": {
                t: _rate(sum(r[t] == "underpowered" for r in held), n) for t in tests[:3]
            },
            "mechanism_asserted": _rate(
                sum(r["attribution"]["mechanism"] is not None for r in held), n
            ),
            # An unread replicate has no statistic; a cell of only those has no median.
            "median_network_keep": float(statistics.median(keeps)) if keeps else None,
        }
        unread = sum(bool(r.get("timing_unread")) for r in held)
        if unread:
            # Replicates §6.9.4 could not read (unread_record), each no rejection and no false
            # positive; a cell with none carries no key, as before 2026-12-09.
            cells[cell.name]["timing_unread"] = _rate(unread, n)
    sizing = sized_cells(sized, half)
    power = {}
    for cell in CELLS["power"]:
        test = OWN_TEST[cell.kind]
        rate = cells[cell.name]["consistent"][test]["rate"]
        power[cell.name] = {
            "test": test,
            "rate": rate,
            "held": rate is not None and rate >= POWER_TARGET,
            "sizing": sizing[cell.name]["status"],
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
        "sizing": sizing,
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
        try:
            model = cal.plan_model(json.loads(central_bytes))
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        design = design_record(
            geometry,
            central_sha256=hashlib.sha256(central_bytes).hexdigest(),
            calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
            # The central plan's background, which every tile carries; a design run's plan
            # states none, and its design none.
            background=None if model.pools is None else model.background,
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
        halves = halves_of(design)
        # Each half sized to its own floor on the one draw (amendment 2026-12-09, first entry); a
        # one-half design's sizing is written as the design runs wrote it. Each cell's points are
        # its grid under the design's background, the one its records were drawn on (amendment
        # 2026-12-11, second entry).
        background = background_of(design)
        by_half = {h: compose_sizing(docs, half=h, background=background) for h in halves}
        stamp = {"commit": commit, "design_sha256": design_digest(design)}
        out = (
            {**stamp, "cells": by_half[HALF]}
            if len(halves) == 1
            else {**stamp, "halves": {h: {"cells": by_half[h]} for h in halves}}
        )
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print(
            {
                h: {k: (v["status"], v["magnitude"]) for k, v in c.items()}
                for h, c in by_half.items()
            }
        )
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        sized = json.loads(args.sized.read_text(encoding="utf-8"))
        try:
            docs, commit = read_records(args.records, design, "main", sized)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        halves = halves_of(design)
        stamp = {"commit": commit, "design_sha256": design_digest(design)}
        by_half = {h: compose(docs, design, sized, half=h) for h in halves}
        written: dict[str, Any] = (
            {**stamp, **by_half[HALF]} if len(halves) == 1 else {**stamp, "halves": by_half}
        )
        write_exclusive(args.out, json.dumps(written, indent=2).encode("utf-8"))
        print(
            json.dumps(
                {
                    h: {"power": v["power"], "joint": v["joint_false_positive"]}
                    for h, v in by_half.items()
                },
                indent=1,
            )
        )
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
        # The end check: the record names the commit only if nothing moved while it was drawn
        # (review round 10, I2, which gave the central harness both checks).
        for driver in drivers:
            unmoved(head, driver)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"{target.name}: {doc['provenance']['wall_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
