"""§7.8-D2's roster epochs: the exact least-disagreement cut, and the calendar it gives.

Oracles:

- **exhaustion:** every cut vector of a small span, scored by :func:`disagreement`, which is written
  from the amendment's definition epoch by epoch and shares no code with the DP's prefix sums. The
  DP's minimum must be the least score, its starts the lexicographically earliest vector reaching
  it, and ``optimum_unique`` true exactly when one vector reaches it;
- **hand-worked spans** whose least cut is visible: a roster that changes once is cut there at
  disagreement 0, and a no-file day counts nothing wherever it falls;
- **the definition by hand** for :func:`disagreement` itself, so the exhaustive oracle is not
  trusted on its own word;
- **calendar arithmetic by hand** for :class:`RosterEpochs`.
"""

from __future__ import annotations

import itertools
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from gcpsig.eventset.epochs import (
    ERA_EPOCH_COUNT,
    ERA_EPOCH_COUNTS,
    TIE_RULE,
    WINDOW_EPOCH_RULE,
    DayRoster,
    RosterEpochs,
    cut_epochs,
    day_span,
    disagreement,
    epoch_labels,
)

FIRST = date(2003, 6, 1)
A, B, C = frozenset({1, 2, 3}), frozenset({1, 2, 4}), frozenset({5})


def _exhaustive(rosters: list[DayRoster], n_epochs: int) -> tuple[int, tuple[int, ...], int]:
    """The least score, the lexicographically earliest vector reaching it, and how many do."""
    scored = [
        (disagreement(rosters, (0, *cuts)), (0, *cuts))
        for cuts in itertools.combinations(range(1, len(rosters)), n_epochs - 1)
    ]
    least = min(s for s, _ in scored)
    reaching = sorted(v for s, v in scored if s == least)
    return least, reaching[0], len(reaching)


def _random_rosters(rng: np.random.Generator, days: int) -> list[DayRoster]:
    out: list[DayRoster] = []
    for _ in range(days):
        if rng.random() < 0.15:
            out.append(None)
        else:
            out.append(frozenset(int(e) for e in np.flatnonzero(rng.random(4) < 0.6)))
    return out


class TestTheDefinition:
    def test_disagreement_by_hand(self) -> None:
        """Days A, A, B, None, C in one epoch: four days with a file. Egg 1 and 2 are on three
        of four (min 3, 1 → 1 each); 3 on two (2); 4 on one (1); 5 on one (1). Total 6."""
        assert disagreement([A, A, B, None, C], [0]) == 1 + 1 + 2 + 1 + 1

    def test_a_cut_at_the_change_costs_nothing(self) -> None:
        assert disagreement([A, A, B, B], [0, 2]) == 0

    @pytest.mark.parametrize("starts", [[], [1], [0, 0], [0, 3, 2], [0, 4]])
    def test_a_start_vector_that_is_not_one_is_refused(self, starts: list[int]) -> None:
        with pytest.raises(ValueError):
            disagreement([A, A, B, B], starts)


class TestTheCutIsTheExhaustiveOptimum:
    @pytest.mark.parametrize("seed", range(40))
    def test_random_spans(self, seed: int) -> None:
        rng = np.random.default_rng([7_823, seed])
        days = int(rng.integers(2, 10))
        rosters = _random_rosters(rng, days)
        for n_epochs in range(1, min(days, 4) + 1):
            least, earliest, reaching = _exhaustive(rosters, n_epochs)
            cut = cut_epochs(rosters, first_day=FIRST, n_epochs=n_epochs)
            assert cut.disagreement == least
            assert tuple((s - FIRST).days for s in cut.starts) == earliest
            assert cut.optimum_unique is (reaching == 1)

    def test_ties_go_to_the_lexicographically_earliest_vector(self) -> None:
        """Identical days: every cut scores 0, so the earliest vector is (0, 1, 2)."""
        cut = cut_epochs([A] * 6, first_day=FIRST, n_epochs=3)
        assert cut.disagreement == 0 and not cut.optimum_unique
        assert cut.starts == (FIRST, FIRST + timedelta(days=1), FIRST + timedelta(days=2))

    def test_a_roster_that_changes_once_is_cut_there(self) -> None:
        cut = cut_epochs([A] * 5 + [B] * 7, first_day=FIRST, n_epochs=2)
        assert cut.disagreement == 0 and cut.optimum_unique
        assert cut.starts == (FIRST, FIRST + timedelta(days=5))

    def test_no_file_days_count_nothing(self) -> None:
        """A no-file run on either side of the change: the cut still costs nothing, and the
        earliest zero-cost start is the first day after the last A."""
        rosters: list[DayRoster] = [A, A, None, None, B, B]
        cut = cut_epochs(rosters, first_day=FIRST, n_epochs=2)
        assert cut.disagreement == 0 and cut.days_with_file == 4
        assert cut.starts[1] == FIRST + timedelta(days=2)
        assert not cut.optimum_unique  # days 2, 3 and 4 all start the second epoch at 0

    def test_the_cut_s_span_and_echoes(self) -> None:
        cut = cut_epochs([A, B, C], first_day=FIRST, n_epochs=1)
        assert (cut.first_day, cut.last_day, cut.n_epochs) == (FIRST, FIRST + timedelta(days=2), 1)
        assert cut.tie_rule == TIE_RULE


class TestTheCutRefuses:
    @pytest.mark.parametrize("n_epochs", [0, 4, True])
    def test_an_epoch_count_outside_the_days(self, n_epochs: int) -> None:
        with pytest.raises(ValueError):
            cut_epochs([A, B, C], first_day=FIRST, n_epochs=n_epochs)

    def test_no_days(self) -> None:
        with pytest.raises(ValueError):
            cut_epochs([], first_day=FIRST, n_epochs=1)

    def test_the_other_tie_rule(self) -> None:
        with pytest.raises(ValueError):
            cut_epochs([A, B, C], first_day=FIRST, n_epochs=2, tie_rule="last_cut_first")

    def test_e_s_grid_is_section_9_5_s(self) -> None:
        assert ERA_EPOCH_COUNTS == (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)

    def test_e_is_ten_by_rule(self) -> None:
        """Oracle: §7.8-D2 (amendment 2026-12-08, seventh entry), "E is ten, fixed by rule: the
        finest cut of the grid {1, …, 10} that §9.5 searched", typed here, not read from the grid."""
        assert ERA_EPOCH_COUNT == 10
        assert ERA_EPOCH_COUNT in ERA_EPOCH_COUNTS


def _utc(day: date, hour: int = 0, second: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC) + timedelta(seconds=second)


CAL = RosterEpochs(
    labels=("e00", "e01", "e02"),
    starts=(date(2000, 1, 1), date(2000, 1, 11), date(2000, 2, 1)),
    last_day=date(2000, 2, 29),
)


class TestTheCalendar:
    def test_labels(self) -> None:
        assert epoch_labels(3) == ("e00", "e01", "e02")
        assert epoch_labels(11)[-1] == "e10"
        with pytest.raises(ValueError):
            epoch_labels(0)

    def test_a_window_is_in_the_epoch_of_its_first_second(self) -> None:
        last_second = _utc(date(2000, 1, 10), 23, 59 * 60 + 59)
        assert CAL.index_of(last_second) == 0
        assert CAL.index_of(last_second + timedelta(seconds=1)) == 1
        assert CAL.label_of(_utc(date(2000, 2, 29), 12)) == "e02"

    def test_spans_and_bounds_are_half_open_whole_days(self) -> None:
        assert CAL.span("e01") == (date(2000, 1, 11), date(2000, 1, 31))
        assert CAL.bounds(1) == (_utc(date(2000, 1, 11)), _utc(date(2000, 2, 1)))
        assert CAL.bounds(2)[1] == _utc(date(2000, 3, 1))
        with pytest.raises(KeyError):
            CAL.span("e03")

    def test_merged_epochs(self) -> None:
        merged = CAL.merged([("e00",), ("e01", "e02")])
        assert merged.labels == ("e00", "e01+e02")
        assert merged.span("e01+e02") == (date(2000, 1, 11), date(2000, 2, 29))
        for groups in (
            [("e00", "e02"), ("e01",)],
            [("e00",), ("e01",)],
            [(), ("e00", "e01", "e02")],
        ):
            with pytest.raises(ValueError):
                CAL.merged(groups)

    def test_the_record_round_trips_and_refuses_a_gap(self) -> None:
        rows = CAL.as_record()
        assert RosterEpochs.from_record(rows) == CAL
        rows[1] = {**rows[1], "first_day": "2000-01-12"}
        with pytest.raises(ValueError):
            RosterEpochs.from_record(rows)

    @pytest.mark.parametrize(
        "moment",
        [datetime(2000, 1, 5), _utc(date(1999, 12, 31), 23), _utc(date(2000, 3, 1))],
        ids=["naive", "before", "after"],
    )
    def test_a_moment_it_cannot_place_is_refused(self, moment: datetime) -> None:
        with pytest.raises(ValueError):
            CAL.index_of(moment)

    def test_the_other_window_rule_is_refused(self) -> None:
        assert WINDOW_EPOCH_RULE == "first_second"
        with pytest.raises(ValueError):
            CAL.index_of(_utc(date(2000, 1, 5)), rule="hold_out_straddlers")

    @pytest.mark.parametrize(
        ("labels", "starts", "last"),
        [
            (("a",), (date(2000, 1, 2), date(2000, 1, 3)), date(2000, 1, 9)),
            (("a", "a"), (date(2000, 1, 2), date(2000, 1, 3)), date(2000, 1, 9)),
            (("a", "b"), (date(2000, 1, 3), date(2000, 1, 3)), date(2000, 1, 9)),
            (("a", "b"), (date(2000, 1, 2), date(2000, 1, 5)), date(2000, 1, 4)),
        ],
        ids=["count", "repeat", "order", "last"],
    )
    def test_a_calendar_that_is_not_one_is_refused(
        self, labels: tuple[str, ...], starts: tuple[date, ...], last: date
    ) -> None:
        with pytest.raises(ValueError):
            RosterEpochs(labels=labels, starts=starts, last_day=last)

    def test_day_span(self) -> None:
        assert day_span(FIRST, FIRST + timedelta(days=2))[-1] == FIRST + timedelta(days=2)
        with pytest.raises(ValueError):
            day_span(FIRST, FIRST - timedelta(days=1))
