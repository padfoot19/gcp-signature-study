r"""How often Outcome 1 is reached under today's rules, one effect driving every phase (a measurement).

**Why.** Outcome 1 needs Phase 3 and Phase 4 to reject on one event set, and their rates under a
true effect have only been measured apart: Phase 3/5 in the parity tree (R35), Phase 4 in the
M3/M4 harness. Their product assumes the phases independent. This run plants one effect in one
synthetic archive a replicate and reads every phase on it, so their dependence is measured, not
assumed. The design, its cells and its cost are ``docs/drafts/outcome1_joint_reach_design.md``;
the owner chose its 400-replicate pass, with the exact Phase-4 refit and without the N = 10 and
N = 65 cells, on 2026-12-07. It reads no archive file: the pinned 465-event calendar and synthetic
draws only.

**The archive.** A replicate is one synthetic main-set archive (5,844 days), drawn by 300-s block:
block b's null network z, Z₀, from ``SeedSequence([SEED, 1, replicate, b + 2016])``, and its
thirty eggs' noise ε from ``SeedSequence([SEED, 2, replicate, b + 2016])``, so any second can be
drawn again without the rest, and every cell reads the same seconds. A cell plants its effect by
scaling each second, Z_c = √(1 + a_c) · Z₀, a_c = (N − 1)ρ_c the netvar excess, adding where events
overlap. Phase 4 scans Z_c. Phase 3, Phase 5 and the gate read per-egg trial sums derived from it
by Matheron's rule, z_i = Z_c/√N + √(1 − ρ_c)(ε_i − ε̄), each sum 100 + √50 · z_i in float32: the
eggs sum to the archive exactly, and their joint law is generator (ii)'s.

**The cells**, all read on every replicate (:data:`CELLS`): ``null``; ``window_1`` and
``window_star``, ρ = m · ρ_w(30, 900) on §5.3's centred 900 s; ``spread_1`` and ``spread_star``,
ρ_e = m · ρ_w(30, S_e) on every registered second; m = 1, the claim, or :data:`M_STAR`, §9.2's ρ\*
as a multiple of it. Thirty eggs, 400 replicates.

**Phase 3, Phase 5, the gate, the locus**: the parity tree's ``run_set`` (``study1_parity_tree``),
unchanged, reading through :class:`JointSource`:

- an event's blocks are its tiles in the archive with 120-s margins, from production's
  ``schedule_tile_starts``;
- shadow j is the event's tiles moved by the j-th of production's ``shadow_weeks`` (every day held:
  the archive has no gap), read in the null archive; event #223, with fewer than five admissible
  weeks, leaves the period rule as production leaves it, and the central rule reads it;
- the ten central baselines of an event are §5.3's window moved by ten whole weeks drawn a
  replicate from those whose read, margins included, lies in the main set and shares no second
  with a registered window (the matcher's weekday and time of day, not its ±1 h tolerance);
- the tree's tests are seeded by ``SeedSequence([SEED, 5, replicate, …])``.

**Phase 4**: production's exact 44-dimensional kNN-Mean, its keep mask (drawn from
``SeedSequence([SEED, 3, replicate])``), the corpus and norm refitted on each planted archive, the H
field and §6.6's min-p under the whole-week shifts; and M3's shortcut beside it, the touched
windows re-scored against the null corpus.

**The outcome** is production's ``assemble_base_outcome`` on the replicate's own §7.2 verdict (the
tree's candidate reading), Test D, gate, §7.6 locus, Phase-5 zone, and Phase 4's p < 0.01 on the
cell's own archive. Test C's p is read against the null cell's AUCs, a null row's own left out.

**The reading rule, fixed here before any replicate** (the design note's Part 4):

- *V, read first; a run failing one is reported as failed, not read.* V1: every task recorded,
  every cell and step held, each cell's Phase 4 over :data:`N_SHIFTS` shifts and
  :data:`HEADLINE_EVENTS` headline events. V2: the derived eggs sum to the archive's network z to
  :data:`DERIVATION_TOL` at every second read. V3: on the first :data:`SCORED_REPLICATES`
  replicates, each cell's Phase-4 result recomputes from the stored scores by production's
  ``aggregate_enrichment``: its p's, ``significant`` and ``n_shifts`` exactly, its two statistics
  to a relative :data:`V3_RTOL` (changed 2026-12-09, the design note's Part 9.5: a statistic is a
  float sum whose order follows the CPU's SIMD dispatch, and the pilot's recomputed ``t_full``
  sat 1 to 19 ulp off, relative at most 3.0e-15, in 11 of 15 cells). V4: the null cell's
  Outcome-1 count is at most ⌊3n / 1,100⌋ of n.
- *R, per cell.* R1, the Outcome-1 share with its 95% Wilson interval (the headline). R2, the share
  meeting every Phase-3/5 conjunct (R35's "Outcome 1 or 4"). R3, Phase 4's share at 0.01 and the
  rule carrying it. R4, R2 · R3 and Δ = R1 − R2 · R3, with a paired bootstrap interval
  (:data:`BOOTSTRAP` resamples of the replicates). R5, the base-outcome distribution and Outcome 1's
  losses by the first conjunct failing, in §7.7's order: verdict, gate, locus, Phase 5, Phase 4.
  R6, replicates whose Phase-4 bool the shortcut reads otherwise. R7, the null cell's Phase-4 share
  at 0.01 and the period rule's pair at 0.05, reported, not read as a calibration.
- *S, the wording.* S1: "most" only if R1's interval lies above 0.5, "fewer than half" only if
  below, else "about half". S2: "positively dependent" only if Δ's interval lies above 0,
  "negatively" only if below, else "no dependence resolved". S3: R2 at 1× beside R35's
  (:data:`R35_R2`); a difference beyond three standard errors is a finding about the construction.

It is a dated measurement: it moves no cut, floor, rule or Phase-4 parameter.

**The task code.** Every task record was computed by :data:`TASK_CODE`'s ``src/`` and drivers
(the Atlas job's ``PRECOMMIT_SHA``). Since 2026-12-09 this file composes from a later commit,
whose driver differs from that one only in what compose does: V3, the check that refuses records
whose commit holds any other ``src/`` or driver (:func:`check_task_code`), and the composing
commit the result names beside the records'.

**The field cell, the selector and the read-once switch** (2026-12-12, the design note's Part
10; each off by default, so the plan, its digest, every default path and every stored record are
unchanged). :data:`FIELD` plants ξ₀ (``GCP_ANCHOR_XI0``) at every registered second, once where
events overlap (:func:`field_segments`), outside :data:`CELLS` at index 5, so it reads the same
archive, ε, keep mask and baselines and no other cell's draws move. ``run_phase3`` and
``run_phase4`` read only the cells they are given (:func:`selected`). ``run_phase3``'s ``kept``
reads the period side from the tiles §5.3's read-once rule keeps (:func:`run_set_read_once`,
``run_set``'s own steps with the period side read from the kept tiles, and the period rule's Test A
and Test B over every tile beside it, from the same read). The run that reads the field is
``scripts/study1_outcome1_xi0.py``.

Seed 2026120741, fixed here before any replicate (amendment 2026-10-08), spread by
``SeedSequence([SEED, tag, …])``; the bootstrap's is ``[SEED, 6, cell]``.

Usage::

    plan --calendar C --out plan.json
    count --plan plan.json
    packs --plan plan.json --records DIR --packs N [--first K]
    task --plan plan.json --index k --out DIR
    compose --plan plan.json --records DIR --out result.json [--first K]

References
----------
- ``docs/drafts/outcome1_joint_reach_design.md`` (the design, cells, cost and reading rule; Part
  9.5, V3's change of 2026-12-09 and the pilot's offsets that prompted it; Part 10, the field cell
  and the read-once switch).
- ``docs/pre_registration.md`` §5.3, §6.1-§6.7, §6.8.6, §7.2, §7.4, §7.6, §7.7, §9.2.
- ``scripts/study1_parity_tree.py`` (R35: Phase 3/5, the gate, the locus, the classification) and
  ``scripts/study1_outcome1_joint_probe.py`` (the plant's segments and Matheron's derivation).
- ``docs/phase3_diagnostics.md`` 2026-11-23 (the period floors), ``docs/phase4_diagnostics.md``
  2026-09-20 and 2026-10-09 (the exact kNN, M3's netvar plant).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint_probe as probe
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.anomaly.enrichment import EventWindow, aggregate_event_arms
from gcpsig.anomaly.scan import STRIDE_SECONDS
from gcpsig.controls.anchor import GCP_ANCHOR_XI0
from gcpsig.controls.phase4_control_run import (
    MAIN_SET_DAYS,
    MAIN_SET_START,
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_fields import ControlGrid, production_keep_mask
from gcpsig.controls.phase4_knn_archives import (
    BLOCKS_PER_WINDOW,
    archive_scores,
    knn_scores,
    monomial_block_sums,
    whitener,
    window_z,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import blobs_at, source_state
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.controls.runners.phase4_enrichment_control import load_calendar
from gcpsig.eventset.matching import Occupancy
from gcpsig.paths.polynomial_feature import feature_span
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised import period_rule as pr

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
Mask = npt.NDArray[np.bool_]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026120741
N_EGGS: Final[int] = ptree.N_EGGS
TILE: Final[int] = ptree.TILE
MARGIN: Final[int] = ptree.MARGIN
STRIDE: Final[int] = STRIDE_SECONDS
SECONDS_PER_DAY: Final[int] = 86_400
WEEK: Final[int] = 7 * SECONDS_PER_DAY
#: Blocks before the main set's first that a read may reach (a week): keys stay non-negative.
KEY_LEAD: Final[int] = WEEK // STRIDE
#: §9.2's ρ* as a multiple of the claim, ρ*/ρ_w = 4.11/5.43 (the design note's Part 1.2).
M_STAR: Final[float] = 0.757
#: (cell, shape, multiple), in the order the cells are keyed.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("window_1", "window", 1.0),
    ("spread_1", "spread", 1.0),
    ("window_star", "window", M_STAR),
    ("spread_star", "spread", M_STAR),
)
CELL_NAMES: Final[tuple[str, ...]] = tuple(c[0] for c in CELLS)
NULL: Final[str] = "null"
#: The field cell (the design note's Part 10, 2026-12-12): ξ₀, the GCP's measured pair correlation,
#: at every registered second, once where events overlap. It lies outside :data:`CELLS`, so the
#: plan, its digest and every default path are the joint run's; a run reads it only by naming it
#: (:func:`selected`). Its index, 5, the next after the five, keys its tree seeds by the joint
#: run's own scheme, and every other draw (Z₀, ε, the keep mask, the baselines) is keyed by the
#: replicate and the block alone, so adding it moves no other cell's draws.
FIELD: Final[str] = "field_xi0"
EXTRA_CELLS: Final[tuple[tuple[str, str, float], ...]] = ((FIELD, "field", 1.0),)
ALL_CELLS: Final[tuple[tuple[str, str, float], ...]] = CELLS + EXTRA_CELLS
ALL_CELL_NAMES: Final[tuple[str, ...]] = tuple(c[0] for c in ALL_CELLS)
REPLICATES: Final[int] = 400
BASELINES_PER_EVENT: Final[int] = 10
#: §6.6's decision level.
ALPHA_P4: Final[float] = 0.01
#: The period floors R35 read (``results/study1_parity_tree_2026-11-23/vanda/tree/plan.json``;
#: ``docs/phase3_diagnostics.md`` 2026-11-23); the central ones are the tree's.
PERIOD_FLOORS: Final[Mapping[str, float]] = {
    "test_a_even": 4.528215839110644e-06,
    "test_a_odd": 7.402524627216335e-06,
    "test_c": 0.5240952711296104,
    "phase5": 0.001436959505741605,
}
#: R35's "Outcome 1 or 4" share at 1x, 400 sets each (S3).
R35_R2: Final[Mapping[str, tuple[int, int]]] = {"window_1": (337, 400), "spread_1": (329, 400)}
# The reading rule.
N_SHIFTS: Final[int] = 834
HEADLINE_EVENTS: Final[int] = 429
DERIVATION_TOL: Final[float] = 1e-9
SCORED_REPLICATES: Final[int] = 3
#: V3's fields read exactly: the three p's, the decision and the shift count (the design note's
#: Part 4: "matches exactly").
V3_EXACT: Final[tuple[str, ...]] = ("p", "p_full", "p_central", "significant", "n_shifts")
#: V3's fields read to :data:`V3_RTOL`: the two statistics, float sums whose order follows the
#: CPU's SIMD dispatch (the design note's Part 9.5, 2026-12-09). A field in neither is a miss.
V3_STATISTICS: Final[tuple[str, ...]] = ("t_full", "t_central")
#: The pilot's statistics recomputed within 3.0e-15 of the stored ones (relative), on another CPU.
V3_RTOL: Final[float] = 1e-12
BOOTSTRAP: Final[int] = 10_000
SE_FLAG: Final[float] = 3.0
#: §7.7's order of reading Outcome 1's conjuncts.
CONJUNCTS: Final[tuple[str, ...]] = ("verdict", "gate", "locus", "phase5", "phase4")
# Seed tags.
_TAG_Z: Final[int] = 1
_TAG_EPS: Final[int] = 2
_TAG_KEEP: Final[int] = 3
_TAG_BASELINE: Final[int] = 4
_TAG_TREE: Final[int] = 5
_TAG_BOOT: Final[int] = 6
KINDS: Final[tuple[str, str]] = ("p3", "p4")
# The task code.
#: The commit whose ``src/`` and drivers computed every task record: the Atlas job's
#: ``PRECOMMIT_SHA`` (``scripts/hpc/calibration/study1_outcome1_joint.pbs``).
TASK_CODE: Final[str] = "d93510a1"
#: The drivers a task ran, this file and every ``scripts/`` module it imports, transitively: the
#: job's ``SCRIPT`` and ``DRIVERS``, compared with ``src/`` at :data:`TASK_CODE`.
TASK_DRIVERS: Final[tuple[str, ...]] = (
    "scripts/study1_outcome1_joint.py",
    "scripts/study1_outcome1_joint_probe.py",
    "scripts/study1_parity_tree.py",
    "scripts/study1_period_tree.py",
    "scripts/study1_period_rule.py",
    "scripts/study1_parity_rule.py",
    "scripts/study1_tree_power.py",
)
_FULL_SHA: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{40}")


def v4_limit(n: int) -> int:
    """Return V4's most null Outcome-1 replicates of ``n``: 3 of 1,100, scaled down."""
    return (3 * n) // 1_100


# ---------------------------------------------------------------------------
# The archive
# ---------------------------------------------------------------------------


def _key(block: int) -> int:
    if block < -KEY_LEAD:
        raise ValueError(f"block {block} lies more than a week before the main set")
    return block + KEY_LEAD


class Archive:
    """One replicate's synthetic archive: each 300-s block's network z and egg noise, by its key."""

    def __init__(self, rep: int) -> None:
        self.rep = rep

    def z0(self, first_block: int, n_blocks: int) -> F64:
        """Return the null network z of ``n_blocks`` blocks from ``first_block``, per second."""
        out = np.empty(n_blocks * STRIDE)
        for i in range(n_blocks):
            seq = np.random.SeedSequence([SEED, _TAG_Z, self.rep, _key(first_block + i)])
            out[i * STRIDE : (i + 1) * STRIDE] = np.random.default_rng(seq).standard_normal(STRIDE)
        return out

    def eps(self, first_block: int, n_blocks: int) -> F64:
        """Return the eggs' noise ε of ``n_blocks`` blocks, ``(seconds, eggs)``."""
        out = np.empty((n_blocks * STRIDE, N_EGGS))
        for i in range(n_blocks):
            seq = np.random.SeedSequence([SEED, _TAG_EPS, self.rep, _key(first_block + i)])
            out[i * STRIDE : (i + 1) * STRIDE] = np.random.default_rng(seq).standard_normal(
                (STRIDE, N_EGGS)
            )
        return out


class Plant:
    """A cell's netvar excess a(t) = (N − 1)ρ(t): its segments' levels, added where they overlap."""

    def __init__(self, segments: Sequence[tuple[int, int, float]]) -> None:
        edges = sorted({a for a, _, _ in segments} | {b for _, b, _ in segments})
        where = {t: i for i, t in enumerate(edges)}
        level = np.zeros(len(edges))
        cover = np.zeros(len(edges), dtype=np.int64)
        for a, b, v in segments:
            if not b > a or not v >= 0.0:
                raise ValueError(f"a segment is [a, b) with b > a and a level ≥ 0; got {a, b, v}")
            level[where[a]] += v
            level[where[b]] -= v
            cover[where[a]] += 1
            cover[where[b]] -= 1
        self.edges = np.asarray(edges, dtype=np.int64)
        # Each piece [edges[i], edges[i + 1]) at its level, exactly zero where nothing covers it.
        self.level = np.where(np.cumsum(cover) > 0, np.cumsum(level), 0.0)

    def excess(self, first: int, n: int) -> F64:
        """Return a(t) for the ``n`` seconds from ``first``."""
        if self.edges.size == 0:
            return np.zeros(n)
        i = np.searchsorted(self.edges, np.arange(first, first + n), side="right") - 1
        out: F64 = np.where(i >= 0, self.level[np.maximum(i, 0)], 0.0)
        return out

    def blocks(self, n_blocks: int) -> I64:
        """Return the blocks of ``[0, n_blocks)`` the plant touches, ascending."""
        touched: set[int] = set()
        for i in np.flatnonzero(self.level > 0.0):
            a, b = int(self.edges[i]), int(self.edges[i + 1])
            touched.update(range(max(a, 0) // STRIDE, min((b - 1) // STRIDE, n_blocks - 1) + 1))
        return np.asarray(sorted(touched), dtype=np.int64)

    def digest(self) -> str:
        """Return a sha256 of the plant's pieces, its edges and their levels, as a record names it."""
        h = hashlib.sha256()
        h.update(np.ascontiguousarray(self.edges, dtype=np.int64).tobytes())
        h.update(np.ascontiguousarray(self.level, dtype=np.float64).tobytes())
        return h.hexdigest()


def network_z(archive: Archive, plant: Plant, first: int, n: int) -> tuple[F64, F64]:
    """Return the cell's network z, Z_c = √(1 + a) · Z₀, and its excess, at ``n`` seconds from ``first``."""
    b0, b1 = first // STRIDE, (first + n - 1) // STRIDE
    lo = first - b0 * STRIDE
    a = plant.excess(first, n)
    return np.sqrt(1.0 + a) * archive.z0(b0, b1 - b0 + 1)[lo : lo + n], a


def egg_trial_sums(archive: Archive, plant: Plant, first: int, n: int) -> tuple[F32, float]:
    """Return the eggs' trial sums at ``n`` seconds from ``first``, and how far they miss Z_c.

    Matheron's derivation (``probe.derive_eggs``) of the eggs from the cell's network z, with ε the
    archive's noise at those seconds; the miss is max |Σ z_i/√N − Z_c| before the float32 sums.
    """
    b0, b1 = first // STRIDE, (first + n - 1) // STRIDE
    lo = first - b0 * STRIDE
    z_net, a = network_z(archive, plant, first, n)
    eps = archive.eps(b0, b1 - b0 + 1)[lo : lo + n]
    z = probe.derive_eggs(z_net, a / (N_EGGS - 1), eps)
    miss = float(np.max(np.abs(z.sum(axis=1) / math.sqrt(N_EGGS) - z_net))) if n else 0.0
    return np.asarray(100.0 + math.sqrt(50.0) * z, dtype=np.float32), miss


def field_segments(
    calendar: Sequence[EventWindow], multiple: float
) -> list[tuple[int, int, float]]:
    """Return the field's segments: the excess (N − 1) · multiple · ξ₀ on the windows' union.

    Each calendar row ``[start, end)`` in seconds from the main set's start, as the probe's
    ``effect_segments`` reads it; rows that overlap or abut are merged, so the excess is the field's
    once at every registered second, however many events register it (the design note's Part 10.1),
    where the budget shapes add.
    """
    rows = sorted((_sec(w.start), _sec(w.end)) for w in calendar)
    merged: list[list[int]] = []
    for a, b in rows:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    level = (N_EGGS - 1) * multiple * GCP_ANCHOR_XI0
    return [(a, b, level) for a, b in merged]


def plants(
    calendar: Sequence[EventWindow], cells: Sequence[tuple[str, str, float]] = CELLS
) -> tuple[Plant, ...]:
    """Return each cell's plant, in ``cells``' order (the null cell's plants nothing).

    By default the five of :data:`CELLS`, as every stored record's tasks built them;
    :data:`ALL_CELLS` adds the field.
    """
    out = []
    for _, shape, multiple in cells:
        if shape == "null":
            segments: list[tuple[int, int, float]] = []
        elif shape == "field":
            segments = field_segments(calendar, multiple)
        else:
            segments = probe.effect_segments(calendar, shape, multiple, MAIN_SET_START)
        out.append(Plant(segments))
    return tuple(out)


def selected(cells: Sequence[str] | None) -> tuple[str, ...]:
    """Return the cells a run reads, in :data:`ALL_CELLS`' order: the five when none are named.

    Raises
    ------
    ValueError
        If a cell is not one of :data:`ALL_CELLS`, is named twice, or none is named.
    """
    if cells is None:
        return CELL_NAMES
    names = list(cells)
    unknown = sorted(set(names) - set(ALL_CELL_NAMES))
    if unknown or len(set(names)) != len(names) or not names:
        raise ValueError(f"a selection names each of {list(ALL_CELL_NAMES)} once; got {names}")
    return tuple(n for n in ALL_CELL_NAMES if n in names)


# ---------------------------------------------------------------------------
# Absolute geometry
# ---------------------------------------------------------------------------


def _sec(t: Any) -> int:
    seconds: float = (t - MAIN_SET_START).total_seconds()
    return round(seconds)


class _EveryDay:
    """Every day held: the synthetic archive has no gap."""

    def __contains__(self, day: object) -> bool:
        return True


def absolute_geometry(
    calendar: Sequence[EventWindow], rejected: Sequence[EventWindow], n_days: int = MAIN_SET_DAYS
) -> dict[str, Any]:
    """Return where every block, shadow and baseline of the plan lies in the archive.

    Each event's blocks are its registered windows' tiles, as ``period.schedules`` cuts them, with
    their margins, as ``[first, seconds]`` from the main set's start. Checked against production:
    the tiles against ``schedule_tile_starts``, §5.3's window against ``centred_window_start``.

    Raises
    ------
    ValueError
        If a block or §5.3's window is not where production places it.
    """
    schedules = period.schedules(calendar)
    occupancy = Occupancy(
        (round(w.start.timestamp()), round(w.end.timestamp())) for w in (*calendar, *rejected)
    )
    origin_unix = round(MAIN_SET_START.timestamp())
    n_seconds = n_days * SECONDS_PER_DAY
    one = timedelta(seconds=1)
    blocks, central, shadows, bases = [], [], [], []
    margin_registered = 0
    for schedule, (event_id, windows) in zip(
        schedules, probe.by_event(calendar).items(), strict=True
    ):
        if schedule.event_id != event_id:
            raise ValueError(f"event {event_id} is not schedule {schedule.event_id}")
        rows = []
        for window, block in zip(windows, schedule.blocks, strict=True):
            length = _sec(window.end) - _sec(window.start)
            lead = length // 2 - (TILE * block.tiles) // 2
            rows.append((_sec(window.start) + lead - MARGIN, TILE * block.tiles + 2 * MARGIN))
        if any(f - rows[0][0] != b.offset for (f, _), b in zip(rows, schedule.blocks, strict=True)):
            raise ValueError(f"event {event_id}: a block is not at its schedule's offset")
        tile_starts = pr.schedule_tile_starts([(w.start, w.end - one) for w in windows])
        ours = [
            f + MARGIN + TILE * t
            for (f, _), b in zip(rows, schedule.blocks, strict=True)
            for t in range(b.tiles)
        ]
        if ours != [_sec(t) for t in tile_starts]:
            raise ValueError(f"event {event_id}: the tiles are not production's")
        c = rows[schedule.central_block][0] + MARGIN + schedule.central_first
        if c != _sec(centred_window_start([(w.start, w.end - one) for w in windows], TILE)):
            raise ValueError(f"event {event_id}: §5.3's window is not production's")
        weeks = pr.shadow_weeks(tile_starts, occupancy=occupancy, held_days=_EveryDay())
        if weeks is not None:
            for k in weeks:
                for f, n in rows:
                    a = origin_unix + f + k * WEEK
                    margin_registered += sum(
                        occupancy.overlaps(t, t + 1)
                        for t in (*range(a, a + MARGIN), *range(a + n - MARGIN, a + n))
                    )
        # Baselines: §5.3's window moved by whole weeks, its read (margins included) inside the
        # main set and clear of every registered second.
        lo = -((c - MARGIN) // WEEK)
        hi = (n_seconds - (c + TILE + MARGIN)) // WEEK
        out = [
            k
            for k in range(lo, hi + 1)
            if k == 0
            or occupancy.overlaps(
                origin_unix + c - MARGIN + k * WEEK, origin_unix + c + TILE + MARGIN + k * WEEK
            )
        ]
        blocks.append([list(r) for r in rows])
        central.append(c)
        shadows.append(None if weeks is None else list(weeks))
        bases.append({"lo": lo, "hi": hi, "out": out})
    return {
        "blocks": blocks,
        "central": central,
        "shadow_weeks": shadows,
        "baseline_weeks": bases,
        "events_without_five_shadows": [
            s.event_id for s, w in zip(schedules, shadows, strict=True) if w is None
        ],
        "shadow_margin_registered_seconds": margin_registered,
    }


@dataclass(frozen=True)
class Geometry:
    """The plan's absolute geometry, read back."""

    blocks: tuple[tuple[tuple[int, int], ...], ...]
    central: tuple[int, ...]
    shadow_weeks: tuple[tuple[int, ...] | None, ...]
    baseline_weeks: tuple[tuple[int, ...], ...]

    @property
    def period_events(self) -> tuple[int, ...]:
        """The schedules the period rule reads: those with five shadows."""
        return tuple(e for e, w in enumerate(self.shadow_weeks) if w is not None)


def read_geometry(raw: Mapping[str, Any]) -> Geometry:
    """Return the plan's absolute geometry."""
    a = raw["absolute"]

    def weeks(b: Mapping[str, Any]) -> tuple[int, ...]:
        out = {int(k) for k in b["out"]}
        return tuple(k for k in range(int(b["lo"]), int(b["hi"]) + 1) if k not in out)

    return Geometry(
        blocks=tuple(tuple((int(f), int(n)) for f, n in ev) for ev in a["blocks"]),
        central=tuple(int(c) for c in a["central"]),
        shadow_weeks=tuple(
            None if w is None else tuple(int(k) for k in w) for w in a["shadow_weeks"]
        ),
        baseline_weeks=tuple(weeks(b) for b in a["baseline_weeks"]),
    )


# ---------------------------------------------------------------------------
# The source the tree reads
# ---------------------------------------------------------------------------


class JointSource:
    """The parity tree's draws, read from one replicate's archive (``ptree.Source``)."""

    def __init__(
        self,
        geometry: Geometry,
        tree_geometry: tree.Geometry,
        rep: int,
        cell_plants: Sequence[Plant],
    ) -> None:
        self.geometry, self.tree_geometry, self.rep = geometry, tree_geometry, rep
        self.archive = Archive(rep)
        self.plants = tuple(cell_plants)
        self.null = Plant([])
        self.period_events: tuple[int, ...] | None = geometry.period_events
        rng = np.random.default_rng(np.random.SeedSequence([SEED, _TAG_BASELINE, rep]))
        self.baseline_starts = tuple(
            tuple(
                c + WEEK * int(k)
                for k in rng.choice(np.asarray(weeks), BASELINES_PER_EVENT, replace=False)
            )
            for c, weeks in zip(geometry.central, geometry.baseline_weeks, strict=True)
        )
        self.max_miss = 0.0
        self.seconds_read = 0

    def _read(self, plant: Plant, first: int, n: int) -> F32:
        sums, miss = egg_trial_sums(self.archive, plant, first, n)
        self.max_miss = max(self.max_miss, miss)
        self.seconds_read += n
        return sums

    def index(self, name: str) -> int:
        """Return the cell's place in :data:`ALL_CELLS`: the five's in :data:`CELLS`, then the field."""
        return ALL_CELL_NAMES.index(name)

    def seq(self, *parts: int) -> np.random.SeedSequence:
        """Return ``SeedSequence([SEED, 5, replicate, *parts])``."""
        return np.random.SeedSequence([SEED, _TAG_TREE, self.rep, *parts])

    def event(self, cell: int, e: int, k: int) -> F32:
        """Return event ``e``'s block ``k`` in the cell's archive."""
        first, n = self.geometry.blocks[e][k]
        return self._read(self.plants[cell], first, n)

    def shadow(self, j: int, e: int, k: int) -> F32:
        """Return the block moved by the event's j-th shadow week, in the null archive."""
        weeks = self.geometry.shadow_weeks[e]
        if weeks is None:
            raise ValueError(f"schedule {e} has no shadows: the period rule does not read it")
        first, n = self.geometry.blocks[e][k]
        return self._read(self.null, first + WEEK * weeks[j], n)

    def baselines(
        self,
        offset: int,
        duration: int,
        seed_seq: np.random.SeedSequence,
        *,
        with_triples: bool,
    ) -> tuple[F64, F64 | None]:
        """Return the baselines' features, each window moved by ``offset``, event by event."""
        starts = [s + offset for event in self.baseline_starts for s in event]
        size = self.tree_geometry.chunk_size
        features, triples = [], []
        for c in range(0, len(starts), size):
            sums = np.stack([self._read(self.null, s, duration) for s in starts[c : c + size]])
            f, t = tree.window_features(sums, self.tree_geometry, with_triples=with_triples)
            features.append(f)
            if t is not None:
                triples.append(t)
        return np.concatenate(features), (np.concatenate(triples) if with_triples else None)


# ---------------------------------------------------------------------------
# Phase 4
# ---------------------------------------------------------------------------


def grid(raw: Mapping[str, Any]) -> ControlGrid:
    """Return the plan's grid: the main set's days from its start."""
    return ControlGrid(MAIN_SET_START, int(raw["n_days"]))


def null_coordinates(archive: Archive, n_blocks: int) -> F64:
    """Return every block's span coordinates in the null archive, a day at a time."""
    projection = feature_span().projection
    per_day = SECONDS_PER_DAY // STRIDE
    out = np.empty((n_blocks, projection.shape[1]))
    for b in range(0, n_blocks, per_day):
        nb = min(per_day, n_blocks - b)
        out[b : b + nb] = monomial_block_sums(archive.z0(b, nb)) @ projection
    return out


def planted_coordinates(archive: Archive, plant: Plant, null: F64) -> tuple[F64, I64]:
    """Return the planted archive's coordinates and the blocks the plant touched."""
    projection = feature_span().projection
    touched = plant.blocks(null.shape[0])
    out = null.copy()
    if touched.size == 0:
        return out, touched
    runs = np.split(touched, np.flatnonzero(np.diff(touched) > 1) + 1)
    for run in runs:
        b0, nb = int(run[0]), int(run.size)
        z, _ = network_z(archive, plant, b0 * STRIDE, nb * STRIDE)
        out[b0 : b0 + nb] = monomial_block_sums(z) @ projection
    return out, touched


def keep_mask(rep: int, n_windows: int) -> npt.NDArray[np.bool_]:
    """Return production's keep mask for the replicate."""
    mask: npt.NDArray[np.bool_] = production_keep_mask(
        n_windows, np.random.default_rng(np.random.SeedSequence([SEED, _TAG_KEEP, rep]))
    )
    return mask


def run_phase4(
    raw: Mapping[str, Any], rep: int, cells: Sequence[str] | None = None
) -> tuple[dict[str, Any], dict[str, F64]]:
    """Run one replicate's Phase 4: the null once, each planted cell exactly and by the shortcut.

    ``cells`` selects the cells read (:func:`run_phase4_selected`); by default the five, by the
    path every stored record ran.
    """
    if cells is not None:
        return run_phase4_selected(raw, rep, selected(cells))
    calendar = plan_calendar(raw)
    headline = aggregate_event_arms(calendar).headline
    g = grid(raw)
    laps = probe._Laps()
    archive = Archive(rep)
    null = null_coordinates(archive, g.n_windows)
    laps("generate_null")
    keep = keep_mask(rep, g.n_windows)
    n_fit = g.n_windows - (BLOCKS_PER_WINDOW - 1)
    holdout = np.flatnonzero(~keep[:n_fit]).astype(np.int64)
    scores0 = archive_scores(null, keep)
    laps("fit_and_score_null")
    mu0, w0, corpus0 = whitener(window_z(null, holdout))
    laps("shortcut_corpus")
    by_cell: dict[str, Any] = {NULL: {"exact": probe._p(g, scores0, keep, headline)}}
    laps("aggregate")
    scores = {NULL: scores0}
    for (name, shape, _), plant in zip(CELLS, plants(calendar), strict=True):
        if shape == "null":
            continue
        planted, touched = planted_coordinates(archive, plant, null)
        laps("plant")
        windows = np.unique(
            np.concatenate([touched - o for o in range(BLOCKS_PER_WINDOW)]).clip(0, g.n_windows - 1)
        )
        rescore = windows[keep[windows]]
        short = scores0.copy()
        short[rescore] = knn_scores((window_z(planted, rescore) - mu0) @ w0, corpus0)
        laps("shortcut")
        exact = archive_scores(planted, keep)
        laps("exact")
        by_cell[name] = {
            "exact": probe._p(g, exact, keep, headline),
            "shortcut": probe._p(g, short, keep, headline),
            "touched_blocks": int(touched.size),
            "rescored_windows": int(rescore.size),
        }
        laps("aggregate")
        scores[name] = exact
    row = {
        "replicate": rep,
        "cells": by_cell,
        "n_windows": g.n_windows,
        "n_scored": int(keep.sum()),
        "n_holdout": int(holdout.size),
        "headline_events": len({w.event_id for w in headline}),
        "seconds": laps.laps,
    }
    return row, scores


def run_phase4_selected(
    raw: Mapping[str, Any], rep: int, names: Sequence[str]
) -> tuple[dict[str, Any], dict[str, F64]]:
    """Run one replicate's Phase 4 on the cells ``names`` holds (:func:`selected`'s).

    :func:`run_phase4`'s steps, on its keys: each planted cell's archive planted and refitted
    exactly. The null is scored, and M3's shortcut read, only where the null is selected, since
    the shortcut re-scores against the null's corpus. The row names each cell's plant by digest.
    """
    calendar = plan_calendar(raw)
    headline = aggregate_event_arms(calendar).headline
    g = grid(raw)
    laps = probe._Laps()
    archive = Archive(rep)
    null = null_coordinates(archive, g.n_windows)
    laps("generate_null")
    keep = keep_mask(rep, g.n_windows)
    n_fit = g.n_windows - (BLOCKS_PER_WINDOW - 1)
    holdout = np.flatnonzero(~keep[:n_fit]).astype(np.int64)
    cells: dict[str, Any] = {}
    scores: dict[str, F64] = {}
    scored = NULL in names
    if scored:
        scores0 = archive_scores(null, keep)
        laps("fit_and_score_null")
        mu0, w0, corpus0 = whitener(window_z(null, holdout))
        laps("shortcut_corpus")
        cells[NULL] = {"exact": probe._p(g, scores0, keep, headline)}
        laps("aggregate")
        scores[NULL] = scores0
    cell_plants = plants(calendar, ALL_CELLS)
    for (name, shape, _), plant in zip(ALL_CELLS, cell_plants, strict=True):
        if shape == "null" or name not in names:
            continue
        planted, touched = planted_coordinates(archive, plant, null)
        laps("plant")
        windows = np.unique(
            np.concatenate([touched - o for o in range(BLOCKS_PER_WINDOW)]).clip(0, g.n_windows - 1)
        )
        rescore = windows[keep[windows]]
        cell: dict[str, Any] = {}
        if scored:
            short = scores0.copy()
            short[rescore] = knn_scores((window_z(planted, rescore) - mu0) @ w0, corpus0)
            laps("shortcut")
        exact = archive_scores(planted, keep)
        laps("exact")
        cell["exact"] = probe._p(g, exact, keep, headline)
        if scored:
            cell["shortcut"] = probe._p(g, short, keep, headline)
        cell |= {"touched_blocks": int(touched.size), "rescored_windows": int(rescore.size)}
        laps("aggregate")
        cells[name] = cell
        scores[name] = exact
    row = {
        "replicate": rep,
        "cells": cells,
        "n_windows": g.n_windows,
        "n_scored": int(keep.sum()),
        "n_holdout": int(holdout.size),
        "headline_events": len({w.event_id for w in headline}),
        "seconds": laps.laps,
        "plants": {
            n: p.digest() for (n, _, _), p in zip(ALL_CELLS, cell_plants, strict=True) if n in names
        },
    }
    return row, scores


# ---------------------------------------------------------------------------
# Phase 3
# ---------------------------------------------------------------------------


def tree_plan(raw: Mapping[str, Any], cells: Sequence[str] = CELL_NAMES) -> stage2.Plan:
    """Return the tree's plan: the calendar's schedules, every replicate holding ``cells``.

    By default the five cells, as every stored record's set held them.
    """
    schedules = tuple(
        period.Schedule(
            event_id=int(x["event_id"]),
            year=int(x["year"]),
            registered_seconds=int(x["registered_seconds"]),
            blocks=tuple(
                period.Block(
                    int(b["tiles"]),
                    int(b["offset"]),
                    (int(b["registered"][0]), int(b["registered"][1])),
                )
                for b in x["blocks"]
            ),
            central_block=int(x["central_block"]),
        )
        for x in raw["schedules"]
    )
    return stage2.Plan(
        stage="tree",
        schedules=schedules,
        extents=tuple(tuple((int(a), int(b)) for a, b in ev) for ev in raw["extents"]),
        sets=tuple(tuple(cells) for _ in range(int(raw["replicates"]))),
        floors=dict(raw["floors"]),
        geometry=tree.Geometry(**raw["geometry"]),
    )


def run_phase3(
    raw: Mapping[str, Any],
    rep: int,
    cells: Sequence[str] | None = None,
    kept: Sequence[Mask] | None = None,
    period_only: Sequence[str] = (),
) -> dict[str, Any]:
    """Run one replicate's Phase 3, Phase 5, gate and locus: the tree's set, read from the archive.

    By default the five cells by the parity tree's ``run_set``, the path every stored record ran.
    ``cells`` selects the cells read (:func:`selected`; the field among them), and the row then names
    each one's plant by its digest. ``kept``, the read-once switch (the design note's Part 10.3),
    reads the period rule's side from the tiles it keeps, one mask a period schedule
    (:func:`run_set_read_once`), with each ``period_only`` cell's period reading beside them.

    Raises
    ------
    ValueError
        If a selection is not :func:`selected`'s, or ``period_only`` is named without ``kept``.
    """
    names = selected(cells)
    plan = tree_plan(raw, names)
    calendar = plan_calendar(raw)
    cell_plants = plants(calendar) if cells is None else plants(calendar, ALL_CELLS)
    source = JointSource(read_geometry(raw), plan.geometry, rep, cell_plants)
    if kept is None:
        if period_only:
            raise ValueError("a period-only cell is read by the read-once reading alone")
        row = ptree.run_set(plan, "plain", rep, source=source)
    else:
        row = run_set_read_once(plan, rep, source, kept, cells=names, period_only=period_only)
    row["replicate"] = row.pop("set")
    row["derivation"] = {"max_miss": source.max_miss, "seconds_read": source.seconds_read}
    if cells is not None:
        row["plants"] = {n: cell_plants[source.index(n)].digest() for n in (*names, *period_only)}
    return row


# ---------------------------------------------------------------------------
# The read-once switch (the design note's Part 10.3)
# ---------------------------------------------------------------------------


def kept_plan(pplan: stage2.Plan, kept: Sequence[Mask], live: Sequence[int]) -> stage2.Plan:
    """Return the period plan's ``live`` schedules, each block holding the tiles ``kept`` keeps of it.

    ``ptree.period_groups`` and the readings after it weigh a schedule by its tiles
    (``n_tiles``); here that is its kept count, as production's ``block_sums`` counts the tiles it
    reads. A schedule the pass empties is not ``live`` and leaves the rule.
    """
    schedules = []
    for e in live:
        schedule = pplan.schedules[e]
        mask = np.asarray(kept[e], dtype=bool)
        edges = np.cumsum([0, *(b.tiles for b in schedule.blocks)])
        schedules.append(
            replace(
                schedule,
                blocks=tuple(
                    replace(b, tiles=int(mask[a:z].sum()))
                    for b, (a, z) in zip(schedule.blocks, pairwise(edges), strict=True)
                ),
            )
        )
    return replace(pplan, schedules=tuple(schedules), extents=tuple(pplan.extents[e] for e in live))


def read_tiles(
    pplan: stage2.Plan,
    draw: Callable[[int, int], F32],
    kept: Sequence[Mask],
    live: Sequence[int],
    *,
    offset: int = 0,
    duration: int = TILE,
    with_triples: bool = False,
    drop_egg: int | None = None,
    every_tile: bool = False,
) -> tuple[stage2.ScheduleStats, stage2.ScheduleStats | None]:
    """Return the ``live`` schedules' kept tiles' stats and, with ``every_tile``, every tile's.

    One read: each block is drawn once and its tiles' features computed once, by
    ``ptree.schedule_stats``' own steps (``tile_windows``, the egg dropped, ``window_features``).
    The kept stats sum the rows ``kept[e]`` holds, over the ``live`` schedules in their order, with
    their squares by group, triples and mean over the kept count. With ``every_tile`` every
    schedule is read, and ``ptree.schedule_stats``' sums over every tile come back beside them;
    otherwise only the live schedules are read. A schedule whose every tile is kept reads its rows
    as they are, so with nothing taken out both are ``ptree.schedule_stats``' byte for byte.
    """
    dim = ptree.SLICES[-1][1]
    groups = len(ptree.SLICES)
    n = len(pplan.schedules)
    where = {e: i for i, e in enumerate(live)}
    if list(live) != sorted(where) or len(where) != len(live):
        raise ValueError("the live schedules are each named once, in the plan's order")
    k_sums, k_squares = np.zeros((len(live), dim)), np.zeros((len(live), groups))
    counts = np.zeros(len(live))
    k_triples: list[F64] = []
    a_sums, a_squares = np.zeros((n, dim)), np.zeros((n, groups))
    a_triples: list[F64] = []
    for e in range(n) if every_tile else live:
        schedule = pplan.schedules[e]
        rows, tris = [], []
        for k, block in enumerate(schedule.blocks):
            windows = stage2.tile_windows(draw(e, k), block.tiles, offset, duration)
            if drop_egg is not None:
                windows = np.ascontiguousarray(np.delete(windows, drop_egg, axis=2))
            features, tri = tree.window_features(windows, pplan.geometry, with_triples=with_triples)
            rows.append(features)
            if tri is not None:
                tris.append(tri)
        stacked = np.concatenate(rows)
        triples = np.concatenate(tris) if tris else None
        if every_tile:
            a_sums[e] = stacked.sum(axis=0)
            a_squares[e] = period.level_squares(stacked[:, ptree.ORDER], ptree.SLICES)
            if triples is not None:
                a_triples.append(triples)
        if e in where:
            i = where[e]
            mask = np.asarray(kept[e], dtype=bool)
            read = stacked if mask.all() else stacked[mask]
            k_sums[i] = read.sum(axis=0)
            k_squares[i] = period.level_squares(read[:, ptree.ORDER], ptree.SLICES)
            counts[i] = read.shape[0]
            if triples is not None:
                k_triples.append(triples if mask.all() else triples[mask])
    kept_stats = stage2.ScheduleStats(k_sums, k_squares, k_sums / counts[:, None], k_triples)
    if not every_tile:
        return kept_stats, None
    tiles = np.asarray([s.n_tiles for s in pplan.schedules], dtype=np.float64)
    return kept_stats, stage2.ScheduleStats(a_sums, a_squares, a_sums / tiles[:, None], a_triples)


def _test_c(x: F64, y: F64, **kw: Any) -> Any:
    """Return production's Test C on features, looked up on the parity tree at call time.

    ``run_set`` calls the name its module imported, so a stand-in for it (the tests') reaches both
    readings only if this one reads that same name.
    """
    return vars(ptree)["run_test_c_on_features"](x, y, **kw)


def run_set_read_once(
    plan: stage2.Plan,
    rep: int,
    source: JointSource,
    kept: Sequence[Mask],
    *,
    cells: Sequence[str],
    period_only: Sequence[str] = (),
) -> dict[str, Any]:
    """Return ``ptree.run_set``'s set with §5.3's read-once rule in the period reading.

    ``run_set``'s own steps, in its order and on its seeds, with one change: the period side reads
    each period schedule's tiles that ``kept`` keeps (one mask a schedule of the source's
    ``period_events``, over its tiles in order), from one read (:func:`read_tiles`), weighs a
    schedule by its kept count and leaves out one with none (:func:`kept_plan`). That covers Test
    A's period statistic and its p's, Test B, the period Phase 5 and Test C, Test D's moved
    period readings, the period gate and the period locus; the central rule, its baselines and
    every seed are ``run_set``'s. With every position kept it is ``run_set``'s set byte for byte.

    Beside the cells: ``every_tile``, each cell's period Test A and Test B over every tile from
    the same features and seed, the harness's reading before the rule; and ``period_only``, a
    cell's period reading alone, read-once (with its Test C AUC, which Test C's null pool reads)
    and over every tile.

    References
    ----------
    - ``docs/pre_registration.md`` §5.3, item 2 ("A tile is read once"; amendment 2026-12-09,
      seventh entry).
    - ``docs/drafts/outcome1_joint_reach_design.md`` Part 10.3 (where the rule applies, the one
      read, Test C's pool) and ``docs/drafts/outcome1_null_period_diagnosis.md`` Part 6 (arm AA_RO,
      the rule on Test A and Test B, which X5 reads this against).

    Raises
    ------
    ValueError
        If ``kept`` is not one mask over each period schedule's tiles, or a period-only cell is
        also a cell.
    """
    src = source
    geometry = plan.geometry
    depth = geometry.depth
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    def int_seed(*parts: int) -> int:
        return int(src.seq(*parts).generate_state(1, dtype=np.uint32)[0])

    if set(cells) & set(period_only):
        raise ValueError(f"{sorted(set(cells) & set(period_only))} named both ways")
    rows = tuple(range(len(plan.schedules))) if src.period_events is None else src.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    if len(kept) != len(rows) or any(
        np.asarray(m).shape != (s.n_tiles,) for m, s in zip(kept, pplan.schedules, strict=True)
    ):
        raise ValueError("read-once keeps one mask over each period schedule's tiles")
    live = tuple(i for i, m in enumerate(kept) if np.asarray(m, dtype=bool).any())
    rplan = kept_plan(pplan, kept, live)

    def pstats(
        draw: Callable[[int, int], F32], *, every_tile: bool = False, **kw: Any
    ) -> tuple[stage2.ScheduleStats, stage2.ScheduleStats | None]:
        return read_tiles(pplan, draw, kept, live, every_tile=every_tile, **kw)

    def kept_only(draw: Callable[[int, int], F32], **kw: Any) -> stage2.ScheduleStats:
        return pstats(draw, **kw)[0]

    def every(stats: stage2.ScheduleStats | None) -> stage2.ScheduleStats:
        if stats is None:
            raise RuntimeError("a read for every tile came back without it")
        return stats

    y_c, y_c_tri = src.baselines(0, TILE, src.seq(3), with_triples=True)
    assert y_c_tri is not None
    lap("central_baselines")

    def shadow_draw(j: int) -> Callable[[int, int], F32]:
        def draw_shadow(e: int, k: int) -> F32:
            return src.shadow(j, rows[e], k)

        return draw_shadow

    both = [
        pstats(shadow_draw(j), with_triples=True, every_tile=True) for j in range(ptree.SHADOWS)
    ]
    shadows = [b[0] for b in both]
    shadows_all = [every(b[1]) for b in both]
    lap("shadows")
    labels = stage2.perturbations()
    moved_baselines: dict[str, F64] = {}
    moved_shadows: dict[str, list[stage2.ScheduleStats]] = {}

    def baselines_moved(label: str) -> F64:
        if label not in moved_baselines:
            offset, duration = labels[label]
            moved_baselines[label] = src.baselines(
                offset,
                duration,
                src.seq(4, list(labels).index(label)),
                with_triples=False,
            )[0]
        return moved_baselines[label]

    def shadows_moved(label: str) -> list[stage2.ScheduleStats]:
        if label not in moved_shadows:
            offset, duration = labels[label]
            moved_shadows[label] = [
                kept_only(shadow_draw(j), offset=offset, duration=duration)
                for j in range(ptree.SHADOWS)
            ]
        return moved_shadows[label]

    def every_tile_reading(events_all: stage2.ScheduleStats, ci: int) -> dict[str, Any]:
        obs, perm = ptree.period_groups(
            events_all, shadows_all, pplan, seed=int_seed(5, ci, 1), n_perm=geometry.B
        )
        assert perm is not None
        return ptree.period_reading(obs, perm)

    cells_out: dict[str, Any] = {}
    every_out: dict[str, Any] = {}
    for name in cells:
        ci = src.index(name)

        def draw(e: int, k: int, ci: int = ci) -> F32:
            return src.event(ci, e, k)

        def pdraw(e: int, k: int, ci: int = ci) -> F32:
            return src.event(ci, rows[e], k)

        events, events_all = pstats(pdraw, with_triples=True, every_tile=True)
        x_c, x_c_tri, _ = stage2.central_stats(plan, draw, with_triples=True)
        assert x_c_tri is not None
        lap("events")
        central = stage2.central_a_b(x_c, y_c, plan, int_seed(5, ci, 0))
        obs, perm = ptree.period_groups(
            events, shadows, rplan, seed=int_seed(5, ci, 1), n_perm=geometry.B
        )
        assert perm is not None
        per = ptree.period_reading(obs, perm)
        every_out[name] = every_tile_reading(every(events_all), ci)
        central["phase5"] = stage2.central_phase5(x_c_tri, y_c_tri, plan, int_seed(5, ci, 2))
        per["phase5"] = stage2.period_phase5(events, shadows, rplan, int_seed(5, ci, 3))
        lap("tests")
        central["test_c_auc"] = float(
            _test_c(x_c, y_c, depth=depth, seed=int_seed(7, ci, 0)).full_signature_auc
        )
        xp, yp, groups = stage2.schedule_rows(events, shadows)
        per["test_c_auc"] = float(
            _test_c(
                xp,
                yp,
                depth=depth,
                seed=int_seed(7, ci, 1),
                groups=(np.arange(xp.shape[0]), groups),
            ).full_signature_auc
        )
        lap("test_c")
        row: dict[str, Any] = {"central": central, "period": per}
        p_c = float(central["p"])
        by_reading = {
            "whole": float(per["p"]["whole"]),
            "pair": parity.pair(float(per["p"]["even"]), float(per["p"]["odd"])),
        }
        # The period rule carries a reading's rejection where its p there is the smaller.
        carries = {
            r: period.combined(p_c, p) < ptree.ALPHA and p < p_c for r, p in by_reading.items()
        }
        moves_period = any(period.combined(p_c, p) < ptree.ALPHA for p in by_reading.values())
        row |= {"test_d": None, "gate": {}, "locus": {}}
        if p_c < ptree.ALPHA or moves_period:
            row["test_d"] = {}
            for label, (offset, duration) in labels.items():
                x_d, _, _ = stage2.central_stats(plan, draw, offset=offset, duration=duration)
                moved: dict[str, Any] = {
                    "central": stage2.central_a_b(
                        x_d, baselines_moved(label), plan, int_seed(8, ci, 0)
                    )["p"],
                    "period": None,
                }
                if moves_period:
                    ev_d = kept_only(pdraw, offset=offset, duration=duration)
                    o, pm = ptree.period_groups(
                        ev_d,
                        shadows_moved(label),
                        rplan,
                        seed=int_seed(8, ci, 1),
                        n_perm=geometry.B,
                    )
                    assert pm is not None
                    at = parity.read_parity(o, pm)["p"]
                    moved["period"] = {part: float(at[part]) for part in ptree.PARTS}
                row["test_d"][label] = moved
            lap("test_d")
        years = [schedule.year for schedule in plan.schedules]
        if p_c < ptree.ALPHA:
            _, _, sums = stage2.central_stats(plan, draw)
            report = tree.gate(
                x_c,
                y_c,
                sums,
                years=years,
                geometry=geometry,
                rng=np.random.default_rng(src.seq(6, ci, 0)),
                floor=ptree.CENTRAL_FLOORS["test_a"],
            )
            row["gate"]["central"] = stage2.gate_row(report)
            row["locus"]["central"] = stage2.locus_row(x_c, y_c, plan, int_seed(9, ci, 0), TILE)
            lap("gate_central")
        if any(carries.values()):
            without = [kept_only(pdraw, drop_egg=egg) for egg in range(N_EGGS)]
            reports = ptree.period_gate(
                rplan,
                events,
                shadows,
                without,
                floors={
                    "whole": ptree.STAGE_2A_FLOORS["test_a"],
                    "even": plan.floors["test_a_even"],
                    "odd": plan.floors["test_a_odd"],
                },
                rng=np.random.default_rng(src.seq(6, ci, 1)),
            )
            row["gate"]["period"] = {part: stage2.gate_row(r) for part, r in reports.items()}
            row["locus"]["period"] = stage2.locus_row(xp, yp, rplan, int_seed(9, ci, 1), TILE)
            lap("gate_period")
        cells_out[name] = row
    only: dict[str, Any] = {}
    for name in period_only:
        ci = src.index(name)

        def pdraw_only(e: int, k: int, ci: int = ci) -> F32:
            return src.event(ci, rows[e], k)

        events, events_all = pstats(pdraw_only, every_tile=True)
        lap("events")
        obs, perm = ptree.period_groups(
            events, shadows, rplan, seed=int_seed(5, ci, 1), n_perm=geometry.B
        )
        assert perm is not None
        ro = ptree.period_reading(obs, perm)
        reading = every_tile_reading(every(events_all), ci)
        lap("tests")
        xp, yp, groups = stage2.schedule_rows(events, shadows)
        ro["test_c_auc"] = float(
            _test_c(
                xp,
                yp,
                depth=depth,
                seed=int_seed(7, ci, 1),
                groups=(np.arange(xp.shape[0]), groups),
            ).full_signature_auc
        )
        lap("test_c")
        only[name] = {"read_once": ro, "every_tile": reading}
    return {
        "family": "plain",
        "set": rep,
        "cells": cells_out,
        "seconds": seconds,
        "every_tile": every_out,
        "period_only": only,
        "read_once_schedules": {"period": len(rows), "kept": len(live)},
    }


# ---------------------------------------------------------------------------
# The plan and its tasks
# ---------------------------------------------------------------------------


def plan_calendar(raw: Mapping[str, Any]) -> list[EventWindow]:
    """Return the plan's calendar, as ``load_calendar`` reads one."""
    return [EventWindow(int(i), pd.Timestamp(s), pd.Timestamp(t)) for i, s, t in raw["calendar"]]


def plan_json(
    calendar_path: Path, *, replicates: int = REPLICATES, n_days: int = MAIN_SET_DAYS
) -> dict[str, Any]:
    """Return the plan's record, from the pinned calendar, as JSON reads it."""
    calendar = load_main_set_calendar(calendar_path)
    # The rejected events' windows are registered too: no shadow or baseline may touch them.
    _, rejected = load_calendar(calendar_path)
    schedules = period.schedules(calendar)
    geometry = tree.Geometry(m_events=len(schedules), n_eggs=N_EGGS)
    record = {
        "driver": "study1_outcome1_joint",
        "seed": SEED,
        "calendar_sha256": hashlib.sha256(calendar_path.read_bytes()).hexdigest(),
        "calendar": [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in calendar],
        "cells": [list(c) for c in CELLS],
        "replicates": replicates,
        "n_days": n_days,
        "floors": dict(PERIOD_FLOORS),
        "central_floors": dict(ptree.CENTRAL_FLOORS),
        "geometry": asdict(geometry),
        "schedules": [asdict(x) for x in schedules],
        "extents": [[list(e) for e in event] for event in stage2.extents(calendar)],
        "absolute": absolute_geometry(calendar, rejected, n_days),
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def check_plan(raw: Mapping[str, Any]) -> None:
    """Refuse a plan that is not this driver's, at this seed, cells and floors.

    Raises
    ------
    ValueError
        If it is not.
    """
    try:
        ok = (
            raw["driver"] == "study1_outcome1_joint"
            and raw["seed"] == SEED
            and [tuple(c) for c in raw["cells"]] == [tuple(c) for c in CELLS]
            and raw["floors"] == dict(PERIOD_FLOORS)
            and raw["central_floors"] == dict(ptree.CENTRAL_FLOORS)
            and int(raw["replicates"]) >= 1
            and int(raw["n_days"]) >= 2
            and len(raw["schedules"]) == len(raw["absolute"]["blocks"]) == len(raw["extents"])
        )
    except (KeyError, TypeError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if not ok:
        raise ValueError("the plan was not written by this driver at this seed, cells and floors")


def digest(raw: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its plan by."""
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()


def task_of(index: int, replicates: int) -> tuple[str, int]:
    """Return task ``index``'s kind and replicate: Phase 3's first, then Phase 4's.

    Raises
    ------
    ValueError
        If the index is off the table.
    """
    if not 0 <= index < 2 * replicates:
        raise ValueError(f"task {index} is outside the {2 * replicates} tasks")
    return (KINDS[0], index) if index < replicates else (KINDS[1], index - replicates)


def task_name(kind: str, rep: int) -> str:
    """Return a task's record stem."""
    return f"{kind}_r{rep:04d}"


def due_packs(
    replicates: int, done: set[str], n_packs: int, first: int | None = None
) -> list[list[int]]:
    """Return the tasks not yet recorded, dealt into ``n_packs`` lines, each line's Phase 3 first.

    ``first`` keeps the replicates below it (a pilot).

    Raises
    ------
    ValueError
        If ``n_packs`` is below one.
    """
    if n_packs < 1:
        raise ValueError(f"a pack count is at least 1; got {n_packs}")
    upto = replicates if first is None else min(first, replicates)
    due = [
        i
        for i in range(2 * replicates)
        if task_of(i, replicates)[1] < upto and task_name(*task_of(i, replicates)) not in done
    ]
    return [due[i::n_packs] for i in range(min(n_packs, len(due)))]


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def read_records(
    records: Path, raw: Mapping[str, Any], first: int | None = None
) -> tuple[list[Row], list[Row], str]:
    """Return each replicate's Phase-3 and Phase-4 rows, in replicate order, and their one commit.

    ``first`` reads the replicates below it only (a pilot); otherwise every task must be recorded
    and nothing else may be.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, was written under another plan, holds
        another replicate, or the records name more than one commit.
    """
    n = int(raw["replicates"])
    upto = n if first is None else min(first, n)
    names = {task_name(k, r) for k in KINDS for r in range(n)}
    wanted = [task_name(k, r) for k in KINDS for r in range(upto)]
    missing = [w for w in wanted if not (records / f"{w}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(wanted)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    plan_digest = digest(raw)
    rows: dict[str, list[Row]] = {k: [] for k in KINDS}
    commits = set()
    for kind in KINDS:
        for r in range(upto):
            doc = json.loads((records / f"{task_name(kind, r)}.json").read_text(encoding="utf-8"))
            row = doc.get("row")
            if doc.get("plan_sha256") != plan_digest:
                raise ValueError(f"{task_name(kind, r)} was written under another plan")
            if doc.get("kind") != kind or not isinstance(row, dict) or row.get("replicate") != r:
                raise ValueError(f"{task_name(kind, r)} does not hold its own replicate")
            row = {**row, "provenance": doc.get("provenance") or {}}
            rows[kind].append(row)
            commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows["p3"], rows["p4"], str(commits.pop())


def check_task_code(commit: str) -> None:
    """Refuse records whose ``commit`` held a ``src/`` or driver other than :data:`TASK_CODE`'s.

    Compose may run from a later commit than the records' (V3's change of 2026-12-09); the tasks
    may not. Every file under ``src/`` and each of :data:`TASK_DRIVERS` is compared blob by blob
    at the two commits, in the imported code's repository (``blobs_at``). The records name the
    full commit their task's start check read (``start_state``), so anything else is refused.

    Raises
    ------
    ValueError
        If ``commit`` is not a full commit, either commit cannot be read, a driver is missing at
        :data:`TASK_CODE`, or a file under ``src/`` or a driver differs between the two.
    """
    if not _FULL_SHA.fullmatch(commit):
        raise ValueError(f"the records name {commit!r}, not a full commit")
    pinned, ran = blobs_at(TASK_CODE), blobs_at(commit)
    if pinned is None or ran is None:
        raise ValueError(f"{TASK_CODE} or {commit} is not a commit of the code's repository")
    missing = [p for p in TASK_DRIVERS if p not in pinned]
    if missing or not any(p.startswith("src/") for p in pinned):
        raise ValueError(f"{TASK_CODE} does not hold the task code: {missing or 'no src/'}")
    moved = sorted(
        p
        for p in pinned.keys() | ran.keys()
        if (p.startswith("src/") or p in TASK_DRIVERS) and pinned.get(p) != ran.get(p)
    )
    if moved:
        raise ValueError(
            f"the records' commit {commit} ran code other than {TASK_CODE}'s: {moved[:5]}"
            + (f" and {len(moved) - 5} more" if len(moved) > 5 else "")
        )


_P3_STEPS: Final[frozenset[str]] = frozenset(
    {"central_baselines", "shadows", "events", "tests", "test_c"}
)
_CELL_KEYS: Final[frozenset[str]] = frozenset({"central", "period", "test_d", "gate", "locus"})


def check_v1(p3: Sequence[Row], p4: Sequence[Row]) -> list[str]:
    """Return V1's failures: a cell, a step or a Phase-4 reading missing or off its count."""
    out = []
    for row in p3:
        r = row["replicate"]
        if tuple(row.get("cells") or {}) != CELL_NAMES:
            out.append(f"p3 r{r}: cells {list(row.get('cells') or {})}")
            continue
        if not _P3_STEPS <= set(row.get("seconds") or {}):
            out.append(f"p3 r{r}: steps {sorted(row.get('seconds') or {})}")
        for name, cell in row["cells"].items():
            if not _CELL_KEYS <= set(cell):
                out.append(f"p3 r{r} {name}: keys {sorted(cell)}")
    for row in p4:
        r = row["replicate"]
        if tuple(row.get("cells") or {}) != CELL_NAMES:
            out.append(f"p4 r{r}: cells {list(row.get('cells') or {})}")
            continue
        if row.get("headline_events") != HEADLINE_EVENTS:
            out.append(f"p4 r{r}: {row.get('headline_events')} headline events")
        for name, cell in row["cells"].items():
            readings = ("exact",) if name == NULL else ("exact", "shortcut")
            for reading in readings:
                if (cell.get(reading) or {}).get("n_shifts") != N_SHIFTS:
                    out.append(f"p4 r{r} {name} {reading}: not {N_SHIFTS} shifts")
    return out


def check_v2(p3: Sequence[Row]) -> dict[str, Any]:
    """Return V2: the derivation's largest miss over every second read, against its tolerance."""
    miss = max(float(row["derivation"]["max_miss"]) for row in p3)
    read = sum(int(row["derivation"]["seconds_read"]) for row in p3)
    return {
        "max_miss": miss,
        "seconds_read": read,
        "tolerance": DERIVATION_TOL,
        "held": miss <= DERIVATION_TOL,
    }


def v3_misses(again: Row, stored: Row) -> tuple[list[str], float]:
    """Return the fields a recomputed Phase-4 result misses the stored one in, and its largest offset.

    :data:`V3_EXACT` must be equal and :data:`V3_STATISTICS` within :data:`V3_RTOL` of each other,
    relative to the larger; a field in neither, or on one side only, is a miss. The offset returned
    is the statistics' largest relative one, ``inf`` where a statistic is not a number.
    """
    named = set(V3_EXACT) | set(V3_STATISTICS)
    both = again.keys() & stored.keys()
    misses = sorted(((again.keys() | stored.keys()) - both) | (both - named))
    misses += [k for k in V3_EXACT if k in both and again[k] != stored[k]]
    largest = 0.0
    for k in V3_STATISTICS:
        if k not in both:
            continue
        a, b = again[k], stored[k]
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b)):
            offset = math.inf
        else:
            offset = 0.0 if a == b else abs(a - b) / max(abs(a), abs(b))
        if not offset <= V3_RTOL:
            misses.append(k)
        largest = max(largest, offset if offset == offset else math.inf)
    return misses, largest


def check_v3(raw: Mapping[str, Any], p4: Sequence[Row], records: Path) -> dict[str, Any]:
    """Return V3: each stored cell's Phase-4 result recomputed from its scores, by :func:`v3_misses`."""
    calendar = plan_calendar(raw)
    headline = aggregate_event_arms(calendar).headline
    g = grid(raw)
    checked, failures, largest = 0, [], 0.0
    for row in p4[:SCORED_REPLICATES]:
        r = int(row["replicate"])
        keep = keep_mask(r, g.n_windows)
        with np.load(records / f"{task_name('p4', r)}_scores.npz") as stored:
            for name in CELL_NAMES:
                again = probe._p(g, np.asarray(stored[name]), keep, headline)
                checked += 1
                misses, offset = v3_misses(again, row["cells"][name]["exact"])
                largest = max(largest, offset)
                if misses:
                    failures.append(f"r{r} {name}: {', '.join(misses)}")
    want = min(SCORED_REPLICATES, len(p4)) * len(CELL_NAMES)
    return {
        "checked": checked,
        "failures": failures,
        "statistic_rtol": V3_RTOL,
        "largest_statistic_offset": largest,
        "held": checked == want and not failures,
    }


def _rate(count: int, n: int) -> dict[str, Any]:
    if n == 0:
        return {"count": count, "n": 0, "rate": None, "wilson": None}
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def first_failing(cell: Row, read: Row, p4_enriched: bool) -> str | None:
    """Return the first of Outcome 1's conjuncts a cell fails, in §7.7's order, or ``None``.

    ``read`` is the tree's classification of the cell (``ptree.classify``).
    """
    if read["verdict"] not in stage2.POSITIVE:
        return "verdict"
    carrier = read["carrier"]
    gate = cell["gate"]["central"] if carrier == "central" else cell["gate"]["period"][read["part"]]
    if gate["verdict"] != "survived":
        return "gate"
    if cell["locus"][carrier]["locus"] != "correlation":
        return "locus"
    if read["outcomes"]["enriched"] != "outcome_1":
        return "phase5"
    if not p4_enriched:
        return "phase4"
    return None


def classify_cells(p3: Sequence[Row], p4: Sequence[Row]) -> dict[str, list[dict[str, Any]]]:
    """Return every replicate's reading of every cell: its classification, Phase 4 and outcome.

    Raises
    ------
    ValueError
        If a cell's first failing conjunct and its base outcome disagree about Outcome 1.
    """
    pools = {w: [float(r["cells"][NULL][w]["test_c_auc"]) for r in p3] for w in ptree.RULES}
    floors = dict(PERIOD_FLOORS)
    out: dict[str, list[dict[str, Any]]] = {}
    for name in CELL_NAMES:
        rows = []
        for i, (a, b) in enumerate(zip(p3, p4, strict=True)):
            cell = a["cells"][name]
            read = ptree.classify(
                cell, pools, floors, reading=ptree.CANDIDATE, own=i if name == NULL else None
            )
            exact, short = b["cells"][name]["exact"], b["cells"][name].get("shortcut")
            enriched = float(exact["p"]) < ALPHA_P4
            outcome = read["outcomes"]["enriched" if enriched else "not_enriched"] or "none"
            failing = first_failing(cell, read, enriched)
            if (failing is None) != (outcome == "outcome_1"):
                raise ValueError(f"r{a['replicate']} {name}: {failing} against {outcome}")
            rows.append(
                {
                    "verdict": read["verdict"],
                    "outcome": outcome,
                    "candidate": read["outcomes"]["enriched"] == "outcome_1",
                    "p4": enriched,
                    "p4_carrier": "full"
                    if float(exact["p_full"]) < float(exact["p_central"])
                    else "central"
                    if float(exact["p_central"]) < float(exact["p_full"])
                    else "both",
                    "p4_shortcut": None if short is None else float(short["p"]) < ALPHA_P4,
                    "failing": failing,
                    "period_pair": ptree.period_p(cell["period"], ptree.CANDIDATE),
                }
            )
        out[name] = rows
    return out


def bootstrap_delta(
    o1: Sequence[bool], c2: Sequence[bool], e3: Sequence[bool], cell: int
) -> list[float]:
    """Return Δ = R1 − R2 · R3's paired bootstrap 95% interval over replicates."""
    a, b, c = (np.asarray(x, dtype=np.float64) for x in (o1, c2, e3))
    rng = np.random.default_rng(np.random.SeedSequence([SEED, _TAG_BOOT, cell]))
    idx = rng.integers(0, a.size, size=(BOOTSTRAP, a.size))
    delta = a[idx].mean(axis=1) - b[idx].mean(axis=1) * c[idx].mean(axis=1)
    return [float(v) for v in np.quantile(delta, [0.025, 0.975])]


def s1(wilson: Sequence[float]) -> str:
    """Return S1's statement on R1's interval."""
    low, high = wilson
    return "most" if low > 0.5 else "fewer than half" if high < 0.5 else "about half"


def s2(interval: Sequence[float]) -> str:
    """Return S2's statement on Δ's interval."""
    low, high = interval
    return (
        "positively dependent"
        if low > 0.0
        else "negatively dependent"
        if high < 0.0
        else "no dependence resolved"
    )


def s3(count: int, n: int, name: str) -> dict[str, Any]:
    """Return S3: R2 at 1x beside R35's, and whether they differ by more than three SE."""
    k, m = R35_R2[name]
    p, q = count / n, k / m
    se = math.sqrt(p * (1 - p) / n + q * (1 - q) / m)
    diff = p - q
    return {
        "r2": p,
        "r35": q,
        "difference": diff,
        "se": se,
        "flagged": abs(diff) > SE_FLAG * se if se > 0 else diff != 0,
    }


def read_cells(reads: Mapping[str, Sequence[Row]]) -> dict[str, Any]:
    """Return R1-R7 and the statements for every cell."""
    out: dict[str, Any] = {}
    for ci, (name, rows) in enumerate(reads.items()):
        n = len(rows)
        o1 = [r["outcome"] == "outcome_1" for r in rows]
        c2 = [bool(r["candidate"]) for r in rows]
        e3 = [bool(r["p4"]) for r in rows]
        r1 = _rate(sum(o1), n)
        outcomes: dict[str, int] = {}
        for r in rows:
            outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
        cell: dict[str, Any] = {
            "R1": r1,
            "R2": _rate(sum(c2), n),
            "R3": {
                **_rate(sum(e3), n),
                "carrier": {
                    w: sum(r["p4"] and r["p4_carrier"] == w for r in rows)
                    for w in ("full", "central", "both")
                },
            },
            "R5": {
                "outcomes": dict(sorted(outcomes.items())),
                "first_failing": {k: sum(r["failing"] == k for r in rows) for k in CONJUNCTS},
            },
        }
        if n:
            interval = bootstrap_delta(o1, c2, e3, ci)
            product = (sum(c2) / n) * (sum(e3) / n)
            cell["R4"] = {
                "product": product,
                "delta": sum(o1) / n - product,
                "bootstrap": interval,
                "resamples": BOOTSTRAP,
            }
            cell["S1"] = s1(r1["wilson"])
            cell["S2"] = s2(interval)
        if name != NULL:
            cell["R6"] = {"disagree": sum(r["p4_shortcut"] != r["p4"] for r in rows), "n": n}
        else:
            cell["R7"] = {
                "phase4_at_0.01": _rate(sum(e3), n),
                "period_pair_at_0.05": _rate(sum(r["period_pair"] < ptree.ALPHA for r in rows), n),
            }
        if name in R35_R2 and n:
            cell["S3"] = s3(sum(c2), n, name)
        out[name] = cell
    return out


def cost(p3: Sequence[Row], p4: Sequence[Row]) -> dict[str, Any]:
    """Return each kind's process seconds by step, wall time and peak memory, a replicate."""

    def kind(rows: Sequence[Row]) -> dict[str, Any]:
        steps: dict[str, list[float]] = {}
        for row in rows:
            for k, v in row["seconds"].items():
                steps.setdefault(k, []).append(float(v))
        totals = [sum(float(v) for v in row["seconds"].values()) for row in rows]
        walls = [float(row["provenance"].get("wall_s") or 0.0) for row in rows]
        return {
            "n": len(rows),
            "process_s": {"mean": float(np.mean(totals)), "max": float(np.max(totals))},
            "wall_s": {"mean": float(np.mean(walls)), "max": float(np.max(walls))},
            "by_step_mean_s": {k: float(np.mean(v)) for k, v in sorted(steps.items())},
            "peak_rss_gb": max(
                float(row["provenance"].get("peak_rss_self_gb") or 0.0) for row in rows
            ),
            "hosts": sorted({str(row["provenance"].get("host")) for row in rows}),
        }

    return {"p3": kind(p3), "p4": kind(p4)}


def compose(records: Path, raw: Mapping[str, Any], first: int | None = None) -> dict[str, Any]:
    """Read the records by the rule fixed above: V1-V4 first, then R1-R7 and S1-S3 if they hold.

    The result names the records' commit and, as ``compose_commit``, the code that read them.

    Raises
    ------
    ValueError
        If the records are incomplete or not this plan's (:func:`read_records`), or were not
        computed by :data:`TASK_CODE`'s code (:func:`check_task_code`).
    """
    check_plan(raw)
    p3, p4, commit = read_records(records, raw, first)
    check_task_code(commit)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    n = len(p3)
    v1 = check_v1(p3, p4)
    v = {
        "V1": {"failures": v1[:20], "n_failures": len(v1), "held": not v1},
        "V2": check_v2(p3),
        "V3": check_v3(raw, p4, records),
    }
    doc: dict[str, Any] = {
        "measurement": "study1_outcome1_joint",
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": digest(raw),
        "seed": SEED,
        "replicates": n,
        "pilot": first is not None,
        "cost": cost(p3, p4),
    }
    if not v["V1"]["held"]:
        return {**doc, "V": v, "status": "failed", "failed": ["V1"]}
    reads = classify_cells(p3, p4)
    null_o1 = sum(r["outcome"] == "outcome_1" for r in reads[NULL])
    v["V4"] = {"count": null_o1, "n": n, "limit": v4_limit(n), "held": null_o1 <= v4_limit(n)}
    failed = [k for k, check in v.items() if not check["held"]]
    if failed:
        return {**doc, "V": v, "status": "failed", "failed": failed}
    return {**doc, "V": v, "status": "read", "cells": read_cells(reads)}


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def _drivers() -> tuple[Path, ...]:
    return (
        Path(__file__),
        *(Path(str(m.__file__)) for m in (probe, ptree, stage2, period, tree)),
    )


def run_task(raw: Mapping[str, Any], index: int, out: Path) -> Path | None:
    """Run one task and write its record once; ``None`` if it is already recorded.

    Raises
    ------
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    kind, rep = task_of(index, int(raw["replicates"]))
    path = out / f"{task_name(kind, rep)}.json"
    if path.exists():
        return None
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the six drivers name commits {sorted(commits)}")
    (commit,) = commits
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    scores: dict[str, F64] = {}
    if kind == "p3":
        row = run_phase3(raw, rep)
    else:
        row, scores = run_phase4(raw, rep)
    record = {
        "kind": kind,
        "plan_sha256": digest(raw),
        "seed": SEED,
        "row": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    for d in _drivers():
        unmoved(commit, d)
    out.mkdir(parents=True, exist_ok=True)
    if kind == "p4" and rep < SCORED_REPLICATES:
        scored = out / f"{task_name(kind, rep)}_scores.npz"
        arrays: dict[str, Any] = dict(scores)
        np.savez_compressed(scored, **arrays)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


def main() -> int:
    """Write the plan, count or deal its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    p = steps.add_parser("plan")
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    c = steps.add_parser("count")
    c.add_argument("--plan", type=Path, required=True)
    k = steps.add_parser("packs")
    k.add_argument("--plan", type=Path, required=True)
    k.add_argument("--records", type=Path, required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--first", type=int, default=None)
    t = steps.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    m = steps.add_parser("compose")
    m.add_argument("--plan", type=Path, required=True)
    m.add_argument("--records", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--first", type=int, default=None)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        try:
            raw = plan_json(args.calendar)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(raw).encode("utf-8"))
        a = raw["absolute"]
        print(
            f"{2 * raw['replicates']} tasks, plan {digest(raw)} -> {args.out}; "
            f"without five shadows {a['events_without_five_shadows']}, shadow margins on "
            f"registered seconds {a['shadow_margin_registered_seconds']}"
        )
        return 0
    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        check_plan(raw)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    n = int(raw["replicates"])
    if args.step == "count":
        print(2 * n)
        return 0
    if args.step == "packs":
        done = {q.stem for q in args.records.glob("*.json")} if args.records.exists() else set()
        for line in due_packs(n, done, args.packs, args.first):
            print(" ".join(map(str, line)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, raw, args.first)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        print(f"{doc['status']}: {doc['replicates']} replicates at {doc['commit']} -> {args.out}")
        return 0
    try:
        path = run_task(raw, args.index, args.out)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
