r"""A second window rule for Test A: the registered periods, beside §5.3's central window.

**Why.** Test A reads the 900 s at the centre of each event (§5.3). On the registered calendar
that is 116 of the 5,824 registered hours. An effect of the claimed size spread over the registered
period is rejected in 36 of 400 synthetic sets, and reached no positive verdict in 400
(``docs/phase3_diagnostics.md`` 2026-11-17, ``docs/phase6_diagnostics.md`` 2026-11-16, second
entry). §6.8.7 and §7.8-A4 disclose that as scope. On 2026-11-20 the owner decided that Phase 3
gets a second window rule, read with the central one as §6.6 reads its two rules, and that the
rule is designed and measured before anything is amended. This is that measurement's first stage:
Test A alone. Test D, the §6.8.6 gate and Phase 5 on the rule are a second stage.

**The rule measured.**

1. *Tiles.* Each registered window of L seconds holds n = max(1, ⌊L / 900⌋) tiles of 900 s, the
   block of n tiles centred in it as §5.3 centres a window: it starts ⌊L/2⌋ − ⌊900n/2⌋ seconds
   after the window does. A window of 900 s or more has its tiles wholly inside it. A shorter one
   has one tile, which is §5.3's window.
2. *Baselines.* An event's whole schedule of tiles moved by a whole number of weeks is a shadow
   schedule. Its tiles keep the event's times of day and weekdays. The candidate takes five
   shadows within six weeks either side of the event, so they share its season and, away
   from the turn of a year, its year.
3. *The null.* An event and its shadows are a block. A permutation picks, in every block at once,
   which of its schedules is read as the event; the others are its baselines. Tiles of one
   schedule stay together. B = 10,000 such permutations.
4. *The statistic.* The unbiased linear MMD² of the §5.1 feature at L = 5, level n weighted by
   c²ⁿ, between the event tiles and the baseline tiles. Two weightings are candidates: every tile
   equal, and every event equal (a tile weighted by 1/√(its event's tiles), which is how a
   Stouffer Z across events weights them).
5. *The combination.* Test A's p is twice the smaller of the two rules' p, at most 1.

*Why whole schedules are permuted.* On the registered calendar the ten longest events hold 18%
of the tiles and one holds 892. A permutation of single tiles reads those as independent draws.
If the archive's days differ at all it rejects a null too often; the structured cells measure it.

**Design.** Three families of replicate sets on the calendar's 465 schedules. A family's cells
share one draw of shadows and of central baselines, which are null in every cell, so sharing
pairs the cells and leaves each cell's rates what baselines of its own would give.

- ``plain``, thirty eggs, 600 sets: ``null``; ``spread_0.5``, ``spread_0.75``, ``spread_1`` and
  ``spread_1.5``, that multiple of the claimed per-event total spread evenly over the event's
  registered seconds; ``window_1``, ρ_w in §5.3's 900 s and nowhere else; ``hour_1``, the claimed
  total in the hour about §5.3's centre, or in the block holding it where that is shorter;
  ``field_30``, ξ₀ at every registered second.
- ``structured``, thirty eggs, 400 sets: ``null_structured`` and ``spread_1_structured``, on
  variances that differ by year and by burst. The year term and the bursts are §6.8.5 (a-ii)'s at
  1×: a standard normal a calendar year times A_W on the variance, and bursts at one in 30 days,
  exponential with a 6-h mean, the variance × (1 + 10 A_W) inside one. An event's five near
  shadows carry its year's term, and five far ones a year term of their own, as shadows drawn
  from other years would. Each schedule and each central baseline has bursts of its own.
- ``eggs_65``, sixty-five eggs, 200 sets: ``field_65``, ξ₀ at every registered second.

**A replicate set.** Each event's ten shadow schedules are drawn as the binomial null. Each
cell's event is drawn over its tile blocks, and §5.3's window is cut from the block that holds
it, so the two rules read the same seconds. The central rule is production's Test A on the 465
central windows against 4,650 null windows. The period rule is read with the first two, the first
five (the candidate) and all ten shadows, under both weightings; in ``structured`` the far five
are read too. In the two null cells a permutation of single tiles over the candidate's tiles is
read beside it, B = 2,000.

**Reading, fixed here before any replicate.** The candidate is five near shadows. Four lines:

1. *Level.* On ``null`` the central rule, the period rule under each weighting and each
   combination, and on ``null_structured`` the period rule under each weighting, reject at 0.05
   in a count whose exact binomial upper tail against 0.05 is at least 0.01.
2. *A spread effect.* On ``spread_1`` the combination rejects at 0.05 in at least 0.80 of sets.
3. *A concentrated effect.* On ``window_1`` the combination rejects at 0.05 in at least 0.95 of
   sets. The central rule alone reads 0.99 there (``docs/phase3_diagnostics.md`` 2026-11-17).
4. *The weighting.* The weighting adopted is the one whose combination has the higher of its two
   rates on ``spread_1`` and ``field_65``, taking each weighting's lower rate. If the two lower
   rates differ by no more than two standard errors of their difference, it is every tile equal.
   Lines 2 and 3 are read on the weighting adopted.

Reported, with no line: every rate at 0.025, 0.005 and 0.0025; the central rule and the
combinations on ``null_structured``, where the central rule's baselines carry year terms of their
own (§7.8-D2's exposure, not this rule's); the far shadows; the permutation of single tiles; two
and ten shadows; ``hour_1``, ``field_30`` and the structured effect; the multiple at which each
reading reaches 0.80, by §6.8.7's interpolation, and the median statistic at each multiple; and
the level shares against §7.6's region. This measures. It gates nothing and moves no registered
value.

**Modelling choices, each stated because it bears on the result.**

- *Events are Gaussian* in an effect cell, as generator (ii) is; shadows, central baselines and
  the null cells' events are the binomial null. The tree measurement does the same.
- *Every schedule of a block has all its tiles.* On the archive a shadow tile can fail §4.5's
  egg count or coverage and leave. Read from the calendar alone, five near shadows fit for 89% of
  events and two for 99%; the egg count and the coverage need the archive.
- *A structured variance* scales each egg's deviation from 100, generator (iii)'s form. The
  year's mean shift and lag-1 terms of §6.8.5's era model are not drawn.
- *The effect is generator (ii)*, an inter-egg correlation fresh each second.
- *c = 0.5* is §9's provisional value, and thirty eggs §6.8.7's calibration count.

It does not measure Tests B, C or D, the gate or Phase 5 on the rule, a shadow with tiles
missing, a roster that changes within a set, or the archive.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_period_rule.py plan --calendar calendar.json --out plan.json
    python scripts/study1_period_rule.py count --plan plan.json
    python scripts/study1_period_rule.py task --plan plan.json --index 0 --out records/
    python scripts/study1_period_rule.py compose --plan plan.json --records records/ --out rule.json

``plan --pilot N`` writes a plan of N sets a family.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.1, §5.3, §6.1, §6.6, §6.8.5, §6.8.7, §7.8-A4, §7.8-D2.
- ``scripts/study1_tree_power.py`` (the generator, the features and the provisional constants).
- ``docs/phase3_diagnostics.md`` 2026-11-20, the record of this stage's run (Vanda, 1,200 sets).
- Westfall & Young (1993), the min-p of several tests; Bonferroni's bound is what the
  combination uses.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import sparse
from scipy.stats import binom

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_tree_power as tree

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.anchor import GCP_ANCHOR_XI0, rho_window_equivalent
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_EXCESS,
    BURST_MEAN_SECONDS,
    BURST_RATE_PER_DAY,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    EVENT_SET_INJECTION,
    _c_weights,
    fast_linear_level_permutation_test,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.paths.signature import _level_offsets
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised.combination import P_CLEAN
from gcpsig.supervised.level_locus import CORRELATION_LEVEL2_MIN, CORRELATION_LEVEL5_MAX

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112001
#: §9.1's provisional c, the level a rule is read at, and §7.1's clean-rejection cut.
C_PHI: Final[float] = tree.C_PHI
ALPHA: Final[float] = tree.ALPHA
STRICT: Final[float] = P_CLEAN
#: A tile's seconds: §5.3's headline window.
TILE: Final[int] = tree.REGISTERED.T_seconds
N_CHANNELS: Final[int] = 4
#: Shadows drawn a schedule, and how many of them are near ones.
SHADOWS: Final[int] = 10
NEAR: Final[int] = 5
#: The central rule's baselines an event, §4.5's count.
CENTRAL_BASELINES: Final[int] = tree.REGISTERED.n_baseline_per_event
#: The shadows each reading takes, by index among the ten. The far five are read in a
#: structured family, where alone they differ from the near five.
READINGS: Final[Mapping[str, tuple[int, ...]]] = {
    "near_2": (0, 1),
    "near_5": tuple(range(NEAR)),
    "all_10": tuple(range(SHADOWS)),
}
FAR_READING: Final[tuple[str, tuple[int, ...]]] = ("far_5", tuple(range(NEAR, SHADOWS)))
CANDIDATE: Final[str] = "near_5"
#: A tile's weight under each weighting, as a power of its event's tile count.
WEIGHTINGS: Final[Mapping[str, float]] = {"tile": 0.0, "event": -0.5}
#: The permutation of single tiles, the comparison: its permutations and its coordinates.
TILE_LEVEL_PERMUTATIONS: Final[int] = 2_000
_SPAN_TOLERANCE: Final[float] = 1e-12
_RESIDUAL_TOLERANCE: Final[float] = 1e-6
#: Bursts that began this long before a schedule are drawn: 28 mean durations.
_BURST_LEAD_SECONDS: Final[int] = 7 * 86_400
#: The lines.
TAIL_FLOOR: Final[float] = 0.01
SPREAD_LINE: Final[float] = 0.80
WINDOW_LINE: Final[float] = 0.95
TARGET: Final[float] = tree.TARGET
_PERMUTATION_CHUNK: Final[int] = 1_000


@dataclass(frozen=True)
class Family:
    """Sets that share one draw of shadows: an egg count, a background, and the cells on it."""

    name: str
    n_eggs: int
    structured: bool
    #: Name, shape and multiple of each cell.
    cells: tuple[tuple[str, str, float], ...]
    replicates: int


FAMILIES: Final[tuple[Family, ...]] = (
    Family(
        name="plain",
        n_eggs=30,
        structured=False,
        cells=(
            ("null", "null", 0.0),
            ("spread_0.5", "spread", 0.5),
            ("spread_0.75", "spread", 0.75),
            ("spread_1", "spread", 1.0),
            ("spread_1.5", "spread", 1.5),
            ("window_1", "window", 1.0),
            ("hour_1", "hour", 1.0),
            ("field_30", "field", 1.0),
        ),
        replicates=600,
    ),
    Family(
        name="structured",
        n_eggs=30,
        structured=True,
        cells=(("null_structured", "null", 0.0), ("spread_1_structured", "spread", 1.0)),
        replicates=400,
    ),
    Family(
        name="eggs_65",
        n_eggs=65,
        structured=False,
        cells=(("field_65", "field", 1.0),),
        replicates=200,
    ),
)
#: The cells the lines read, and the multiples of the spread curve.
NULL_CELL: Final[str] = "null"
STRUCTURED_NULL_CELL: Final[str] = "null_structured"
SPREAD_CELL: Final[str] = "spread_1"
WINDOW_CELL: Final[str] = "window_1"
FIELD_CELL: Final[str] = "field_65"
SPREAD_CURVE: Final[tuple[tuple[float, str], ...]] = (
    (0.5, "spread_0.5"),
    (0.75, "spread_0.75"),
    (1.0, "spread_1"),
    (1.5, "spread_1.5"),
)
#: The hour ``hour_1`` puts the claimed total in.
HOUR: Final[int] = 3_600


@dataclass(frozen=True)
class Block:
    """One registered window's tiles."""

    tiles: int
    #: Seconds from the schedule's first block to this one.
    offset: int
    #: The registered seconds inside the block, as ``[first, end)`` in block seconds.
    registered: tuple[int, int]


@dataclass(frozen=True)
class Schedule:
    """One event's tiles, as the rule cuts them from its registered windows."""

    event_id: int
    #: The calendar year of §5.3's window, as the tree measurement reads an event's year.
    year: int
    #: S_e: its registered seconds, over all its windows.
    registered_seconds: int
    blocks: tuple[Block, ...]
    #: The block that holds §5.3's window.
    central_block: int

    @property
    def n_tiles(self) -> int:
        """Its tiles, over all its blocks."""
        return sum(block.tiles for block in self.blocks)

    @property
    def central_first(self) -> int:
        """The second of the central block at which §5.3's window starts."""
        return (TILE * self.blocks[self.central_block].tiles) // 2 - TILE // 2


@dataclass(frozen=True)
class PeriodTask:
    """One replicate set of one family."""

    family: str
    replicate: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return f"{self.family}_r{self.replicate:04d}"


def schedules(calendar: Sequence[EventWindow]) -> tuple[Schedule, ...]:
    """Return every event's schedule of tiles, in the order of the events' numbers.

    A registered window of L seconds holds max(1, ⌊L / 900⌋) tiles, centred in it by §5.3's
    whole-second rule. §5.3's own window is placed by production's ``centred_window_start``, and
    the block it lies in is the event's central block.

    Raises
    ------
    ValueError
        If an event's central window is not the centred 900 s of one of its blocks.
    """
    by_event: dict[int, list[EventWindow]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    one = timedelta(seconds=1)
    out = []
    for event_id in sorted(by_event):
        windows = sorted(by_event[event_id], key=lambda w: (w.start, w.end))
        central = centred_window_start([(w.start, w.end - one) for w in windows], TILE)
        blocks = []
        central_block = None
        origin = None
        for window in windows:
            length = round((window.end - window.start).total_seconds())
            tiles = max(1, length // TILE)
            lead = length // 2 - (TILE * tiles) // 2
            start = window.start + timedelta(seconds=lead)
            origin = start if origin is None else origin
            first = max(0, -lead)
            blocks.append(
                Block(
                    tiles=tiles,
                    offset=round((start - origin).total_seconds()),
                    registered=(first, min(TILE * tiles, length - lead)),
                )
            )
            if window.start + timedelta(seconds=length // 2 - TILE // 2) == central:
                central_block = len(blocks) - 1 if central_block is None else central_block
        if central_block is None:
            raise ValueError(f"event {event_id}: §5.3's window is in none of its blocks")
        out.append(
            Schedule(
                event_id=event_id,
                year=central.astimezone(timezone.utc).year,
                registered_seconds=sum(round((w.end - w.start).total_seconds()) for w in windows),
                blocks=tuple(blocks),
                central_block=central_block,
            )
        )
    return tuple(out)


def rho_block(shape: str, multiple: float, schedule: Schedule, index: int, n_eggs: int) -> F64:
    """Return the correlation at each second of one block of an event's schedule.

    Raises
    ------
    ValueError
        If the shape is not one of the design's.
    """
    block = schedule.blocks[index]
    rho = np.zeros(TILE * block.tiles, dtype=np.float64)
    first, end = block.registered
    if shape == "null":
        return rho
    if shape == "spread":
        rho[first:end] = multiple * rho_window_equivalent(
            n_eggs, float(schedule.registered_seconds)
        )
    elif shape == "field":
        rho[first:end] = multiple * GCP_ANCHOR_XI0
    elif shape in ("window", "hour"):
        if index == schedule.central_block:
            seconds = TILE if shape == "window" else min(HOUR, rho.size)
            start = schedule.central_first + TILE // 2 - seconds // 2
            rho[start : start + seconds] = multiple * rho_window_equivalent(n_eggs, float(seconds))
    else:
        raise ValueError(f"unknown shape {shape!r}")
    return rho


def burst_seconds(schedule: Schedule, rng: np.random.Generator) -> list[npt.NDArray[np.bool_]]:
    """Return, block by block, the seconds of one schedule that lie in a burst.

    §6.8.5 (a-ii)'s bursts on the schedule's own time line: starts a Poisson process, durations
    exponential, counted once where two overlap. Bursts under way when the schedule begins are
    drawn from :data:`_BURST_LEAD_SECONDS` before it.
    """
    last = schedule.blocks[-1]
    horizon = _BURST_LEAD_SECONDS + last.offset + TILE * last.tiles
    count = int(rng.poisson(horizon * BURST_RATE_PER_DAY / 86_400.0))
    starts = rng.integers(0, horizon, size=count) - _BURST_LEAD_SECONDS
    ends = starts + rng.exponential(BURST_MEAN_SECONDS, size=count).astype(np.int64) + 1
    out = []
    for block in schedule.blocks:
        inside = np.zeros(TILE * block.tiles, dtype=np.bool_)
        for start, end in zip(starts.tolist(), ends.tolist(), strict=True):
            lo, hi = max(0, start - block.offset), min(inside.size, end - block.offset)
            if lo < hi:
                inside[lo:hi] = True
        out.append(inside)
    return out


def variance_multipliers(
    schedule: Schedule, year_term: float, rng: np.random.Generator
) -> list[F64]:
    """Return one schedule's per-second variance multiplier, block by block.

    ``(1 + A_W · year_term)`` at every second, times ``(1 + 10 A_W)`` inside a burst: §6.8.5
    (a-ii)'s era variance and bursts at 1×.
    """
    return [
        (1.0 + A_W * year_term) * np.where(inside, 1.0 + BURST_EXCESS, 1.0)
        for inside in burst_seconds(schedule, rng)
    ]


def scaled(trial_sums: F32, multiplier: F64) -> F32:
    """Scale each egg's deviation from the theoretical mean so its variance is multiplied.

    ``trial_sums`` ends in an egg axis and ``multiplier`` matches the axes before it.
    """
    mean = np.float32(TRIAL_THEORETICAL_MEAN)
    root = np.sqrt(multiplier).astype(np.float32)[..., None]
    return np.asarray(mean + (trial_sums - mean) * root, dtype=np.float32)


def null_seconds(seconds: int, n_eggs: int, seed_seq: np.random.SeedSequence) -> F32:
    """Draw ``(seconds, eggs)`` trial sums of the binomial null, by the engine's own draw."""
    return np.asarray(
        _generate_window_trial_sums(
            injection=EVENT_SET_INJECTION,
            magnitude=0.0,
            n_paths=1,
            T_seconds=seconds,
            n_eggs_per_window=n_eggs,
            seed_seq=seed_seq,
        )[:, 0, :],
        dtype=np.float32,
    )


def level_squares(features: F64, offsets: Sequence[tuple[int, int]]) -> F64:
    """Return the sum over the rows of each level's squared norm."""
    return np.asarray(
        [float(np.einsum("ij,ij->", features[:, a:b], features[:, a:b])) for a, b in offsets],
        dtype=np.float64,
    )


def draw_choices(n_blocks: int, n_schedules: int, n_perm: int, seed: int) -> I64:
    """Return, for each permutation and block, which of the block's schedules is the event.

    Schedule 0 is the event as observed. Every block draws independently and uniformly.
    """
    rng = np.random.default_rng(seed)
    return np.asarray(rng.integers(0, n_schedules, size=(n_perm, n_blocks)), dtype=np.int64)


def block_statistics(
    sums: F64,
    squares: F64,
    tiles: npt.NDArray[np.int64],
    weights: F64,
    offsets: Sequence[tuple[int, int]],
    choices: I64,
) -> F64:
    """Return each level's weighted unbiased linear MMD² under each row of ``choices``.

    ``sums[b, j]`` is the sum of the features of schedule j of block b and ``squares[b, j]`` the
    sum of their squared norms a level; every schedule of block b has ``tiles[b]`` tiles, each
    weighted ``weights[b]``. Under a row of ``choices`` the schedule it names in each block is the
    event sample X and the block's other k schedules are the baseline sample Y. With a_i a tile's
    weight over its sample's total, a level's statistic is

        (‖Σ a_i x_i‖² − Σ a_i² ‖x_i‖²) / (1 − Σ a_i²)  +  the same for Y  −  2 ⟨Σ a_i x_i, Σ a_j y_j⟩,

    which is §6.1's unbiased estimator where the weights are equal.

    Raises
    ------
    ValueError
        If a block has fewer than two schedules, or the arrays disagree in shape.
    """
    n_blocks, n_schedules, dim = sums.shape
    k = n_schedules - 1
    if k < 1 or squares.shape != (n_blocks, n_schedules, len(offsets)):
        raise ValueError(f"sums of shape {sums.shape} and squares of shape {squares.shape}")
    if tiles.shape != (n_blocks,) or weights.shape != (n_blocks,) or choices.shape[1] != n_blocks:
        raise ValueError("tiles, weights and choices must each hold one entry a block")
    total = float(weights @ tiles)
    flat_sums = (sums * weights[:, None, None]).reshape(n_blocks * n_schedules, dim)
    flat_squares = (squares * (weights**2)[:, None, None]).reshape(n_blocks * n_schedules, -1)
    all_sums = flat_sums.sum(axis=0)
    all_squares = flat_squares.sum(axis=0)
    own_x = float((weights**2) @ tiles) / total**2
    own_y = own_x / k
    out = np.empty((choices.shape[0], len(offsets)), dtype=np.float64)
    base = np.arange(n_blocks, dtype=np.int64) * n_schedules
    for first in range(0, choices.shape[0], _PERMUTATION_CHUNK):
        chunk = choices[first : first + _PERMUTATION_CHUNK]
        rows = chunk.shape[0]
        pick = sparse.csr_matrix(
            (
                np.ones(rows * n_blocks, dtype=np.float64),
                (base[None, :] + chunk).ravel(),
                np.arange(0, rows * n_blocks + 1, n_blocks),
            ),
            shape=(rows, n_blocks * n_schedules),
        )
        x_sum = np.asarray(pick @ flat_sums)
        x_squares = np.asarray(pick @ flat_squares)
        mean_x = x_sum / total
        mean_y = (all_sums[None, :] - x_sum) / (k * total)
        squares_x = x_squares / total**2
        squares_y = (all_squares[None, :] - x_squares) / (k * total) ** 2
        for level, (a, b) in enumerate(offsets):
            xx = np.einsum("ij,ij->i", mean_x[:, a:b], mean_x[:, a:b])
            yy = np.einsum("ij,ij->i", mean_y[:, a:b], mean_y[:, a:b])
            xy = np.einsum("ij,ij->i", mean_x[:, a:b], mean_y[:, a:b])
            out[first : first + rows, level] = (
                (xx - squares_x[:, level]) / (1.0 - own_x)
                + (yy - squares_y[:, level]) / (1.0 - own_y)
                - 2.0 * xy
            )
    return out


def period_test(
    sums: F64,
    squares: F64,
    tiles: npt.NDArray[np.int64],
    *,
    power: float,
    c: float,
    n_perm: int,
    seed: int,
) -> dict[str, Any]:
    """Return the period rule's p, statistic and level statistics for one stack of schedules.

    ``sums[:, 0]`` is the event's schedule and ``sums[:, 1:]`` the shadows read. ``power`` is the
    weighting's: a tile weighs its event's tile count to that power. The p-value counts as §6.1
    counts, (1 + #{permuted ≥ observed}) / (B + 1).
    """
    offsets = _level_offsets(N_CHANNELS, len(squares[0, 0]))
    weights = np.asarray(tiles, dtype=np.float64) ** power
    level_weights = _c_weights(c, len(offsets))
    observed = block_statistics(
        sums, squares, tiles, weights, offsets, np.zeros((1, sums.shape[0]), dtype=np.int64)
    )[0]
    choices = draw_choices(sums.shape[0], sums.shape[1], n_perm, seed)
    permuted = block_statistics(sums, squares, tiles, weights, offsets, choices) @ level_weights
    statistic = float(observed @ level_weights)
    return {
        "p": (1.0 + int(np.sum(permuted >= statistic))) / (n_perm + 1.0),
        "statistic": statistic,
        "levels": [float(v) for v in observed * level_weights],
    }


def central_test(x: F64, y: F64, *, c: float, n_perm: int, seed: int) -> dict[str, Any]:
    """Return the central rule's p, statistic and level statistics: the engine's Test A."""
    offsets = _level_offsets(N_CHANNELS, tree.REGISTERED.depth)
    levels = fast_linear_level_permutation_test(x, y, offsets=offsets, B=n_perm, seed=seed)
    level_weights = _c_weights(c, len(offsets))
    return {
        "p": float(levels.p_value_at_c(c)),
        "statistic": float(levels.statistic_at_c(c)),
        "levels": [float(v) for v in levels.level_observed * level_weights],
    }


def span_basis(features: F64, c: float) -> F64:
    """Return an orthonormal basis of the span of φ-weighted features, as columns.

    The 1,364 coordinates of a §5.1 feature span 44 dimensions (§6.6). The basis keeps every
    direction above rounding, so inner products in it are the features' own.
    """
    weighted = scale_levels(features, c, d=N_CHANNELS, depth=tree.REGISTERED.depth)
    _, singular, rows = np.linalg.svd(weighted, full_matrices=False)
    return np.asarray(rows[singular > singular[0] * _SPAN_TOLERANCE].T, dtype=np.float64)


def in_span(features: F64, basis: F64, c: float) -> F64:
    """Return φ-weighted features in ``basis``'s coordinates, refusing ones that leave its span.

    Raises
    ------
    ValueError
        If a feature's part outside the span exceeds :data:`_RESIDUAL_TOLERANCE` of its norm.
    """
    weighted = scale_levels(features, c, d=N_CHANNELS, depth=tree.REGISTERED.depth)
    coordinates = weighted @ basis
    left = np.einsum("ij,ij->i", weighted, weighted) - np.einsum(
        "ij,ij->i", coordinates, coordinates
    )
    worst = float(np.max(left / np.einsum("ij,ij->i", weighted, weighted)))
    if worst > _RESIDUAL_TOLERANCE**2:
        raise ValueError(f"a feature has {math.sqrt(worst):.2e} of its norm outside the span")
    return np.asarray(coordinates, dtype=np.float64)


def tile_level_test(x: F64, y: F64, *, n_perm: int, seed: int) -> dict[str, Any]:
    """Return the p of a permutation of single tiles: the comparison the block null is read beside.

    ``x`` and ``y`` are φ-weighted features in the span's coordinates, so the unbiased linear MMD²
    of their rows is the statistic at c. Each permutation relabels the pooled rows.
    """
    pooled = np.vstack([x, y])
    norms = np.einsum("ij,ij->i", pooled, pooled)
    m, n = x.shape[0], y.shape[0]
    all_sum, all_norm = pooled.sum(axis=0), float(norms.sum())

    def statistic(index: npt.NDArray[np.intp]) -> float:
        sx = pooled[index].sum(axis=0)
        qx = float(norms[index].sum())
        sy = all_sum - sx
        return float(
            (sx @ sx - qx) / (m * (m - 1))
            + (sy @ sy - (all_norm - qx)) / (n * (n - 1))
            - 2.0 * (sx @ sy) / (m * n)
        )

    observed = statistic(np.arange(m))
    rng = np.random.default_rng(seed)
    count = sum(statistic(rng.permutation(m + n)[:m]) >= observed for _ in range(n_perm))
    return {"p": (1.0 + count) / (n_perm + 1.0), "statistic": observed, "n_perm": n_perm}


def family_named(name: str) -> Family:
    """Return the family of that name.

    Raises
    ------
    ValueError
        If there is none.
    """
    for family in FAMILIES:
        if family.name == name:
            return family
    raise ValueError(f"unknown family {name!r}")


def run_set(
    family: Family,
    replicate: int,
    plan: Sequence[Schedule],
    *,
    geometry: tree.Geometry = tree.REGISTERED,
    seed: int = SEED,
    tile_level_permutations: int = TILE_LEVEL_PERMUTATIONS,
) -> dict[str, Any]:
    """Run one replicate set of a family and return its row: every cell's readings.

    The seeds are spawned from the family's place among :data:`FAMILIES` and the replicate, in a
    fixed order: the shadows, the central baselines, each cell, the structure, the permutations.
    """
    geometry = replace(geometry, n_eggs=family.n_eggs)
    offsets = _level_offsets(N_CHANNELS, geometry.depth)
    dim = offsets[-1][1]
    n_blocks = len(plan)
    root = np.random.SeedSequence([seed, FAMILIES.index(family), replicate])
    shadow_seq, baseline_seq, structure_seq, perm_seq, *cell_seqs = root.spawn(
        4 + len(family.cells)
    )
    central_seed, block_seed, tile_seed = (
        int(v) for v in perm_seq.generate_state(3, dtype=np.uint32)
    )
    structure = np.random.default_rng(structure_seq)
    years = sorted({schedule.year for schedule in plan})
    year_terms = dict(zip(years, structure.standard_normal(len(years)).tolist(), strict=True))
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    def features_of(trial_sums: F32) -> F64:
        return tree.window_features(trial_sums, geometry, with_triples=False)[0]

    # The central rule's baselines, null windows of 900 s, in ten draws of one an event.
    baselines = []
    for child in baseline_seq.spawn(CENTRAL_BASELINES):
        sums = np.ascontiguousarray(
            _generate_window_trial_sums(
                injection=EVENT_SET_INJECTION,
                magnitude=0.0,
                n_paths=n_blocks,
                T_seconds=TILE,
                n_eggs_per_window=family.n_eggs,
                seed_seq=child,
            ).transpose(1, 0, 2)
        )
        if family.structured:
            lone = Schedule(0, 0, TILE, (Block(1, 0, (0, TILE)),), 0)
            multiplier = np.stack(
                [
                    variance_multipliers(lone, float(structure.standard_normal()), structure)[0]
                    for _ in range(n_blocks)
                ]
            )
            sums = scaled(sums, multiplier)
        baselines.append(features_of(sums))
    y_central = np.concatenate(baselines)
    del baselines
    basis = span_basis(y_central, C_PHI)
    lap("central_baselines")

    null_cells = [name for name, shape, _ in family.cells if shape == "null"]
    shadow_sums = np.empty((n_blocks, SHADOWS, dim), dtype=np.float64)
    shadow_squares = np.empty((n_blocks, SHADOWS, len(offsets)), dtype=np.float64)
    shadow_tiles: list[F64] = []
    for b, (schedule, event_seq) in enumerate(zip(plan, shadow_seq.spawn(n_blocks), strict=True)):
        for j, child in enumerate(event_seq.spawn(SHADOWS)):
            sums = np.ascontiguousarray(
                _generate_window_trial_sums(
                    injection=EVENT_SET_INJECTION,
                    magnitude=0.0,
                    n_paths=schedule.n_tiles,
                    T_seconds=TILE,
                    n_eggs_per_window=family.n_eggs,
                    seed_seq=child,
                ).transpose(1, 0, 2)
            )
            if family.structured:
                term = year_terms[schedule.year] if j < NEAR else float(structure.standard_normal())
                multiplier = np.concatenate(
                    variance_multipliers(schedule, term, structure)
                ).reshape(schedule.n_tiles, TILE)
                sums = scaled(sums, multiplier)
            features = features_of(sums)
            shadow_sums[b, j] = features.sum(axis=0)
            shadow_squares[b, j] = level_squares(features, offsets)
            if null_cells and j < NEAR:
                shadow_tiles.append(in_span(features, basis, C_PHI))
    lap("shadows")

    tiles = np.asarray([schedule.n_tiles for schedule in plan], dtype=np.int64)
    readings = dict(READINGS)
    if family.structured:
        readings[FAR_READING[0]] = FAR_READING[1]
    rows: dict[str, dict[str, Any]] = {}
    for (name, shape, multiple), cell_seq in zip(family.cells, cell_seqs, strict=True):
        event_sums = np.empty((n_blocks, dim), dtype=np.float64)
        event_squares = np.empty((n_blocks, len(offsets)), dtype=np.float64)
        x_central = np.empty((n_blocks, dim), dtype=np.float64)
        event_tiles: list[F64] = []
        for b, (schedule, event_seq) in enumerate(zip(plan, cell_seq.spawn(n_blocks), strict=True)):
            multipliers = (
                variance_multipliers(schedule, year_terms[schedule.year], structure)
                if family.structured
                else None
            )
            total = np.zeros(dim, dtype=np.float64)
            squares = np.zeros(len(offsets), dtype=np.float64)
            for index, (block, child) in enumerate(
                zip(schedule.blocks, event_seq.spawn(len(schedule.blocks)), strict=True)
            ):
                if shape == "null":
                    stream = null_seconds(TILE * block.tiles, family.n_eggs, child)
                else:
                    stream = tree.event_span(
                        rho_block(shape, multiple, schedule, index, family.n_eggs),
                        family.n_eggs,
                        int(child.generate_state(1, dtype=np.uint32)[0]),
                    )
                if multipliers is not None:
                    stream = scaled(stream, multipliers[index])
                features = features_of(
                    np.ascontiguousarray(stream.reshape(block.tiles, TILE, family.n_eggs))
                )
                total += features.sum(axis=0)
                squares += level_squares(features, offsets)
                if name in null_cells:
                    event_tiles.append(in_span(features, basis, C_PHI))
                if index == schedule.central_block:
                    first = schedule.central_first
                    x_central[b] = features_of(
                        np.ascontiguousarray(stream[None, first : first + TILE])
                    )[0]
            event_sums[b] = total
            event_squares[b] = squares
        lap("events")

        row: dict[str, Any] = {
            "central": central_test(
                x_central, y_central, c=C_PHI, n_perm=geometry.B, seed=central_seed
            ),
            "period": {},
        }
        lap("central_test")
        for reading, shadows in readings.items():
            stack = np.concatenate([event_sums[:, None, :], shadow_sums[:, shadows, :]], axis=1)
            stack_squares = np.concatenate(
                [event_squares[:, None, :], shadow_squares[:, shadows, :]], axis=1
            )
            row["period"][reading] = {
                weighting: period_test(
                    stack,
                    stack_squares,
                    tiles,
                    power=power,
                    c=C_PHI,
                    n_perm=geometry.B,
                    seed=block_seed,
                )
                for weighting, power in WEIGHTINGS.items()
            }
        lap("period_test")
        if name in null_cells:
            row["tile_level"] = tile_level_test(
                np.concatenate(event_tiles),
                np.concatenate(shadow_tiles),
                n_perm=tile_level_permutations,
                seed=tile_seed,
            )
            lap("tile_level_test")
        rows[name] = row
    return {"family": family.name, "replicate": replicate, "cells": rows, "seconds": seconds}


def tasks(replicates: Mapping[str, int]) -> list[PeriodTask]:
    """Return the task table: one set a task, ordered by replicate and then by family."""
    table = [
        PeriodTask(family=family.name, replicate=r)
        for family in FAMILIES
        for r in range(replicates[family.name])
    ]
    order = {family.name: i for i, family in enumerate(FAMILIES)}
    return sorted(table, key=lambda task: (task.replicate, order[task.family]))


def design_record(
    plan: Sequence[Schedule],
    *,
    replicates: Mapping[str, int],
    calendar_sha256: str | None,
    seed: int = SEED,
    geometry: tree.Geometry = tree.REGISTERED,
) -> dict[str, Any]:
    """Return what every record of a run is computed under, as JSON reads it."""
    record = {
        "seed": seed,
        "c_phi": C_PHI,
        "alpha": ALPHA,
        "strict": STRICT,
        "tile_seconds": TILE,
        "shadows": SHADOWS,
        "near": NEAR,
        "central_baselines": CENTRAL_BASELINES,
        "readings": {**READINGS, FAR_READING[0]: FAR_READING[1]},
        "candidate": CANDIDATE,
        "weightings": dict(WEIGHTINGS),
        "tile_level_permutations": TILE_LEVEL_PERMUTATIONS,
        "families": [asdict(family) for family in FAMILIES],
        "replicates": dict(replicates),
        "geometry": asdict(geometry),
        "calendar_sha256": calendar_sha256,
        "schedules": [asdict(schedule) for schedule in plan],
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(
    design: Mapping[str, Any],
) -> tuple[tuple[Schedule, ...], tree.Geometry, dict[str, int]]:
    """Return a plan's schedules, its geometry and its sets a family, refusing a foreign plan.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own schedules.
    """
    try:
        geometry = tree.Geometry(**design["geometry"])
        plan = tuple(
            Schedule(
                event_id=int(s["event_id"]),
                year=int(s["year"]),
                registered_seconds=int(s["registered_seconds"]),
                blocks=tuple(
                    Block(
                        tiles=int(b["tiles"]),
                        offset=int(b["offset"]),
                        registered=(int(b["registered"][0]), int(b["registered"][1])),
                    )
                    for b in s["blocks"]
                ),
                central_block=int(s["central_block"]),
            )
            for s in design["schedules"]
        )
        replicates = {str(name): int(count) for name, count in design["replicates"].items()}
        expected = design_record(
            plan,
            replicates=replicates,
            calendar_sha256=design["calendar_sha256"],
            seed=int(design["seed"]),
            geometry=geometry,
        )
    except (KeyError, TypeError, IndexError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design) or int(design["seed"]) != SEED:
        raise ValueError("the plan was not written by this code at this seed")
    if set(replicates) != {family.name for family in FAMILIES} or min(replicates.values()) < 1:
        raise ValueError(f"the plan's sets {replicates} are not one count a family")
    return plan, geometry, replicates


def task_table(design: Mapping[str, Any]) -> list[PeriodTask]:
    """Return a plan's tasks."""
    return tasks(read_design(design)[2])


def run_task(
    task: PeriodTask, design: Mapping[str, Any], *, git_head: str | None = None
) -> dict[str, Any]:
    """Run one replicate set and return its record.

    Raises
    ------
    ValueError
        If the task is not one of the plan's.
    """
    plan, geometry, _ = read_design(design)
    if task not in task_table(design):
        raise ValueError(f"{task.name} is not a task of this plan")
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    row = run_set(family_named(task.family), task.replicate, plan, geometry=geometry)
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "set": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(
    records: Path, design: Mapping[str, Any]
) -> tuple[dict[str, list[Row]], str, float]:
    """Return each family's sets in replicate order, the one commit they name, and peak memory.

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
    rows: dict[str, list[Row]] = {family.name: [] for family in FAMILIES}
    commits = set()
    peak = 0.0
    for task in sorted(table, key=lambda t: (t.family, t.replicate)):
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design_sha256") != digest:
            raise ValueError(f"{task.name} ran under another task or design")
        row = doc.get("set")
        if (
            not isinstance(row, dict)
            or row.get("replicate") != task.replicate
            or row.get("family") != task.family
        ):
            raise ValueError(f"{task.name} does not hold its own set")
        rows[task.family].append(row)
        provenance = doc.get("provenance") or {}
        commits.add(provenance.get("git_head"))
        peak = max(peak, float(provenance.get("peak_rss_self_gb") or 0.0))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop()), peak


def _rate(count: int, n: int) -> dict[str, Any]:
    return {
        "count": count,
        "n": n,
        "rate": count / n if n else None,
        "wilson": list(wilson_ci(count, n)) if n else None,
    }


def combined(p_central: float, p_period: float) -> float:
    """Return the combination's p: twice the smaller of the two rules', at most 1."""
    return min(1.0, 2.0 * min(p_central, p_period))


def _rates(p_values: Sequence[float]) -> dict[str, Any]:
    """Return the shares of ``p_values`` under 0.05, 0.005 and half of each."""
    n = len(p_values)
    return {
        str(level): _rate(sum(p < level for p in p_values), n)
        for level in (ALPHA, ALPHA / 2, STRICT, STRICT / 2)
    }


def in_level_share_region(levels: Sequence[float]) -> bool:
    """Return whether c-weighted level statistics lie in §7.6's level-share region."""
    total = float(sum(levels))
    return (
        total > 0.0
        and levels[1] / total >= CORRELATION_LEVEL2_MIN
        and levels[4] / total <= CORRELATION_LEVEL5_MAX
    )


def _rule_summary(results: Sequence[Row]) -> dict[str, Any]:
    """Return one rule's rates, median statistic and level-share region over a cell's sets."""
    rejecting = [r for r in results if float(r["p"]) < ALPHA]
    return {
        "rejects": _rates([float(r["p"]) for r in results]),
        "median_statistic": float(np.median([float(r["statistic"]) for r in results])),
        "in_level_share_region": _rate(
            sum(in_level_share_region(r["levels"]) for r in results), len(results)
        ),
        "in_level_share_region_given_rejects": _rate(
            sum(in_level_share_region(r["levels"]) for r in rejecting), len(rejecting)
        ),
    }


def cell_summary(rows: Sequence[Row], cell: str) -> dict[str, Any]:
    """Return one cell's reading: each rule and each combination over the family's sets.

    Raises
    ------
    ValueError
        If a set lacks the cell or one of its readings.
    """
    try:
        cells = [row["cells"][cell] for row in rows]
        central = [c["central"] for c in cells]
        summary: dict[str, Any] = {"n": len(cells), "central": _rule_summary(central)}
        summary["period"] = {}
        summary["combination"] = {}
        for reading in cells[0]["period"]:
            summary["period"][reading] = {}
            summary["combination"][reading] = {}
            for weighting in WEIGHTINGS:
                period = [c["period"][reading][weighting] for c in cells]
                summary["period"][reading][weighting] = _rule_summary(period)
                summary["combination"][reading][weighting] = _rates(
                    [
                        combined(float(a["p"]), float(b["p"]))
                        for a, b in zip(central, period, strict=True)
                    ]
                )
        if "tile_level" in cells[0]:
            summary["tile_level"] = _rates([float(c["tile_level"]["p"]) for c in cells])
    except (KeyError, IndexError, TypeError) as missing:
        raise ValueError(f"a set lacks a reading of {cell}") from missing
    return summary


def upper_tail(rate: Mapping[str, Any], level: float = ALPHA) -> float:
    """Return the exact binomial probability of a count this large or larger at ``level``."""
    return float(binom.sf(int(rate["count"]) - 1, int(rate["n"]), level))


def crossing(points: Sequence[tuple[float, float]], target: float = TARGET) -> float | None:
    """Return the multiple at which a rate first reaches ``target``, by §6.8.7's rule.

    The first interval whose upper point reaches the target, interpolated linearly in log₁₀ of
    the multiple; the first multiple if it already reaches it; ``None`` if no point does.
    """
    for index, (multiple, rate) in enumerate(points):
        if rate >= target:
            if index == 0:
                return multiple
            below, low = points[index - 1]
            share = (target - low) / (rate - low)
            return float(10.0 ** (math.log10(below) + share * math.log10(multiple / below)))
    return None


def weighting_adopted(cells: Mapping[str, Any]) -> dict[str, Any]:
    """Return line 4's reading: each weighting's lower rate, and the one the rule adopts."""
    lower = {}
    for weighting in WEIGHTINGS:
        rates = [
            cells[cell]["combination"][CANDIDATE][weighting][str(ALPHA)]
            for cell in (SPREAD_CELL, FIELD_CELL)
        ]
        lower[weighting] = min(rates, key=lambda r: float(r["rate"]))
    tile, event = lower["tile"], lower["event"]
    spread = math.sqrt(
        tile["rate"] * (1.0 - tile["rate"]) / tile["n"]
        + event["rate"] * (1.0 - event["rate"]) / event["n"]
    )
    adopted = "event" if event["rate"] - tile["rate"] > 2.0 * spread else "tile"
    return {"lower_rate": lower, "standard_error": spread, "adopted": adopted}


def lines(cells: Mapping[str, Any]) -> dict[str, Any]:
    """Return the four lines' readings, each with whether it held."""
    weighting = weighting_adopted(cells)
    level: dict[str, Any] = {}
    null = cells[NULL_CELL]
    readings = {"null central": null["central"]["rejects"][str(ALPHA)]}
    for name in WEIGHTINGS:
        readings[f"null period {name}"] = null["period"][CANDIDATE][name]["rejects"][str(ALPHA)]
        readings[f"null combination {name}"] = null["combination"][CANDIDATE][name][str(ALPHA)]
        readings[f"null_structured period {name}"] = cells[STRUCTURED_NULL_CELL]["period"][
            CANDIDATE
        ][name]["rejects"][str(ALPHA)]
    for name, rate in readings.items():
        tail = upper_tail(rate)
        level[name] = {**rate, "upper_tail": tail, "held": tail >= TAIL_FLOOR}
    adopted = weighting["adopted"]
    spread = cells[SPREAD_CELL]["combination"][CANDIDATE][adopted][str(ALPHA)]
    window = cells[WINDOW_CELL]["combination"][CANDIDATE][adopted][str(ALPHA)]
    return {
        "level": level,
        "spread": {**spread, "needed": SPREAD_LINE, "held": spread["rate"] >= SPREAD_LINE},
        "window": {**window, "needed": WINDOW_LINE, "held": window["rate"] >= WINDOW_LINE},
        "weighting": weighting,
    }


def compose(records: Path, design: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records into the result: every cell, the spread curve and the four lines.

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`).
    """
    rows, commit, peak = read_records(records, design)
    cells = {
        name: cell_summary(rows[family.name], name)
        for family in FAMILIES
        for name, _, _ in family.cells
    }
    curve: dict[str, Any] = {}
    for reading in READINGS:
        curve[reading] = {}
        for weighting in WEIGHTINGS:
            period = [
                (m, cells[c]["period"][reading][weighting]["rejects"][str(ALPHA)]["rate"])
                for m, c in SPREAD_CURVE
            ]
            both = [
                (m, cells[c]["combination"][reading][weighting][str(ALPHA)]["rate"])
                for m, c in SPREAD_CURVE
            ]
            curve[reading][weighting] = {
                "period_reaches_target_at": crossing(period),
                "combination_reaches_target_at": crossing(both),
                "median_statistic": {
                    c: cells[c]["period"][reading][weighting]["median_statistic"]
                    for _, c in SPREAD_CURVE
                },
            }
    seconds: dict[str, dict[str, list[float]]] = {}
    for family, sets in rows.items():
        for row in sets:
            for key, value in row["seconds"].items():
                seconds.setdefault(family, {}).setdefault(key, []).append(float(value))
    return {
        "commit": commit,
        "design_sha256": design_digest(design),
        "seed": design["seed"],
        "sets": design["replicates"],
        "candidate": CANDIDATE,
        "alpha": ALPHA,
        "strict": STRICT,
        "peak_rss_gb": peak,
        "lines": lines(cells),
        "spread_curve": curve,
        "cells": cells,
        "core_seconds_per_set": {
            family: {
                key: {"mean": float(np.mean(v)), "max": float(np.max(v))}
                for key, v in sorted(parts.items())
            }
            for family, parts in sorted(seconds.items())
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
        if args.pilot is not None and args.pilot < 1:
            sys.exit("refused: a pilot needs at least one set a family")
        replicates = {
            family.name: family.replicates if args.pilot is None else args.pilot
            for family in FAMILIES
        }
        try:
            calendar = load_main_set_calendar(args.calendar)
            design = design_record(
                schedules(calendar),
                replicates=replicates,
                calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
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
        held = doc["lines"]
        print(
            f"composed {len(doc['cells'])} cells at {doc['commit']} -> {args.out}; "
            f"level {all(v['held'] for v in held['level'].values())}, "
            f"spread {held['spread']['held']}, window {held['window']['held']}, "
            f"weighting {held['weighting']['adopted']}"
        )
        return 0

    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    # This driver runs the tree measurement's generator and features, so both files must be the
    # commit's.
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
