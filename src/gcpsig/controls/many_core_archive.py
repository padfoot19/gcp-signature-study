"""Build and read Study 1's archives on many processes: the registered functions, called ahead.

As registered, the main set's pseudorandom clone is drawn a day at a time, an archive is cleaned a
year at a time, and §6.6's day-of-year diagnostic reads a day at a time, each in one process. The
days, and the years, do not depend on one another, so here a pool makes the same calls
(:mod:`gcpsig.many_core`) and the registered function runs whole, reading their answers. **No file
is written, and no number computed, but by the registered functions.** What this module replaces,
in memory and for the length of a block alone, is:

- ``clone_archive`` and ``clean_archive``, where ``gcpsig.controls.phase4_run`` calls them, and
  ``clean_archive`` and ``archive_day_statistics``, where ``gcpsig.acquisition.phase1_run`` does,
  each by itself with its calls made ahead (:func:`clone_by_day`, :func:`clean_by_year`,
  :func:`statistics_by_day`);
- inside them, ``gcpsig.controls.pseudorandom_clone._clone_daily_file`` and
  ``gcpsig.acquisition.clean._process_year``, by the move of the finished file into its place.

A finished file waits in a directory inside the one it is for, so the move is a rename and nothing
is left beside the archive when a step fails. A day or a year whose call raised is made again by
the registered function in its own place: it raises there what it always does, and the files of the
days or years after it are not kept, as the registered function would not have written them.
"""

from __future__ import annotations

import contextlib
import dataclasses
import tempfile
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import gcpsig.controls.phase4_run as phase4_run
import gcpsig.controls.pseudorandom_clone as pseudorandom_clone
from gcpsig.acquisition import clean, day_of_year, phase1_run
from gcpsig.acquisition.clean import CleanReport, YearSummary
from gcpsig.acquisition.day_of_year import DayStatistic
from gcpsig.controls.many_core_scan import calls_ahead
from gcpsig.controls.pseudorandom_clone import CloneFileReport, CloneReport
from gcpsig.many_core import ManyCore, Tally, bound, left_to_the_run

# ------------------------------------------------------------------------------------ the clone


def _clone_one_day(
    source: Path, destination: Path, staging: Path, replicate: int, seed: int
) -> CloneFileReport:
    return pseudorandom_clone._clone_daily_file(
        source, destination, staging, replicate=replicate, seed=seed
    )


def clone_by_day(
    registered: Callable[..., CloneReport],
    workers: int,
    pools: list[ManyCore],
    raw_dir: Path | str,
    out_dir: Path | str,
    *,
    first_day: date,
    last_day: date,
    **options: Any,
) -> CloneReport:
    """Return ``clone_archive(raw_dir, out_dir, ...)``, its days cloned by a pool.

    The pool runs when the registered function asks for its first day: after every refusal, and
    after the label that says what the directory holds. It writes into the staging directory the
    registered function made and removes.
    """
    in_place = pseudorandom_clone._clone_daily_file
    finished: dict[tuple[Path, int, int], tuple[Path, CloneFileReport]] = {}
    tally: Tally | None = None

    def one_day(
        source: Path, destination: Path, staging: Path, *, replicate: int, seed: int
    ) -> CloneFileReport:
        nonlocal tally
        if tally is None:
            waiting = staging / "finished"
            waiting.mkdir()
            days = pseudorandom_clone._source_files(Path(raw_dir), first_day, last_day)
            calls = [(day, waiting / day.name, staging, replicate, seed) for _, day in days]
            reports, tally = calls_ahead(
                workers,
                pools,
                f"{pseudorandom_clone.__name__}._clone_daily_file",
                _clone_one_day,
                calls,
            )
            for (day, file, *_), made in zip(calls, reports, strict=True):
                if made is not None:
                    finished[day, replicate, seed] = file, made
        if (source, replicate, seed) not in finished:
            tally.in_place += 1
            return in_place(source, destination, staging, replicate=replicate, seed=seed)
        tally.read += 1
        file, report = finished.pop((source, replicate, seed))
        file.replace(destination)
        return report

    with bound(pseudorandom_clone, "_clone_daily_file", one_day):
        return registered(raw_dir, out_dir, first_day=first_day, last_day=last_day, **options)


# --------------------------------------------------------------------------------- the cleaning


def _clean_one_year(arguments: dict[str, Any], out_dir: Path) -> YearSummary:
    return clean._process_year(**{**arguments, "out_dir": out_dir})


def clean_by_year(
    registered: Callable[..., CleanReport],
    workers: int,
    pools: list[ManyCore],
    raw_dir: Path | str,
    out_dir: Path | str,
    **options: Any,
) -> CleanReport:
    """Return ``clean_archive(raw_dir, out_dir, ...)``, its years cleaned by a pool.

    The registered function runs twice: once to note its years, which writes no file, and once
    whole. A year's answer is read only for the arguments it was computed from, and a year that
    kept no day, and so wrote no file, is left to the registered function, which clears its place.
    """
    in_place = clean._process_year
    noted: list[dict[str, Any]] = []
    # With no summary to add up, the noting run stops at its report.
    with (
        bound(clean, "_process_year", lambda **arguments: noted.append(arguments)),
        left_to_the_run(),
    ):
        registered(raw_dir, out_dir, **options)
    if len(noted) < 2:
        return registered(raw_dir, out_dir, **options)
    with tempfile.TemporaryDirectory(prefix=".years-", dir=out_dir) as waiting:
        summaries, tally = calls_ahead(
            workers,
            pools,
            f"{clean.__name__}._process_year",
            _clean_one_year,
            [(arguments, Path(waiting)) for arguments in noted],
        )
        finished: dict[int, tuple[dict[str, Any], YearSummary]] = {
            arguments["year"]: (arguments, summary)
            for arguments, summary in zip(noted, summaries, strict=True)
            if summary is not None and summary.parquet_path.exists()
        }

        def one_year(**arguments: Any) -> YearSummary:
            made = finished.pop(arguments["year"], None)
            if made is None or made[0] != arguments:
                tally.in_place += 1
                return in_place(**arguments)
            tally.read += 1
            summary = made[1]
            places = {
                name: arguments["out_dir"] / getattr(summary, name).name
                for name in ("parquet_path", "metadata_path")
            }
            for name, place in places.items():
                getattr(summary, name).replace(place)
            return dataclasses.replace(summary, **places)

        with bound(clean, "_process_year", one_year):
            return registered(raw_dir, out_dir, **options)


# ------------------------------------------------------------------------------ the day of year


def _read_one_day(processed_dir: Path, day: date) -> tuple[DayStatistic, ...]:
    return day_of_year.archive_day_statistics(processed_dir, day, day)


def statistics_by_day(
    registered: Callable[..., tuple[DayStatistic, ...]],
    workers: int,
    pools: list[ManyCore],
    processed_dir: Path,
    first: date,
    last: date,
) -> tuple[DayStatistic, ...]:
    """Return ``archive_day_statistics(processed_dir, first, last)``, a day to a call."""
    days = [first + timedelta(days=k) for k in range((last - first).days + 1)]
    if not days:
        return registered(processed_dir, first, last)
    answers, tally = calls_ahead(
        workers,
        pools,
        f"{day_of_year.__name__}.archive_day_statistics",
        _read_one_day,
        [(processed_dir, day) for day in days],
    )
    out: list[DayStatistic] = []
    for day, answer in zip(days, answers, strict=True):
        if answer is None:
            tally.in_place += 1
            out += registered(processed_dir, day, day)
        else:
            tally.read += 1
            out += answer
    return tuple(out)


# ------------------------------------------------------------------------------------ the steps


@contextlib.contextmanager
def _on_many_cores(workers: int, *names: tuple[Any, str, Any]) -> Iterator[list[ManyCore]]:
    ManyCore(workers)  # refused here, before the step's first read, or not at all
    pools: list[ManyCore] = []
    with contextlib.ExitStack() as held:
        for module, name, ahead in names if workers > 1 else ():
            value = partial(ahead, getattr(module, name), workers, pools)
            held.enter_context(bound(module, name, value))
        yield pools


def clone_on_many_cores(
    workers: int,
) -> contextlib.AbstractContextManager[list[ManyCore]]:
    """Let ``build_main_set_clone`` clone its days, then clean its years, on ``workers`` processes.

    The block yields the pools it opened, for the log. With one worker nothing is replaced.

    Raises
    ------
    ValueError
        As :class:`~gcpsig.many_core.ManyCore`, for these workers.
    """
    return _on_many_cores(
        workers,
        (phase4_run, "clone_archive", clone_by_day),
        (phase4_run, "clean_archive", clean_by_year),
    )


def phase1_on_many_cores(
    workers: int,
) -> contextlib.AbstractContextManager[list[ManyCore]]:
    """Let Phase 1 clean its years, and read its days of the year, on ``workers`` processes.

    As :func:`clone_on_many_cores`.
    """
    return _on_many_cores(
        workers,
        (phase1_run, "clean_archive", clean_by_year),
        (phase1_run, "archive_day_statistics", statistics_by_day),
    )
