"""Fit and scan Phase 4 on many processes: the registered functions, called ahead or read by day.

As registered, the scorer's holdout windows are read in one process, and every window of the fit
and of the scan decodes the row groups it touches again. Here a pool computes the holdout's windows
a day to a call (:mod:`gcpsig.many_core`), and a process decodes each row group once
(:class:`gcpsig.paths.day_reader.DayReader`). **No feature, fit or score is computed by this
module.** What it replaces, in memory and for the length of a block alone, is:

- ``gcpsig.anomaly.scan.fit_holdout_scorer``, by itself with each holdout window's answer read from
  the pool's (:func:`fit_by_day`): in place of ``gcpsig.anomaly.scan._scored_window`` for a run on
  its archive, or of the ``features`` it was given for an arm of §8;
- ``build_window``, in the module that reads the scan's windows, by the day reader's
  (:func:`windows_by_day`), in this process and in those the registered scan forks from it.

**A forked process reads with a reader of its own.** The scan forks its workers so that they share
the fit, and a file opened, or a pool of threads started, before a fork is not whole after it. So a
reader belongs to the process that opened it (:func:`read_window`), the scan's first read of the
archive is made after the fork, and more than one worker needs the thread counts
:class:`~gcpsig.many_core.ManyCore` needs, which hold pyarrow to one thread too. The one thread
beside its own that the parent has at the fork is jemalloc's, idle, which importing pyarrow starts:
it is there in the registered scan as well.

This module names no event and imports nothing that reads one (§3.2).
"""

from __future__ import annotations

import contextlib
import itertools
import multiprocessing
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from multiprocessing.sharedctypes import SynchronizedArray
from pathlib import Path
from types import ModuleType
from typing import Any, Final

from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly.scan import HoldoutFit, ScoredWindow, Unscored, WindowFeatures
from gcpsig.many_core import ManyCore, Tally, UnlikeRegisteredError, bound, left_to_the_run
from gcpsig.paths.day_reader import DayReader
from gcpsig.paths.window import Window


def calls_ahead(
    workers: int,
    pools: list[ManyCore],
    name: str,
    function: Callable[..., Any],
    inputs: Sequence[tuple[Any, ...]],
) -> tuple[list[Any], Tally]:
    """Return ``function(*input)`` for each input, ``None`` where it raised, and a tally to fill.

    The pool has no more processes than calls, is closed before this returns, and is added to
    ``pools`` for the log, where the tally goes by ``name``, the registered function's. One call
    alone is left to the caller. The caller counts what it reads and what it makes in place.
    """
    if len(inputs) < 2:
        return [None] * len(inputs), Tally(name)
    with ManyCore(min(workers, len(inputs))) as pool:
        pools.append(pool)
        answers = pool.map_or_none(function, inputs)
    tally = pool.tallies[-1]
    tally.function, tally.read, tally.in_place = name, 0, 0
    return answers, tally


# ------------------------------------------------------------------------------ windows by day


@dataclass(frozen=True)
class DayReads:
    """What the processes of a scan read, counted in memory they share."""

    #: Processes that read, windows cut from a day's rows, windows left to ``build_window``, row
    #: groups decoded, and windows cut and then built by ``build_window`` too.
    counts: SynchronizedArray[int]

    def add(self, *more: int) -> None:
        """Add to each count."""
        with self.counts.get_lock():
            for i, n in enumerate(more):
                self.counts[i] += n

    def log(self) -> str:
        """Return one line for the job's log."""
        processes, cut, left, decoded, checked = self.counts[:]
        return (
            f"{processes} process(es) read {cut} windows from {decoded} row groups decoded, and "
            f"{left} by build_window; {checked} of those cut were built by it too, the same"
        )


#: In a run's directory: the difference that stopped it (:func:`stopped_for_good`).
DIFFERS_FILE: Final[str] = "READER_DIFFERS.txt"


@contextlib.contextmanager
def stopped_for_good(out: Path | None) -> Iterator[None]:
    """Let no step of a run follow one that a reader's difference stopped.

    A scan saves each chunk as it ends, and its next submission does only those missing, so the
    chunks a wrong reader had already written would stand. The difference is written into the
    run's directory, and every later step there is refused. ``None`` guards nothing.

    Raises
    ------
    UnlikeRegisteredError
        If the directory holds the file, or as the step.
    """
    marker = None if out is None else out / DIFFERS_FILE
    if marker is not None and marker.exists():
        raise UnlikeRegisteredError(
            f"this run was stopped, {marker} says why: {marker.read_text()}"
        )
    try:
        yield
    except UnlikeRegisteredError as unlike:
        if marker is not None:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(f"{unlike}\n", encoding="utf-8")
        raise


#: Each archive's reader, by the process that opened it.
_READERS: dict[tuple[int, Path], DayReader] = {}
_READS: DayReads | None = None


def read_window(
    processed_dir: Path | str, t_start: datetime, duration_seconds: int, **options: Any
) -> Window:
    """Return ``build_window``'s window, from a reader this process opened."""
    process, directory = os.getpid(), Path(processed_dir)
    new = not any(opened_by == process for opened_by, _ in _READERS)
    if (process, directory) not in _READERS:
        _READERS[process, directory] = DayReader(directory)
    reader = _READERS[process, directory]
    before = reader.cut, reader.fell_back, reader.decoded, reader.checked
    window = reader.window(t_start, duration_seconds, **options)
    if _READS is not None:
        after = reader.cut, reader.fell_back, reader.decoded, reader.checked
        _READS.add(int(new), *(b - a for a, b in zip(before, after, strict=True)))
    return window


@contextlib.contextmanager
def windows_by_day(workers: int, module: ModuleType) -> Iterator[DayReads]:
    """Let ``module`` read its windows by day inside the block, and in the processes it forks.

    ``module`` is the one whose ``build_window`` the scan's windows are read by:
    :mod:`gcpsig.anomaly.scan`, or :mod:`gcpsig.controls.phase4_arms` for an arm of §8. The
    ``workers`` are the registered scan's own, checked here and no more.

    Raises
    ------
    ValueError
        As :class:`~gcpsig.many_core.ManyCore`, for these workers.
    """
    global _READS
    ManyCore(workers)
    reads = DayReads(multiprocessing.get_context("fork").Array("q", 5))
    _READS = reads
    try:
        with bound(module, "build_window", read_window):
            yield reads
    finally:
        _READS = None
        _READERS.clear()


# -------------------------------------------------------------------------------------- the fit


def _windows_of_one_day(
    function: Callable[..., Any], module: str, inputs: Sequence[tuple[Any, ...]]
) -> list[Any]:
    """Return ``function(*input)`` for each input, its ``module``'s windows read by day."""
    with bound(sys.modules[module], "build_window", read_window):
        return [function(*args) for args in inputs]


def fit_by_day(
    registered: Callable[..., HoldoutFit],
    workers: int,
    pools: list[ManyCore],
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    *,
    holdout_cache_dir: Path | str,
    features: WindowFeatures | None = None,
    **options: Any,
) -> HoldoutFit:
    """Return ``fit_holdout_scorer(archive_dir, ...)``, its holdout's windows computed by a pool.

    The registered fit runs twice: once to note which windows it holds out, on a copy of the cache
    (an arm of §8 finds the primary's draw there), and once whole, reading each window's answer. A window the pool did not
    answer, one of a day in which a window raised, is computed where the registered fit reads it,
    so it raises what it always does, at the same window. Each answer is let go as it is read.
    """
    of_window = scan_module._scored_window if features is None else features
    module = scan_module.__name__ if features is None else type(features).__module__

    def fit(read: Callable[..., ScoredWindow | Unscored], draw: Path | str) -> HoldoutFit:
        call = partial(
            registered, archive_dir, start_date, end_date, holdout_cache_dir=draw, **options
        )
        if features is not None:
            return call(features=read)
        with bound(scan_module, "_scored_window", read):
            return call()

    noted: list[tuple[Any, ...]] = []

    def note(*window: Any) -> Unscored:
        noted.append(window)
        return Unscored.NO_FEATURE

    # Left with no window to fit on, the noting run stops there.
    with tempfile.TemporaryDirectory() as scratch, left_to_the_run():
        if Path(holdout_cache_dir).is_dir():
            shutil.copytree(holdout_cache_dir, scratch, dirs_exist_ok=True)
        fit(note, scratch)
    days = [list(day) for _, day in itertools.groupby(noted, key=lambda w: w[-2].date())]
    answers, tally = calls_ahead(
        workers,
        pools,
        f"{module}'s holdout windows",
        _windows_of_one_day,
        [(of_window, module, day) for day in days],
    )
    tally.noted = len(noted)
    held: dict[tuple[Any, ...], ScoredWindow | Unscored] = {
        window: answer
        for day, of_day in zip(days, answers, strict=True)
        if of_day is not None
        for window, answer in zip(day, of_day, strict=True)
    }
    del answers

    def read(*window: Any) -> ScoredWindow | Unscored:
        answer = held.pop(window, None)
        if answer is None:
            tally.in_place += 1
            return of_window(*window)
        tally.read += 1
        return answer

    return fit(read, holdout_cache_dir)


@contextlib.contextmanager
def fit_on_many_cores(workers: int) -> Iterator[list[ManyCore]]:
    """Let Phase 4's fit, or an arm's, compute its holdout's windows on ``workers`` processes.

    Yields the pools it opened, for the log. With one worker nothing is replaced.

    Raises
    ------
    ValueError
        As :class:`~gcpsig.many_core.ManyCore`, for these workers.
    """
    ManyCore(workers)
    pools: list[ManyCore] = []
    with contextlib.ExitStack() as held:
        if workers > 1:
            fit = partial(fit_by_day, scan_module.fit_holdout_scorer, workers, pools)
            held.enter_context(bound(scan_module, "fit_holdout_scorer", fit))
        yield pools
