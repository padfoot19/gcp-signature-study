r"""The power of Test A's 24 reported combinations under a true effect (§6.1's robustness grid).

**Why.** §6.1 runs Test A at every window T ∈ {60, 300, 900, 3600} s, depth L ∈ {4, 5, 6} and
kernel, and reads one of the 24: T = 900 s, L = 5, linear. The other 23 are reported as
robustness. Power is measured for the headline alone (``docs/phase6_diagnostics.md`` 2026-08-24
and 2026-11-10), and the entries that measured it name the other depths, the RBF kernel and the
other windows as not run (``docs/phase3_diagnostics.md`` 2026-11-12 and 2026-11-13,
``docs/phase6_diagnostics.md`` 2026-11-10). So nothing says what a real effect of the claimed size
puts in the 23 cells beside a rejecting headline, and a robustness table could be read either way
after the fact. The owner asked for the measurement on 2026-11-16.

**Design.** Six cells of 400 replicate sets, at §9.2's geometry: 450 events against 4,500
baselines, N = 30, τ_s = 3 s, c = 0.5, B = 10,000. The cells are the tree-under-effect
measurement's (``study1_tree_power.py``), drawn by its functions on its 450 events of the
registered calendar, so the two measurements read the same effects:

- ``null``: no effect. The control.
- ``window_1``: ρ_w in the analysed 900 s and nowhere else, §6.8.7's anchor as it is defined.
- ``event_1``: the claimed per-event total spread evenly over the event's registered seconds.
- ``span_1``, ``span_1.5``, ``span_2``: ρ at every second drawn, at 1, 1.5 and 2 times ρ_w.

**A replicate set.**

1. Each cell's 450 events are drawn once over 4,500 s, and the four T-windows are cut from that
   draw about one centre, where §5.3 places them: a window of T seconds starts ⌊900/2⌋ − ⌊T/2⌋
   seconds after the 900-s window does.
2. For each T, 4,500 null baselines of T seconds are drawn once and serve the set's six cells.
   They are null in every cell, so sharing them pairs the cells and leaves each cell's rates what
   baselines of its own would give.
3. Features are computed at depth 6. Depths 4 and 5 are its leading coordinates.
4. Each cell at each T is tested at the three depths and both kernels. The linear kernel is read
   from the set-level engine's level sums composed at c, one permutation pass for the three
   depths. The RBF kernel is the engine's pooled-Gram test on each depth's φ-weighted features,
   σ by the median heuristic on the pooled sample. One permutation seed serves every test of a
   set, as one stream serves production's grid.

**Reading, fixed here before any replicate.** For each cell, of its 400 sets:

1. each combination's share with p < 0.05, and with p < 0.005;
2. among the sets whose headline rejects at 0.05, each other combination's share that does too;
3. the number of the 24 combinations with p < 0.05, as a distribution.

Each share is reported with its Wilson interval. This measures; it gates nothing and moves no
registered value.

**Modelling choices, each stated because it bears on the result.**

- *Events are Gaussian* in an effect cell, as generator (ii) is; baselines and the null cell's
  events are the binomial null. The tree measurement and the engine's calibrations are the same.
- *Baselines* are independent across T and shared across a set's cells.
- *The effect is generator (ii)*, an inter-egg correlation fresh each second. Another mechanism
  would fill the cells differently.
- *c = 0.5 and N = 30* are §9's provisional values.
- *450 events* are the tree measurement's seeded draw of the calendar's 465 accepted ones.

It does not measure the τ_s = 15 s rung, Tests B and C off the headline, or the archive.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

**The null follow-up (2026-11-17).** The run read its null cell at 36 of 400 sets with p < 0.05 at
T = 3,600 s, linear, L = 5, an exact binomial upper tail of 0.0006 against 0.05, and its RBF
combinations at 900 s at 28 to 34 (``docs/phase3_diagnostics.md`` 2026-11-17). A check of the draw
found no mechanism, which is an inference and not a count. The owner asked for the count on
2026-11-17. ``plan --follow-up`` writes it:

- the null cell alone, at 900 and 3,600 s, at the three depths and both kernels;
- 800 sets the run did not draw: sets 400 to 1,199 of the same design, each seeded as the design
  seeds it, so a set's null cell is what the full set would hold.

*Its reading, fixed here before any fresh set.* The count of the 800 with p < 0.05 at T = 3,600 s,
linear, L = 5, and its exact binomial upper tail against 0.05. A tail below 0.01, which is 56 sets
or more, reads as the excess recurring: Test A does not hold its level at 3,600 s in this harness,
a calibration finding for the owner. Fewer reads the 36 as a fluctuation. A true rate of 0.09
gives 56 or more with probability 0.98, and one of 0.05 with probability 0.008. The other eleven
combinations are reported the same way and decide nothing. ``compose`` does not refuse a follow-up
whose null cell is off its level: that level is what it reads.

Usage::

    python scripts/study1_robustness_grid.py plan --calendar calendar.json --out plan.json
    python scripts/study1_robustness_grid.py count --plan plan.json
    python scripts/study1_robustness_grid.py task --plan plan.json --index 0 --out records/
    python scripts/study1_robustness_grid.py compose --plan plan.json --records records/ --out grid.json

``plan --pilot N`` writes a plan of N sets, ``plan --follow-up`` the null follow-up's, and ``count``
prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §5.1, §5.3, §6.1, §6.8.7.
- ``scripts/study1_tree_power.py`` (the cells, the event draw and the 450 events).
- ``docs/phase3_diagnostics.md`` 2026-11-17 (this measurement's result).
- ``docs/phase3_diagnostics.md`` 2026-11-17, second entry (the null follow-up's result).
- ``docs/pre_registration.md`` §6.1, "How the 24 are read" (amendment 2026-11-19, third entry): the
  table of 24 is printed with this measurement's rates, counted by window in
  ``docs/phase3_diagnostics.md`` 2026-11-19. If §9 locks a c other than 0.5 or an N other than 30,
  this driver measures them again before a main-set file is read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_tree_power as tree

from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    _c_weights,
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
    scale_levels,
    wilson_ci,
)
from gcpsig.eventset.plan import LOCKED_DURATIONS
from gcpsig.paths.signature import HEADLINE_DEPTH, LOCKED_DEPTHS, _level_offsets
from gcpsig.supervised.combination import P_CLEAN
from gcpsig.supervised.phase3.run import KERNELS

F64 = npt.NDArray[np.float64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111602
#: The c §9.1's provisional selection holds, which production's grid runs every cell at.
C_PHI: Final[float] = tree.C_PHI
#: The level a robustness cell is read at, and §7.1's clean-rejection cut beside it.
ALPHA: Final[float] = tree.ALPHA
STRICT: Final[float] = P_CLEAN
REPLICATES: Final[int] = 400
#: Name, shape and multiple of each cell, in the tree measurement's terms.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("window_1", "window", 1.0),
    ("event_1", "event", 1.0),
    ("span_1", "span", 1.0),
    ("span_1.5", "span", 1.5),
    ("span_2", "span", 2.0),
)
#: §6.1's grid, from the constants production's own grid loops over.
DURATIONS: Final[tuple[int, ...]] = LOCKED_DURATIONS
DEPTHS: Final[tuple[int, ...]] = tuple(sorted(LOCKED_DEPTHS))
N_CHANNELS: Final[int] = 4
#: The geometry events are drawn at, and the one features are computed at: its deepest depth.
DRAW: Final[tree.Geometry] = tree.REGISTERED
FEATURES: Final[tree.Geometry] = replace(tree.REGISTERED, depth=max(DEPTHS))
#: The combination §6.1 reads.
HEADLINE: Final[tuple[int, int, str]] = (DRAW.T_seconds, HEADLINE_DEPTH, "linear")
#: Windows a chunk holds at the 900-s window; longer windows take fewer, for the same memory.
_CHUNK_SECONDS: Final[int] = FEATURES.chunk_size * DRAW.T_seconds


@dataclass(frozen=True)
class Part:
    """The part of the design a plan runs: its cells, its windows, and its first set."""

    cells: tuple[str, ...]
    durations: tuple[int, ...]
    first: int


#: The measurement: every cell at every window, from set 0.
WHOLE: Final[Part] = Part(cells=tuple(name for name, _, _ in CELLS), durations=DURATIONS, first=0)
#: The null follow-up, fixed here before any fresh set: the null cell at the two windows the run
#: read above the level, on the sets after the run's own.
FOLLOW_UP: Final[Part] = Part(cells=("null",), durations=(900, 3_600), first=REPLICATES)
FOLLOW_UP_REPLICATES: Final[int] = 800


@dataclass(frozen=True)
class GridTask:
    """One replicate set."""

    replicate: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return f"set_r{self.replicate:04d}"


def window_first(duration: int, draw: tree.Geometry) -> int:
    """Return the second of an event's drawn span at which its T-window of ``duration`` starts.

    §5.3 centres every T-window on one midpoint, in whole seconds: a window of T seconds starts
    ⌊T₀/2⌋ − ⌊T/2⌋ seconds after the T₀-second window the span is drawn about.

    Raises
    ------
    ValueError
        If the window leaves the drawn span, or its length does not divide by τ_s.
    """
    first = tree.REACH + draw.T_seconds // 2 - duration // 2
    if first < 0 or first + duration > draw.span_seconds or duration % draw.tau:
        raise ValueError(f"T = {duration} reads [{first}, {first + duration}) of the drawn span")
    return first


def _at_duration(features: tree.Geometry, duration: int) -> tree.Geometry:
    """Return ``features`` with a chunk that holds the same seconds at this window length."""
    return replace(features, chunk_size=max(1, _CHUNK_SECONDS // max(duration, 1)))


def _depth_columns(depth: int) -> int:
    """Return how many leading coordinates of the deepest feature make the depth-``depth`` one."""
    return int(_level_offsets(N_CHANNELS, depth)[-1][1])


def linear_cells(x: F64, y: F64, *, c: float, n_perm: int, seed: int) -> dict[int, list[float]]:
    """Return Test A's linear-kernel ``[p, MMD²]`` at each depth, from one permutation pass.

    The linear MMD² is additive over levels and φ-scaling multiplies level n's by c²ⁿ, so the
    depth-L statistic is the first L level sums composed at c (the engine's ``LevelPermResult``).
    The engine refuses features that are not at the deepest depth.
    """
    offsets = _level_offsets(N_CHANNELS, max(DEPTHS))
    levels = fast_linear_level_permutation_test(x, y, offsets=offsets, B=n_perm, seed=seed)
    cells = {}
    for depth in DEPTHS:
        weights = _c_weights(c, depth)
        observed = float(levels.level_observed[:depth] @ weights)
        permuted = levels.level_permuted[:, :depth] @ weights
        cells[depth] = [(1.0 + int(np.sum(permuted >= observed))) / (n_perm + 1.0), observed]
    return cells


def rbf_cells(x: F64, y: F64, *, c: float, n_perm: int, seed: int) -> dict[int, list[float]]:
    """Return Test A's RBF-kernel ``[p, MMD²]`` at each depth, on that depth's φ-weighted features.

    Raises
    ------
    ValueError
        If the features are not at the deepest depth. A shallower feature would otherwise be
        read as every depth above its own: the slice below takes what columns there are.
    """
    deepest = _depth_columns(max(DEPTHS))
    if x.shape[1] != deepest or y.shape[1] != deepest:
        raise ValueError(f"features of {x.shape[1]} and {y.shape[1]} coordinates, not {deepest}")
    cells = {}
    for depth in DEPTHS:
        columns = _depth_columns(depth)
        result = fast_rbf_permutation_test(
            scale_levels(np.ascontiguousarray(x[:, :columns]), c, d=N_CHANNELS, depth=depth),
            scale_levels(np.ascontiguousarray(y[:, :columns]), c, d=N_CHANNELS, depth=depth),
            B=n_perm,
            seed=seed,
        )
        cells[depth] = [float(result.p_value), float(result.observed)]
    return cells


def run_set(
    replicate: int,
    *,
    profiles: Sequence[tree.EventProfile],
    draw: tree.Geometry = DRAW,
    features: tree.Geometry = FEATURES,
    seed: int = SEED,
    cells: Sequence[tuple[str, str, float]] = CELLS,
    durations: Sequence[int] = DURATIONS,
    only_cells: Sequence[str] | None = None,
    only_durations: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Run one replicate set and return its row: every cell's 24 ``[p, MMD²]`` pairs.

    ``only_cells`` and ``only_durations`` run a part of the set. The seeds are spawned for the
    whole of ``cells`` and ``durations`` whatever is run, so a part holds what the whole set
    would hold for it.

    Raises
    ------
    ValueError
        If a part names a cell or a window the set does not have, or names none.
    """
    kept_cells = [name for name, _, _ in cells] if only_cells is None else list(only_cells)
    kept_durations = list(durations) if only_durations is None else list(only_durations)
    if not kept_cells or set(kept_cells) - {name for name, _, _ in cells}:
        raise ValueError(f"cells {kept_cells} are not a part of this set's")
    if not kept_durations or set(kept_durations) - set(durations):
        raise ValueError(f"windows {kept_durations} are not a part of this set's")
    root = np.random.SeedSequence([seed, replicate])
    children = root.spawn(len(durations) + len(cells) + 1)
    baseline_seqs = children[: len(durations)]
    event_seqs = children[len(durations) : -1]
    perm_seed = int(children[-1].generate_state(1, dtype=np.uint32)[0])
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    events: dict[tuple[str, int], F64] = {}
    for (name, shape, multiple), seq in zip(cells, event_seqs, strict=True):
        if name not in kept_cells:
            continue
        spans = tree.event_spans(shape, multiple, profiles, draw, seq)
        for duration in kept_durations:
            first = window_first(duration, draw)
            events[name, duration], _ = tree.window_features(
                spans[:, first : first + duration],
                _at_duration(features, duration),
                with_triples=False,
            )
        del spans
    lap("events")

    rows: dict[str, dict[str, Any]] = {name: {} for name, _, _ in cells if name in kept_cells}
    for duration, seq in zip(durations, baseline_seqs, strict=True):
        if duration not in kept_durations:
            continue
        y, _ = tree.baselines(_at_duration(features, duration), duration, seq, with_triples=False)
        lap("baselines")
        for name in rows:
            x = events.pop((name, duration))
            linear = linear_cells(x, y, c=C_PHI, n_perm=features.B, seed=perm_seed)
            lap("linear")
            rbf = rbf_cells(x, y, c=C_PHI, n_perm=features.B, seed=perm_seed)
            lap("rbf")
            rows[name][str(duration)] = {
                "linear": {str(depth): pair for depth, pair in linear.items()},
                "rbf": {str(depth): pair for depth, pair in rbf.items()},
            }
    return {"replicate": replicate, "cells": rows, "seconds": seconds}


def tasks(n_replicates: int = REPLICATES, first: int = 0) -> list[GridTask]:
    """Return the task table: one replicate set a task, from set ``first``."""
    return [GridTask(replicate=r) for r in range(first, first + n_replicates)]


def design_record(
    profiles: Sequence[tree.EventProfile],
    *,
    n_replicates: int,
    calendar_sha256: str | None,
    seed: int = SEED,
    draw: tree.Geometry = DRAW,
    features: tree.Geometry = FEATURES,
    follow_up: bool = False,
) -> dict[str, Any]:
    """Return what every record of a run is computed under, as JSON reads it.

    The measurement's own record has no ``follow_up`` entry, so its plans read as they were
    written. The null follow-up's names its part of the design.
    """
    record: dict[str, Any] = {
        "seed": seed,
        "events_seed": tree.SEED,
        "c_phi": C_PHI,
        "alpha": ALPHA,
        "strict": STRICT,
        "replicates": n_replicates,
        "cells": [list(cell) for cell in CELLS],
        "durations": list(DURATIONS),
        "depths": list(DEPTHS),
        "kernels": list(KERNELS),
        "headline": list(HEADLINE),
        "geometry": asdict(draw),
        "feature_depth": features.depth,
        "window_first": {str(t): window_first(t, draw) for t in DURATIONS},
        "calendar_sha256": calendar_sha256,
        "profiles": [asdict(profile) for profile in profiles],
    }
    if follow_up:
        record["follow_up"] = asdict(FOLLOW_UP)
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(
    design: Mapping[str, Any],
) -> tuple[tuple[tree.EventProfile, ...], tree.Geometry, tree.Geometry, int]:
    """Return a plan's profiles, its two geometries and its set count, refusing a foreign plan.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own profiles and geometry.
    """
    try:
        draw = tree.Geometry(**design["geometry"])
        features = replace(draw, depth=int(design["feature_depth"]))
        profiles = tuple(
            tree.EventProfile(
                event_id=int(p["event_id"]),
                year=int(p["year"]),
                registered_seconds=int(p["registered_seconds"]),
                segments=tuple((int(a), int(b)) for a, b in p["segments"]),
            )
            for p in design["profiles"]
        )
        n_replicates = int(design["replicates"])
        expected = design_record(
            profiles,
            n_replicates=n_replicates,
            calendar_sha256=design["calendar_sha256"],
            seed=int(design["seed"]),
            draw=draw,
            features=features,
            follow_up="follow_up" in design,
        )
    except (KeyError, TypeError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design) or int(design["seed"]) != SEED:
        raise ValueError("the plan was not written by this code at this seed")
    if len(profiles) != draw.m_events:
        raise ValueError(f"{len(profiles)} profiles for {draw.m_events} events")
    if features.depth != max(DEPTHS):
        raise ValueError(f"features at depth {features.depth}, not {max(DEPTHS)}")
    return profiles, draw, features, n_replicates


def part_of(design: Mapping[str, Any]) -> Part:
    """Return the part of the design a plan runs. The plan is one :func:`read_design` accepts."""
    return FOLLOW_UP if "follow_up" in design else WHOLE


def task_table(design: Mapping[str, Any]) -> list[GridTask]:
    """Return a plan's tasks: its sets, from its part's first."""
    _, _, _, n_replicates = read_design(design)
    return tasks(n_replicates, part_of(design).first)


def run_task(
    task: GridTask, design: Mapping[str, Any], *, git_head: str | None = None
) -> dict[str, Any]:
    """Run one replicate set, or the plan's part of it, and return its record.

    Raises
    ------
    ValueError
        If the task is not one of the plan's.
    """
    profiles, draw, features, _ = read_design(design)
    if task not in task_table(design):
        raise ValueError(f"{task.name} is not a task of this plan")
    part = part_of(design)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    row = run_set(
        task.replicate,
        profiles=profiles,
        draw=draw,
        features=features,
        only_cells=part.cells,
        only_durations=part.durations,
    )
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "set": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(records: Path, design: Mapping[str, Any]) -> tuple[list[Row], str, float]:
    """Return the sets in replicate order, the one commit they name, and their peak memory.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, ran under another design or holds
        another set, or the records name more than one commit.
    """
    table = task_table(design)
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in {t.name for t in table})
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    digest = design_digest(design)
    rows: list[Row] = []
    commits = set()
    peak = 0.0
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design_sha256") != digest:
            raise ValueError(f"{task.name} ran under another task or design")
        row = doc.get("set")
        if not isinstance(row, dict) or row.get("replicate") != task.replicate:
            raise ValueError(f"{task.name} does not hold its own set")
        rows.append(row)
        provenance = doc.get("provenance") or {}
        commits.add(provenance.get("git_head"))
        peak = max(peak, float(provenance.get("peak_rss_self_gb") or 0.0))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop()), peak


def combination(duration: int, depth: int, kernel: str) -> str:
    """Return a combination's name in the result."""
    return f"T{duration}_L{depth}_{kernel}"


def combinations(durations: Sequence[int] = DURATIONS) -> list[str]:
    """Return the combinations at ``durations``, in §6.1's order: window, then depth, then kernel.

    At §6.1's four windows they are its 24.
    """
    return [combination(t, d, k) for t in durations for d in DEPTHS for k in KERNELS]


def set_values(
    row: Row, cell: str, index: int, durations: Sequence[int] = DURATIONS
) -> dict[str, float]:
    """Return one cell's p-values (``index`` 0) or MMD²s (``index`` 1) of a set, by combination.

    Raises
    ------
    ValueError
        If the set lacks one of the cell's combinations at ``durations``.
    """
    try:
        values = {
            combination(t, d, k): float(row["cells"][cell][str(t)][k][str(d)][index])
            for t in durations
            for d in DEPTHS
            for k in KERNELS
        }
    except (KeyError, IndexError, TypeError) as missing:
        raise ValueError(f"set {row.get('replicate')} lacks a combination of {cell}") from missing
    return values


def _rate(count: int, n: int) -> dict[str, Any]:
    return {
        "count": count,
        "n": n,
        "rate": count / n if n else None,
        "wilson": list(wilson_ci(count, n)) if n else None,
    }


def cell_summary(
    rows: Sequence[Row], cell: str, durations: Sequence[int] = DURATIONS
) -> dict[str, Any]:
    """Return one cell's shares over the combinations at ``durations``, in the reading's order.

    ``durations`` hold the headline's window.
    """
    n = len(rows)
    p_values = [set_values(row, cell, 0, durations) for row in rows]
    statistics = [set_values(row, cell, 1, durations) for row in rows]
    names = combinations(durations)
    headline = combination(*HEADLINE)
    with_headline = [p for p in p_values if p[headline] < ALPHA]
    k = len(with_headline)
    counts = Counter(sum(p[name] < ALPHA for name in names) for p in p_values)
    return {
        "n": n,
        "rejects_at_alpha": {
            name: _rate(sum(p[name] < ALPHA for p in p_values), n) for name in names
        },
        "rejects_at_strict": {
            name: _rate(sum(p[name] < STRICT for p in p_values), n) for name in names
        },
        "given_headline_rejects": {
            name: _rate(sum(p[name] < ALPHA for p in with_headline), k)
            for name in names
            if name != headline
        },
        "combinations_rejecting": {
            str(count): _rate(sets, n) for count, sets in sorted(counts.items())
        },
        "median_statistic": {
            name: float(np.median([s[name] for s in statistics])) for name in names
        },
    }


def compose(records: Path, design: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records into the result, with the instrument's check.

    The null follow-up has no such check, since the null cell's level is what it reads. Its
    result carries each combination's exact binomial upper tail against 0.05 instead: the
    probability of its count or more among as many sets at that level.

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`), or the measurement's null cell does
        not hold its level on the headline: its rejection rate at 0.05 must have a Wilson
        interval containing 0.05.
    """
    rows, commit, peak = read_records(records, design)
    part = part_of(design)
    cells = {name: cell_summary(rows, name, part.durations) for name in part.cells}
    null = cells[CELLS[0][0]]["rejects_at_alpha"]
    follow_up: dict[str, Any] = {}
    if part == WHOLE:
        low, high = null[combination(*HEADLINE)]["wilson"]
        if not low <= ALPHA <= high:
            raise ValueError(
                f"the null cell's headline rejects at [{low:.4f}, {high:.4f}], not at {ALPHA}"
            )
    else:
        follow_up = {
            "first_set": part.first,
            "null_upper_tail": {
                name: float(binom.sf(rate["count"] - 1, rate["n"], ALPHA))
                for name, rate in null.items()
            },
        }
    seconds: dict[str, list[float]] = {}
    for row in rows:
        for key, value in row["seconds"].items():
            seconds.setdefault(key, []).append(float(value))
    return {
        **follow_up,
        "commit": commit,
        "design_sha256": design_digest(design),
        "seed": design["seed"],
        "sets": design["replicates"],
        "alpha": ALPHA,
        "strict": STRICT,
        "headline": combination(*HEADLINE),
        "peak_rss_gb": peak,
        "cells": cells,
        "core_seconds_per_set": {
            key: {"mean": float(np.mean(v)), "max": float(np.max(v))}
            for key, v in sorted(seconds.items())
        },
    }


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    plan.add_argument("--follow-up", action="store_true")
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

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        n_replicates = FOLLOW_UP_REPLICATES if args.follow_up else REPLICATES
        if args.pilot is not None:
            n_replicates = args.pilot
        if n_replicates < 1:
            sys.exit("refused: a pilot needs at least one set")
        try:
            calendar = load_main_set_calendar(args.calendar)
            profiles = tree.event_profiles(calendar, DRAW)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        design = design_record(
            profiles,
            n_replicates=n_replicates,
            calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
            follow_up=args.follow_up,
        )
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
        print(f"composed {len(doc['cells'])} cells at {doc['commit']} -> {args.out}")
        return 0

    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    # This driver runs the tree measurement's draws, so both files must be the commit's.
    drivers = (Path(__file__), Path(tree.__file__))
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the two drivers name commits {sorted(commits)}")
        (commit,) = commits
        record = run_task(target, design, git_head=commit)
        for driver in drivers:
            unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
