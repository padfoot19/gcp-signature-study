"""Run Phase 3's archive run on many processes: the registered functions, called ahead.

As registered, ``scripts/study1_phase3_run.py``'s two archive steps read and match every window
in turn, in one process: §6.8.6's gate alone matches or rebuilds a contrast once for every egg.
Here a pool makes the same calls (:mod:`gcpsig.many_core`), and the registered run reads their
answers. **No statistic, feature, match or draw is computed by this module.** What it replaces, in
memory and for the length of :func:`on_many_cores` alone, is:

- ``build_window``, where Phase 3's modules call it, by
  :meth:`gcpsig.paths.day_reader.DayReader.window`;
- ``contrast_features``, by itself on one event at a time, joined (:func:`contrast_by_event`);
- the period rule's ``_block`` and, in §6.8.6's gate, ``match_contrast``,
  ``prepare_period_blocks`` and ``integrity_metrics``, by their answers;
- ``run_headline_test_d``, by itself with each perturbation's samples read from the process that
  matched and built them (:func:`test_d_by_perturbation`);
- Tests A and B, by themselves with their shuffles' statistics computed by the pool
  (:mod:`gcpsig.supervised.tests_many_core`, which says how and what it replaces);
- ``headline_test_c``, by its answers, where the job made the fits first.

The archive index is built a year to a process (:func:`index_by_year`), and
:func:`prepare_on_many_cores` runs the preparation with its §4.5 matches computed ahead, each
event's candidates read on their own (:mod:`gcpsig.eventset.match_ahead`).
"""

from __future__ import annotations

import contextlib
import pickle
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.index import ArchiveIndex, DayCells, build_archive_index
from gcpsig.eventset.match_ahead import matches_by_event
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.many_core import Ahead, ManyCore, Shared, bound, run_ahead
from gcpsig.paths.day_reader import DayReader
from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import test_a as test_a_module
from gcpsig.supervised import test_d as test_d_module
from gcpsig.supervised.phase3 import driver as driver_module
from gcpsig.supervised.phase3 import features as features_module
from gcpsig.supervised.phase3 import gate as gate_module
from gcpsig.supervised.phase3 import period as period_module
from gcpsig.supervised.phase3 import run as run_module
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.period import PeriodBlocks
from gcpsig.supervised.test_a import TestAResult
from gcpsig.supervised.test_d import PERTURBATION_LABELS, TestDResult, perturbation_spec
from gcpsig.supervised.tests_many_core import tests_on_many_cores

#: This process's reader of each archive it has read.
_READERS: dict[Path, DayReader] = {}
#: Every module of Phase 3's run that calls ``build_window`` by that name.
_READS_WINDOWS: tuple[ModuleType, ...] = (features_module, gate_module, run_module, test_d_module)


def read_window(
    processed_dir: Path | str, t_start: datetime, duration_seconds: int, **options: Any
) -> Window:
    """Return ``build_window``'s window, from this process's reader of that archive."""
    directory = Path(processed_dir)
    if directory not in _READERS:
        _READERS[directory] = DayReader(directory)
    return _READERS[directory].window(t_start, duration_seconds, **options)


class SharedArchive(Shared):
    """The archive's index and the registry, which nearly every call of the run reads.

    The index's cells are written to one file under ``directory``, which every process maps, so
    they are in memory once. An index with one more egg excluded is named by that egg: the only
    others the run reads are the leave-outs' (:meth:`~gcpsig.eventset.index.ArchiveIndex.
    without_egg`), and any other index is sent whole.
    """

    def __init__(self, index: ArchiveIndex, registry: EventRegistry, directory: Path) -> None:
        self._directory = directory
        self._registry = registry
        self._index: ArchiveIndex | None = index
        self._without: tuple[int, ArchiveIndex] | None = None
        days = sorted(index.days)
        cells = [index.days[d].packed for d in days]
        np.save(directory / "cells.npy", np.concatenate(cells) if cells else np.empty((0, 0)))
        (directory / "index.pkl").write_bytes(
            pickle.dumps(
                (
                    index.first_day,
                    index.last_day,
                    index.excluded_eggs,
                    [(d, index.days[d].egg_ids) for d in days],
                )
            )
        )

    def __getstate__(self) -> dict[str, Any]:
        """Leave the index behind: a process maps the file."""
        return {**self.__dict__, "_index": None, "_without": None}

    def start(self) -> None:
        """Map the index, and read windows through this process's reader."""
        first, last, excluded, held = pickle.loads((self._directory / "index.pkl").read_bytes())
        cells = np.load(self._directory / "cells.npy", mmap_mode="r")
        days: dict[date, DayCells] = {}
        row = 0
        for day, eggs in held:
            packed = np.asarray(cells[row : row + len(eggs)])
            days[day] = DayCells(day=day, egg_ids=eggs, packed=packed)
            row += len(eggs)
        self._index = ArchiveIndex(
            first_day=first, last_day=last, days=days, excluded_eggs=excluded
        )
        for module in _READS_WINDOWS:
            setattr(module, "build_window", read_window)  # noqa: B010

    def token(self, obj: object) -> object | None:
        """Name the index, an index less one egg, or the registry."""
        if obj is self._registry:
            return ("registry", None)
        if not isinstance(obj, ArchiveIndex) or self._index is None:
            return None
        base = self._index
        if obj is base:
            return ("index", None)
        extra = obj.excluded_eggs - base.excluded_eggs
        if (
            len(extra) == 1
            and obj.excluded_eggs > base.excluded_eggs
            and (obj.first_day, obj.last_day) == (base.first_day, base.last_day)
        ):
            return ("index", next(iter(extra)))
        return None

    def load(self, token: Any) -> object:
        """Return the registry, the index, or the index less one egg (the last one is kept)."""
        kind, egg = token
        if kind == "registry":
            return self._registry
        assert self._index is not None
        if egg is None:
            return self._index
        if self._without is None or self._without[0] != egg:
            self._without = None
            self._without = (egg, self._index.without_egg(egg))
        return self._without[1]


def _year_of_index(processed_dir: Path, first: date, last: date) -> ArchiveIndex:
    return build_archive_index(processed_dir, first, last)


def _holds_its_year_alone(path: Path) -> bool:
    """Whether every row group's time range lies in the year the file is named for."""
    year = int(path.stem)
    lo, hi = datetime(year, 1, 1, tzinfo=UTC), datetime(year + 1, 1, 1, tzinfo=UTC)
    metadata = pq.ParquetFile(path).metadata
    for group in range(metadata.num_row_groups):
        columns = [metadata.row_group(group).column(i) for i in range(metadata.num_columns)]
        stats = next(c.statistics for c in columns if c.path_in_schema == "timestamp")
        if stats is None or not stats.has_min_max or not (lo <= stats.min and stats.max < hi):
            return False
    return True


def index_by_year(
    processed_dir: Path | str, first_day: date, last_day: date, *, workers: int
) -> ArchiveIndex:
    """Return ``build_archive_index(processed_dir, first_day, last_day)``, a year to a process.

    The index of a span is its years' indexes side by side as long as each year's file holds that
    year's rows alone, which its row groups' time ranges say. Where they do not, the registered
    function builds the span in one piece.
    """
    directory = Path(processed_dir)
    years = range(first_day.year, last_day.year + 1)
    held = [p for y in years if (p := directory / f"{y}.parquet").exists()]
    if workers == 1 or len(years) < 2 or not all(map(_holds_its_year_alone, held)):
        return build_archive_index(directory, first_day, last_day)
    spans = [
        (directory, max(first_day, date(y, 1, 1)), min(last_day, date(y, 12, 31))) for y in years
    ]
    with ManyCore(min(workers, len(spans))) as pool:
        parts: list[ArchiveIndex] = pool.map(_year_of_index, spans)
    days = {day: cells for part in parts for day, cells in part.days.items()}
    return ArchiveIndex(
        first_day=first_day,
        last_day=last_day,
        days=days,
        excluded_eggs=parts[0].excluded_eggs,
    )


@contextlib.contextmanager
def phase3_pool(workers: int, index: ArchiveIndex, registry: EventRegistry) -> Iterator[ManyCore]:
    """Open a pool whose processes hold the run's index and registry."""
    with tempfile.TemporaryDirectory(prefix="gcpsig_index_") as directory:
        shared = SharedArchive(index, registry, Path(directory)) if workers > 1 else Shared()
        with ManyCore(workers, shared) as pool:
            yield pool


# ------------------------------------------------------------------------- one contrast's features


def join_contrasts(parts: Sequence[ContrastFeatures]) -> ContrastFeatures:
    """Return the contrast whose events are these contrasts' events, in order.

    Raises
    ------
    ValueError
        If the parts are not of one duration, scale and arm.
    """
    if len({(p.duration_seconds, p.tau, p.arm) for p in parts}) != 1:
        raise ValueError("a contrast's parts are one T, one tau and one arm")
    event_rows: list[int] = []
    baseline_rows: list[int] = []
    events = baselines = 0
    for part in parts:
        event_rows += [events + i for i in part.echo_event_rows]
        baseline_rows += [baselines + i for i in part.echo_baseline_rows]
        events += len(part.event_ids)
        baselines += len(part.baseline_event_ids)
    return ContrastFeatures(
        duration_seconds=parts[0].duration_seconds,
        tau=parts[0].tau,
        arm=parts[0].arm,
        event_ids=tuple(e for p in parts for e in p.event_ids),
        baseline_event_ids=tuple(e for p in parts for e in p.baseline_event_ids),
        events=np.concatenate([p.events for p in parts]),
        baselines=np.concatenate([p.baselines for p in parts]),
        echo_event_rows=tuple(event_rows),
        echo_baseline_rows=tuple(baseline_rows),
        echo_events=np.concatenate([p.echo_events for p in parts]),
        echo_baselines=np.concatenate([p.echo_baselines for p in parts]),
    )


def _one_event(
    processed_dir: Path | str | None, pair: tuple[Any, Any], options: Mapping[str, Any]
) -> ContrastFeatures:
    return features_module.contrast_features(processed_dir, [pair], **options)


def contrast_by_event(
    pool: ManyCore,
    processed_dir: Path | str | None,
    matched: Sequence[tuple[Any, Any]],
    **options: Any,
) -> ContrastFeatures:
    """Return ``contrast_features(processed_dir, matched, ...)``, an event to a call.

    The registered function reads its windows in turn and shares nothing between them but the
    refusal of a contrast that mixes durations or scales, so such a contrast, an empty one and one
    read from a window source are left to it whole. An event whose call raises raises here, the
    first in the contrast's order.
    """
    registered = features_module.contrast_features
    kinds = {w.duration_seconds for w, _ in matched} | {m.duration_seconds for _, m in matched}
    if (
        not pool.on
        or len(kinds) != 1
        or {m.tau for _, m in matched} != {options.get("tau")}
        or options.get("window_of") is not None
    ):
        return registered(processed_dir, matched, **options)
    return join_contrasts(
        pool.map(_one_event, [(processed_dir, pair, options) for pair in matched])
    )


# ------------------------------------------------------------------------ §6.4's central half


class _HasRunError(Exception):
    """A process has reached what it was asked for."""


@dataclass(frozen=True)
class _Perturbed:
    """One perturbation's Test A up to its permutation test, as a process left it."""

    #: The φ-weighted samples and settings its Test A's core was called with.
    samples: tuple[Any, Any]
    options: dict[str, Any]
    #: The settings ``_run_one_test_a`` was called with.
    settings: dict[str, Any]
    #: The events the perturbation left out and why, and its baseline counts.
    excluded: dict[int, Any]
    counts: dict[int, int]


def _one_perturbation(
    label: str | None, args: tuple[Any, ...], options: dict[str, Any]
) -> _Perturbed:
    """Run the registered Test D as far as one perturbation's permutation test.

    ``None`` is the unperturbed run. The other runs before it are passed over, each reading the
    headline's result, so nothing of theirs is computed.
    """
    match_registered = test_d_module._match_registered
    admit = test_d_module._admit_perturbed
    test_a = test_d_module._run_one_test_a
    mine = None if label is None else perturbation_spec(label)
    left: dict[str, Any] = {"excluded": {}, "counts": {}}

    def registered_only(windows: Any, factory: Any) -> Any:
        return match_registered(windows, factory) if label is None else None

    def one_only(windows: Any, factory: Any, kind: Any, magnitude: Any, tau: Any) -> Any:
        if (kind, magnitude) != mine:
            return None, None, {}, {}
        admitted, baselines, left["excluded"], left["counts"] = admit(
            windows, factory, kind, magnitude, tau
        )
        return admitted, baselines, left["excluded"], left["counts"]

    def test_a_once(windows: Any, baselines: Any, **settings: Any) -> TestAResult:
        if baselines is None:
            headline: TestAResult = options["headline"]
            return headline
        left["settings"] = settings
        return test_a(windows, baselines, **settings)

    def as_far_as_here(x: Any, y: Any, **core: Any) -> TestAResult:
        left["samples"], left["options"] = (x, y), core
        raise _HasRunError

    with (
        bound(test_d_module, "_match_registered", registered_only),
        bound(test_d_module, "_admit_perturbed", one_only),
        bound(test_d_module, "_run_one_test_a", test_a_once),
        bound(test_a_module, "_test_a_from_scaled_features", as_far_as_here),
        contextlib.suppress(_HasRunError),
    ):
        run_module.run_headline_test_d(*args, **options)
    return _Perturbed(**left)


def test_d_by_perturbation(pool: ManyCore, *args: Any, **options: Any) -> TestDResult:
    """Return ``run_headline_test_d(...)``, each of its thirteen matches made in a process.

    Each perturbation matches from a pool and a stream of its own, so the thirteen do not depend
    on one another. The registered function then runs whole. Where it would match and build a
    perturbation's samples and run Test A on them, Test A's registered core runs here on the
    samples a process built, at the same settings; one whose process raised it runs itself.
    """
    if not pool.on:
        return run_module.run_headline_test_d(*args, **options)
    labels: tuple[str | None, ...] = (None, *PERTURBATION_LABELS)
    answers = dict(
        zip(
            labels,
            pool.map_or_none(_one_perturbation, [(n, args, options) for n in labels]),
            strict=True,
        )
    )
    by_spec = {perturbation_spec(name): name for name in PERTURBATION_LABELS}
    match_registered = test_d_module._match_registered
    admit = test_d_module._admit_perturbed
    test_a = test_d_module._run_one_test_a

    def registered_windows(windows: Any, factory: Any) -> Any:
        return match_registered(windows, factory) if answers[None] is None else answers[None]

    def admitted(windows: Any, factory: Any, kind: Any, magnitude: Any, tau: Any) -> Any:
        answer = answers[by_spec[(kind, magnitude)]]
        if answer is None:
            return admit(windows, factory, kind, magnitude, tau)
        return windows, answer, answer.excluded, answer.counts

    def result(windows: Any, baselines: Any, **settings: Any) -> TestAResult:
        if not isinstance(baselines, _Perturbed):
            return test_a(windows, baselines, **settings)
        if baselines.settings != settings:
            raise RuntimeError("a perturbation's samples were built at other settings than these")
        return test_a_module._test_a_from_scaled_features(*baselines.samples, **baselines.options)

    with (
        bound(test_d_module, "_match_registered", registered_windows),
        bound(test_d_module, "_admit_perturbed", admitted),
        bound(test_d_module, "_run_one_test_a", result),
    ):
        return run_module.run_headline_test_d(*args, **options)


# ------------------------------------------------------------------------------ the run


def no_match(windows: Sequence[tuple[datetime, int]], *, tau: int, **_: Any) -> tuple[Any, ...]:
    """Return a match with no baseline for each window, so the run goes on to its next contrast."""
    return tuple(MatchedWindow(t, seconds, tau, (), 0, 0, 0) for t, seconds in windows)


def _no_block(directory: Any, schedules: Sequence[Any], *_: Any, **__: Any) -> tuple[Any, ...]:
    """Return a block of zeros, one row a schedule."""
    depth = period_module.PERIOD_DEPTH
    rows, groups = len(schedules), len(pr.feature_groups(depth))
    width = truncated_signature_dim(N_CHANNELS, depth)
    return np.zeros((rows, width)), np.zeros((rows, groups)), np.zeros(rows)


def _pooled(pool: ManyCore) -> list[tuple[ModuleType, str, Any]]:
    """Every name :func:`on_many_cores` replaces, with what it reads instead."""
    of = {
        name: getattr(driver_module, name)
        for name in (
            "headline_period_blocks",
            "period_arm_blocks",
            "period_test_d",
            "central_gate",
            "period_gate_on_archive",
        )
    }

    def period(name: str, *also: tuple[ModuleType, str, Any]) -> Callable[..., Any]:
        return lambda *a, **k: run_ahead(
            pool,
            lambda: of[name](*a, **k),
            [Ahead(period_module, "_block", _no_block)],
            while_noting=also,
        )

    def central_gate(*a: Any, **k: Any) -> Any:
        return run_ahead(
            pool,
            lambda: of["central_gate"](*a, **k),
            [Ahead(gate_module, "match_contrast", no_match)],
        )

    def period_gate(processed: Any, registry: Any, blocks: Any, *a: Any, **k: Any) -> Any:
        return run_ahead(
            pool,
            lambda: of["period_gate_on_archive"](processed, registry, blocks, *a, **k),
            [
                Ahead(gate_module, "prepare_period_blocks", lambda *_, **__: blocks),
                Ahead(gate_module, "integrity_metrics", lambda *_: np.zeros(1)),
            ],
        )

    def contrast(*a: Any, **k: Any) -> ContrastFeatures:
        return contrast_by_event(pool, *a, **k)

    return [
        *((module, "build_window", read_window) for module in _READS_WINDOWS),
        (driver_module, "contrast_features", contrast),
        (gate_module, "contrast_features", contrast),
        (driver_module, "headline_period_blocks", period("headline_period_blocks")),
        (driver_module, "period_arm_blocks", period("period_arm_blocks")),
        (
            driver_module,
            "period_test_d",
            period(
                "period_test_d",
                (pr, "run_period_test", lambda *_, **__: _NO_TEST),
            ),
        ),
        (
            driver_module,
            "run_headline_test_d",
            lambda *a, **k: test_d_by_perturbation(pool, *a, **k),
        ),
        (driver_module, "central_gate", central_gate),
        (driver_module, "period_gate_on_archive", period_gate),
    ]


class _NoTest:
    """What the period rule's test returns while its blocks are noted."""

    p_pair = 1.0


_NO_TEST = _NoTest()


@contextlib.contextmanager
def on_many_cores(pool: ManyCore, *, fit: Callable[..., Any] | None = None) -> Iterator[None]:
    """Let Phase 3's run make its costly calls on ``pool``, inside the block.

    ``fit`` is ``headline_test_c`` with its fits already made
    (:func:`gcpsig.supervised.tests_many_core.fits_ahead`), which the run then reads. With one
    worker nothing is replaced, and the run is the registered one.
    """
    with contextlib.ExitStack() as held:
        if pool.on and fit is not None:
            held.enter_context(bound(driver_module, "headline_test_c", fit))
        held.enter_context(tests_on_many_cores(pool))
        for module, name, value in _pooled(pool) if pool.on else ():
            held.enter_context(bound(module, name, value))
        yield


def period_blocks_ahead(pool: ManyCore, build: Callable[[], PeriodBlocks]) -> PeriodBlocks:
    """Return ``build()``, a call that builds the period rule's blocks, each block by the pool.

    For a job that reads the blocks and no more of Phase 3: Phase 5's.
    """
    if not pool.on:
        return build()
    with bound(features_module, "build_window", read_window):
        return run_ahead(pool, build, [Ahead(period_module, "_block", _no_block)])


def prepare_on_many_cores(pool: ManyCore, prepare: Callable[[], PreparedPhase3]) -> PreparedPhase3:
    """Return ``prepare()``, a :func:`~gcpsig.supervised.phase3.driver.prepare_phase3` call.

    Its §4.5 matches are noted first, each contrast's with its own stream, and computed together.
    """

    def stop(*_: Any, **__: Any) -> Any:
        raise _HasRunError

    with on_many_cores(pool):
        return run_ahead(
            pool,
            prepare,
            [Ahead(driver_module, "match_contrast", no_match, by=matches_by_event)],
            while_noting=[
                (driver_module, "contrast_features", lambda *_, **__: None),
                (driver_module, "exclusion_report", lambda *_, **__: {}),
                (driver_module, "headline_period_blocks", stop),
            ],
        )
