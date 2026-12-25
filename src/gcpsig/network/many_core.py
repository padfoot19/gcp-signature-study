"""Run Phase 5's archive run on many processes: the registered functions, called ahead.

As registered, ``scripts/study1_phase5_run.py`` reads every window and tile in turn and draws each
one's own null as it goes (§6.7, amendment 2026-11-27), nearly all of the run's time. Here a pool
makes the same calls (:mod:`gcpsig.many_core`), and the registered run reads their answers. **No
window, triple, null or test is computed by this module.** What it replaces, in memory and for the
length of :func:`on_many_cores` alone, is:

- ``build_window``, where Phase 5's window sources call it, by
  :meth:`gcpsig.paths.day_reader.DayReader.window`;
- ``central_windows``, by itself with its windows read ahead (:func:`central_ahead`);
- ``_summarise_window`` and ``gram_permutation_test`` in ``run_phase5``, by their answers: the
  windows' summaries first, then its nine tests, a test to a process;
- ``period_tiles``, by itself with each tile's triple and count of eggs left out read ahead
  (:func:`period_ahead`).

A window or tile whose call raises is read and refused, or left out, by the registered function in
its own place.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.eventset.match_ahead import matches_by_event
from gcpsig.many_core import Ahead, ManyCore, UnlikeRegisteredError, bound, run_ahead
from gcpsig.mmd.permutation import PermutationResult
from gcpsig.network import inputs as inputs_module
from gcpsig.network import phase5 as phase5_module
from gcpsig.network import phase5_run as run_module
from gcpsig.network.inputs import CentralWindows, PeriodTiles
from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import Phase5Result, zero_variance_eggs
from gcpsig.network.phase5_run import PreparedPhase5
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.many_core import no_match, read_window
from gcpsig.supervised.phase3.period import PeriodBlocks

#: Consecutive tiles, or windows, to one call: they lie in the same few row groups.
_TILES_A_CALL: Final[int] = 8
_WINDOWS_A_CALL: Final[int] = 11


@dataclass(frozen=True)
class ArchiveWindows:
    """:func:`~gcpsig.network.phase5_run.window_source`'s source, in a form a process can be sent."""

    processed_dir: Path | str
    arm: str = "primary"
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS

    def __call__(self, start: datetime, seconds: int) -> Window:
        """Read one window from the registered source of this archive and arm."""
        with bound(run_module, "build_window", read_window):
            return _registered_source(
                self.processed_dir, self.arm, excluded_eggs=self.excluded_eggs
            )(start, seconds)


_registered_source: Final = run_module.window_source


@dataclass(frozen=True)
class _Unread:
    """A tile whose window is read only if its answer was not computed ahead."""

    source: Callable[[datetime, int], Window]
    start: datetime
    seconds: int

    def read(self) -> Window:
        return self.source(self.start, self.seconds)


def _read_windows(source: ArchiveWindows, spans: Sequence[tuple[datetime, int]]) -> list[Window]:
    return [source(start, seconds) for start, seconds in spans]


def _read_tiles(
    source: Callable[[datetime, int], Window], starts: Sequence[datetime], options: dict[str, Any]
) -> list[tuple[npt.NDArray[np.float64], tuple[int, ...]] | None]:
    """Return each tile's triple and the eggs left out of it, ``None`` where its read raised."""
    out: list[tuple[npt.NDArray[np.float64], tuple[int, ...]] | None] = []
    for start in starts:
        try:
            tile = source(start, pr.TILE_SECONDS)
            out.append(
                (
                    tile_triple(tile, **options),
                    zero_variance_eggs(tile),
                )
            )
        except UnlikeRegisteredError:
            raise
        except Exception:  # the registered run meets it in its own place, and rules on it there
            out.append(None)
    return out


def _pieces(items: Sequence[Any], size: int) -> list[Sequence[Any]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _over_tiles(
    function: Callable[..., Any],
    window_of: Callable[[datetime, int], Any],
    starts: Sequence[datetime],
    args: tuple[Any, ...],
    options: dict[str, Any],
) -> list[Any]:
    """Return ``function`` of each tile, ``None`` where the call, or the tile's read, raised."""
    out: list[Any] = []
    for start in starts:
        try:
            out.append(function(window_of(start, pr.TILE_SECONDS), *args, **options))
        except UnlikeRegisteredError:
            raise
        except Exception:  # the registered run meets it in its own place, and raises it there
            out.append(None)
    return out


def unread(window_of: Callable[[datetime, int], Any]) -> Callable[[datetime, int], Any]:
    """Return ``window_of`` with every window left unread, for a function of :func:`tiles_ahead`."""
    return lambda start, seconds: _Unread(window_of, start, seconds)


def tiles_ahead(
    pool: ManyCore,
    function: Callable[..., Any],
    window_of: Callable[[datetime, int], Any],
    blocks: PeriodBlocks,
    *args: Any,
    **options: Any,
) -> Callable[..., Any]:
    """Return ``function(tile, *args, **options)`` with its answers computed by the pool.

    The tiles are the ``blocks``' kept ones, each schedule's in order; one that two events share is
    computed once. The function returned takes a tile :func:`unread` handed out. It reads and
    computes a tile here where the pool's call raised, and refuses a call made with other arguments
    than these. ``function`` returns no ``None``.
    """
    seen: set[datetime] = set()
    pieces: list[Sequence[datetime]] = []
    for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
        for schedule in inputs_module.block_tile_starts(starts, weeks, keep):
            fresh = [start for start in dict.fromkeys(schedule) if start not in seen]
            seen.update(fresh)
            pieces += _pieces(fresh, _TILES_A_CALL)
    read = pool.map(_over_tiles, [(function, window_of, p, args, options) for p in pieces])
    held = {
        start: answer
        for piece, answers in zip(pieces, read, strict=True)
        for start, answer in zip(piece, answers, strict=True)
    }

    def answered(tile: _Unread, *asked: Any, **asked_options: Any) -> Any:
        if asked != args or asked_options != options:
            raise RuntimeError("the tiles were read ahead with other arguments than this run's")
        answer = held[tile.start]
        return function(tile.read(), *asked, **asked_options) if answer is None else answer

    return answered


def prepare_ahead(pool: ManyCore, prepare: Callable[[], PreparedPhase5]) -> PreparedPhase5:
    """Return ``prepare()``, a ``prepare_phase5`` call, its match read by the pool by event."""
    return run_ahead(
        pool, prepare, [Ahead(run_module, "match_contrast", no_match, by=matches_by_event)]
    )


def central_ahead(
    pool: ManyCore, processed_dir: Any, matched: Sequence[tuple[Any, Any]], **options: Any
) -> CentralWindows:
    """Return ``central_windows(...)``, its windows read by the pool."""
    registered = inputs_module.central_windows
    source = options.get("window_of")
    if not pool.on or not isinstance(source, ArchiveWindows):
        return registered(processed_dir, matched, **options)
    spans = [
        span
        for planned, match in matched
        for span in (
            (planned.t_start, planned.duration_seconds),
            *((start, match.duration_seconds) for start in match.baselines),
        )
    ]
    pieces = _pieces(spans, _WINDOWS_A_CALL)
    read = pool.map(_read_windows, [(source, piece) for piece in pieces])
    held = {
        span: window
        for piece, windows in zip(pieces, read, strict=True)
        for span, window in zip(piece, windows, strict=True)
    }
    return registered(
        processed_dir,
        matched,
        **{**options, "window_of": lambda start, seconds: held[(start, seconds)]},
    )


def period_ahead(
    pool: ManyCore, processed_dir: Any, blocks: PeriodBlocks, **options: Any
) -> PeriodTiles:
    """Return ``period_tiles(...)``, each tile's triple and eggs left out read by the pool.

    The registered function walks the same tiles. Where it would read a tile's window it is handed
    the tile unread, and where it would compute from the window it reads the answer; a tile whose
    call raised is read then, and the registered functions raise on it and rule on it.
    """
    registered = inputs_module.period_tiles
    source = options.get("window_of")
    if not pool.on or not isinstance(source, ArchiveWindows):
        return registered(processed_dir, blocks, **options)
    pieces: list[Sequence[datetime]] = []
    for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
        for schedule in inputs_module.block_tile_starts(starts, weeks, keep):
            pieces += _pieces(schedule, _TILES_A_CALL)
    settings = {
        "null_draws": options.get("null_draws", phase5_module.NULL_DRAWS),
        "exploratory_reason": options.get("exploratory_reason"),
        "null_table": options.get("null_table"),
    }
    read = pool.map(_read_tiles, [(source, piece, settings) for piece in pieces])
    held = {
        start: answer
        for piece, answers in zip(pieces, read, strict=True)
        for start, answer in zip(piece, answers, strict=True)
    }
    rule = options.get("short_tiles", "leave_out")

    def triple(tile: Any, **asked: Any) -> npt.NDArray[np.float64]:
        if asked != settings:
            raise RuntimeError("the tiles were read ahead at other settings than this run's")
        answer = held[tile.start]
        return tile_triple(tile.read(), **asked) if answer is None else answer[0].copy()

    def left_out(tile: Any) -> tuple[int, ...]:
        answer = held[tile.start]
        return zero_variance_eggs(tile.read()) if answer is None else answer[1]

    with (
        bound(inputs_module, "tile_triple", triple),
        bound(inputs_module, "zero_variance_eggs", left_out),
    ):
        return registered(
            processed_dir,
            blocks,
            **{
                **options,
                "window_of": lambda start, seconds: _Unread(source, start, seconds),
                "short_tiles": (lambda tile: rule(tile.read())) if callable(rule) else rule,
            },
        )


def _no_test(_x: Any, _y: Any, _gram: Any, B: int, **_: Any) -> PermutationResult:
    """Return a test that rejects nothing, so the run goes on to its next test."""
    return PermutationResult(observed=0.0, permutation_distribution=np.zeros(B), p_value=1.0, B=B)


def phase5_ahead(pool: ManyCore, *args: Any, **options: Any) -> Phase5Result:
    """Return ``run_phase5(...)``, its windows' summaries and its tests computed by the pool.

    The tests read the summaries, so theirs is the inner of two: while the summaries are noted the
    run stops at the first thing it makes of them, before any test.
    """

    def tests_ahead() -> Phase5Result:
        return run_ahead(
            pool,
            lambda: phase5_module.run_phase5(*args, **options),
            [Ahead(phase5_module, "gram_permutation_test", _no_test)],
        )

    return run_ahead(
        pool, tests_ahead, [Ahead(phase5_module, "_summarise_window", lambda *_: None)]
    )


@contextlib.contextmanager
def on_many_cores(pool: ManyCore) -> Iterator[None]:
    """Let :func:`~gcpsig.network.phase5_run.run_phase5_on_archive` call on ``pool``, in the block.

    With one worker nothing is replaced, and the run is the registered one.
    """
    if not pool.on:
        yield
        return

    def with_pool(function: Callable[..., Any]) -> Callable[..., Any]:
        return lambda *a, **k: function(pool, *a, **k)

    with (
        bound(run_module, "window_source", ArchiveWindows),
        bound(run_module, "central_windows", with_pool(central_ahead)),
        bound(run_module, "run_phase5", with_pool(phase5_ahead)),
        bound(run_module, "period_tiles", with_pool(period_ahead)),
    ):
        yield
