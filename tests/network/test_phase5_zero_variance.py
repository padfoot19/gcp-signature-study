"""Phase 5 on a window its matrices cannot read (§6.7, §8; amendment 2026-12-06, sixth entry).

An egg whose series in a window has zero variance, which is an egg with no measured second or one
whose measured seconds all sit at the expectation, is not one of the window's Phase-5 eggs. It is
left out of M_b and D² in every reading, and the number left out is reported, counted over the
windows and tiles the reading keeps in its contrast. A window or tile an
arm leaves with fewer than two eggs refuses that arm's Phase-5 run, which is listed refused. A
window with no valued D² pair has no D² and is left out of D²'s contrast.

In the primary reading a window or tile left with fewer than two eggs is left out of the contrast
and counted: an event window takes its event out, its baselines with it, a baseline window that
baseline, an event left with no baseline leaves under §4.5's rule, and a tile takes its block
position out. Where fewer than two windows a side have a D², D² is recorded not run (amendment
2026-12-06, eighth entry).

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
from gcpsig.network.inputs import block_tile_starts, central_windows, period_triples
from gcpsig.network.period import period_phase5_test, tile_triple
from gcpsig.network.phase5 import run_phase5
from gcpsig.paths.window import Window
from gcpsig.supervised.ledger import Phase5LedgerValues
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
        primary_source = run.window_source(archive)
        arm = run.read_arm(prepared, config, source, arm=OOB, primary_window_of=primary_source)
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
        # The arm's removal empties eggs 1 to 3 and leaves them on the window: none is taken off.
        assert refusal["removed"] == []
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
        source, primary = run.window_source(archive, OOB), run.window_source(archive)
        with pytest.raises(run.Phase5ArmRefusedError) as refused:
            run.read_arm(
                prepared,
                config,
                _altered(source, tile, _unmeasure(1, 2, 3)),
                arm=OOB,
                primary_window_of=primary,
            )
        assert refused.value.record()["unit"] == "tile"
        assert refused.value.record()["start"] == tile.isoformat()
        assert refused.value.record()["what"] == "the tile"
        arm = run.read_arm(
            prepared,
            config,
            _altered(source, tile, _unmeasure(2, 3)),
            arm=OOB,
            primary_window_of=primary,
        )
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

    def test_a_window_left_with_one_egg_is_left_out_with_its_event_and_counted(
        self, plain: dict[str, Any]
    ) -> None:
        """§6.7 gives such a window no M_b; the primary reading leaves it out, taking its event and
        that event's baselines out of the contrast, and counts it (amendment 2026-12-06, eighth
        entry). Oracle: :func:`run_phase5` on the windows with that event and its baselines taken
        out by hand, at the arm's seeds. Mirror: left with two eggs, the window is read and
        nothing is left out."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        k = plain["order"].index(first.event_id)
        source = _altered(
            run.window_source(plain["archive"]), first.t_start, _one_second_at(100.0, 1, 2, 3)
        )
        arm = run.read_arm(prepared, config, source)
        central = central_windows(None, prepared.matched, window_of=source)
        mine = [j for j, e in enumerate(central.baseline_events) if e == k]
        assert mine, "the event has no baseline: the case is untested"
        assert arm.events_left_out == (first.event_id,)
        assert arm.baseline_windows_left_out == 0 and arm.events_without_baseline == ()
        assert arm.central.n_event_windows == len(prepared.matched) - 1
        assert arm.central.n_baseline_windows == len(central.baselines) - len(mine)
        kept = [j for j in range(len(central.baselines)) if j not in mine]
        oracle = run_phase5(
            [w for i, w in enumerate(central.events) if i != k],
            [central.baselines[j] for j in kept],
            B=config.B,
            seed=run._run_seed(config, 0),
            exploratory_reason=config.exploratory_reason,
            active_set_shortfall_reason=run.arm_shortfall_reason(
                "primary", central.shortfall_reason()
            ),
            null_draws=config.null_draws,
            baseline_events=[e - (e > k) for e in (central.baseline_events[j] for j in kept)],
            bootstrap_resamples=config.bootstrap_resamples,
            bootstrap_seed=run._run_seed(config, 1),
        )
        for got, want in (
            (arm.central.joint_headline, oracle.joint_headline),
            (arm.central.second_moment.ran(), oracle.second_moment.ran()),
        ):
            assert (got.observed, got.p_value) == (want.observed, want.p_value)
        record = run.phase5_record(run.Phase5Run(primary=arm), prepared)
        assert record["primary"]["central"]["windows_left_out"] == {
            "event": [first.event_id],
            "baseline": 0,
            "events_without_baseline": [],
        }
        assert record["events"] == plain["order"]
        mirror = run.read_arm(
            prepared,
            config,
            _altered(
                run.window_source(plain["archive"]), first.t_start, _one_second_at(100.0, 2, 3)
            ),
        )
        assert max(mirror.central.event_eggs_left_out) == 2
        assert mirror.events_left_out == () and mirror.baseline_windows_left_out == 0
        assert mirror.central.n_event_windows == len(prepared.matched)

    def test_a_baseline_window_left_with_one_egg_takes_that_baseline_out(
        self, plain: dict[str, Any]
    ) -> None:
        """One of the first event's baselines left with one egg: that baseline leaves, its event
        stays (oracle: the window counts from :func:`central_windows`, less one baseline). Mirror:
        left with two eggs, it is read."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        k = plain["order"].index(first.event_id)
        plain_source = run.window_source(plain["archive"])
        central = central_windows(None, prepared.matched, window_of=plain_source)
        mine = [j for j, e in enumerate(central.baseline_events) if e == k]
        assert len(mine) >= 2, "one baseline: leaving it out would take the event out"
        start = central.baselines[mine[0]].t_start
        arm = run.read_arm(
            prepared, config, _altered(plain_source, start, _one_second_at(100.0, 1, 2, 3))
        )
        assert arm.baseline_windows_left_out == 1
        assert arm.events_left_out == () and arm.events_without_baseline == ()
        assert arm.central.n_event_windows == len(prepared.matched)
        assert arm.central.n_baseline_windows == len(central.baselines) - 1
        mirror = run.read_arm(
            prepared, config, _altered(plain_source, start, _one_second_at(100.0, 2, 3))
        )
        assert mirror.baseline_windows_left_out == 0
        assert mirror.central.n_baseline_windows == len(central.baselines)

    def test_an_event_left_with_no_baseline_leaves_under_4_5_s_rule(
        self, plain: dict[str, Any]
    ) -> None:
        """Every baseline of the first event left with one egg: each is counted out, and the event,
        its own window read, leaves as §4.5 leaves an event with no baseline, named apart from an
        event whose own window was left out. Mirror: one baseline left two eggs keeps the event."""
        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        k = plain["order"].index(first.event_id)
        plain_source = run.window_source(plain["archive"])
        central = central_windows(None, prepared.matched, window_of=plain_source)
        starts = {
            central.baselines[j].t_start for j, e in enumerate(central.baseline_events) if e == k
        }

        def source_with(change: Change, spared: datetime | None = None) -> run.WindowSource:
            def window(t: datetime, seconds: int) -> Window:
                built = plain_source(t, seconds)
                return change(built) if t in starts and t != spared else built

            return window

        arm = run.read_arm(prepared, config, source_with(_one_second_at(100.0, 1, 2, 3)))
        assert arm.events_without_baseline == (first.event_id,) and arm.events_left_out == ()
        assert arm.baseline_windows_left_out == len(starts) >= 2
        assert arm.central.n_event_windows == len(prepared.matched) - 1
        record = run.phase5_record(run.Phase5Run(primary=arm), prepared)
        assert record["primary"]["central"]["windows_left_out"] == {
            "event": [],
            "baseline": len(starts),
            "events_without_baseline": [first.event_id],
        }
        spared = min(starts)
        mirror = run.read_arm(prepared, config, source_with(_one_second_at(100.0, 1, 2, 3), spared))
        assert mirror.events_without_baseline == ()
        assert mirror.baseline_windows_left_out == len(starts) - 1
        assert mirror.central.n_event_windows == len(prepared.matched)

    def test_a_tile_left_with_one_egg_takes_its_position_and_block_out(
        self, plain: dict[str, Any]
    ) -> None:
        """A shadow tile left with one egg: its block's one position leaves, so the block does,
        and the period reading reads the rest. Oracle: :func:`period_phase5_test` on the unaltered
        archive's block triples with that block dropped by hand. Mirror: left with two eggs, the
        tile is read and nothing is left out."""
        prepared, config, archive = plain["prepared"], plain["config"], plain["archive"]
        source = run.window_source(archive)
        central = central_windows(None, prepared.matched, window_of=source)
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        blocks = prepared.period
        b, tile = next(
            (b, t)
            for b, (starts, weeks, keep) in enumerate(
                zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
            )
            for schedule in block_tile_starts(starts, weeks, keep)[1:]
            for t in schedule
            if t not in taken and int(keep.sum()) == 1
        )
        arm = run.read_arm(prepared, config, _altered(source, tile, _unmeasure(1, 2, 3)))
        assert arm.period_tiles_left_out == 1 and arm.period_positions_left_out == 1
        assert arm.period_blocks_left_out == (blocks.event_ids[b],)
        assert arm.period.n_blocks == len(blocks.event_ids) - 1
        whole = period_triples(
            None,
            blocks,
            null_draws=config.null_draws,
            exploratory_reason=config.exploratory_reason,
            window_of=source,
        )
        oracle = period_phase5_test(
            [t for i, t in enumerate(whole) if i != b],
            n_permutations=config.B,
            exploratory_reason=config.exploratory_reason,
        )
        assert arm.period == oracle
        record = run.phase5_record(run.Phase5Run(primary=arm), prepared)
        assert record["primary"]["period_tiles_left_out"] == {
            "tiles": 1,
            "positions": 1,
            "blocks": [blocks.event_ids[b]],
        }
        assert record["period_events"] == list(blocks.event_ids)
        mirror = run.read_arm(prepared, config, _altered(source, tile, _unmeasure(2, 3)))
        assert mirror.period_tiles_left_out == 0 and mirror.period_blocks_left_out == ()
        assert mirror.period.n_blocks == len(blocks.event_ids)

    def test_through_the_archive_driver_the_primary_runs_where_the_arm_is_refused(
        self, three_eggs: dict[str, Any]
    ) -> None:
        """Through :func:`run_phase5_on_archive`: the archive whose out-of-bound arm leaves windows
        at 01:00 egg 4 alone refuses that arm, while the primary, on the same archive, reads every
        window (each egg varies there) and leaves none out. The rule is the primary's own: the
        arm's refusal does not reach it."""
        prepared, config, archive = (
            three_eggs["prepared"],
            three_eggs["config"],
            three_eggs["archive"],
        )
        r = run.run_phase5_on_archive(prepared, config, archive)
        assert OOB in r.refusals and OOB not in r.arms
        assert r.primary.events_left_out == () and r.primary.period_tiles_left_out == 0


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


class TestD2NotRun:
    def _halved(self, plain: dict[str, Any], spare: int) -> run.Phase5Arm:
        """Every event window but the first ``spare`` (in the match's order) has no valued pair."""
        prepared, config = plain["prepared"], plain["config"]
        plain_source = run.window_source(plain["archive"])
        starts = {w.t_start for w, _ in prepared.matched[spare:]}
        change = _halves(0)

        def window(t: datetime, seconds: int) -> Window:
            built = plain_source(t, seconds)
            return change(built) if t in starts and seconds == HEADLINE_T else built

        return run.read_arm(prepared, config, window)

    def test_d2_with_one_valued_event_window_is_recorded_not_run(
        self, plain: dict[str, Any]
    ) -> None:
        """One event window keeps a D²: D² is not run, its numbers absent and its reason given, the
        confirmatory tests read as before, and the composer's ledger lists D² not run with the
        record's reason. Oracle for "as before": the same windows' joint headline, which D² does
        not enter. Mirror: two valued windows a side, and D² runs."""
        arm = self._halved(plain, 1)
        moment = arm.central.second_moment
        assert moment.result is None and moment.event_mean is None and moment.not_run
        assert moment.event_windows_left_out == len(plain["prepared"].matched) - 1
        with pytest.raises(ValueError):
            moment.ran()
        mirror = self._halved(plain, 2)
        assert mirror.central.second_moment.result is not None
        assert mirror.central.second_moment.not_run is None
        assert mirror.central.second_moment.ran() is mirror.central.second_moment.result
        record = run.phase5_record(run.Phase5Run(primary=arm), plain["prepared"])
        block = record["primary"]["central"]["second_moment"]
        assert block["p"] is None and block["statistic"] is None and block["event_mean"] is None
        assert block["not_run"] == moment.not_run
        values = Phase5LedgerValues.from_result(arm.central)
        assert values.d2_not_run == moment.not_run and values.d2_p is None
        assert Phase5LedgerValues.from_result(mirror.central).d2_not_run is None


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


# ------------------------------------------------------------------------ §8's error-list arm


def _listed(archive: Path, out: Path, start: datetime, seconds: int) -> Path:
    """The archive cleaned as GCP's error list cleans what it lists: eggs 1 to 3 nulled and flagged
    rotten over ``seconds`` from ``start``, as ``test_phase5_run``'s ``error_list_archive`` cleans a
    day (the cleaner's own form: trial null, ``rotten`` true)."""
    import shutil
    from datetime import timedelta

    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq

    out.mkdir()
    shutil.copy(archive / "2010.metadata.json", out / "2010.metadata.json")
    source = archive / "2010.parquet"
    frame = pd.read_parquet(source)
    stamp = frame["timestamp"]
    hit = (stamp >= start) & (stamp < start + timedelta(seconds=seconds))
    hit &= frame["egg_id"].isin([1, 2, 3])
    assert hit.any()
    frame.loc[hit, "trial_sum"] = np.nan
    frame.loc[hit, "rotten"] = True
    table = pa.Table.from_pandas(frame, schema=pq.read_schema(source), preserve_index=False)
    pq.write_table(table, out / "2010.parquet")
    return out


def _read_back(r: run.Phase5Run, setup: dict[str, Any], path: Path) -> dict[str, Any]:
    """The run's record as the driver writes it and the composer reads it back."""
    import json

    body = run.phase5_record(r, setup["prepared"])
    run.write_phase5_record(body, path, config=setup["config"])
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


class _ReadError(Exception):
    """A window was read."""


def _unread(_start: datetime, _seconds: int) -> Window:
    raise _ReadError


class TestTheErrorListArm:
    """§8's error-list arm reads the archive GCP's list cleaned. An egg the list nulls throughout a
    window or tile is not active there (:func:`gcpsig.paths.window.build_window`), so the arm's
    removal takes it off the window instead of leaving it with zero variance. A window or tile it
    leaves with one egg refuses the arm (§8, amendment 2026-12-06, sixth entry), and the refusal
    names the eggs the removal took, so the main-set composer reads it (round 14's I1: the
    refusal named none, and the composer refused the record, and with it every §7.4 outcome).
    """

    def test_a_window_the_list_leaves_one_egg_refuses_the_arm_and_the_composer_reads_it(
        self, plain: dict[str, Any], tmp_path: Path
    ) -> None:
        """Through :func:`run.run_phase5_on_archive`, :func:`run.phase5_record` and its writer,
        to the composer's audit of the arms (``phase5_arms_failures``) and of the whole record
        (``phase5_record_failures``). Oracle for the eggs: the cleaning nulls eggs 1 to 3 over the
        first event's window, read by ``build_window`` on each archive. Mirror: the same refusal
        naming no egg removed is the one window already short before any removal, which the
        composer still refuses, one failure more through its whole audit."""
        import copy

        from gcpsig.paths.window import build_window
        from gcpsig.supervised import main_set_outcome as mso

        prepared, config, archive, first = (
            plain["prepared"],
            plain["config"],
            plain["archive"],
            plain["first"],
        )
        listed = _listed(archive, tmp_path / "listed", first.t_start, HEADLINE_T)
        assert build_window(archive, first.t_start, HEADLINE_T).egg_ids == (1, 2, 3, 4)
        assert build_window(listed, first.t_start, HEADLINE_T).egg_ids == (4,)
        r = run.run_phase5_on_archive(prepared, config, archive, error_list_dir=listed)
        assert set(r.arms) == {OOB} and set(r.refusals) == {"error_list"}
        refusal = r.refusals["error_list"]
        assert refusal["unit"] == "window" and refusal["start"] == first.t_start.isoformat()
        assert refusal["what"] == f"event {first.event_id}'s window"
        assert (refusal["eggs"], refusal["left_out"], refusal["removed"]) == ([4], [], [1, 2, 3])
        doc = _read_back(r, plain, tmp_path / "phase5_record.json")
        assert doc["refused"] == {"error_list": refusal}
        assert mso.phase5_arms_failures(doc) == []
        neither = copy.deepcopy(doc)
        neither["refused"]["error_list"]["removed"] = []
        assert len(mso.phase5_arms_failures(neither)) == 1
        whole = mso.phase5_record_failures(doc, config=config)
        assert len(mso.phase5_record_failures(neither, config=config)) == len(whole) + 1

    def test_a_tile_the_list_leaves_one_egg_refuses_the_arm_and_the_composer_reads_it(
        self, plain: dict[str, Any], tmp_path: Path
    ) -> None:
        """The same at a tile that is no central window: the central reading runs, and the
        period reading meets the tile. Oracle: the cleaning nulls eggs 1 to 3 over that tile."""
        from gcpsig.paths.window import build_window
        from gcpsig.supervised import main_set_outcome as mso

        prepared, config, archive = plain["prepared"], plain["config"], plain["archive"]
        central = central_windows(None, prepared.matched, window_of=run.window_source(archive))
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        tile = next(t for t in _tile_starts(prepared) if t not in taken)
        listed = _listed(archive, tmp_path / "listed", tile, TILE_SECONDS)
        assert build_window(archive, tile, TILE_SECONDS).egg_ids == (1, 2, 3, 4)
        assert build_window(listed, tile, TILE_SECONDS).egg_ids == (4,)
        r = run.run_phase5_on_archive(prepared, config, archive, error_list_dir=listed)
        assert set(r.arms) == {OOB} and set(r.refusals) == {"error_list"}
        refusal = r.refusals["error_list"]
        assert refusal["unit"] == "tile" and refusal["start"] == tile.isoformat()
        assert refusal["what"] == "the tile"
        assert (refusal["eggs"], refusal["left_out"], refusal["removed"]) == ([4], [], [1, 2, 3])
        doc = _read_back(r, plain, tmp_path / "phase5_record.json")
        assert mso.phase5_arms_failures(doc) == []

    def test_an_arm_read_without_the_primary_s_windows_is_refused_before_any_read(
        self, plain: dict[str, Any]
    ) -> None:
        """An arm's refusal names the eggs its removal took, read against the primary analysis's
        windows, so an arm read without them is refused before any window is read. Mirrors: the
        primary, and the arm given them, each read a window."""
        prepared, config = plain["prepared"], plain["config"]
        with pytest.raises(ValueError):
            run.read_arm(prepared, config, _unread, arm="error_list")
        with pytest.raises(_ReadError):
            run.read_arm(prepared, config, _unread)
        with pytest.raises(_ReadError):
            run.read_arm(prepared, config, _unread, arm="error_list", primary_window_of=_unread)

    def test_a_refusal_pickles_as_itself(self) -> None:
        """A refusal raised in a worker reaches the run as itself, the eggs its removal took with
        it. Oracle: the fields it was built with."""
        import pickle

        refusal = run.Phase5ArmRefusedError(
            "error_list", "tile", "2010-01-25T01:00:00+00:00", "the tile", (4,), (3,), (1, 2)
        )
        again = pickle.loads(pickle.dumps(refusal))
        assert type(again) is run.Phase5ArmRefusedError
        assert again.record() == refusal.record()
        assert (again.eggs, again.left_out, again.removed) == ((4,), (3,), (1, 2))


# ------------------------------------------ §8's arms at a window already short: item 27 (a)


@pytest.fixture(scope="module")
def already_short(
    plain: dict[str, Any], tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Any]:
    """The plain archive cleaned over the first event's window as GCP's list cleans (eggs 1 to 3
    nulled), planned, admitted and matched on its own index (:func:`run.prepare_phase5`), read as
    the primary analysis's archive and given as the error-list arm's too, through
    :func:`run.run_phase5_on_archive`, and its record written and read back. The primary reading's
    window there keeps egg 4 alone, so it is short before either arm removes anything: the
    out-of-bound arm finds no trial out of bound, and the error-list arm reads the same archive."""
    first = plain["first"]
    listed = _listed(
        plain["archive"], tmp_path_factory.mktemp("already") / "listed", first.t_start, HEADLINE_T
    )
    setup = _setup(listed)
    r = run.run_phase5_on_archive(setup["prepared"], setup["config"], listed, error_list_dir=listed)
    doc = _read_back(r, setup, tmp_path_factory.mktemp("already_record") / "phase5_record.json")
    return {**setup, "listed": listed, "run": r, "doc": doc}


class TestAnArmAtAWindowAlreadyShort:
    """§8 refuses an arm's Phase-5 run at a window or tile "the removal leaves" with fewer than two
    eggs. The owner's decision of 2026-12-08 (item 27 (a), amendment 2026-12-08, eighteenth entry;
    review round 14's K4) reads it so: only one the arm's own removal made short refuses the arm,
    and one already short in the primary reading is left out of the arm's contrast, as the primary
    leaves it out. Before it, the out-of-bound arm, which removed nothing, was refused at such a
    window. The arms decide nothing, and the primary reading is the one it was.
    """

    def test_each_arm_leaves_it_out_as_the_primary_does_and_reads_as_the_primary_reads(
        self, plain: dict[str, Any], already_short: dict[str, Any]
    ) -> None:
        """Through :func:`run.run_phase5_on_archive`: neither arm is refused, and each leaves out
        what the primary left out: event 1's window, its baselines and its block. Oracles for the
        windows: ``build_window`` on each archive, and the match, which prefers event 1's active
        set, egg 4 alone, so draws baselines with egg 4 alone, each short too; event 1's tile is
        its window. Oracle for the reading: an arm differs from the headline only by what it
        removes, and here neither removes anything, so each reads the primary's p, statistic,
        carrying reading, zone and period reading exactly."""
        from gcpsig.paths.window import build_window

        first, listed, r = plain["first"], already_short["listed"], already_short["run"]
        assert build_window(plain["archive"], first.t_start, HEADLINE_T).egg_ids == (1, 2, 3, 4)
        assert build_window(listed, first.t_start, HEADLINE_T).egg_ids == (4,)
        match = next(
            m for w, m in already_short["prepared"].matched if w.event_id == first.event_id
        )
        assert match.exact_active_set and len(match.baselines) >= 2
        assert all(build_window(listed, b, HEADLINE_T).egg_ids == (4,) for b in match.baselines)
        assert r.refusals == {} and set(r.arms) == {OOB, "error_list"}
        primary = r.primary
        assert primary.events_left_out == (first.event_id,)
        assert primary.baseline_windows_left_out == len(match.baselines)
        assert primary.period_blocks_left_out == (first.event_id,)
        for arm in r.arms.values():
            assert arm.events_left_out == primary.events_left_out
            assert arm.baseline_windows_left_out == primary.baseline_windows_left_out
            assert arm.events_without_baseline == primary.events_without_baseline == ()
            assert arm.period_blocks_left_out == primary.period_blocks_left_out
            assert arm.period_tiles_left_out == primary.period_tiles_left_out == 1
            got, want = arm.central.joint_headline, primary.central.joint_headline
            assert (got.observed, got.p_value) == (want.observed, want.p_value)
            assert arm.carrying == primary.carrying and arm.zone == primary.zone
            assert arm.period == primary.period

    def test_the_record_lists_no_refusal_and_the_composer_reads_it(
        self, plain: dict[str, Any], already_short: dict[str, Any]
    ) -> None:
        """The record, as the driver writes it and the composer reads it back: no arm refused,
        each arm's windows left out the primary's, and the composer's audits of the arms and of
        their windows left out pass. Mirror: an arm leaving out a baseline window the primary
        read is one failure more through the composer's whole audit."""
        import copy

        from gcpsig.supervised import main_set_outcome as mso

        doc, first = already_short["doc"], plain["first"]
        assert doc["refused"] == {} and set(doc["arms"]) == {OOB, "error_list"}
        left = doc["primary"]["central"]["windows_left_out"]
        tiles = doc["primary"]["period_tiles_left_out"]
        assert left["event"] == [first.event_id] and left["baseline"] >= 2
        assert tiles == {"tiles": 1, "positions": 1, "blocks": [first.event_id]}
        for name in (OOB, "error_list"):
            assert doc["arms"][name]["central"]["windows_left_out"] == left
            assert doc["arms"][name]["period_tiles_left_out"] == tiles
        assert mso.phase5_arms_failures(doc) == []
        assert mso.windows_left_out_failures(doc) == []
        more = copy.deepcopy(doc)
        more["arms"][OOB]["central"]["windows_left_out"]["baseline"] += 1
        config = already_short["config"]
        whole = mso.phase5_record_failures(doc, config=config)
        assert len(mso.phase5_record_failures(more, config=config)) == len(whole) + 1

    def test_the_same_window_made_short_by_the_arm_s_removal_refuses_it(
        self, plain: dict[str, Any], already_short: dict[str, Any]
    ) -> None:
        """The mirror of the two above, on the same arm windows: read beside the plain archive's,
        where the window has four eggs, the error-list arm's removal made it short, and the arm
        is refused there, naming the eggs its removal took."""
        first, listed = plain["first"], already_short["listed"]
        with pytest.raises(run.Phase5ArmRefusedError) as refused:
            run.read_arm(
                plain["prepared"],
                plain["config"],
                run.window_source(listed, "error_list"),
                arm="error_list",
                primary_window_of=run.window_source(plain["archive"]),
            )
        record = refused.value.record()
        assert (record["unit"], record["start"]) == ("window", first.t_start.isoformat())
        assert (record["eggs"], record["left_out"], record["removed"]) == ([4], [], [1, 2, 3])

    def test_a_tile_already_short_is_left_out_by_the_arm_as_the_primary_leaves_it(
        self, plain: dict[str, Any], tmp_path: Path
    ) -> None:
        """A tile that is no central window, cleaned as GCP's list cleans (eggs 1 to 3 nulled):
        the primary leaves it out, its position and block with it, and the out-of-bound arm,
        which removes nothing there, leaves out the same and reads the primary's period reading
        exactly. Mirror: the same arm windows read beside the plain archive's, where the tile has
        four eggs, refuse the arm at the tile."""
        prepared, config, archive = plain["prepared"], plain["config"], plain["archive"]
        central = central_windows(None, prepared.matched, window_of=run.window_source(archive))
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        tile = next(t for t in _tile_starts(prepared) if t not in taken)
        listed = _listed(archive, tmp_path / "listed", tile, TILE_SECONDS)
        primary = run.read_arm(prepared, config, run.window_source(listed))
        assert (primary.period_tiles_left_out, primary.period_positions_left_out) == (1, 1)
        assert len(primary.period_blocks_left_out) == 1
        arm = run.read_arm(
            prepared,
            config,
            run.window_source(listed, OOB),
            arm=OOB,
            primary_window_of=run.window_source(listed),
        )
        assert (arm.period_tiles_left_out, arm.period_positions_left_out) == (1, 1)
        assert arm.period_blocks_left_out == primary.period_blocks_left_out
        assert arm.period == primary.period and arm.zone == primary.zone
        with pytest.raises(run.Phase5ArmRefusedError) as refused:
            run.read_arm(
                prepared,
                config,
                run.window_source(listed, OOB),
                arm=OOB,
                primary_window_of=run.window_source(archive),
            )
        assert (refused.value.unit, refused.value.start) == ("tile", tile.isoformat())


def _left_out_of(block: dict[str, Any], events: int) -> None:
    """``block``'s central reading less ``events`` event windows read, taken out by their own
    window or for want of a baseline: its per-window counts one shorter for each, as the driver
    writes a reading that read fewer windows."""
    central = block["central"]
    for _ in range(events):
        central["n_events"] -= 1
        central["eggs_left_out"]["event"].pop()
        central["second_moment"]["event_pairs_left_out"].pop()


def _events_out(
    block: dict[str, Any], *, own: list[int], without: list[int], baseline: int
) -> None:
    """``block``'s windows left out: events by their own window (``own``), events for want of a
    baseline (``without``) and the baseline windows; its reading reads the fewer events."""
    left = block["central"]["windows_left_out"]
    added = len(own) - len(left["event"]) + len(without) - len(left["events_without_baseline"])
    left.update(event=own, events_without_baseline=without, baseline=baseline)
    _left_out_of(block, added)


def _tiles(block: dict[str, Any], tiles: int, positions: int, blocks: list[int]) -> None:
    """``block``'s period tiles left out, its blocks read fewer by each block added to them."""
    before = len(block["period_tiles_left_out"]["blocks"])
    block["period_tiles_left_out"] = {"tiles": tiles, "positions": positions, "blocks": blocks}
    block["period"]["n_blocks"] -= len(blocks) - before


def _ids(d: dict[str, Any]) -> tuple[int, int, int, int, int]:
    """What :func:`already_short`'s primary and arms left out, and two more to leave out: the
    event left out by its window, its baseline windows left out, the block left out, another
    event, and another block."""
    left = d["primary"]["central"]["windows_left_out"]
    first, n_baselines = int(left["event"][0]), int(left["baseline"])
    block = int(d["primary"]["period_tiles_left_out"]["blocks"][0])
    other = next(int(e) for e in reversed(d["events"]) if e != first)
    other_block = next(int(e) for e in reversed(d["period_events"]) if e != block)
    return first, n_baselines, block, other, other_block


def _arm_window_more(d: dict[str, Any]) -> None:
    e0, nb, _, e, _ = _ids(d)
    _events_out(d["arms"][OOB], own=[e0, e], without=[], baseline=nb)


def _arm_window_where_the_primary_lacked_baselines(d: dict[str, Any]) -> None:
    # Within the events the primary took out by one cause or the other, so only the arm's events
    # taken out by their own window are not among the primary's.
    e0, nb, _, e, _ = _ids(d)
    _events_out(d["primary"], own=[e0], without=[e], baseline=nb + 2)
    _events_out(d["arms"][OOB], own=[e0, e], without=[], baseline=nb + 2)


def _arm_without_baseline_more(d: dict[str, Any]) -> None:
    e0, nb, _, e, _ = _ids(d)
    _events_out(d["primary"], own=[e0], without=[], baseline=nb + 2)
    _events_out(d["arms"][OOB], own=[e0], without=[e], baseline=nb + 2)


def _arm_baseline_more(d: dict[str, Any]) -> None:
    e0, nb, _, _, _ = _ids(d)
    _events_out(d["arms"][OOB], own=[e0], without=[], baseline=nb + 1)


def _arm_tile_more(d: dict[str, Any]) -> None:
    _, _, b0, _, _ = _ids(d)
    _tiles(d["primary"], 2, 1, [b0])
    _tiles(d["arms"][OOB], 3, 1, [b0])


def _arm_position_more(d: dict[str, Any]) -> None:
    _, _, b0, _, _ = _ids(d)
    _tiles(d["primary"], 2, 1, [b0])
    _tiles(d["arms"][OOB], 2, 2, [b0])


def _arm_block_more(d: dict[str, Any]) -> None:
    _, _, b0, _, b = _ids(d)
    _tiles(d["primary"], 2, 2, [b0])
    _tiles(d["arms"][OOB], 2, 2, [b0, b])


#: Each a record whose out-of-bound arm left out one kind of window or tile the primary did not,
#: every other kind within the primary's: each, one condition of the composer's audit
#: (:func:`gcpsig.supervised.main_set_outcome.windows_left_out_failures`), on the record
#: :func:`already_short` wrote, where the primary and both arms left out event 1's window, its
#: baselines and its block (:func:`_ids`).
_AN_ARM_LEAVING_OUT_MORE: dict[str, Callable[[dict[str, Any]], None]] = {
    "by_its_window_an_event_the_primary_read": _arm_window_more,
    "by_its_window_an_event_the_primary_left_for_want_of_a_baseline": (
        _arm_window_where_the_primary_lacked_baselines
    ),
    "for_want_of_a_baseline_an_event_the_primary_read": _arm_without_baseline_more,
    "a_baseline_window_the_primary_read": _arm_baseline_more,
    "a_tile_the_primary_read": _arm_tile_more,
    "a_position_the_primary_kept": _arm_position_more,
    "a_block_the_primary_read": _arm_block_more,
}


def _as_written(_d: dict[str, Any]) -> None:
    """The record as the driver wrote it: each arm left out the primary's windows and tile."""


def _both_events(d: dict[str, Any]) -> None:
    e0, nb, _, e, _ = _ids(d)
    for block in (d["primary"], d["arms"][OOB]):
        _events_out(block, own=[e0], without=[e], baseline=nb + 2)


def _arm_fewer(d: dict[str, Any]) -> None:
    e0, nb, _, e, _ = _ids(d)
    _events_out(d["primary"], own=[e0], without=[e], baseline=nb + 2)
    _events_out(d["arms"][OOB], own=[e0], without=[], baseline=nb + 1)


def _both_tiles(d: dict[str, Any]) -> None:
    _, _, b0, _, b = _ids(d)
    for block in (d["primary"], d["arms"][OOB]):
        _tiles(block, 2, 2, [b0, b])


#: The mirrors: the arm leaving out what the primary left out, or less, of each kind above.
_AN_ARM_LEAVING_OUT_THE_PRIMARY_S: dict[str, Callable[[dict[str, Any]], None]] = {
    "as_the_driver_wrote_it": _as_written,
    "events_by_their_window_and_for_want_of_a_baseline": _both_events,
    "fewer_events_and_baselines_than_the_primary": _arm_fewer,
    "the_primary_s_tiles_positions_and_block": _both_tiles,
}


class TestTheComposerReadsAnArmByThePrimary:
    """The composer's audit of what §8's arms left out, through its whole audit of the record
    (:func:`gcpsig.supervised.main_set_outcome.phase5_record_failures`), on the record
    :func:`already_short` wrote: an arm leaves out only what the primary left out (the owner's
    decision of 2026-12-08, item 27 (a)). Each case is the record with one kind more left out by
    an arm than by the primary, which is one failure more; each mirror, the arm leaving out the
    primary's, is none."""

    @pytest.mark.parametrize("name", sorted(_AN_ARM_LEAVING_OUT_MORE))
    def test_an_arm_leaving_out_more_than_the_primary_is_refused(
        self, plain: dict[str, Any], already_short: dict[str, Any], name: str
    ) -> None:
        import copy

        from gcpsig.supervised import main_set_outcome as mso

        doc, config = already_short["doc"], already_short["config"]
        whole = mso.phase5_record_failures(doc, config=config)
        changed = copy.deepcopy(doc)
        _AN_ARM_LEAVING_OUT_MORE[name](changed)
        assert len(mso.windows_left_out_failures(changed)) == 1
        assert len(mso.phase5_record_failures(changed, config=config)) == len(whole) + 1

    @pytest.mark.parametrize("name", sorted(_AN_ARM_LEAVING_OUT_THE_PRIMARY_S))
    def test_an_arm_leaving_out_the_primary_s_is_read(
        self, plain: dict[str, Any], already_short: dict[str, Any], name: str
    ) -> None:
        import copy

        from gcpsig.supervised import main_set_outcome as mso

        doc, config = already_short["doc"], already_short["config"]
        whole = mso.phase5_record_failures(doc, config=config)
        changed = copy.deepcopy(doc)
        _AN_ARM_LEAVING_OUT_THE_PRIMARY_S[name](changed)
        assert mso.windows_left_out_failures(changed) == []
        assert len(mso.phase5_record_failures(changed, config=config)) == len(whole)

    @pytest.mark.parametrize("unreadable", ["primary", OOB])
    def test_a_block_that_cannot_be_read_is_its_one_failure(
        self, already_short: dict[str, Any], unreadable: str
    ) -> None:
        """The record as :func:`already_short` wrote it, one block's windows left out made
        unreadable: that is the one failure the composer's audit of them returns, and it raises
        nothing. With the primary's unreadable no arm is compared with it; with an arm's, the
        other arm is compared and passes."""
        import copy

        from gcpsig.supervised import main_set_outcome as mso

        broken = copy.deepcopy(already_short["doc"])
        block = broken["primary"] if unreadable == "primary" else broken["arms"][unreadable]
        del block["central"]["windows_left_out"]["baseline"]
        assert len(mso.windows_left_out_failures(broken)) == 1

    # ------------------------------------- the number left out, over what is kept: item 28 (a)


def _altered_at(source: run.WindowSource, changes: dict[datetime, Change]) -> run.WindowSource:
    """The source, with every window starting at one of ``changes``' starts changed by its own."""

    def window(t: datetime, seconds: int) -> Window:
        built = source(t, seconds)
        return changes[t](built) if t in changes else built

    return window


class TestTheNumberLeftOutCountsWhatIsKept:
    """§6.7: an egg whose series in a window has zero variance is left out of its matrices, "and
    the number left out is reported". The owner's decision of 2026-12-08 (item 28 (a), amendment
    2026-12-08, nineteenth entry; review round 14's I2): it is counted over the windows and tiles
    the reading keeps in its contrast, as the central reading counted. The period reading had
    counted every tile it read, those it left out and those at a position one took out included, so
    on identical inputs the record read 0 eggs left out on the central reading and 6 on the period
    reading. Neither count enters a p or a zone.

    The world: the plain archive, where every egg varies, each block one position of six tiles,
    and the event's tile the event's own window."""

    def _changes(self, plain: dict[str, Any], *, flat_beside_short: bool) -> dict[str, Any]:
        """Event 1's window, its block's event tile, flat in all four eggs; in a second block one
        shadow tile left with one egg and, where ``flat_beside_short``, another of its shadows at
        the same position with one egg flat; and in a third block one shadow tile with one egg
        flat, which is kept."""
        prepared, archive, first = plain["prepared"], plain["archive"], plain["first"]
        central = central_windows(None, prepared.matched, window_of=run.window_source(archive))
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        blocks = prepared.period
        schedules = [
            block_tile_starts(starts, weeks, keep)
            for starts, weeks, keep in zip(
                blocks.tile_starts, blocks.weeks, blocks.kept, strict=True
            )
        ]
        b1 = next(b for b, s in enumerate(schedules) if s[0][0] == first.t_start)
        free = [
            b
            for b, s in enumerate(schedules)
            if b != b1 and sum(t[0] not in taken for t in s[1:]) >= 2
        ]
        b2, b3 = free[0], free[1]
        shadows2 = [t[0] for t in schedules[b2][1:] if t[0] not in taken]
        shadow3 = next(t[0] for t in schedules[b3][1:] if t[0] not in taken)
        changes: dict[datetime, Change] = {
            first.t_start: _one_second_at(100.0, 0, 1, 2, 3),
            shadows2[0]: _unmeasure(1, 2, 3),
            shadow3: _one_second_at(100.0, 3),
        }
        if flat_beside_short:
            changes[shadows2[1]] = _one_second_at(100.0, 3)
        return {
            "changes": changes,
            "blocks": (blocks.event_ids[b1], blocks.event_ids[b2]),
        }

    def test_the_two_readings_count_over_what_they_keep(self, plain: dict[str, Any]) -> None:
        """Through :func:`run.read_arm`, :func:`run.phase5_record` and the composer's report of the
        eggs left out. Oracle, by construction: event 1's window and its block's event tile, one
        window, flat in every egg, are left out by both readings, so neither counts its eggs; the
        second block's short tile takes its one position out, its flat-egg shadow with it, so
        neither is counted; the third block's flat egg is the one egg left out of a tile kept.
        Mirror: that kept tile's egg is counted, one egg on one tile."""
        import json

        from gcpsig.supervised import main_set_outcome as mso

        prepared, config, first = plain["prepared"], plain["config"], plain["first"]
        case = self._changes(plain, flat_beside_short=True)
        source = _altered_at(run.window_source(plain["archive"]), case["changes"])
        arm = run.read_arm(prepared, config, source)
        assert arm.events_left_out == (first.event_id,)
        assert arm.period_blocks_left_out == case["blocks"]
        assert (arm.period_tiles_left_out, arm.period_positions_left_out) == (2, 2)
        assert set(arm.central.event_eggs_left_out) == {0}
        assert (arm.period_tiles_with_eggs_left_out, arm.period_eggs_left_out) == (1, 1)
        doc = json.loads(json.dumps(run.phase5_record(run.Phase5Run(primary=arm), prepared)))
        assert doc["primary"]["period_eggs_left_out"] == {"tiles": 1, "eggs": 1}
        report = mso.eggs_left_out_report(mso._eggs_left_out(doc["primary"]))
        assert (report["event_total"], report["period_total"]) == (0, 1)
        assert report["period_tiles_with_any"] == 1

    def test_a_tile_not_kept_moves_neither_the_count_nor_the_reading(
        self, plain: dict[str, Any]
    ) -> None:
        """The same windows with and without one egg flat on a shadow tile at the position the
        second block's short tile took out: that tile enters no contrast, so the two runs read the
        same central and period readings, carrying reading and zone, and count the same eggs left
        out. Oracle: the tile is not in the contrast (its position is taken out), so nothing read
        can differ."""
        prepared, config = plain["prepared"], plain["config"]
        archive = run.window_source(plain["archive"])
        flat, plain_beside = (
            run.read_arm(
                prepared,
                config,
                _altered_at(archive, self._changes(plain, flat_beside_short=f)["changes"]),
            )
            for f in (True, False)
        )
        assert flat.period == plain_beside.period
        assert flat.carrying == plain_beside.carrying and flat.zone == plain_beside.zone
        got, want = flat.central.joint_headline, plain_beside.central.joint_headline
        assert (got.observed, got.p_value) == (want.observed, want.p_value)
        assert flat.period_eggs_left_out == plain_beside.period_eggs_left_out == 1
        assert flat.period_tiles_with_eggs_left_out == plain_beside.period_tiles_with_eggs_left_out


class TestTheRuleItself:
    """What a reading does with a short window is a rule, fixed or read window by window
    (:func:`gcpsig.network.phase5.short_rule`, shared by the central and period readings)."""

    def test_a_rule_of_neither_kind_is_refused_before_any_tile_is_read(
        self, plain: dict[str, Any]
    ) -> None:
        """Through :func:`gcpsig.network.inputs.period_tiles`, on a source that raises if read: a
        rule neither fixed nor read window by window is refused first. Mirrors: each fixed rule,
        and one read window by window, reaches the source."""
        from gcpsig.network.inputs import period_tiles

        blocks = plain["prepared"].period
        with pytest.raises(ValueError):
            period_tiles(None, blocks, window_of=_unread, short_tiles="skip")  # type: ignore[arg-type]
        for rule in ("leave_out", "refuse", lambda _w: "refuse"):
            with pytest.raises(_ReadError):
                period_tiles(None, blocks, window_of=_unread, short_tiles=rule)
