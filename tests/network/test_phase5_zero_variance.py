"""Phase 5 on a window its matrices cannot read (§6.7, §8; amendment 2026-12-06, sixth entry).

An egg whose series in a window has zero variance, which is an egg with no measured second or one
whose measured seconds all sit at the expectation, is not one of the window's Phase-5 eggs. It is
left out of M_b and D² in every reading, and the number left out is reported. A window or tile an
arm leaves with fewer than two eggs refuses that arm's Phase-5 run, which is listed refused. A
window with no valued D² pair has no D² and is left out of D²'s contrast.

Everything here runs through Phase 5's archive entry points: :func:`run_phase5_on_archive` on
an archive written by :class:`PseudoArchiveEmitter`, and :func:`read_arm`, the function it calls
for each reading, given a window source that alters one window by hand. The archive is
``test_phase5_run.py``'s: four eggs reporting from 01:00 to 05:00, fourteen events at 01:00 and
03:00. Here eggs are driven out of bound from 01:00 to 01:15 each day, so the out-of-bound arm
empties them in every window starting at 01:00.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition._gcp_format import OUT_OF_BOUND_HIGH, OUT_OF_BOUND_LOW
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as run
from gcpsig.network.inputs import block_tile_starts, central_windows
from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import Phase5WindowLeftShortError
from gcpsig.paths.window import Window
from gcpsig.supervised.period_rule import TILE_SECONDS
from gcpsig.supervised.phase3.period import prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_T
from tests.network.test_phase5_run import EVENTS, FIRST, LAST, REASON, _event

OOB = "out_of_bound_excluded"
#: The seconds of each day from 01:00 to 01:15, where the events at 01:00 sit.
_DRIVEN = slice(3_600, 3_600 + 900)


class _OutOfBound:
    """Binomial trials, with ``eggs`` (column indices) out of bound from 01:00 to 01:15 each day:
    alternately above and below §4.2's bounds, so each such series varies in the primary."""

    def __init__(self, eggs: tuple[int, ...]) -> None:
        self.eggs = eggs

    def generate(self, n_seconds: int, n_eggs: int, *, seed: int = 0) -> npt.NDArray[np.float32]:
        out = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed)
        for column in self.eggs:
            driven = out[_DRIVEN, column]
            driven[0::2] = OUT_OF_BOUND_HIGH + 5
            driven[1::2] = OUT_OF_BOUND_LOW - 5
        return np.asarray(out, dtype=np.float32)


def _archive(out: Path, eggs: tuple[int, ...]) -> Path:
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:18_000] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        FIRST, LAST, _OutOfBound(eggs), seed=11
    )
    return out


def _setup(archive: Path) -> dict[str, Any]:
    registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
    index = build_archive_index(archive, FIRST, LAST)
    config = run.Phase5Config(
        effect_floor=1e-3,
        period_floor=1.437e-3,
        B=99,
        bootstrap_resamples=99,
        null_draws=30,
        exploratory_reason=REASON,
    )
    blocks = prepare_period_blocks(
        archive,
        registry,
        [i + 1 for i, _, _ in EVENTS],
        index=index,
        first_day=FIRST,
        last_day=LAST,
        tau=3,
    )
    prepared = run.prepare_phase5(
        registry, blocks, index=index, first_day=FIRST, last_day=LAST, config=config
    )
    return {"archive": archive, "config": config, "prepared": prepared}


@pytest.fixture(scope="module")
def one_egg(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Egg 3 out of bound from 01:00 to 01:15: the arm leaves its windows three eggs."""
    return _setup(_archive(tmp_path_factory.mktemp("one_egg"), (2,)))


@pytest.fixture(scope="module")
def three_eggs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Eggs 1 to 3 out of bound from 01:00 to 01:15: the arm leaves its windows egg 4 alone."""
    return _setup(_archive(tmp_path_factory.mktemp("three_eggs"), (0, 1, 2)))


def _unmeasured(window: Window) -> int:
    """The oracle: the window's eggs with no measured second, read off its valid cells."""
    return int((~window.valid_mask.any(axis=0)).sum())


def _tile_starts(prepared: run.PreparedPhase5) -> list[datetime]:
    blocks = prepared.period
    return [
        t
        for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
        for schedule in block_tile_starts(starts, weeks, keep)
        for t in schedule
    ]


class TestTheOutOfBoundArm:
    def test_an_egg_with_every_trial_removed_is_left_out_and_the_departure_declared(
        self, one_egg: dict[str, Any]
    ) -> None:
        """The arm reads each window on its Phase-5 eggs: each window's count is the eggs its
        removal left with no measured second (oracle: the arm's own window, read off its valid
        cells), both counts occur, and the baselines whose Phase-5 eggs left their event's are
        counted beside the arm's declaration. Mirror: the primary on the same archive, where every
        egg varies, leaves nothing out."""
        prepared, config, archive = one_egg["prepared"], one_egg["config"], one_egg["archive"]
        source = run.window_source(archive, OOB)
        arm = run.read_arm(prepared, config, source, arm=OOB)
        windows = central_windows(None, prepared.matched, window_of=source)
        events = tuple(_unmeasured(w) for w in windows.events)
        baselines = tuple(_unmeasured(w) for w in windows.baselines)
        assert set(events) == {0, 1}
        assert arm.central.event_eggs_left_out == events
        assert arm.central.baseline_eggs_left_out == baselines
        tiles = [_unmeasured(source(t, TILE_SECONDS)) for t in _tile_starts(prepared)]
        assert arm.period_eggs_left_out == sum(tiles) > 0
        assert arm.period_tiles_with_eggs_left_out == sum(1 for n in tiles if n)
        primary = run.read_arm(prepared, config, run.window_source(archive))
        assert set(primary.central.event_eggs_left_out) == {0}
        assert set(primary.central.baseline_eggs_left_out) == {0}
        assert primary.period_eggs_left_out == 0
        off, off_primary = (
            arm.central.baselines_off_event_set,
            primary.central.baselines_off_event_set,
        )
        assert off is not None and off_primary is not None and off > off_primary
        assert arm.central.active_set_shortfall is not None
        assert OOB in arm.central.active_set_shortfall

    def test_a_window_left_with_one_egg_refuses_the_arm_and_lists_it_refused(
        self, three_eggs: dict[str, Any], one_egg: dict[str, Any]
    ) -> None:
        """Through :func:`run_phase5_on_archive`: the first event at 01:00 is left with egg 4
        alone, so the arm is refused there, listed refused and not 'not run'; the error-list arm,
        given the same archive, runs. Mirror: the archive leaving three eggs runs the arm."""
        prepared, config, archive = (
            three_eggs["prepared"],
            three_eggs["config"],
            three_eggs["archive"],
        )
        r = run.run_phase5_on_archive(prepared, config, archive, error_list_dir=archive)
        assert set(r.arms) == {"error_list"} and r.refused_arms == {}
        refusal = r.refusals[OOB]
        first = next(w for w, _ in prepared.matched if w.t_start.hour == 1)
        assert set(refusal) == run.REFUSAL_FIELDS
        assert refusal["unit"] == "window"
        assert refusal["start"] == first.t_start.isoformat()
        assert refusal["what"] == f"event {first.event_id}'s window"
        assert refusal["eggs"] == [4] and refusal["left_out"] == [1, 2, 3]
        record = run.phase5_record(r, prepared)
        assert record["refused"] == {OOB: refusal}
        assert record["not_run"] == {} and set(record["arms"]) == {"error_list"}
        mirror = run.run_phase5_on_archive(
            one_egg["prepared"], one_egg["config"], one_egg["archive"]
        )
        assert set(mirror.arms) == {OOB} and mirror.refusals == {}

    def test_a_tile_left_with_one_egg_refuses_the_arm(self, one_egg: dict[str, Any]) -> None:
        """A tile that is no central window, left with one egg by the arm: refused at the tile.
        Mirror: the same tile left with two eggs is read."""
        prepared, config, archive = one_egg["prepared"], one_egg["config"], one_egg["archive"]
        central = central_windows(None, prepared.matched, window_of=run.window_source(archive))
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        tile = next(t for t in _tile_starts(prepared) if t not in taken)
        source = run.window_source(archive, OOB)
        with pytest.raises(run.Phase5ArmRefusedError) as refused:
            run.read_arm(prepared, config, _altered(source, tile, _unmeasure(1, 2, 3)), arm=OOB)
        assert refused.value.record()["unit"] == "tile"
        assert refused.value.record()["start"] == tile.isoformat()
        assert refused.value.record()["what"] == "the tile"
        arm = run.read_arm(prepared, config, _altered(source, tile, _unmeasure(2, 3)), arm=OOB)
        assert arm.period_eggs_left_out >= 2


# -------------------------------------------------------------------- windows altered by hand

Change = Callable[[Window], Window]


def _altered(source: run.WindowSource, start: datetime, change: Change) -> run.WindowSource:
    """The source, with every window starting at ``start`` changed by ``change``."""

    def window(t: datetime, seconds: int) -> Window:
        built = source(t, seconds)
        return change(built) if t == start else built

    return window


def _columns(window: Window, columns: tuple[int, ...], values: Callable[[int], Any]) -> Window:
    """The window with each column's trials set from ``values(column)``: a ``(T,)`` float array,
    NaN where the egg did not report."""
    sums = np.array(window.trial_sums, dtype=np.float32, copy=True)
    for column in columns:
        sums[:, column] = values(column)
    valid = ~np.isnan(sums)
    oob = None if window.out_of_bound is None else window.out_of_bound & valid
    return replace(window, trial_sums=sums, valid_mask=valid, out_of_bound=oob)


def _unmeasure(*columns: int) -> Change:
    """Each column reports no second."""
    return lambda w: _columns(w, columns, lambda _c: np.nan)


def _one_second_at(value: float, *columns: int) -> Change:
    """Each column reports one second, its first, with trial sum ``value``."""

    def series(_column: int) -> npt.NDArray[np.float32]:
        out = np.full(HEADLINE_T, np.nan, dtype=np.float32)
        out[0] = value
        return out

    return lambda w: _columns(w, columns, series)


def _halves(overlap: int) -> Change:
    """Egg 1 reports the first half, egg 2 the second, sharing ``overlap`` seconds; eggs 3 and 4
    report one second at exactly 100, so they are left out of the window's matrices."""

    def change(w: Window) -> Window:
        half = HEADLINE_T // 2
        sums = np.array(w.trial_sums, dtype=np.float32, copy=True)
        sums[half + overlap :, 0] = np.nan
        sums[: half - overlap, 1] = np.nan
        return _one_second_at(100.0, 2, 3)(_columns(w, (0, 1), lambda c: sums[:, c]))

    return change


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """An archive with no egg driven out of bound, and its first event at 01:00."""
    setup = _setup(_archive(tmp_path_factory.mktemp("plain"), ()))
    setup["first"] = next(w for w, _ in setup["prepared"].matched if w.t_start.hour == 1)
    setup["order"] = [w.event_id for w, _ in setup["prepared"].matched]
    return setup


class TestThePrimary:
    def test_an_egg_with_one_second_at_exactly_100_is_left_out(self, plain: dict[str, Any]) -> None:
        """A single measured second at the expectation is a zero series: left out of the event's
        matrices, and counted for that window alone. Mirror: the same second at 101 varies, and
        nothing is left out."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        k = plain["order"].index(first.event_id)
        source = run.window_source(plain["archive"])
        arm = run.read_arm(
            prepared, config, _altered(source, first.t_start, _one_second_at(100.0, 2))
        )
        expected = [0] * len(prepared.matched)
        expected[k] = 1
        assert list(arm.central.event_eggs_left_out) == expected
        assert set(arm.central.baseline_eggs_left_out) == {0}
        mirror = run.read_arm(
            prepared, config, _altered(source, first.t_start, _one_second_at(101.0, 2))
        )
        assert set(mirror.central.event_eggs_left_out) == {0}
        record = run.phase5_record(run.Phase5Run(primary=arm), prepared)
        assert record["primary"]["central"]["eggs_left_out"]["event"] == expected

    def test_a_window_left_with_one_egg_has_no_m_b_and_the_run_raises(
        self, plain: dict[str, Any]
    ) -> None:
        """§6.7 gives such a window no M_b and states no rule for the primary run meeting one:
        the run raises, naming it. Mirror: left with two eggs, the run reads it."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        source = run.window_source(plain["archive"])
        with pytest.raises(Phase5WindowLeftShortError) as short:
            run.read_arm(
                prepared, config, _altered(source, first.t_start, _one_second_at(100.0, 1, 2, 3))
            )
        assert short.value.start == first.t_start and short.value.left_out == (2, 3, 4)
        arm = run.read_arm(
            prepared, config, _altered(source, first.t_start, _one_second_at(100.0, 2, 3))
        )
        assert max(arm.central.event_eggs_left_out) == 2


class TestTheRegisteredTriple:
    def test_a_tile_read_without_its_null_leaves_the_egg_out(self, plain: dict[str, Any]) -> None:
        """The period reading at ``null_draws=None`` (a calibration's, with a reason) reads the
        registered triple, which reads the tile on its Phase-5 eggs too. Oracle: the same tile
        without the egg. Mirror: the egg at 101 varies, and the triple is not that one."""
        source = run.window_source(plain["archive"])
        tile = source(plain["first"].t_start, TILE_SECONDS)
        flat = _one_second_at(100.0, 2)(tile)
        kept = [0, 1, 3]
        without = replace(
            tile,
            egg_ids=tuple(tile.egg_ids[i] for i in kept),
            trial_sums=np.ascontiguousarray(flat.trial_sums[:, kept]),
            valid_mask=np.ascontiguousarray(flat.valid_mask[:, kept]),
            out_of_bound=None,
            parquet_dir=None,
        )

        def read(window: Window) -> npt.NDArray[np.float64]:
            return tile_triple(window, null_draws=None, exploratory_reason=REASON)

        np.testing.assert_array_equal(read(flat), read(without))
        assert not np.array_equal(read(_one_second_at(101.0, 2)(tile)), read(without))


class TestD2:
    def test_a_window_with_no_valued_pair_is_left_out_of_d2_s_contrast(
        self, plain: dict[str, Any]
    ) -> None:
        """The event's two Phase-5 eggs share no measured second: its one pair has no value, so
        the window has no D² and is left out of D²'s contrast and counted, while M_b reads it.
        Mirror: sharing 100 seconds, the pair has a value and nothing is left out."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        k = plain["order"].index(first.event_id)
        source = run.window_source(plain["archive"])
        arm = run.read_arm(prepared, config, _altered(source, first.t_start, _halves(0)))
        moment = arm.central.second_moment
        assert moment.event_windows_left_out == 1 and moment.baseline_windows_left_out == 0
        assert moment.event_pairs_left_out[k] == 1 and arm.central.event_eggs_left_out[k] == 2
        record = run.phase5_record(run.Phase5Run(primary=arm), prepared)
        assert record["primary"]["central"]["second_moment"]["event_windows_left_out"] == 1
        mirror = run.read_arm(prepared, config, _altered(source, first.t_start, _halves(50)))
        assert mirror.central.second_moment.event_windows_left_out == 0
        assert mirror.central.second_moment.event_pairs_left_out[k] == 0
