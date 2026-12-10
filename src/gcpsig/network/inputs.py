r"""Phase 5's inputs read from a cleaned archive: the central reading's windows, the period reading's tiles.

§6.7 reads two windows rules (amendment 2026-11-25). The central reading contrasts each event's
§5.3 window with its matched baselines, which for Phase 5 prefer an exact active-egg-set match
(:func:`gcpsig.eventset.matching.match_contrast` with ``prefer_exact_active_set``); the period
reading contrasts every tile of the registered periods with its five shadows, on the period rule's
kept positions (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`). This module builds
both from the archive, for :func:`gcpsig.network.phase5.run_phase5` and
:func:`gcpsig.network.period.period_phase5_test`:

- :func:`central_windows` builds every event window and baseline, with the event each baseline
  was matched to, and the events whose baselines fell back to §4.5's ±2 count. Its
  :meth:`CentralWindows.shortfall_reason` is §6.7's flag, declared exactly when one did.
- :func:`period_triples` builds each block's ``(6, kept tiles, 3)`` M_b triples, each tile read
  against its own null (amendment 2026-11-27), the event's schedule first, its shadows in their
  weeks' order. Its tiles are :func:`block_tile_starts`', read one at a time through
  :func:`block_reads`, which §7.8-A1's period half reads its tiles through too. :func:`period_tiles` returns them with what §6.7's
  rule for a tile left with fewer than two Phase-5 eggs left out (amendment 2026-12-06, eighth
  entry), and the eggs left out of the tiles it kept (the owner's decision of 2026-12-08, item
  28 (a)).

The windows are held whole for the central reading, as :func:`run_phase5` reads them; the tiles
are read one at a time and only their triples kept.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.3, §6.7.
- ``docs/amendments.md`` 2026-11-25; 2026-11-27.
- ``docs/preregistration_design_notes.md`` 2026-06-14 (def-4).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, TypeVar

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import (
    NULL_DRAWS,
    NullTable,
    Phase5WindowLeftShortError,
    ShortWindowRule,
    ShortWindows,
    short_rule,
    zero_variance_eggs,
)
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import WindowSource
from gcpsig.supervised.phase3.period import PeriodBlocks

_T = TypeVar("_T")


def _source(
    processed_dir: Path | str | None, excluded_eggs: frozenset[int], window_of: WindowSource | None
) -> WindowSource:
    if window_of is not None:
        return window_of
    if processed_dir is None:
        raise ValueError("Phase 5's inputs need a processed archive or a window source")
    directory = Path(processed_dir)
    return lambda start, seconds: build_window(
        directory, start, seconds, excluded_eggs=excluded_eggs
    )


@dataclass(frozen=True)
class CentralWindows:
    """The central reading's windows, each baseline with the event it was matched to."""

    events: tuple[Window, ...]
    baselines: tuple[Window, ...]
    #: For each baseline, the index in :attr:`events` of its event.
    baseline_events: tuple[int, ...]
    #: The registry ids of the events, in :attr:`events`' order.
    event_ids: tuple[int, ...]
    #: The events whose pool held no exact-set candidate, so their baselines fell back.
    fell_back: tuple[int, ...]

    def shortfall_reason(self) -> str | None:
        """§6.7's shortfall flag: which events fell back to §4.5's ±2 count, or ``None``."""
        if not self.fell_back:
            return None
        return (
            f"§6.7's exact active-egg-set preference fell back to §4.5's ±2 count for "
            f"{len(self.fell_back)} of {len(self.events)} events: {list(self.fell_back)}"
        )


def central_windows(
    processed_dir: Path | str | None,
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    window_of: WindowSource | None = None,
) -> CentralWindows:
    """Build the central reading's event windows and baselines from the archive.

    ``matched`` is each admitted event window with its Phase 5 baselines, drawn with
    ``prefer_exact_active_set`` (an event with none is left out by the caller, as §4.5 leaves it).
    ``window_of`` is where the trials come from in place of ``processed_dir``, a calibration's
    synthetic archive (:data:`gcpsig.supervised.phase3.features.WindowSource`).

    Raises
    ------
    ValueError
        If a window was matched without Phase 5's preference, or an event has no baseline.
    """
    window = _source(processed_dir, excluded_eggs, window_of)
    events: list[Window] = []
    baselines: list[Window] = []
    owners: list[int] = []
    fell_back: list[int] = []
    for k, (planned, match) in enumerate(matched):
        if match.exact_active_set is None:
            raise ValueError(
                f"event {planned.event_id}'s baselines were drawn without Phase 5's exact-set "
                "preference (§6.7)"
            )
        if not match.baselines:
            raise ValueError(f"event {planned.event_id} has no baseline: §4.5 leaves it out")
        events.append(window(planned.t_start, planned.duration_seconds))
        for start in match.baselines:
            baselines.append(window(start, match.duration_seconds))
            owners.append(k)
        if not match.exact_active_set:
            fell_back.append(planned.event_id)
    return CentralWindows(
        events=tuple(events),
        baselines=tuple(baselines),
        baseline_events=tuple(owners),
        event_ids=tuple(p.event_id for p, _ in matched),
        fell_back=tuple(fell_back),
    )


def block_tile_starts(
    starts: Sequence[datetime], weeks: Sequence[int], keep: npt.NDArray[np.bool_]
) -> tuple[tuple[datetime, ...], ...]:
    """Return one block's kept tile starts, schedule by schedule: the event's, then its shadows'.

    The period rule's tiles (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`): the
    event's schedule ``starts``, then the schedule moved by each of ``weeks`` in their order
    (:func:`gcpsig.supervised.period_rule.moved`), each read at the kept positions ``keep``. Phase
    5's period reading (:func:`period_triples`) and §7.8-A1's period half
    (:func:`gcpsig.supervised.supplementaries_run.lagged_period_triples`) both read their tiles
    from here, so the two read the same seconds.

    Raises
    ------
    ValueError
        If ``keep`` is not one flag a position of the schedule.
    """
    schedules = [tuple(starts), *(pr.moved(starts, k) for k in weeks)]
    return tuple(
        tuple(t for t, kept in zip(schedule, keep, strict=True) if kept) for schedule in schedules
    )


def block_reads(
    window_of: WindowSource,
    tiles: Sequence[Sequence[datetime]],
    read: Callable[[Window], _T],
) -> list[list[_T]]:
    """Return what ``read`` gives each tile of one block, by schedule, one window held at a time.

    ``tiles`` is :func:`block_tile_starts`'s; each tile's window is built from ``window_of`` at
    :data:`gcpsig.supervised.period_rule.TILE_SECONDS`, read by ``read``, and dropped before the
    next is built, so only what it gives is kept. The one tile iteration Phase 5's period reading
    and §7.8-A1's period half read through (:func:`block_triples`, :func:`period_tiles`).
    """
    return [[read(window_of(t, pr.TILE_SECONDS)) for t in schedule] for schedule in tiles]


def block_triples(
    window_of: WindowSource,
    tiles: Sequence[Sequence[datetime]],
    triple: Callable[[Window], npt.NDArray[np.float64]],
) -> npt.NDArray[np.float64]:
    """Return one block's ``(schedules, kept tiles, 3)`` triples, one tile's window held at a time.

    ``tiles`` is :func:`block_tile_starts`'s, read through :func:`block_reads`.

    Raises
    ------
    ValueError
        If a schedule holds no tile, or as ``triple`` raises on a window.
    """
    return np.stack([np.stack(row) for row in block_reads(window_of, tiles, triple)])


def _positions_taken_out(read: Sequence[Sequence[object | None]]) -> list[bool]:
    """Return, for each position of a block, whether some schedule's tile there was not read.

    §5.3's rule keeps a position only where every schedule's tile admits, so a tile left out takes
    its position out of every schedule (:func:`kept_positions`, :func:`period_tiles`).
    """
    return [any(row[i] is None for row in read) for i in range(len(read[0]))]


def kept_positions(
    read: Sequence[Sequence[npt.NDArray[np.float64] | None]],
) -> tuple[npt.NDArray[np.float64] | None, int, int]:
    """Return a block's triples at the positions every schedule's tile has one, and what left.

    ``read`` is each schedule's tiles in position order, ``None`` where a tile was left with too
    few eggs to read. A position is kept only where every schedule's tile was read, as §5.3's rule
    keeps a position only where every schedule's tile admits, so the six schedules keep the same
    positions (:class:`PeriodTiles`). Shared by Phase 5's period reading and §7.8-A1's period
    half (amendment 2026-12-06, eighth entry).

    Returns
    -------
    tuple
        The ``(schedules, positions kept, 3)`` triples, or ``None`` where no position is kept; the
        tiles left out; and the positions left out.

    Raises
    ------
    ValueError
        If the schedules do not hold the same number of tiles, or hold none.
    """
    lengths = {len(row) for row in read}
    if len(lengths) != 1 or not read[0]:
        raise ValueError(f"a block's schedules hold {sorted(lengths)} tiles, not one count ≥ 1")
    short = _positions_taken_out(read)
    tiles = sum(t is None for row in read for t in row)
    if all(short):
        return None, tiles, len(short)
    triples = np.stack(
        [
            np.stack([t for t, out in zip(row, short, strict=True) if not out and t is not None])
            for row in read
        ]
    )
    return np.asarray(triples, dtype=np.float64), tiles, sum(short)


@dataclass(frozen=True, eq=False)
class PeriodTiles:
    """Phase 5's period reading's tile triples, and what §6.7's rule for a short tile left out.

    §6.7 (amendment 2026-12-06, eighth entry): "A window or tile left with fewer than two eggs has
    no M_b. In the primary reading, such a window or tile is left out of Phase 5's
    event-versus-baseline contrast [...] and the number left out is reported." A block's six
    schedules hold the same kept positions, which the period statistic needs
    (:func:`gcpsig.supervised.period_rule.block_sums`), so a tile left out takes its position out
    of its block, every schedule's tile there with it, as §5.3's rule keeps a position only where
    every schedule's tile admits (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`).
    A block left with no position leaves the reading, as an event with no kept position leaves
    the rule.
    """

    #: Each block read, its ``(6, positions read, 3)`` triples, in block order.
    triples: tuple[npt.NDArray[np.float64], ...]
    #: The events of the blocks read, in block order.
    event_ids: tuple[int, ...]
    #: The tiles left with fewer than two Phase-5 eggs.
    tiles_left_out: int = 0
    #: The block positions taken out for such a tile.
    positions_left_out: int = 0
    #: The events whose block kept no position, so left the reading.
    blocks_left_out: tuple[int, ...] = ()
    #: The tiles the reading kept in its contrast that left out an egg whose series has zero
    #: variance, and the eggs they left out in all: §6.7's number left out (amendment 2026-12-06,
    #: sixth entry), counted over the tiles the reading keeps, as the central reading counts over
    #: the windows it keeps (the owner's decision of 2026-12-08, item 28 (a), amendment 2026-12-08,
    #: nineteenth entry). A tile left out, and every tile at a position or in a block it took out,
    #: is not counted: it is reported left out (``tiles_left_out``, ``positions_left_out``).
    tiles_with_eggs_left_out: int = 0
    eggs_left_out: int = 0


#: Why the period reading is recorded not run where the period rule **gave** it no block: no event
#: kept a position under §5.3's rule, before any tile was read. The amendment's "left with no
#: block" does not name it; recorded not run on the owner's instruction of 2026-12-07 (agent 42's
#: brief), its own reason so the owner's decision on the case changes it here alone.
PERIOD_GIVEN_NO_BLOCK: Final[str] = (
    "Not run: the period rule gave the period reading no block, so it has no contrast; recorded not "
    "run as §6.7 records a period reading left with no block (amendment 2026-12-07, second "
    "entry), a reading the amendment's words do not name"
)
#: Why the period reading is recorded not run where every block it was given lost its every
#: position to tiles left with fewer than two Phase-5 eggs: the case the amendment names.
PERIOD_LEFT_NO_BLOCK: Final[str] = (
    "Not run: once the tiles with fewer than two Phase-5 eggs were left out, their positions with "
    "them (amendment 2026-12-06, eighth entry), the period reading was left with no block, so it "
    "has no contrast; it is recorded not run and decides nothing (§6.7, amendment 2026-12-07, "
    "second entry)"
)


class PeriodReadingLeftNoBlockError(ValueError):
    """The period reading with no block: it has no contrast, and is recorded not run (§6.7).

    Amendment 2026-12-07 (second entry): "[...] or a period reading left with no block, is recorded
    as not run, with its reason, and decides nothing, as D² is." Raised by :func:`period_tiles`
    where no block keeps a position: the blocks given were none (its reason
    :data:`PERIOD_GIVEN_NO_BLOCK`), or every one lost its every position to tiles left with fewer
    than two Phase-5 eggs (:data:`PERIOD_LEFT_NO_BLOCK`, the case the amendment names). Phase 5's
    archive driver records the reading not run (:func:`gcpsig.network.phase5_run.read_arm`). A
    ``ValueError``, as it was before it was typed.

    Attributes
    ----------
    tiles_left_out, positions_left_out, blocks_left_out
        :class:`PeriodTiles`' three accounts: the tiles left out, the positions they took out, and
        the events whose block kept none, in block order; empty where no block was given.
    """

    def __init__(
        self, tiles_left_out: int, positions_left_out: int, blocks_left_out: tuple[int, ...]
    ) -> None:
        self.tiles_left_out = tiles_left_out
        self.positions_left_out = positions_left_out
        self.blocks_left_out = blocks_left_out
        if blocks_left_out:
            reason = (
                f"{PERIOD_LEFT_NO_BLOCK}: {len(blocks_left_out)} block(s) left out, "
                f"{positions_left_out} position(s) taken out by {tiles_left_out} tile(s)"
            )
        else:
            reason = PERIOD_GIVEN_NO_BLOCK
        super().__init__(reason)

    @property
    def given(self) -> bool:
        """Whether the period rule gave the reading no block, so none was left out."""
        return not self.blocks_left_out

    def __reduce__(
        self,
    ) -> tuple[type[PeriodReadingLeftNoBlockError], tuple[int, int, tuple[int, ...]]]:
        """Pickle by the fields, so the error raised in a worker reaches the run as itself."""
        return (
            type(self),
            (self.tiles_left_out, self.positions_left_out, self.blocks_left_out),
        )


def period_tiles(
    processed_dir: Path | str | None,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None = NULL_DRAWS,
    exploratory_reason: str | None = None,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    null_table: NullTable | None = None,
    window_of: WindowSource | None = None,
    short_tiles: ShortWindows | ShortWindowRule = "leave_out",
) -> PeriodTiles:
    """Return each block's tile triples, read from the archive, and the tiles §6.7 left out.

    The tiles are the period rule's: each block's kept positions on the event's schedule and its
    five shadows (``blocks``, from :func:`gcpsig.supervised.phase3.period.prepare_period_blocks`;
    :func:`block_tile_starts`), so the two readings of the period rule read the same seconds,
    each tile's window built from ``window_of`` (or ``processed_dir``) and dropped once its triple
    is read. ``null_draws`` and ``null_table`` are §6.7's (:func:`gcpsig.network.period.tile_triple`).

    ``short_tiles`` is what a tile left with fewer than two Phase-5 eggs does
    (:data:`gcpsig.network.phase5.ShortWindows`): the primary reading leaves it out, its position
    with it (:class:`PeriodTiles`); ``"refuse"`` raises at the first one. A rule read tile by tile
    (:data:`gcpsig.network.phase5.ShortWindowRule`), §8's arms', is asked of each tile left short
    and refuses at the first it refuses: the tile the arm's removal made short (the owner's
    decision of 2026-12-08, item 27 (a)). With no tile left out, every block is read whole, as
    :func:`period_triples` read it before.

    The eggs left out, their series of zero variance (:func:`gcpsig.network.phase5.
    zero_variance_eggs`), are counted over the tiles kept in the contrast, as the central reading
    counts over the windows it keeps (:attr:`PeriodTiles.eggs_left_out`; the owner's decision of
    2026-12-08, item 28 (a)).

    Raises
    ------
    ProtocolViolationError
        If ``null_draws`` is ``None`` or below §6.7's without a reason.
    Phase5WindowLeftShortError
        Under ``"refuse"``, at the first tile with fewer than two Phase-5 eggs; under a rule, at
        the first such tile it refuses.
    ValueError
        If ``short_tiles`` is neither rule nor a rule read tile by tile, or a block holds no kept
        tile (:func:`kept_positions`).
    PeriodReadingLeftNoBlockError
        A :class:`ValueError`: if no block keeps a position, whether the blocks given were none or
        every one was left out (amendment 2026-12-07, second entry).
    """
    rule = short_rule(short_tiles, name="short_tiles")
    window = _source(processed_dir, excluded_eggs, window_of)

    def triple(tile: Window) -> tuple[npt.NDArray[np.float64] | None, int]:
        """Return the tile's triple and the eggs it leaves out; ``None`` and 0 where left out."""
        try:
            read = tile_triple(
                tile,
                null_draws=null_draws,
                exploratory_reason=exploratory_reason,
                null_table=null_table,
            )
        except Phase5WindowLeftShortError:
            if rule(tile) == "refuse":
                raise
            return None, 0  # left out, its position with it, so not counted
        return read, len(zero_variance_eggs(tile))

    triples: list[npt.NDArray[np.float64]] = []
    event_ids: list[int] = []
    left: list[int] = []
    tiles_out = positions_out = 0
    counts: list[int] = []
    for event_id, starts, weeks, keep in zip(
        blocks.event_ids, blocks.tile_starts, blocks.weeks, blocks.kept, strict=True
    ):
        reads = block_reads(window, block_tile_starts(starts, weeks, keep), triple)
        read = [[t for t, _ in row] for row in reads]
        block, tiles, positions = kept_positions(read)
        tiles_out += tiles
        positions_out += positions
        if block is None:
            left.append(int(event_id))
            continue
        triples.append(block)
        event_ids.append(int(event_id))
        # §6.7's number left out, over the tiles kept: a position taken out takes every
        # schedule's tile there out of the count (the owner's decision of 2026-12-08, 28 (a)).
        taken_out = _positions_taken_out(read)
        counts.extend(
            n for row in reads for (_, n), out in zip(row, taken_out, strict=True) if not out
        )
    if not triples:
        # §6.7: a period reading left with no block is recorded not run (amendment 2026-12-07,
        # second entry); the archive driver records it so.
        raise PeriodReadingLeftNoBlockError(tiles_out, positions_out, tuple(left))
    return PeriodTiles(
        triples=tuple(triples),
        event_ids=tuple(event_ids),
        tiles_left_out=tiles_out,
        positions_left_out=positions_out,
        blocks_left_out=tuple(left),
        tiles_with_eggs_left_out=sum(1 for n in counts if n),
        eggs_left_out=sum(counts),
    )


def period_triples(
    processed_dir: Path | str | None,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None = NULL_DRAWS,
    exploratory_reason: str | None = None,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    null_table: NullTable | None = None,
    window_of: WindowSource | None = None,
    short_tiles: ShortWindows | ShortWindowRule = "leave_out",
) -> list[npt.NDArray[np.float64]]:
    """Return each block's ``(6, kept tiles, 3)`` tile triples, read from the archive.

    :func:`period_tiles`' triples, without its account of what was left out: for a caller that
    reads the triples alone, the §6.8.1 and §6.8.2 controls among them, which read Phase 5 as the
    primary reading does.

    Raises
    ------
    ProtocolViolationError, Phase5WindowLeftShortError, ValueError
        As :func:`period_tiles`.
    """
    return list(
        period_tiles(
            processed_dir,
            blocks,
            null_draws=null_draws,
            exploratory_reason=exploratory_reason,
            excluded_eggs=excluded_eggs,
            null_table=null_table,
            window_of=window_of,
            short_tiles=short_tiles,
        ).triples
    )
