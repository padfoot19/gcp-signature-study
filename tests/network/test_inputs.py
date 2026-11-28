"""Tests for ``gcpsig.network.inputs`` — Phase 5's inputs read from a cleaned archive.

The archive is a pseudo-archive of four eggs, three reporting from 01:00 to 02:00 each day and
the fourth all day, since a second with no egg is not written. Oracles:
``build_window`` at each start the test names by hand, the period rule's schedule written out
(a tile every 900 s from the event's first, each shadow whole weeks from it), and
``tile_triple`` on those windows.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.inputs import central_windows, period_triples
from gcpsig.network.period import tile_triple
from gcpsig.paths.window import build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import contrast_features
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
