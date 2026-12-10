r"""Phase 5 under unequal coverage and rosters: the registered summaries against two candidates.

**Why.** Phase 5's M_b summaries move with each window's effective sample and egg count. The
participation ratio of a null window is about N / (1 + (N − 1)/(c·T)) under whole-second gaps
(``docs/phase5_diagnostics.md`` 2026-09-08, second entry), so a coverage difference inside §4.5's
±0.10, or an egg count inside its ±2, separates event windows from their baselines on data with no
effect in it. The period rule (amendment 2026-11-25) adds a second exposure: an event's tiles and
its shadows' tiles can differ in coverage and in egg count. The owner decided on 2026-11-26 that
candidate constructions are measured on synthetic data first and the choice made on the numbers,
by amendment.

**Per-window check** (``per-window``). One window at a time, null data, thirty eggs: the
registered summaries, the summaries over reported seconds only (each egg pair's correlation over
the seconds both report), and the summaries standardised against the window's own null. Run
before this stage's design was fixed. It found that reporting seconds only leaves the dependence
under whole-second gaps where it was and creates one under per-egg gaps, because the dependence is
the effective sample of each pair's correlation, not the imputation, and that the standardised
summaries are near-invariant to both and to the egg count. Recorded in
``docs/phase5_diagnostics.md`` 2026-11-26.

**The constructions measured.**

1. *registered*: §6.7's triple of M_b (off-diagonal mean, spectral radius, participation ratio),
   as ``gcpsig.network.period.tile_triple`` reads it.
2. *standardised*: each window's triple less its null mean, over its null SD, coordinate by
   coordinate. The null is independent N(0, 1) trials on the window's valid cells, imputed as §5.1
   imputes, at its egg count. Under whole-second gaps the null depends only on the egg count and
   the reported seconds, so the moments are read from a table by (eggs, seconds), computed once
   with the plan. Every window with a key shares its estimate's error, so a key one arm reads
   more than the other is drawn 1,000,000 times: at 4,000 its error, about σ/63, was a bias the
   period reading's 23,291 event tiles resolve (the smoke, ``docs/phase5_diagnostics.md``
   2026-11-26 (second entry)). The other keys, at 20–27 and 31–65 eggs, are read only by the
   central roster cells, where an event and its own baselines share a key, so a key's error moves
   both arms alike; they are drawn 4,000 times.
3. *equal_count* (the period rule only): a block is kept only where its six schedules have the
   same egg count; otherwise registered. On the archive a count is per tile; here it is per
   schedule, so the rule keeps or drops whole blocks.

**Design.** Synthetic sets on the main set's 465-event calendar, z-trials Gaussian.

- *central*, 465 event windows against ten baselines each, 900 s, Phase 5's joint RBF test (the
  §6.7 primary verdict) at B = 99:
  ``c_null``; ``c_gap_9``, ``c_gap_45`` and ``c_gap_90``, each event window missing that many
  whole seconds in one run, its baselines whole (coverage 0.99, 0.95, 0.90, inside §4.5's ±0.10);
  ``c_short_1`` and ``c_short_2``, event windows at 29 and 28 eggs against baselines at 30 (§4.5's
  ±2 fallback); ``c_effect_{0.2, 0.35, 0.5}``, generator (ii) at that multiple of ρ_w in the event
  windows; ``c_effect_roster_*``, the same with each event's egg count drawn uniformly from 20 to
  65 and its baselines at its count.
- *period*, 465 blocks of an event's tiles and five shadow schedules, §5.3's tiles, the period
  reading's linear block statistic at B = 999:
  ``p_null``; ``p_gap_9`` and ``p_gap_45``, every event tile missing that many whole seconds;
  ``p_short_1``, every event tile at 29 eggs against shadows at 30; ``p_roster``, each schedule
  missing Binomial(2, 0.1) of thirty eggs, independently; ``p_effect_{0.25, 0.5, 1}``, generator (ii)
  at every event tile, that multiple of the claimed per-event total spread over the event's
  tiles; and ``p_effect_roster_*``, the same on ``p_roster``'s counts.

In the gap and short cells the difference sits on the event side only. That models an outage or an
egg loss linked to the events, the one form the period rule's block null does not absorb; for the
central rule it is also the systematic imbalance §4.5's tolerances admit.

**Reading, fixed here before any replicate.** One line a construction and null cell, its *level*:
the construction rejects at 0.05 in a count whose exact binomial upper tail against 0.05 is at
least 0.01. Null cells: ``c_null``, ``c_gap_*``, ``c_short_*``, ``p_null``, ``p_gap_*``,
``p_short_1``, ``p_roster``. A construction that keeps fewer than two blocks has no test in that
set, which reads as no rejection and is counted. Reported, with no line: every rate at 0.01, the
effect cells, the blocks ``equal_count`` keeps, and the median statistic. This measures. It gates
nothing and moves no registered value; the choice is the owner's.

**Modelling choices, each stated because it bears on the result.**

- *Whole-second gaps only*, one contiguous run a window. Per-egg gaps leave the registered
  summaries unmoved (the per-window check), and on them the standardised construction would read
  each window's own draws rather than the table.
- *A roster is per window or per schedule*, not per second.
- *Gaussian z-trials*, the null and generator (ii) alike; the binomial marginal is not read.
- *The effect sizes* are a grid fixed with no pilot, since no line reads them. The period grid
  was 1, 2 and 3 until the smoke, whose one set read p = 0.001 at all three for the registered
  and standardised constructions; it is a quarter, a half and one. In the
  ``c_effect_*`` and ``p_effect_*`` cells every window has thirty eggs and full coverage, so the
  standardised construction is the registered one under one affine map a coordinate and reads
  the same p, and ``equal_count`` keeps every block: both are recorded as the registered reading
  there, marked ``same_as``, not computed again. The null cells are computed for every
  construction.

It does not measure the archive's coverage or roster, per-tile rosters, Test C, the
D⁽²⁾ arm (already read on valid cells, amendment 2026-09-08), or the §9.2 floors under a new
construction.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_phase5_coverage.py per-window --workers 7 --out per_window.json
    python scripts/study1_phase5_coverage.py plan --calendar calendar.json --out plan.json
    python scripts/study1_phase5_coverage.py count --plan plan.json
    python scripts/study1_phase5_coverage.py task --plan plan.json --index 0 --out records/
    python scripts/study1_phase5_coverage.py compose --plan plan.json --records records/ --out p5.json

``plan --pilot N`` writes a plan of N sets a rule.

**The period rule's geometry, stated (amendment 2026-12-09, seventh entry).** The period cells read
every tile of each event's schedule, 23,291 event tiles, as the rule stood before amendment
2026-12-09 (seventh entry)'s read-once pass (on the registered calendar 17,958 tiles of 414 events
since). Nothing here feeds §9.2's floors, §6.8.6's period arm or §6.8.7's period reading; the
constructions it compared were chosen on it (amendment 2026-11-27), and it is kept as measured.
Where it sizes a draw on the event tiles (the standardised table's 1,000,000 draws, set against the
bias 23,291 tiles resolve), the count is an upper bound on the read-once rule's, so the size still
suffices.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.1, §5.3, §6.7, §6.8.7.
- ``docs/phase5_diagnostics.md`` 2026-09-08 (second entry), the mechanism; 2026-11-26, this record.
- Chevyrev & Oberhauser (2022); Gretton et al. (2012), the unbiased MMD².
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_period_rule as period_driver

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.mmd import permutation_test
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import _rbf_statistic, _standardise_pooled
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple

F64 = npt.NDArray[np.float64]
Mask = npt.NDArray[np.bool_]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112601
T: Final[int] = 900
N_EGGS: Final[int] = 30
CENTRAL_BASELINES: Final[int] = 10
SCHEDULES: Final[int] = 6
B_CENTRAL: Final[int] = 99
B_PERIOD: Final[int] = 999
#: Draws a null-table key: a key one arm reads more than the other, and a key read only where an
#: event and its own baselines share it.
K_TABLE: Final[int] = 1_000_000
K_TABLE_SHARED: Final[int] = 4_000
#: Draws a worker computes at once while the table is built.
TABLE_CHUNK: Final[int] = 50_000
REPLICATES: Final[int] = 400
ROSTER_CENTRAL: Final[tuple[int, int]] = (20, 65)
#: Eggs a schedule loses in a roster cell: Binomial(n, p).
ROSTER_LOSS: Final[tuple[int, float]] = (2, 0.1)
ALPHA: Final[float] = 0.05
ALPHAS: Final[tuple[float, ...]] = (0.05, 0.01)
TAIL_FLOOR: Final[float] = 0.01
REASON: Final[str] = (
    "a synthetic measurement of Phase 5 under unequal coverage and rosters "
    "(docs/phase5_diagnostics.md 2026-11-26); it reports, and decides nothing"
)
CONSTRUCTIONS: Final[Mapping[str, tuple[str, ...]]] = {
    "central": ("registered", "standardised"),
    "period": ("registered", "standardised", "equal_count"),
}
RULES: Final[tuple[str, ...]] = ("central", "period")
#: The effect grid, fixed here with no pilot: generator (ii) at these multiples of ρ_w in the
#: central rule's event windows, and of the claimed per-event total spread over an event's tiles.
CENTRAL_MULTIPLES: Final[tuple[float, ...]] = (0.2, 0.35, 0.5)
PERIOD_MULTIPLES: Final[tuple[float, ...]] = (0.25, 0.5, 1.0)


@dataclass(frozen=True)
class Cell:
    """One cell: its rule, the event side's gap and egg shortfall, the roster, the effect."""

    name: str
    rule: str
    gap: int = 0
    short: int = 0
    roster: bool = False
    multiple: float = 0.0

    @property
    def null(self) -> bool:
        """Whether no effect is drawn: the cell carries a level line."""
        return self.multiple == 0.0

    @property
    def one_key(self) -> bool:
        """Whether every window has thirty eggs and full coverage: one null-table key."""
        return not (self.gap or self.short or self.roster)


CELLS: Final[tuple[Cell, ...]] = (
    Cell("c_null", "central"),
    Cell("c_gap_9", "central", gap=9),
    Cell("c_gap_45", "central", gap=45),
    Cell("c_gap_90", "central", gap=90),
    Cell("c_short_1", "central", short=1),
    Cell("c_short_2", "central", short=2),
    *(Cell(f"c_effect_{m}", "central", multiple=m) for m in CENTRAL_MULTIPLES),
    *(Cell(f"c_effect_roster_{m}", "central", roster=True, multiple=m) for m in CENTRAL_MULTIPLES),
    Cell("p_null", "period"),
    Cell("p_gap_9", "period", gap=9),
    Cell("p_gap_45", "period", gap=45),
    Cell("p_short_1", "period", short=1),
    Cell("p_roster", "period", roster=True),
    *(Cell(f"p_effect_{m}", "period", multiple=m) for m in PERIOD_MULTIPLES),
    *(Cell(f"p_effect_roster_{m}", "period", roster=True, multiple=m) for m in PERIOD_MULTIPLES),
)


@dataclass(frozen=True)
class Task:
    """One replicate set of one rule: every cell of the rule on it."""

    rule: str
    replicate: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return f"{self.rule}_r{self.replicate:04d}"


def cells_of(rule: str) -> tuple[Cell, ...]:
    """Return a rule's cells, in the order the table lists them."""
    return tuple(cell for cell in CELLS if cell.rule == rule)


def _cell_index(cell: Cell) -> int:
    return CELLS.index(cell)


# --- one window ---------------------------------------------------------------------------------


def window_z(rng: np.random.Generator, n_eggs: int, rho: float) -> F64:
    """Return a window's ``(T, n_eggs)`` z-trials: generator (ii) at ρ, the null at 0."""
    eps = rng.standard_normal((T, n_eggs))
    if rho == 0.0:
        return eps
    common = rng.standard_normal((T, 1))
    return np.asarray(math.sqrt(rho) * common + math.sqrt(1.0 - rho) * eps, dtype=np.float64)


def gap_mask(rng: np.random.Generator, n_eggs: int, gap: int) -> Mask:
    """Return a window's valid cells: every egg missing ``gap`` whole seconds in one run."""
    valid = np.ones((T, n_eggs), dtype=bool)
    if gap:
        start = int(rng.integers(0, T - gap + 1))
        valid[start : start + gap] = False
    return valid


def triple(z: F64, valid: Mask) -> F64:
    """Return a window's registered M_b triple: §6.7's summaries, null trials imputed at 0."""
    imputed = np.where(valid, z, 0.0)
    return np.asarray(matrix_summary_triple(correlation_matrix(imputed.T)), dtype=np.float64)


def reported_only(z: F64, valid: Mask) -> F64:
    """Return the triple of M_b with each egg pair read over the seconds both report."""
    n = z.shape[1]
    m = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            both = valid[:, i] & valid[:, j]
            a = z[both, i] - z[both, i].mean()
            b = z[both, j] - z[both, j].mean()
            m[i, j] = m[j, i] = float(a @ b / math.sqrt(float(a @ a) * float(b @ b)))
    return np.asarray(matrix_summary_triple(m), dtype=np.float64)


def null_moments(n_eggs: int, seconds: int, draws: int, rng: np.random.Generator) -> F64:
    """Return the ``(2, 3)`` null mean and SD of the triple at ``n_eggs`` and ``seconds`` reported.

    Under whole-second gaps the triple's null law depends on the reported seconds and not on
    where they are, so the missing ones are put last.
    """
    valid = np.ones((T, n_eggs), dtype=bool)
    valid[seconds:] = False
    rows = np.asarray([triple(rng.standard_normal((T, n_eggs)), valid) for _ in range(draws)])
    return np.stack([rows.mean(axis=0), rows.std(axis=0, ddof=1)])


Key = tuple[int, int]


def table_keys() -> list[Key]:
    """Return every (eggs, reported seconds) a cell's windows can carry, ascending."""
    keys: set[Key] = set()
    lo, hi = ROSTER_CENTRAL
    loss = ROSTER_LOSS[0]
    for cell in CELLS:
        if cell.rule == "central":
            counts = range(lo, hi + 1) if cell.roster else range(N_EGGS, N_EGGS + 1)
            for n in counts:
                keys.add((n, T))
                keys.add((n - cell.short, T - cell.gap))
        else:
            counts = range(N_EGGS - loss, N_EGGS + 1) if cell.roster else range(N_EGGS, N_EGGS + 1)
            for n in counts:
                keys.add((n, T))
                keys.add((n - cell.short, T - cell.gap))
    return sorted(keys)


def shared_keys() -> set[Key]:
    """Return the keys only a central roster cell reads, where an event shares its baselines' key."""
    precise: set[Key] = set()
    for cell in CELLS:
        if cell.rule == "central" and cell.roster:
            continue
        loss = ROSTER_LOSS[0] if cell.roster else 0
        for n in range(N_EGGS - loss, N_EGGS + 1):
            precise.add((n, T))
            precise.add((n - cell.short, T - cell.gap))
    return set(table_keys()) - precise


def table_draws(key: Key) -> int:
    """Return the draws a key's moments are estimated from."""
    return K_TABLE_SHARED if key in shared_keys() else K_TABLE


Moments = tuple[int, F64, F64]


def _chunk(job: tuple[Key, int, int]) -> Moments:
    """Return a chunk's draw count, mean triple and sum of squared deviations from it."""
    (n_eggs, seconds), index, size = job
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 7, n_eggs, seconds, index]))
    valid = np.ones((T, n_eggs), dtype=bool)
    valid[seconds:] = False
    rows = np.asarray([triple(rng.standard_normal((T, n_eggs)), valid) for _ in range(size)])
    mean = rows.mean(axis=0)
    return size, mean, np.asarray(((rows - mean) ** 2).sum(axis=0), dtype=np.float64)


def combine(parts: Sequence[Moments]) -> F64:
    """Return the ``(2, 3)`` mean and SD (ddof 1) of the chunks' draws together (Chan et al.)."""
    count, mean, m2 = parts[0]
    for n_b, mean_b, m2_b in parts[1:]:
        total = count + n_b
        delta = mean_b - mean
        mean = mean + delta * (n_b / total)
        m2 = m2 + m2_b + delta**2 * (count * n_b / total)
        count = total
    return np.stack([mean, np.sqrt(m2 / (count - 1))])


def table_jobs() -> list[tuple[Key, int, int]]:
    """Return every chunk of every key, as (key, chunk index, draws)."""
    jobs = []
    for key in table_keys():
        draws = table_draws(key)
        for index, start in enumerate(range(0, draws, TABLE_CHUNK)):
            jobs.append((key, index, min(TABLE_CHUNK, draws - start)))
    return jobs


def build_table(workers: int = 1) -> dict[str, list[list[float]]]:
    """Return the null-moment table, keyed ``"eggs:seconds"``."""
    jobs = table_jobs()
    if workers == 1:
        parts = [_chunk(j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers) as pool:
            parts = list(pool.map(_chunk, jobs))
    by_key: dict[Key, list[Moments]] = {}
    for (key, _, _), part in zip(jobs, parts, strict=True):
        by_key.setdefault(key, []).append(part)
    return {f"{n}:{s}": combine(by_key[(n, s)]).tolist() for n, s in table_keys()}


def standardise(raw: F64, key: Key, table: Mapping[str, Any]) -> F64:
    """Return a triple less its key's null mean, over its null SD."""
    moments = np.asarray(table[f"{key[0]}:{key[1]}"], dtype=np.float64)
    return np.asarray((raw - moments[0]) / moments[1], dtype=np.float64)


# --- one set ------------------------------------------------------------------------------------


def _rng(cell: Cell, replicate: int, stream: int) -> np.random.Generator:
    return np.random.default_rng(
        np.random.SeedSequence([SEED, _cell_index(cell), replicate, stream])
    )


def _seed(cell: Cell, replicate: int) -> int:
    state = np.random.SeedSequence([SEED, _cell_index(cell), replicate, 1]).generate_state(1)
    return int(state[0])


def central_windows(
    cell: Cell, replicate: int, n_events: int, table: Mapping[str, Any]
) -> dict[str, tuple[F64, F64]]:
    """Return each construction's event and baseline triples for one central set."""
    rng = _rng(cell, replicate, 0)
    lo, hi = ROSTER_CENTRAL
    events: dict[str, list[F64]] = {"registered": [], "standardised": []}
    bases: dict[str, list[F64]] = {"registered": [], "standardised": []}
    for _ in range(n_events):
        n_base = int(rng.integers(lo, hi + 1)) if cell.roster else N_EGGS
        n_event = n_base - cell.short
        rho = cell.multiple * rho_window_equivalent(n_event, T) if cell.multiple else 0.0
        raw = triple(window_z(rng, n_event, rho), gap_mask(rng, n_event, cell.gap))
        events["registered"].append(raw)
        events["standardised"].append(standardise(raw, (n_event, T - cell.gap), table))
        for _ in range(CENTRAL_BASELINES):
            raw = triple(window_z(rng, n_base, 0.0), gap_mask(rng, n_base, 0))
            bases["registered"].append(raw)
            bases["standardised"].append(standardise(raw, (n_base, T), table))
    return {k: (np.asarray(events[k]), np.asarray(bases[k])) for k in events}


def joint_p(events: F64, baselines: F64, seed: int) -> tuple[float, float]:
    """Return Phase 5's joint RBF statistic and p on two arms' triples, as ``run_phase5`` reads it."""
    x, y = _standardise_pooled(events, baselines)
    result = permutation_test(x, y, _rbf_statistic, B_CENTRAL, seed=seed)
    return float(result.observed), float(result.p_value)


def period_blocks(
    cell: Cell, replicate: int, tiles: Sequence[int], table: Mapping[str, Any]
) -> tuple[dict[str, list[F64]], list[tuple[int, ...]]]:
    """Return each construction's ``(6, tiles, 3)`` blocks and each block's six egg counts."""
    rng = _rng(cell, replicate, 0)
    trials, p_loss = ROSTER_LOSS
    out: dict[str, list[F64]] = {"registered": [], "standardised": []}
    counts: list[tuple[int, ...]] = []
    for n_tiles in tiles:
        eggs = [
            N_EGGS - (int(rng.binomial(trials, p_loss)) if cell.roster else 0)
            for _ in range(SCHEDULES)
        ]
        eggs[0] -= cell.short
        rho = (
            cell.multiple * rho_window_equivalent(eggs[0], T) / math.sqrt(n_tiles)
            if cell.multiple
            else 0.0
        )
        reg = np.empty((SCHEDULES, n_tiles, 3))
        std = np.empty((SCHEDULES, n_tiles, 3))
        for s in range(SCHEDULES):
            gap = cell.gap if s == 0 else 0
            for k in range(n_tiles):
                raw = triple(
                    window_z(rng, eggs[s], rho if s == 0 else 0.0), gap_mask(rng, eggs[s], gap)
                )
                reg[s, k] = raw
                std[s, k] = standardise(raw, (eggs[s], T - gap), table)
        out["registered"].append(reg)
        out["standardised"].append(std)
        counts.append(tuple(eggs))
    return out, counts


def equal_count(blocks: Sequence[F64], counts: Sequence[tuple[int, ...]]) -> list[F64]:
    """Return the blocks whose six schedules carry one egg count."""
    return [b for b, c in zip(blocks, counts, strict=True) if len(set(c)) == 1]


def period_p(blocks: Sequence[F64], seed: int) -> tuple[float, float] | None:
    """Return the period reading's statistic and p, or ``None`` with fewer than two blocks."""
    if len(blocks) < 2:
        return None
    result = period_phase5_test(
        blocks, n_permutations=B_PERIOD, seed=seed, exploratory_reason=REASON
    )
    return result.statistic, result.p


def _same_as_registered(cell: Cell) -> bool:
    """Whether a construction other than the registered one is read from the registered one.

    In an effect cell with one null-table key the standardised triples are the registered ones
    under one affine map a coordinate, which the tests' pooled standardisation undoes, and every
    block has one egg count, so ``equal_count`` keeps them all. The null cells are computed
    whatever, since they carry the level lines.
    """
    return cell.one_key and not cell.null


def run_set(
    rule: str, replicate: int, tiles: Sequence[int], table: Mapping[str, Any]
) -> dict[str, Any]:
    """Run every cell of a rule on one replicate set and return its row."""
    row: dict[str, Any] = {"rule": rule, "replicate": replicate, "cells": {}, "seconds": {}}
    for cell in cells_of(rule):
        clock = time.perf_counter()
        seed = _seed(cell, replicate)
        readings: dict[str, Any] = {}
        if rule == "central":
            arms = central_windows(cell, replicate, len(tiles), table)
            for name, (x, y) in arms.items():
                if name == "standardised" and _same_as_registered(cell):
                    readings[name] = {**readings["registered"], "same_as": "registered"}
                    continue
                statistic, p = joint_p(x, y, seed)
                readings[name] = {"statistic": statistic, "p": p, "blocks": len(tiles)}
        else:
            blocks, counts = period_blocks(cell, replicate, tiles, table)
            kept = equal_count(blocks["registered"], counts)
            for name, chosen in (
                ("registered", blocks["registered"]),
                ("standardised", blocks["standardised"]),
                ("equal_count", kept),
            ):
                if name != "registered" and _same_as_registered(cell):
                    readings[name] = {**readings["registered"], "same_as": "registered"}
                    continue
                read = period_p(chosen, seed)
                readings[name] = {
                    "statistic": None if read is None else read[0],
                    "p": None if read is None else read[1],
                    "blocks": len(chosen),
                }
        row["cells"][cell.name] = readings
        row["seconds"][cell.name] = time.perf_counter() - clock
    return row


# --- the plan -----------------------------------------------------------------------------------


def tasks(replicates: Mapping[str, int]) -> list[Task]:
    """Return the task table: the central sets first, the heavier, then the period sets."""
    return [Task(rule, r) for rule in RULES for r in range(replicates[rule])]


def design_record(
    tiles: Sequence[int],
    *,
    replicates: Mapping[str, int],
    calendar_sha256: str | None,
    table: Mapping[str, Any],
    seed: int = SEED,
) -> dict[str, Any]:
    """Return what every record of a run is computed under, as JSON reads it."""
    record = {
        "seed": seed,
        "T": T,
        "n_eggs": N_EGGS,
        "central_baselines": CENTRAL_BASELINES,
        "B_central": B_CENTRAL,
        "B_period": B_PERIOD,
        "K_table": K_TABLE,
        "K_table_shared": K_TABLE_SHARED,
        "table_draws": {f"{n}:{s}": table_draws((n, s)) for n, s in table_keys()},
        "roster_central": list(ROSTER_CENTRAL),
        "roster_loss": list(ROSTER_LOSS),
        "cells": [asdict(cell) for cell in CELLS],
        "constructions": {k: list(v) for k, v in CONSTRUCTIONS.items()},
        "replicates": dict(replicates),
        "calendar_sha256": calendar_sha256,
        "tiles": [int(n) for n in tiles],
        "table": dict(table),
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(design: Mapping[str, Any]) -> tuple[list[int], dict[str, int], dict[str, Any]]:
    """Return a plan's tile counts, its sets a rule and its table, refusing a foreign plan.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes, or its table lacks a key.
    """
    try:
        tiles = [int(n) for n in design["tiles"]]
        replicates = {str(k): int(v) for k, v in design["replicates"].items()}
        table = dict(design["table"])
        expected = design_record(
            tiles,
            replicates=replicates,
            calendar_sha256=design["calendar_sha256"],
            table=table,
            seed=int(design["seed"]),
        )
    except (KeyError, TypeError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design) or int(design["seed"]) != SEED:
        raise ValueError("the plan was not written by this code at this seed")
    if set(replicates) != set(RULES) or min(replicates.values()) < 1:
        raise ValueError(f"the plan's sets {replicates} are not one count a rule")
    missing = [f"{n}:{s}" for n, s in table_keys() if f"{n}:{s}" not in table]
    if missing:
        raise ValueError(f"the plan's table lacks {missing[:5]}")
    return tiles, replicates, table


def task_table(design: Mapping[str, Any]) -> list[Task]:
    """Return a plan's tasks."""
    return tasks(read_design(design)[1])


def run_task(
    task: Task, design: Mapping[str, Any], *, git_head: str | None = None
) -> dict[str, Any]:
    """Run one task and return its record.

    Raises
    ------
    ValueError
        If the task is not one of the plan's.
    """
    tiles, _, table = read_design(design)
    if task not in task_table(design):
        raise ValueError(f"{task.name} is not a task of this plan")
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    row = run_set(task.rule, task.replicate, tiles, table)
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "set": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(records: Path, design: Mapping[str, Any]) -> tuple[dict[str, list[Row]], str]:
    """Return each rule's sets in replicate order and the one commit they name.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, ran under another design or holds
        another set, or the records name more than one commit.
    """
    table = task_table(design)
    names = {t.name for t in table}
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    digest = design_digest(design)
    rows: dict[str, list[Row]] = {rule: [] for rule in RULES}
    commits = set()
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design_sha256") != digest:
            raise ValueError(f"{task.name} ran under another task or design")
        row = doc.get("set")
        if not isinstance(row, dict) or (row.get("rule"), row.get("replicate")) != (
            task.rule,
            task.replicate,
        ):
            raise ValueError(f"{task.name} does not hold its own set")
        if set(row.get("cells", {})) != {c.name for c in cells_of(task.rule)}:
            raise ValueError(f"{task.name} does not hold its rule's cells")
        rows[task.rule].append(row)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop())


def _rate(count: int, n: int) -> dict[str, Any]:
    lo, hi = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson_95": [lo, hi]}


def cell_summary(rows: Sequence[Row], cell: Cell) -> dict[str, Any]:
    """Return a cell's rates, blocks kept and median statistic a construction, and its level line."""
    out: dict[str, Any] = {}
    for name in CONSTRUCTIONS[cell.rule]:
        reads = [row["cells"][cell.name][name] for row in rows]
        p = [r["p"] for r in reads]
        n = len(reads)
        rejects = {str(a): _rate(sum(1 for v in p if v is not None and v <= a), n) for a in ALPHAS}
        tested = [r["statistic"] for r in reads if r["statistic"] is not None]
        entry: dict[str, Any] = {
            "rejects": rejects,
            "untested": sum(1 for v in p if v is None),
            "blocks_kept_mean": float(np.mean([r["blocks"] for r in reads])),
            "median_statistic": float(np.median(tested)) if tested else None,
        }
        if cell.null:
            count = rejects[str(ALPHA)]["count"]
            tail = float(binom.sf(count - 1, n, ALPHA))
            entry["level"] = {"upper_tail": tail, "held": tail >= TAIL_FLOOR}
        out[name] = entry
    return out


def compose(records: Path, design: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records into every cell's summary and the level lines.

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`).
    """
    rows, commit = read_records(records, design)
    cells = {cell.name: cell_summary(rows[cell.rule], cell) for cell in CELLS}
    level = {
        f"{cell.name}/{name}": cells[cell.name][name]["level"]["held"]
        for cell in CELLS
        if cell.null
        for name in CONSTRUCTIONS[cell.rule]
    }
    seconds = {
        cell.name: float(np.mean([row["seconds"][cell.name] for row in rows[cell.rule]]))
        for cell in CELLS
    }
    return {
        "commit": commit,
        "design_sha256": design_digest(design),
        "seed": design["seed"],
        "sets": design["replicates"],
        "level": level,
        "cells": cells,
        "core_seconds_per_cell_mean": seconds,
    }


# --- the per-window check -----------------------------------------------------------------------

#: The per-window check's cells: gap model, eggs, coverage.
PER_WINDOW_CELLS: Final[tuple[tuple[str, int, float], ...]] = (
    ("shared", 30, 1.0),
    ("shared", 28, 1.0),
    ("shared", 32, 1.0),
    ("shared", 30, 0.9),
    ("shared", 30, 0.5),
    ("per-cell", 30, 0.9),
    ("per-cell", 30, 0.5),
    ("mixed", 30, 0.0),
)
PER_WINDOW_WINDOWS: Final[int] = 400
PER_WINDOW_DRAWS: Final[int] = 100
SUMMARIES: Final[tuple[str, ...]] = ("offdiag", "radius", "participation")


def per_window_mask(rng: np.random.Generator, model: str, n_eggs: int, coverage: float) -> Mask:
    """Return one window's valid cells under a gap model."""
    if model == "shared":
        return np.repeat((rng.random(T) < coverage)[:, None], n_eggs, axis=1)
    if model == "per-cell":
        return np.asarray(rng.random((T, n_eggs)) < coverage)
    # mixed: a 45-s outage and 10% per-egg loss
    valid = np.asarray(rng.random((T, n_eggs)) < 0.9)
    start = int(rng.integers(0, T - 45 + 1))
    valid[start : start + 45] = False
    return valid


def per_window_cell(index: int) -> dict[str, Any]:
    """Return one per-window cell's triples under the three constructions."""
    model, n_eggs, coverage = PER_WINDOW_CELLS[index]
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 11, index]))
    out: dict[str, list[list[float]]] = {"registered": [], "reported_only": [], "standardised": []}
    for _ in range(PER_WINDOW_WINDOWS):
        valid = per_window_mask(rng, model, n_eggs, coverage)
        z = rng.standard_normal((T, n_eggs))
        raw = triple(z, valid)
        null = np.asarray(
            [triple(rng.standard_normal((T, n_eggs)), valid) for _ in range(PER_WINDOW_DRAWS)]
        )
        out["registered"].append(raw.tolist())
        out["reported_only"].append(reported_only(z, valid).tolist())
        out["standardised"].append(((raw - null.mean(axis=0)) / null.std(axis=0, ddof=1)).tolist())
    return {"model": model, "n_eggs": n_eggs, "coverage": coverage, "triples": out}


def per_window_summary(cells: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return each cell's shift from the first cell, in the first cell's per-window SD, and moments."""
    ref = {k: np.asarray(v) for k, v in cells[0]["triples"].items()}
    out = []
    for cell in cells:
        entry: dict[str, Any] = {k: cell[k] for k in ("model", "n_eggs", "coverage")}
        for name, rows in cell["triples"].items():
            a = np.asarray(rows)
            entry[name] = {
                s: {
                    "mean": float(a[:, k].mean()),
                    "sd": float(a[:, k].std(ddof=1)),
                    "shift_in_ref_sd": float(
                        (a[:, k].mean() - ref[name][:, k].mean()) / ref[name][:, k].std(ddof=1)
                    ),
                    "q05": float(np.quantile(a[:, k], 0.05)),
                    "q95": float(np.quantile(a[:, k], 0.95)),
                }
                for k, s in enumerate(SUMMARIES)
            }
        out.append(entry)
    return out


# --- the command line ---------------------------------------------------------------------------


def main() -> int:
    """Run the per-window check, write the plan, count its tasks, run one, or compose."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    window = steps.add_parser("per-window")
    window.add_argument("--workers", type=int, default=1)
    window.add_argument("--out", type=Path, required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    plan.add_argument("--workers", type=int, default=1)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, required=True)
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "per-window":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        indices = range(len(PER_WINDOW_CELLS))
        with ProcessPoolExecutor(args.workers) as pool:
            cells = list(pool.map(per_window_cell, indices))
        doc: dict[str, Any] = {
            "seed": SEED,
            "head": start_state(Path(__file__)),
            "cells": per_window_summary(cells),
        }
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        for entry in doc["cells"]:
            line = f"{entry['model']:8s} N={entry['n_eggs']} c={entry['coverage']:.2f}"
            for name in ("registered", "reported_only", "standardised"):
                parts = entry[name]
                line += f" | {name}: " + " ".join(
                    f"{s} {parts[s]['shift_in_ref_sd']:+.2f}" for s in SUMMARIES
                )
            print(line)
        return 0

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        if args.pilot is not None and args.pilot < 1:
            sys.exit("refused: a pilot needs at least one set a rule")
        replicates = dict.fromkeys(RULES, REPLICATES if args.pilot is None else args.pilot)
        try:
            calendar = load_main_set_calendar(args.calendar)
            tiles = [s.n_tiles for s in period_driver.schedules(calendar)]
            design = design_record(
                tiles,
                replicates=replicates,
                calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
                table=build_table(args.workers),
            )
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(design, indent=1).encode("utf-8"))
        print(f"{len(task_table(design))} tasks, design {design_digest(design)} -> {args.out}")
        return 0

    design = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        table = task_table(design)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if args.step == "count":
        print(len(table))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, design)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        failed = sorted(k for k, held in doc["level"].items() if not held)
        print(
            f"composed {len(doc['cells'])} cells at {doc['commit']} -> {args.out}; "
            f"level lines failed: {failed}"
        )
        return 0

    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    drivers = (Path(__file__), Path(period_driver.__file__))
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the two drivers name commits {sorted(commits)}")
        head = commits.pop()
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    doc = run_task(target, design, git_head=head)
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc, indent=1).encode("utf-8"))
    print(f"{target.name}: {doc['provenance']['wall_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
