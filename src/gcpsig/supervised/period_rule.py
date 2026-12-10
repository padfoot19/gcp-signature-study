"""Test A's second window rule: the registered periods, read by their sign halves (§5.3).

Implements ``docs/pre_registration.md`` §5.3's second window rule (amendment 2026-11-25 and its
second and third entries), and the reading §6.1 makes of it beside the central window:

1. **Tiles.** Each registered window of L seconds holds n = max(1, ⌊L/900⌋) tiles of 900 s, the
   block of n tiles centred in it by §5.3's whole-second rule: it starts ⌊L/2⌋ − ⌊900n/2⌋ seconds
   after the window does (:func:`schedule_tile_starts`). An event's tiles are its *schedule*.
2. **Shadow schedules.** A week within six either side is admissible if every tile of the moved
   schedule lies in the main set, outside every parsed event's registered window, and on days the
   archive holds (:func:`admissible_weeks`). The shadows are the five admissible weeks nearest
   the event, the earlier first at equal distance; an event with fewer leaves the rule
   (:func:`shadow_weeks`). A tile of the event or of any shadow that fails §4.2's null bar or has
   no complete sub-path takes its position out of the whole block (:func:`kept_positions`).
   **A tile is read once** (:func:`read_once`, amendment 2026-12-09, seventh entry): on the
   schedules alone, before the bar and the sub-path, the blocks in registry order and their
   positions in time order, a position one of whose tiles starts at the same second as a tile at a
   position already kept, an earlier block's or its own, is taken out of the whole block, so no two
   blocks read one tile; a tile that only partly overlaps one already read is kept, and disclosed.
3. **The statistic.** The unbiased linear MMD² of the φ-weighted §5.1 feature between the event
   tiles and the shadow tiles, each tile weighted by 1/√(its event's tiles)
   (:func:`group_statistics`), split exactly into a sign-keeping and a sign-flipping half by
   §7.6's identity (:func:`gcpsig.paths.features.sign_flip_odd_mask`).
4. **The null.** An event and its five shadows are a block; a permutation picks, in every block
   at once, which of its six schedules is the event. B = 10,000, p as §6.1 counts it. Each half's
   p is counted on the same permutations (:func:`run_period_test`).
5. **The pair and the combination.** The rule's p is twice the smaller half's p, at most 1, the
   smaller half carrying it (:func:`pair_p`); Test A's p is twice the smaller of the central
   rule's p and the pair, at most 1, the smaller rule carrying it (:func:`combined_p`).

**What this module does not do.** It reads no archive file and computes no feature: the Phase-3
run reads each tile's cells and features and hands them here (``s1-registered-period-rule``).
Test D's moved tiles, Test C's and Phase 5's period readings, the §6.8.6 gate and §7.6's locus
read the carrying reading this returns; they are wired elsewhere.

**The weighted statistic.** With a_i a tile's weight over its sample's total, a group's statistic is

    (‖Σ a_i x_i‖² − Σ a_i² ‖x_i‖²) / (1 − Σ a_i²)  +  the same for Y  −  2 ⟨Σ a_i x_i, Σ a_j y_j⟩,

which is §6.1's unbiased linear estimator where the weights are equal. It was measured in this form
by ``scripts/study1_period_rule.py``'s ``block_statistics`` (``docs/phase3_diagnostics.md``
2026-11-20), which this reproduces on φ-weighted features.

References
----------
- ``docs/pre_registration.md`` §5.3 (the rule), §6.1 (the decision p), §4.2, §4.3, §4.5, §5.1,
  §7.6 (the sign-flip identity).
- ``docs/amendments.md`` 2026-11-25 and its second and third entries.
- ``docs/phase3_diagnostics.md`` 2026-11-20 (stage 1: tiles, shadows, block null, weighting),
  2026-11-23 (second entry: the halves), 2026-11-25 (the tree under this reading) and its second
  entry (the shadow weeks on the calendar); 2026-12-09, third entry (:func:`read_once`'s null
  rates before and after, and its cost in positions).
- Amendment 2026-12-09, seventh entry (``docs/drafts/amendments_2026-12-09_D.md``), the owner's
decisions of
  2026-12-09 on item 21 (b) and on its mechanism (review round 12, protocol lens K1 and behaviour
  lens I1), extending amendment 2026-12-08 (sixteenth entry)'s read-once rule (§4.2) to the rule's
  tiles: :func:`read_once`.
- Westfall, P. H. and Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley (Test B's
  single-step max-statistic, read here over the rule's levels).
"""

from __future__ import annotations

from collections.abc import Container, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.eventset.admission import exceeds_null_bar, has_complete_subpath
from gcpsig.eventset.index import WindowCells
from gcpsig.eventset.matching import Occupancy
from gcpsig.eventset.sets import sets_read
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import N_CHANNELS, sign_flip_odd_mask
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.test_b import (
    FAMILY_WISE_CONTROLS,
    FamilyWiseControl,
    bonferroni_level_p_values,
    level_permutation_p_values,
)

#: A tile's length, seconds (§5.3).
TILE_SECONDS: Final[int] = 900
#: One week, seconds: a shadow is the schedule moved by a whole number of them.
WEEK_SECONDS: Final[int] = 7 * 86_400
#: The weeks either side a shadow may sit at (§5.3).
SHADOW_REACH_WEEKS: Final[int] = 6
#: The shadows an event takes (§5.3).
N_SHADOWS: Final[int] = 5
#: The schedules of a block: the event's and its shadows'.
SCHEDULES_PER_BLOCK: Final[int] = N_SHADOWS + 1
#: A tile weighs its event's tile count to this power, so every event weighs the same (§5.3).
TILE_WEIGHT_POWER: Final[float] = -0.5
#: The permutations computed at once: a chunk's one-hot selection is ``chunk × 6·blocks`` floats.
_PERMUTATION_CHUNK: Final[int] = 500

Half = Literal["keep", "flip"]
Rule = Literal["central", "period"]


def _seconds(t: datetime) -> int:
    if t.tzinfo is None:
        raise ValueError(f"a time must be timezone-aware; got {t.isoformat()}")
    return int(t.timestamp())


def schedule_tile_starts(registered: Sequence[tuple[datetime, datetime]]) -> tuple[datetime, ...]:
    """Return the start of every tile of an event's schedule, its windows in start order.

    ``registered`` holds the event's windows as the registry gives them, ``(start, end)`` with the
    end **inclusive** (``EventRecord.windows``), so a window holds ``end − start + 1`` seconds.

    Raises
    ------
    ValueError
        If there is no window, a time is naive, or a window ends before it starts.
    """
    if not registered:
        raise ValueError("an event's schedule needs at least one registered window")
    out: list[datetime] = []
    for start, end in sorted(registered):
        length = _seconds(end) - _seconds(start) + 1
        if length < 1:
            raise ValueError(f"a window ends before it starts: {start.isoformat()} to {end}")
        n = max(1, length // TILE_SECONDS)
        first = start + timedelta(seconds=length // 2 - (TILE_SECONDS * n) // 2)
        out.extend(first + timedelta(seconds=TILE_SECONDS * i) for i in range(n))
    return tuple(out)


def candidate_weeks(reach: int = SHADOW_REACH_WEEKS) -> tuple[int, ...]:
    """Return the week offsets within ``reach`` either side, nearest first, the earlier first."""
    return tuple(k for d in range(1, reach + 1) for k in (-d, d))


def tile_admissible(
    start: datetime,
    *,
    occupancy: Occupancy,
    held_days: Container[date],
    sample_set: str = "main",
) -> bool:
    """Return whether a shadow tile starting at ``start`` is admitted (§5.3, item 2).

    It must read only days of ``sample_set`` (§4.3: the main set; the tuning set for §6.8.1's and
    §6.8.2's controls, which read the tuning set as §5.3 reads the main set, amendment 2026-11-26,
    fourth entry), share no second with a registered window (``occupancy``, as
    :func:`gcpsig.eventset.matching.registered_occupancy` builds it), and read only days the
    archive holds (``held_days``, an archive index's ``days``).
    """
    if sets_read(start, TILE_SECONDS) != frozenset({sample_set}):
        return False
    first = _seconds(start)
    if occupancy.overlaps(first, first + TILE_SECONDS):
        return False
    day = start.astimezone(UTC).date()
    last = (start + timedelta(seconds=TILE_SECONDS - 1)).astimezone(UTC).date()
    while day <= last:
        if day not in held_days:
            return False
        day += timedelta(days=1)
    return True


def moved(starts: Sequence[datetime], week: int) -> tuple[datetime, ...]:
    """Return a schedule's tile starts moved by ``week`` whole weeks."""
    return tuple(s + timedelta(seconds=week * WEEK_SECONDS) for s in starts)


def admissible_weeks(
    tile_starts: Sequence[datetime],
    *,
    occupancy: Occupancy,
    held_days: Container[date],
    reach: int = SHADOW_REACH_WEEKS,
    sample_set: str = "main",
) -> tuple[int, ...]:
    """Return the weeks, nearest first, at which every tile of the moved schedule is admitted."""
    return tuple(
        k
        for k in candidate_weeks(reach)
        if all(
            tile_admissible(s, occupancy=occupancy, held_days=held_days, sample_set=sample_set)
            for s in moved(tile_starts, k)
        )
    )


def shadow_weeks(
    tile_starts: Sequence[datetime],
    *,
    occupancy: Occupancy,
    held_days: Container[date],
    sample_set: str = "main",
) -> tuple[int, ...] | None:
    """Return an event's five nearest admissible weeks, or ``None``: it then leaves the rule."""
    weeks = admissible_weeks(
        tile_starts, occupancy=occupancy, held_days=held_days, sample_set=sample_set
    )
    return weeks[:N_SHADOWS] if len(weeks) >= N_SHADOWS else None


def tile_passes(cells: WindowCells, *, tau: int) -> bool:
    """Return whether a tile meets §4.2's null bar and has a complete τ-second sub-path (§5.1)."""
    return not exceeds_null_bar(cells) and has_complete_subpath(cells, tau)


def kept_positions(
    block_cells: Sequence[Sequence[WindowCells]], *, tau: int
) -> npt.NDArray[np.bool_]:
    """Return, for each tile position of a block, whether every schedule's tile there passes.

    ``block_cells[j][i]`` is schedule j's tile i, the event's at j = 0. A position one schedule's
    tile fails is taken out of the whole block, so every schedule holds the same positions.

    Raises
    ------
    ValueError
        If the block does not hold six schedules of one length.
    """
    if len(block_cells) != SCHEDULES_PER_BLOCK:
        raise ValueError(f"a block holds {SCHEDULES_PER_BLOCK} schedules; got {len(block_cells)}")
    n = len(block_cells[0])
    if any(len(s) != n for s in block_cells):
        raise ValueError("every schedule of a block must hold the event's tiles")
    return np.asarray(
        [all(tile_passes(s[i], tau=tau) for s in block_cells) for i in range(n)], dtype=bool
    )


def in_span(
    start: datetime, first_day: date, last_day: date, *, duration: int = TILE_SECONDS
) -> bool:
    """Return whether a span from ``start`` lies in the days ``first_day`` to ``last_day``.

    Its first and its last second's UTC days both within them, inclusive: the set a run reads. A
    tile outside is no tile of the set, so its position is not read (§5.3, item 2).
    """
    last = (start + timedelta(seconds=duration - 1)).astimezone(UTC).date()
    return first_day <= start.astimezone(UTC).date() and last <= last_day


def positions_in_span(
    schedules: Sequence[Sequence[datetime]], first_day: date, last_day: date
) -> npt.NDArray[np.bool_]:
    """Return, for each position of a block, whether every schedule's tile there lies in the span.

    Read on the schedules alone (:func:`in_span`): the positions :func:`read_once` reads.
    """
    n = len(schedules[0]) if schedules else 0
    return np.asarray(
        [all(in_span(s[i], first_day, last_day) for s in schedules) for i in range(n)], dtype=bool
    )


@dataclass(frozen=True)
class TakenOut:
    """A position the read-once pass takes out of its block, with the blocks that read it first.

    Amendment 2026-12-09, seventh entry (§5.3, item 2): "The record lists each position taken out
    with the block that read its tile first". ``read_by`` holds every block whose kept position
    holds a tile identical to one of this position's, in registry order: the one block in nearly
    every case, two where the position's tiles were read first by two; ``event`` itself where an
    earlier position of its own block reads it.
    """

    #: The block's event, and the position taken out of it (the event's tile there at ``start``).
    event: int
    position: int
    start: datetime
    #: The blocks that read the position's identical tiles first.
    read_by: tuple[int, ...]
    #: Whether the event's own tile is one of them, and how many of its five shadow tiles are: a
    #: position taken out for shadow tiles alone has ``event_tile`` false.
    event_tile: bool
    shadow_tiles: int

    def record(self) -> dict[str, object]:
        """Return the position as a record states it."""
        return {
            "event": self.event,
            "position": self.position,
            "start": self.start.isoformat(),
            "read_by": list(self.read_by),
            "event_tile": self.event_tile,
            "shadow_tiles": self.shadow_tiles,
        }


@dataclass(frozen=True)
class TileOverlap:
    """Two blocks whose kept tiles partly overlap: each tile kept, and the pair disclosed.

    Amendment 2026-12-09, seventh entry: "A tile that only partly overlaps one already read is
    kept", and the record lists "each pair of blocks whose kept tiles share seconds, with how many".
    """

    #: The later block in registry order, and the earlier; one block twice where two of its own
    #: kept tiles overlap.
    event: int
    other: int
    #: How many pairs of their kept tiles overlap, and the seconds they share, summed over the pairs.
    tile_pairs: int
    seconds: int

    def record(self) -> dict[str, int]:
        """Return the pair as a record states it."""
        return {
            "event": self.event,
            "other": self.other,
            "tile_pairs": self.tile_pairs,
            "seconds": self.seconds,
        }


@dataclass(frozen=True, eq=False)
class ReadOnce:
    """What the read-once pass keeps of each block, what it takes out, and what it keeps twice."""

    #: Each block's positions the pass keeps, in the blocks' given order.
    kept: tuple[npt.NDArray[np.bool_], ...]
    #: The positions taken out, in the pass's order: registry order, then time order.
    taken_out: tuple[TakenOut, ...]
    #: The pairs of blocks whose kept tiles partly overlap, by ``event`` then ``other``.
    overlaps: tuple[TileOverlap, ...]


def read_once(
    event_ids: Sequence[int],
    schedules: Sequence[Sequence[Sequence[datetime]]],
    in_set: Sequence[npt.NDArray[np.bool_]],
) -> ReadOnce:
    """Return what the read-once pass keeps of each block (§5.3, item 2, as amended by amendment 2026-12-09, seventh entry).

    Amendment 2026-12-09, seventh entry, decided by the owner on 2026-12-09: "The blocks are taken
    in registry order, and a block's positions in time order. A position takes its position out of
    the whole block, as a failing tile does, when any of its six tiles holds the same 900 seconds as
    a tile at a position already kept, an earlier block's or an earlier one of its own block. So no
    two blocks read one tile. A tile that only partly overlaps one already read is kept. This is
    read on the schedules alone, before §4.2's bar and the sub-path admission, so it reads no trial
    value."

    So two tiles are one when they start at the same second, a tile being 900 seconds. Registry
    order is ascending event id; time order is the event's tile start, the position's index
    breaking a tie. A position kept claims its six tiles whether or not §4.2's bar or the sub-path
    admission later keeps it; a position taken out claims none. A position whose tiles do not all
    lie in the set (``in_set`` false) is not read and claims nothing. Then the kept tiles that
    partly overlap are counted, pair of blocks by pair (:class:`TileOverlap`).

    Sharing reaches the rule three ways on the pinned registry (review round 12, behaviour lens
    I1): registrations of one occasion from the same instant (the New-Year pairs), the set's end
    cutting two registrations to the same tiles (tuning #42 and #43), and a shadow week two events
    take at one clock time, or one long event takes twice at two of its positions.

    Parameters
    ----------
    event_ids
        Each block's event, distinct.
    schedules
        Each block's six schedules' tile starts, the event's first, at every position
        (:func:`schedule_tile_starts`, :func:`moved`).
    in_set
        Each block's positions whose every tile lies in the set (:func:`positions_in_span`).

    Returns
    -------
    ReadOnce
        Each block's positions kept, in the blocks' given order, each within ``in_set``; the
        positions taken out; the partial overlaps of the kept tiles.

    Raises
    ------
    ValueError
        If the three disagree in length, an event is given twice, a block does not hold six
        schedules of ``in_set``'s length, or a tile start is naive.

    References
    ----------
    - Amendment 2026-12-09, seventh entry (``docs/drafts/amendments_2026-12-09_D.md``; the owner's
    decisions of
      2026-12-09 on item 21 (b) and on its mechanism); amendment 2026-12-08 (sixteenth entry)
      (§4.2), whose read-once rule for a window it extends to the tiles.
    - ``docs/phase3_diagnostics.md`` 2026-12-09 (second entry): its count on the pinned registry;
      (third entry): the rule as built reproducing that count, and the null rates under it.
    """
    if not len(event_ids) == len(schedules) == len(in_set):
        raise ValueError(
            f"{len(event_ids)} events, {len(schedules)} blocks and {len(in_set)} masks disagree"
        )
    if len(set(event_ids)) != len(event_ids):
        raise ValueError("an event is given twice: each block is one event's")
    starts: list[list[list[int]]] = []
    for given, mask in zip(schedules, in_set, strict=True):
        if len(given) != SCHEDULES_PER_BLOCK or any(len(s) != len(mask) for s in given):
            raise ValueError(
                f"a block holds {SCHEDULES_PER_BLOCK} schedules of its mask's {len(mask)} positions"
            )
        starts.append([[_seconds(t) for t in s] for s in given])
    claimed: dict[int, int] = {}
    kept: list[npt.NDArray[np.bool_]] = [np.zeros(len(m), dtype=bool) for m in in_set]
    taken: list[TakenOut] = []
    for b in sorted(range(len(event_ids)), key=lambda k: event_ids[k]):
        event = int(event_ids[b])
        block = starts[b]
        positions = [int(i) for i in np.flatnonzero(np.asarray(in_set[b], dtype=bool))]
        for i in sorted(positions, key=lambda k: (block[0][k], k)):
            hits = [(j, claimed[s[i]]) for j, s in enumerate(block) if s[i] in claimed]
            if hits:
                taken.append(
                    TakenOut(
                        event=event,
                        position=i,
                        start=schedules[b][0][i],
                        read_by=tuple(sorted({owner for _, owner in hits})),
                        event_tile=any(j == 0 for j, _ in hits),
                        shadow_tiles=sum(1 for j, _ in hits if j > 0),
                    )
                )
                continue
            kept[b][i] = True
            for s in block:
                claimed[s[i]] = event
    return ReadOnce(kept=tuple(kept), taken_out=tuple(taken), overlaps=_overlaps(claimed))


def _overlaps(claimed: dict[int, int]) -> tuple[TileOverlap, ...]:
    """Return the pairs of blocks whose kept tiles (``start: event``) partly overlap."""
    rows = sorted(claimed.items())
    counts: dict[tuple[int, int], list[int]] = {}
    for k, (t, a) in enumerate(rows):
        for u, c in rows[k + 1 :]:
            if u - t >= TILE_SECONDS:
                break
            tally = counts.setdefault((max(a, c), min(a, c)), [0, 0])
            tally[0] += 1
            tally[1] += TILE_SECONDS - (u - t)
    return tuple(
        TileOverlap(event=e, other=o, tile_pairs=n, seconds=sec)
        for (e, o), (n, sec) in sorted(counts.items())
    )


def feature_groups(depth: int) -> tuple[npt.NDArray[np.intp], ...]:
    """Return each level's sign-keeping and sign-flipping coordinates, in that order, level by level.

    Group ``2(n − 1)`` is level n's sign-keeping half and group ``2(n − 1) + 1`` its sign-flipping
    one, where :func:`gcpsig.paths.features.sign_flip_odd_mask` marks the coordinates that flip.
    """
    odd = sign_flip_odd_mask(depth=depth, n_channels=N_CHANNELS)
    groups: list[npt.NDArray[np.intp]] = []
    for first, end in _level_offsets(N_CHANNELS, depth):
        index = np.arange(first, end, dtype=np.intp)
        groups.append(index[~odd[first:end]])
        groups.append(index[odd[first:end]])
    return tuple(groups)


@dataclass(frozen=True, eq=False)
class BlockSums:
    """Each schedule's φ-weighted feature summed over its kept tiles, and its squared norms.

    ``sums[b, j]`` is schedule j of block b's sum (the event's at j = 0), ``squares[b, j, g]`` the
    sum over its tiles of the squared norm of group g's coordinates, and ``n_tiles[b]`` the kept
    positions of block b, which every schedule of it holds.
    """

    sums: npt.NDArray[np.float64]
    squares: npt.NDArray[np.float64]
    n_tiles: npt.NDArray[np.int64]

    def at_c(self, c: float, *, depth: int) -> BlockSums:
        """Return these sums φ-weighted at ``c``: level n's coordinates × cⁿ, its squares × c²ⁿ.

        For sums of unweighted features (:func:`block_sums` on raw ones), this is :func:`block_sums`
        on the same features φ-weighted at ``c``, by linearity; the Phase-3 run keeps one set of
        sums and reads the selected c and §7.6's c = 0.5 off it.

        Raises
        ------
        ValueError
            If ``c`` is not positive and finite, or the sums are not ``depth``'s, two groups a
            level.
        """
        if not (np.isfinite(c) and c > 0.0):
            raise ValueError(f"c must be positive and finite; got {c}")
        offsets = _level_offsets(N_CHANNELS, depth)
        if self.sums.shape[2] != offsets[-1][1] or self.squares.shape[2] != 2 * depth:
            raise ValueError(f"sums of width {self.sums.shape[2]} are not depth {depth}'s")
        coordinate = np.concatenate(
            [np.full(b - a, c ** (n + 1)) for n, (a, b) in enumerate(offsets)]
        )
        group = np.repeat([c ** (2 * (n + 1)) for n in range(depth)], 2)
        return BlockSums(
            sums=self.sums * coordinate[None, None, :],
            squares=self.squares * group[None, None, :],
            n_tiles=self.n_tiles,
        )

    def schedule_means(self) -> npt.NDArray[np.float64]:
        """Return each schedule's mean tile feature, ``(blocks, 6, D)``: §7.6's one row a schedule."""
        return np.asarray(self.sums / self.n_tiles[:, None, None], dtype=np.float64)


def block_sums(
    block_features: Sequence[npt.NDArray[np.float64]], groups: Sequence[npt.NDArray[np.intp]]
) -> BlockSums:
    """Return the sums the statistic reads, from each block's ``(6, kept tiles, D)`` features.

    The features are φ-weighted already (:func:`gcpsig.paths.features.phi_weight` at the locked c),
    so the linear kernel weighs level n by c²ⁿ as §6.1's does.

    Raises
    ------
    ValueError
        If a block is not ``(6, n, D)`` with n ≥ 1, or the blocks' widths differ.
    """
    if not block_features:
        raise ValueError("there is no block")
    width = None
    sums, squares, tiles = [], [], []
    for features in block_features:
        f = np.asarray(features, dtype=np.float64)
        if f.ndim != 3 or f.shape[0] != SCHEDULES_PER_BLOCK or f.shape[1] < 1:
            raise ValueError(f"a block's features are (6, n >= 1, D); got {f.shape}")
        if width is not None and f.shape[2] != width:
            raise ValueError("every block's features must have one width")
        width = f.shape[2]
        sums.append(f.sum(axis=1))
        squares.append(
            np.stack([np.einsum("jtd,jtd->j", f[:, :, g], f[:, :, g]) for g in groups], axis=1)
        )
        tiles.append(f.shape[1])
    return BlockSums(
        sums=np.stack(sums), squares=np.stack(squares), n_tiles=np.asarray(tiles, dtype=np.int64)
    )


def group_statistics(
    block: BlockSums,
    groups: Sequence[npt.NDArray[np.intp]],
    choices: npt.NDArray[np.int64],
) -> npt.NDArray[np.float64]:
    """Return each group's weighted unbiased linear MMD² under each row of ``choices``.

    Under a row, the schedule it names in each block is the event sample X and the block's other
    five schedules the baseline sample Y; a tile of block b weighs ``n_tiles[b] ** −½``. The
    formula is the module docstring's. Row ``(0, …, 0)`` is the observed statistic.

    Raises
    ------
    ValueError
        If the arrays disagree in shape or a choice names no schedule.
    """
    n_blocks, n_schedules, dim = block.sums.shape
    k = n_schedules - 1
    if n_schedules != SCHEDULES_PER_BLOCK or block.squares.shape != (
        n_blocks,
        n_schedules,
        len(groups),
    ):
        raise ValueError(f"sums {block.sums.shape} and squares {block.squares.shape} disagree")
    c = np.asarray(choices, dtype=np.int64)
    if (
        c.ndim != 2
        or c.shape[1] != n_blocks
        or c.min(initial=0) < 0
        or c.max(initial=0) >= n_schedules
    ):
        raise ValueError(f"choices must be (P, {n_blocks}) in [0, {n_schedules}); got {c.shape}")
    weights = block.n_tiles.astype(np.float64) ** TILE_WEIGHT_POWER
    total = float(weights @ block.n_tiles)
    order = np.concatenate(groups)
    bounds = np.cumsum([0, *(g.size for g in groups)])
    flat_sums = (block.sums * weights[:, None, None]).reshape(n_blocks * n_schedules, dim)[:, order]
    flat_squares = (block.squares * (weights**2)[:, None, None]).reshape(n_blocks * n_schedules, -1)
    all_sums = flat_sums.sum(axis=0)
    all_squares = flat_squares.sum(axis=0)
    own_x = float((weights**2) @ block.n_tiles) / total**2
    own_y = own_x / k
    base = np.arange(n_blocks, dtype=np.int64) * n_schedules
    out = np.empty((c.shape[0], len(groups)), dtype=np.float64)
    for first in range(0, c.shape[0], _PERMUTATION_CHUNK):
        chunk = c[first : first + _PERMUTATION_CHUNK]
        pick = np.zeros((chunk.shape[0], n_blocks * n_schedules), dtype=np.float64)
        np.put_along_axis(pick, base[None, :] + chunk, 1.0, axis=1)
        x_sum = pick @ flat_sums
        x_squares = pick @ flat_squares
        mean_x = x_sum / total
        mean_y = (all_sums[None, :] - x_sum) / (k * total)
        squares_x = x_squares / total**2
        squares_y = (all_squares[None, :] - x_squares) / (k * total) ** 2
        for g in range(len(groups)):
            a, b = int(bounds[g]), int(bounds[g + 1])
            xx = np.einsum("ij,ij->i", mean_x[:, a:b], mean_x[:, a:b])
            yy = np.einsum("ij,ij->i", mean_y[:, a:b], mean_y[:, a:b])
            xy = np.einsum("ij,ij->i", mean_x[:, a:b], mean_y[:, a:b])
            out[first : first + chunk.shape[0], g] = (
                (xx - squares_x[:, g]) / (1.0 - own_x)
                + (yy - squares_y[:, g]) / (1.0 - own_y)
                - 2.0 * xy
            )
    return out


def draw_choices(
    n_blocks: int, n_permutations: int, rng: np.random.Generator
) -> npt.NDArray[np.int64]:
    """Return, for each permutation and block, which of the block's six schedules is the event."""
    return np.asarray(
        rng.integers(0, SCHEDULES_PER_BLOCK, size=(n_permutations, n_blocks)), dtype=np.int64
    )


def _p(observed: float, permuted: npt.NDArray[np.float64]) -> float:
    return float((1 + int(np.sum(permuted >= observed))) / (permuted.size + 1))


def pair_p(p_keep: float, p_flip: float) -> tuple[float, Half]:
    """Return the rule's p, twice the smaller half's at most 1, and the half that carries it.

    The sign-keeping half carries a tie (§5.3, item 5).
    """
    for p in (p_keep, p_flip):
        if not 0.0 < p <= 1.0:
            raise ValueError(f"a p-value lies in (0, 1]; got {p}")
    return min(1.0, 2.0 * min(p_keep, p_flip)), "keep" if p_keep <= p_flip else "flip"


def combined_p(p_central: float, p_period: float) -> tuple[float, Rule]:
    """Return Test A's decision p, twice the smaller rule's at most 1, and the rule carrying it.

    The central rule carries a tie (§5.3, item 6).
    """
    for p in (p_central, p_period):
        if not 0.0 < p <= 1.0:
            raise ValueError(f"a p-value lies in (0, 1]; got {p}")
    return min(1.0, 2.0 * min(p_central, p_period)), (
        "central" if p_central <= p_period else "period"
    )


@dataclass(frozen=True)
class PeriodResult:
    """The period rule on one event set: its two halves, its pair, its whole, and Test B's levels."""

    statistic_keep: float
    statistic_flip: float
    p_keep: float
    p_flip: float
    #: The rule's p (§5.3, item 5) and the half that carries it.
    p_pair: float
    carrying_half: Half
    #: The whole statistic, the two halves' sum, and its p on the same permutations (reported).
    statistic_whole: float
    p_whole: float
    #: Each level's statistic, its two halves added (Test B's input, §6.2).
    level_statistics: tuple[float, ...]
    #: Test B's single-step max-statistic p over the levels: the smallest adjusted p (§6.2).
    test_b_p: float
    #: Each level's unadjusted p on the same permutations, which §10's Bonferroni fallback reads.
    level_p_unadjusted: tuple[float, ...]
    #: The permutation shift on the carrying half's permutations, [S − q97.5, S − q2.5] (§7.1).
    interval: tuple[float, float]
    n_blocks: int
    n_permutations: int

    @property
    def carrying_statistic(self) -> float:
        """The carrying half's statistic: the one §7.1's effect conjunct and the gate read."""
        return self.statistic_keep if self.carrying_half == "keep" else self.statistic_flip

    def family_wise_p(self, control: FamilyWiseControl) -> float:
        """Return Test B's zone p under the registered control, as Test B's own result does.

        ``"max_statistic"`` is :attr:`test_b_p` (§6.2); ``"bonferroni"`` the smallest of §10's
        ``min(1, L·p_n)`` over the levels.

        Raises
        ------
        ValueError
            If ``control`` is not one of :data:`gcpsig.supervised.test_b.FAMILY_WISE_CONTROLS`.
        """
        if control == "max_statistic":
            return self.test_b_p
        if control == "bonferroni":
            levels = {n + 1: p for n, p in enumerate(self.level_p_unadjusted)}
            return float(min(bonferroni_level_p_values(levels).values()))
        raise ValueError(
            f"unknown family-wise control {control!r}; expected {FAMILY_WISE_CONTROLS}"
        )


def run_period_test(
    block: BlockSums,
    *,
    depth: int,
    n_permutations: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> PeriodResult:
    """Return the period rule's reading of one event set (§5.3, items 3–5).

    ``block`` holds each event's and its shadows' sums over their kept tiles (:func:`block_sums`).
    The permutations are drawn from ``seed``, or, when it is ``None``, from a stream keyed on
    :data:`gcpsig.config.RNG_SEED` and the number of blocks. Below B = 10,000 the call is refused
    unless ``exploratory_reason`` says why (:func:`gcpsig.mmd.permutation.require_prereg_permutations`).

    A permutation counts against the observed statistic where it reaches it, ``>=``, compared in
    floating point as :func:`gcpsig.mmd.permutation_test` compares, so a tie that exact arithmetic
    would make can fall either side by rounding (that function's notes; left to an ``mmd/`` round).

    Raises
    ------
    ValueError
        If ``block`` disagrees with ``depth``'s groups, fewer than two blocks are given, or a
        statistic is not finite.
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered B without a reason.
    """
    require_prereg_permutations(
        n_permutations, context="§5.3 period rule", exploratory_reason=exploratory_reason
    )
    groups = feature_groups(depth)
    n_blocks = block.sums.shape[0]
    if n_blocks < 2:
        raise ValueError(f"the period rule needs at least two blocks; got {n_blocks}")
    if block.sums.shape[2] != sum(g.size for g in groups):
        raise ValueError(f"features of width {block.sums.shape[2]} are not depth {depth}'s")
    rng = (
        np.random.default_rng(
            np.random.SeedSequence(entropy=[RNG_SEED, n_blocks, SCHEDULES_PER_BLOCK])
        )
        if seed is None
        else np.random.default_rng(seed)
    )
    observed = group_statistics(block, groups, np.zeros((1, n_blocks), dtype=np.int64))[0]
    permuted = group_statistics(block, groups, draw_choices(n_blocks, n_permutations, rng))
    if not (np.isfinite(observed).all() and np.isfinite(permuted).all()):
        # As gcpsig.mmd.permutation_test refuses one: NaN >= NaN is False for every permutation,
        # so a non-finite statistic would read as the smallest attainable p.
        raise ValueError("non-finite period statistic: check the tile features for NaN or inf")
    keep_obs, flip_obs = float(observed[0::2].sum()), float(observed[1::2].sum())
    keep_perm, flip_perm = permuted[:, 0::2].sum(axis=1), permuted[:, 1::2].sum(axis=1)
    p_keep, p_flip = _p(keep_obs, keep_perm), _p(flip_obs, flip_perm)
    p_pair, half = pair_p(p_keep, p_flip)
    levels_obs = observed[0::2] + observed[1::2]
    levels_perm = permuted[:, 0::2] + permuted[:, 1::2]
    unadjusted, adjusted = level_permutation_p_values(levels_obs, levels_perm)
    carried_obs, carried_perm = (keep_obs, keep_perm) if half == "keep" else (flip_obs, flip_perm)
    q_lo, q_hi = np.percentile(carried_perm, [2.5, 97.5])
    return PeriodResult(
        statistic_keep=keep_obs,
        statistic_flip=flip_obs,
        p_keep=p_keep,
        p_flip=p_flip,
        p_pair=p_pair,
        carrying_half=half,
        statistic_whole=keep_obs + flip_obs,
        p_whole=_p(keep_obs + flip_obs, keep_perm + flip_perm),
        level_statistics=tuple(float(v) for v in levels_obs),
        test_b_p=float(min(adjusted.values())),
        level_p_unadjusted=tuple(float(unadjusted[n + 1]) for n in range(len(levels_obs))),
        interval=(float(carried_obs - q_hi), float(carried_obs - q_lo)),
        n_blocks=n_blocks,
        n_permutations=n_permutations,
    )
