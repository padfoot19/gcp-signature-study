"""Tests for ``gcpsig.network.inputs`` — Phase 5's inputs read from a cleaned archive.

The archive is a pseudo-archive of four eggs, three reporting from 01:00 to 02:00 each day and
the fourth all day, since a second with no egg is not written. Oracles:
``build_window`` at each start the test names by hand, the period rule's schedule written out
(a tile every 900 s from the event's first, each shadow whole weeks from it), and
``tile_triple`` on those windows. The tile iteration shared with §7.8-A1's period half is held to
``period_triples`` as it stood before the refactor, kept verbatim in this file, byte for byte.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.inputs import (
    _source,
    block_tile_starts,
    block_triples,
    central_windows,
    period_tiles,
    period_triples,
)
from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import NULL_DRAWS, NullTable, Phase5WindowLeftShortError
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import WindowSource, contrast_features
from gcpsig.supervised.phase3.period import PeriodBlocks, prepare_period_blocks

FIRST, LAST = date(2010, 1, 4), date(2010, 2, 14)
REASON = "unit test of Phase 5's archive inputs"
DRAWS = 20


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("processed")
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:7_200] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        FIRST, LAST, BinomialNullGenerator(), seed=5
    )
    return out


def _at(day: date, minutes: int) -> datetime:
    return datetime(day.year, day.month, day.day, 1, tzinfo=UTC) + timedelta(minutes=minutes)


def _record(i: int, window: tuple[datetime, datetime]) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=(window,),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def _planned(event_id: int, start: datetime) -> PlannedWindow:
    return PlannedWindow(
        event_id=event_id,
        duration_seconds=900,
        t_start=start,
        sample_set="tuning",
        sub_duration=False,
        include_rejected=False,
    )


def _match(start: datetime, baselines: list[datetime], exact: bool | None) -> MatchedWindow:
    return MatchedWindow(
        window_start=start,
        duration_seconds=900,
        tau=3,
        baselines=tuple(baselines),
        pool_size=len(baselines),
        pool_size_without_coverage=len(baselines),
        pool_size_without_share=len(baselines),
        exact_active_set=exact,
        exact_pool_size=None if exact is None else len(baselines) * int(exact),
    )


class TestCentralWindows:
    def _contrast(self, second_exact: bool) -> list[tuple[PlannedWindow, MatchedWindow]]:
        e1, e2 = _at(date(2010, 1, 6), 0), _at(date(2010, 1, 13), 15)
        b1 = [_at(date(2010, 1, 20), 0), _at(date(2010, 1, 27), 5)]
        b2 = [_at(date(2010, 2, 3), 15)]
        return [
            (_planned(7, e1), _match(e1, b1, True)),
            (_planned(9, e2), _match(e2, b2, second_exact)),
        ]

    def test_each_window_is_build_windows_and_each_baseline_names_its_event(
        self, archive: Path
    ) -> None:
        contrast = self._contrast(second_exact=True)
        got = central_windows(archive, contrast)
        expected_events = [build_window(archive, p.t_start, 900) for p, _ in contrast]
        expected_baselines = [
            build_window(archive, b, 900) for _, m in contrast for b in m.baselines
        ]
        assert got.events == tuple(expected_events)
        assert got.baselines == tuple(expected_baselines)
        for w, e in zip(got.events, expected_events, strict=True):
            np.testing.assert_array_equal(w.trial_sums, e.trial_sums)
        assert got.baseline_events == (0, 0, 1) and got.event_ids == (7, 9)
        assert got.fell_back == () and got.shortfall_reason() is None

    def test_an_event_that_fell_back_is_named_and_declares_the_flag(self, archive: Path) -> None:
        got = central_windows(archive, self._contrast(second_exact=False))
        assert got.fell_back == (9,) and got.shortfall_reason() is not None

    def test_baselines_drawn_without_phase_5s_preference_are_refused(self, archive: Path) -> None:
        start = _at(date(2010, 1, 6), 0)
        with pytest.raises(ValueError):
            central_windows(archive, [(_planned(7, start), _match(start, [start], None))])

    def test_an_event_with_no_baseline_is_refused(self, archive: Path) -> None:
        start = _at(date(2010, 1, 6), 0)
        with pytest.raises(ValueError):
            central_windows(archive, [(_planned(7, start), _match(start, [], True))])


class TestPeriodTriples:
    def _blocks(self) -> PeriodBlocks:
        first = _at(date(2010, 1, 6), 0)
        starts = tuple(first + timedelta(seconds=900 * i) for i in range(3))
        return PeriodBlocks(
            event_ids=(7,),
            weeks=((1, 2, 3, 4, 5),),
            tile_starts=(starts,),
            kept=(np.asarray([True, False, True]),),
            sums=pr.BlockSums(
                sums=np.zeros((1, 6, 1)), squares=np.zeros((1, 6, 1)), n_tiles=np.asarray([2])
            ),
        )

    def test_each_kept_tile_of_each_schedule_is_read_in_the_period_rules_order(
        self, archive: Path
    ) -> None:
        got = period_triples(archive, self._blocks(), null_draws=DRAWS, exploratory_reason=REASON)
        assert len(got) == 1 and got[0].shape == (6, 2, 3)
        first = _at(date(2010, 1, 6), 0)
        for row, week in enumerate((0, 1, 2, 3, 4, 5)):
            for col, i in enumerate((0, 2)):  # the second position is not kept
                start = first + timedelta(weeks=week, seconds=900 * i)
                expected = tile_triple(
                    build_window(archive, start, 900), null_draws=DRAWS, exploratory_reason=REASON
                )
                np.testing.assert_array_equal(got[0][row, col], expected)

    def test_fewer_draws_than_section_6_7s_need_a_reason(self, archive: Path) -> None:
        with pytest.raises(ProtocolViolationError):
            period_triples(archive, self._blocks(), null_draws=DRAWS)


class TestTheWindowSource:
    """Each composition with no processed directory and a window source reading the same archive
    equals the composition reading the directory: the hook is threaded, and nothing else moves."""

    def _source(self, archive: Path) -> Any:
        return lambda start, seconds: build_window(archive, start, seconds)

    def _registry(self) -> EventRegistry:
        start = _at(date(2010, 1, 27), 0)
        window = (start, start + timedelta(seconds=1_799))
        return EventRegistry(events=(_record(7, window),))

    def test_the_period_rule_s_blocks(self, archive: Path) -> None:
        index = build_archive_index(archive, FIRST, LAST)
        kw: dict[str, Any] = {"index": index, "first_day": FIRST, "last_day": LAST, "tau": 3}
        a = prepare_period_blocks(archive, self._registry(), [7], **kw)
        b = prepare_period_blocks(
            None, self._registry(), [7], window_of=self._source(archive), **kw
        )
        assert a.event_ids == b.event_ids == (7,) and a.weeks == b.weeks
        np.testing.assert_array_equal(a.sums.sums, b.sums.sums)
        np.testing.assert_array_equal(a.sums.squares, b.sums.squares)
        with pytest.raises(ValueError):
            prepare_period_blocks(None, self._registry(), [7], **kw)

    def test_test_a_s_central_contrast(self, archive: Path) -> None:
        contrast = TestCentralWindows()._contrast(second_exact=True)
        a = contrast_features(archive, contrast, tau=3)
        b = contrast_features(None, contrast, tau=3, window_of=self._source(archive))
        np.testing.assert_array_equal(a.events, b.events)
        np.testing.assert_array_equal(a.baselines, b.baselines)
        with pytest.raises(ValueError):
            contrast_features(None, contrast, tau=3)

    def test_phase_5_s_inputs(self, archive: Path) -> None:
        contrast = TestCentralWindows()._contrast(second_exact=True)
        a = central_windows(archive, contrast)
        b = central_windows(None, contrast, window_of=self._source(archive))
        assert a.events == b.events and a.baselines == b.baselines
        blocks = TestPeriodTriples()._blocks()
        kw: dict[str, Any] = {"null_draws": DRAWS, "exploratory_reason": REASON}
        for x, y in zip(
            period_triples(archive, blocks, **kw),
            period_triples(None, blocks, window_of=self._source(archive), **kw),
            strict=True,
        ):
            np.testing.assert_array_equal(x, y)
        with pytest.raises(ValueError):
            central_windows(None, contrast)
        with pytest.raises(ValueError):
            period_triples(None, blocks, **kw)


# ------------------------------------------------------------------- the shared tile iteration


def _period_triples_before_2026_12_05(
    processed_dir: Path | str | None,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None = NULL_DRAWS,
    exploratory_reason: str | None = None,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    null_table: NullTable | None = None,
    window_of: WindowSource | None = None,
) -> list[npt.NDArray[np.float64]]:
    """``period_triples`` as it stood at cbe3819, before its tile iteration was shared with
    §7.8-A1's period half: kept verbatim as the oracle that the refactor moved no byte."""
    window = _source(processed_dir, excluded_eggs, window_of)
    out: list[npt.NDArray[np.float64]] = []
    for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        out.append(
            np.stack(
                [
                    np.stack(
                        [
                            tile_triple(
                                window(t, pr.TILE_SECONDS),
                                null_draws=null_draws,
                                exploratory_reason=exploratory_reason,
                                null_table=null_table,
                            )
                            for t, kept in zip(schedule, keep, strict=True)
                            if kept
                        ]
                    )
                    for schedule in schedules
                ]
            )
        )
    return out


def _synthetic_window(start: datetime, seconds: int) -> Window:
    """A window drawn from a seed keyed on its start: three to six binomial eggs, a twentieth of
    the cells null, so each tile's own null reads a different valid mask and egg count."""
    rng = np.random.default_rng([2026_12_05, int(start.timestamp())])
    n_eggs = int(rng.integers(3, 7))
    sums = rng.binomial(200, 0.5, size=(seconds, n_eggs)).astype(np.float32)
    valid = rng.random((seconds, n_eggs)) > 0.05
    sums[~valid] = np.nan
    return Window(start, seconds, tuple(range(1, n_eggs + 1)), sums, valid)


def _seeded_blocks(seed: int) -> PeriodBlocks:
    """Five blocks of one to five tiles, at random starts, weeks and kept positions, with at least
    one tile kept in every block."""
    rng = np.random.default_rng(seed)
    candidates = [k for k in range(-6, 7) if k != 0]
    starts, weeks, kept = [], [], []
    for _ in range(5):
        n = int(rng.integers(1, 6))
        first = datetime(2010, 3, 1, tzinfo=UTC) + timedelta(
            days=int(rng.integers(0, 60)), seconds=900 * int(rng.integers(0, 90))
        )
        starts.append(tuple(first + timedelta(seconds=900 * i) for i in range(n)))
        weeks.append(tuple(int(k) for k in rng.choice(candidates, size=5, replace=False)))
        keep = rng.random(n) < 0.6
        keep[int(rng.integers(n))] = True
        kept.append(keep)
    return PeriodBlocks(
        event_ids=tuple(range(1, 6)),
        weeks=tuple(weeks),
        tile_starts=tuple(starts),
        kept=tuple(kept),
        sums=pr.BlockSums(
            sums=np.zeros((5, 6, 1)), squares=np.zeros((5, 6, 1)), n_tiles=np.ones(5, np.int64)
        ),
    )


class TestTheSharedTileIteration:
    """``period_triples`` reads its tiles through ``block_tile_starts`` and ``block_triples``, which
    §7.8-A1's period half reads through too. Phase 5's output must not move a byte."""

    @pytest.mark.parametrize("seed", [11, 12, 13])
    @pytest.mark.parametrize("draws", [DRAWS, None])
    def test_period_triples_is_byte_identical_to_the_function_before_the_refactor(
        self, seed: int, draws: int | None
    ) -> None:
        """Oracle: the pre-refactor function, verbatim above, on the same seeded blocks and the
        same synthetic window source; ``None`` is the registered triple's path."""
        blocks = _seeded_blocks(seed)
        assert any(not k.all() for k in blocks.kept), "no tile is dropped: the case is untested"
        kw: dict[str, Any] = {"null_draws": draws, "exploratory_reason": REASON}
        got = period_triples(None, blocks, window_of=_synthetic_window, **kw)
        want = _period_triples_before_2026_12_05(None, blocks, window_of=_synthetic_window, **kw)
        assert len(got) == len(want) == 5
        for g, w, keep in zip(got, want, blocks.kept, strict=True):
            assert g.dtype == w.dtype and g.shape == w.shape == (6, int(keep.sum()), 3)
            assert g.tobytes() == w.tobytes()

    def test_a_block_with_every_tile_dropped_is_refused_by_both(self) -> None:
        blocks = _seeded_blocks(11)
        kept = (np.zeros_like(blocks.kept[0]), *blocks.kept[1:])
        empty = PeriodBlocks(blocks.event_ids, blocks.weeks, blocks.tile_starts, kept, blocks.sums)
        kw: dict[str, Any] = {"null_draws": DRAWS, "exploratory_reason": REASON}
        with pytest.raises(ValueError):
            _period_triples_before_2026_12_05(None, empty, window_of=_synthetic_window, **kw)
        with pytest.raises(ValueError):
            period_triples(None, empty, window_of=_synthetic_window, **kw)

    def test_the_tiles_are_the_period_rule_s_schedule_written_out(self) -> None:
        """Oracle: §5.3's schedule by hand: a tile every 900 s from the event's first, each shadow
        the same schedule whole weeks away, in the weeks' order, at the kept positions only."""
        first = datetime(2010, 3, 3, 1, tzinfo=UTC)
        starts = (first, first + timedelta(seconds=900), first + timedelta(seconds=1_800))
        weeks = (1, -1, 2, -3, 6)
        tiles = block_tile_starts(starts, weeks, np.asarray([True, False, True]))
        assert tiles == tuple(
            (first + timedelta(weeks=k), first + timedelta(weeks=k, seconds=1_800))
            for k in (0, 1, -1, 2, -3, 6)
        )
        with pytest.raises(ValueError):
            block_tile_starts(starts, weeks, np.asarray([True, False]))

    def test_each_tile_is_read_by_the_triple_given_one_window_at_a_time(self) -> None:
        """``block_triples`` hands ``triple`` each tile's window at its start and 900 s, in the
        schedules' order, and builds a window only after the one before was read."""
        tiles = block_tile_starts(
            (datetime(2010, 3, 3, 1, tzinfo=UTC),), (1, 2, 3, 4, 5), np.asarray([True])
        )
        built: list[datetime] = []
        read: list[int] = []

        def window_of(start: datetime, seconds: int) -> Window:
            assert seconds == pr.TILE_SECONDS
            assert len(read) == len(built), "a window was built before the last one was read"
            built.append(start)
            return _synthetic_window(start, seconds)

        def triple(window: Window) -> npt.NDArray[np.float64]:
            read.append(len(built))
            return np.full(3, float(len(built)))

        got = block_triples(window_of, tiles, triple)
        assert built == [t for schedule in tiles for t in schedule]
        assert got.shape == (6, 1, 3) and got[:, 0, 0].tolist() == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]


class TestATileLeftShort:
    """§6.7's primary reading (amendment 2026-12-06, eighth entry): a tile left with fewer than two
    Phase-5 eggs leaves the reading, and with it its block position on every schedule, since the
    period rule keeps a position only where every schedule's tile admits; a block keeping no
    position leaves too."""

    @staticmethod
    def _short_at(tile: datetime) -> Any:
        """``_synthetic_window``, the tile at ``tile`` left one egg reporting."""

        def window_of(start: datetime, seconds: int) -> Window:
            window = _synthetic_window(start, seconds)
            if start != tile:
                return window
            sums = np.array(window.trial_sums, copy=True)
            sums[:, 1:] = np.nan
            return Window(start, seconds, window.egg_ids, sums, ~np.isnan(sums))

        return window_of

    def test_a_short_shadow_tile_takes_its_position_out_of_every_schedule_and_no_more(self) -> None:
        """A block of several positions, one shadow tile left one egg: that position leaves all
        six schedules, the block's other positions are read, and no block leaves. Oracle: the
        unaltered reading with that position deleted by hand. Mirror: under ``"refuse"`` the same
        tile raises."""
        blocks = _seeded_blocks(13)
        b = next(i for i, keep in enumerate(blocks.kept) if int(keep.sum()) >= 2)
        tiles = block_tile_starts(blocks.tile_starts[b], blocks.weeks[b], blocks.kept[b])
        position = 1
        kw: dict[str, Any] = {"null_draws": DRAWS, "exploratory_reason": REASON}
        got = period_tiles(None, blocks, window_of=self._short_at(tiles[3][position]), **kw)
        whole = period_triples(None, blocks, window_of=_synthetic_window, **kw)
        assert (got.tiles_left_out, got.positions_left_out, got.blocks_left_out) == (1, 1, ())
        assert got.event_ids == blocks.event_ids
        for i, (g, w) in enumerate(zip(got.triples, whole, strict=True)):
            want = np.delete(w, position, axis=1) if i == b else w
            assert g.shape == want.shape and g.tobytes() == want.tobytes()
        with pytest.raises(Phase5WindowLeftShortError):
            period_tiles(
                None,
                blocks,
                window_of=self._short_at(tiles[3][position]),
                short_tiles="refuse",
                **kw,
            )

    @staticmethod
    def _altered(short: datetime, flat: tuple[datetime, ...]) -> Any:
        """``_synthetic_window``, the tile at ``short`` left one egg reporting and each tile at
        ``flat`` with its first egg's every measured second at the expectation, an egg
        :func:`gcpsig.network.phase5.zero_variance_eggs` leaves out."""

        def window_of(start: datetime, seconds: int) -> Window:
            window = _synthetic_window(start, seconds)
            sums = np.array(window.trial_sums, copy=True)
            if start == short:
                sums[:, 1:] = np.nan
            elif start in flat:
                sums[:, 0] = np.where(window.valid_mask[:, 0], 100.0, np.nan)
            else:
                return window
            return Window(start, seconds, window.egg_ids, sums, ~np.isnan(sums))

        return window_of

    @pytest.mark.parametrize(
        ("beside", "counted"), [(True, (1, 1)), (False, (2, 2))], ids=["beside", "kept"]
    )
    def test_the_eggs_left_out_are_counted_over_the_tiles_kept(
        self, beside: bool, counted: tuple[int, int]
    ) -> None:
        """The owner's decision of 2026-12-08, item 28 (a): §6.7's number left out is counted over
        the tiles the reading keeps. A block of several positions: at one position a shadow tile
        left one egg reporting, which takes that position out of every schedule; a tile at a
        kept position with one egg flat; and a third tile with one egg flat, at the position taken
        out (``beside``) or at the kept one. Oracle: a tile at a position taken out is not in the
        contrast, so it is not counted: one tile and one egg beside, two and two kept. The
        position taken out is the one the short tile names either way (1 tile, 1 position)."""
        blocks = _seeded_blocks(13)
        b = next(i for i, keep in enumerate(blocks.kept) if int(keep.sum()) >= 2)
        tiles = block_tile_starts(blocks.tile_starts[b], blocks.weeks[b], blocks.kept[b])
        out, kept = 1, 0
        short, flat_kept = tiles[3][out], tiles[2][kept]
        flat_third = tiles[1][out] if beside else tiles[1][kept]
        every = [
            t
            for i in range(len(blocks.event_ids))
            for row in block_tile_starts(blocks.tile_starts[i], blocks.weeks[i], blocks.kept[i])
            for t in row
        ]
        assert all(every.count(t) == 1 for t in (short, flat_kept, flat_third))
        kw: dict[str, Any] = {"null_draws": DRAWS, "exploratory_reason": REASON}
        got = period_tiles(
            None, blocks, window_of=self._altered(short, (flat_kept, flat_third)), **kw
        )
        assert (got.tiles_left_out, got.positions_left_out, got.blocks_left_out) == (1, 1, ())
        assert (got.tiles_with_eggs_left_out, got.eggs_left_out) == counted

    def test_a_block_whose_one_position_is_short_leaves_the_reading(self) -> None:
        """A block of one position, its event tile left one egg: the block leaves and is named.
        Oracle: the unaltered reading without that block. Mirror: the other blocks read as
        before."""
        blocks = _seeded_blocks(11)
        b = next(i for i, keep in enumerate(blocks.kept) if int(keep.sum()) == 1)
        tiles = block_tile_starts(blocks.tile_starts[b], blocks.weeks[b], blocks.kept[b])
        kw: dict[str, Any] = {"null_draws": DRAWS, "exploratory_reason": REASON}
        got = period_tiles(None, blocks, window_of=self._short_at(tiles[0][0]), **kw)
        whole = period_triples(None, blocks, window_of=_synthetic_window, **kw)
        assert (got.tiles_left_out, got.positions_left_out) == (1, 1)
        assert got.blocks_left_out == (blocks.event_ids[b],)
        assert got.event_ids == tuple(e for i, e in enumerate(blocks.event_ids) if i != b)
        want = [w for i, w in enumerate(whole) if i != b]
        assert [g.tobytes() for g in got.triples] == [w.tobytes() for w in want]
