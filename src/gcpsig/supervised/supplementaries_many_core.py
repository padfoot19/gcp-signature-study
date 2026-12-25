"""Run §7.8's supplementaries on many processes: the registered functions, called ahead.

As registered, ``scripts/study1_supplementaries_run.py`` reads A2's and A1's windows in turn, and
shares A1's period tiles out by whole events, so the longest event sets the time. Here a pool makes
the same calls (:mod:`gcpsig.many_core`), the tiles a few at a time, and the registered run reads
their answers. **No window, profile, null or summary is computed by this module.** What it
replaces, in memory and for the length of :func:`on_many_cores` alone, is:

- in :mod:`gcpsig.supervised.supplementaries_run`: ``prepare_phase5``, by itself with its match
  read ahead; ``build_window``, ``window_source`` and ``central_windows``, where windows are read; ``scan_windows``, ``run_sub_window_scan``,
  ``run_lagged_correlation`` and ``lagged_period_triples``, each by itself with the calls named
  below read ahead; and ``_lagged_tile``, by its answers;
- in :mod:`gcpsig.supervised.supplementary`: ``sub_window_profile``, by its answers;
- in :mod:`gcpsig.network.lagged`: ``lagged_triple``, by its answers.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Final

from gcpsig.many_core import Ahead, ManyCore, bound, run_ahead
from gcpsig.network import lagged as lagged_module
from gcpsig.network import phase5_run as phase5_module
from gcpsig.network.many_core import (
    ArchiveWindows,
    central_ahead,
    prepare_ahead,
    tiles_ahead,
    unread,
)
from gcpsig.supervised import supplementaries_run as run_module
from gcpsig.supervised import supplementary as scan_module
from gcpsig.supervised.phase3.period import PeriodBlocks

_SCAN_WINDOWS: Final = run_module.scan_windows
_SUB_WINDOW_SCAN: Final = scan_module.run_sub_window_scan
_PREPARE_PHASE5: Final = phase5_module.prepare_phase5
_LAGGED_CORRELATION: Final = lagged_module.run_lagged_correlation
_LAGGED_PERIOD_TRIPLES: Final = run_module.lagged_period_triples


def lagged_period_ahead(
    pool: ManyCore,
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None,
    workers: int = 1,
) -> list[run_module.LaggedBlock]:
    """Return ``lagged_period_triples(...)``, each tile's triple computed by the pool.

    ``workers`` is the registered function's own way to share out whole blocks; the pool takes its
    place, and the triples do not depend on either.
    """
    window_of = ArchiveWindows(str(processed_dir))
    read = tiles_ahead(pool, run_module._lagged_tile, window_of, blocks, null_draws=null_draws)
    with (
        bound(run_module, "window_source", lambda _: unread(window_of)),
        bound(run_module, "_lagged_tile", read),
    ):
        return _LAGGED_PERIOD_TRIPLES(processed_dir, blocks, null_draws=null_draws)


@contextlib.contextmanager
def on_many_cores(pool: ManyCore) -> Iterator[None]:
    """Let the supplementaries' archive run call on ``pool``, in the block.

    With one worker nothing is replaced, and the run is the registered one.
    """
    if not pool.on:
        yield
        return

    def with_pool(function: Callable[..., Any]) -> Callable[..., Any]:
        return lambda *a, **k: function(pool, *a, **k)

    def ahead(function: Callable[..., Any], *names: Ahead) -> Callable[..., Any]:
        return lambda *a, **k: run_ahead(pool, lambda: function(*a, **k), names)

    # A stand-in's answer is never read: the noting run keeps nothing.
    window = Ahead(run_module, "build_window", lambda *_, **__: None)
    profile = Ahead(scan_module, "sub_window_profile", lambda *_, **__: None)
    triple = Ahead(lagged_module, "lagged_triple", lambda *_, **__: None)
    with (
        bound(
            run_module,
            "prepare_phase5",
            lambda *a, **k: prepare_ahead(pool, lambda: _PREPARE_PHASE5(*a, **k)),
        ),
        bound(run_module, "scan_windows", ahead(_SCAN_WINDOWS, window)),
        bound(run_module, "run_sub_window_scan", ahead(_SUB_WINDOW_SCAN, profile)),
        bound(run_module, "window_source", ArchiveWindows),
        bound(run_module, "central_windows", with_pool(central_ahead)),
        bound(run_module, "run_lagged_correlation", ahead(_LAGGED_CORRELATION, triple)),
        bound(run_module, "lagged_period_triples", with_pool(lagged_period_ahead)),
    ):
        yield
