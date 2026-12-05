"""§7.8-D2 mitigation (ii), the era-augmented match: §4.5's pool, kept to the window's epoch.

``match_window``'s ``epochs`` (2026-12-06). Oracles:

- **§4.5's pool by hand** (``tests/eventset/test_matching.py``'s :func:`_pool_by_hand`, every
  criterion written out per candidate), restricted here to the candidates whose first second lies in
  the epoch holding the window's first second, from the calendar's bounds computed by hand;
- **no restriction is no change:** a calendar of one epoch over the whole set admits every
  candidate, so the draw must equal the default's, field by field, from the same seed;
- **the window's own epoch:** a window in the first epoch draws nothing from the second, and the
  same window moved into the second draws nothing from the first.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pytest

from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import Occupancy, match_contrast, match_window
from tests.eventset.test_matching import FIRST, LAST, _index, _pool_by_hand

T, TAU = 300, 3
#: Two epochs: 2010-01-01 .. 2010-02-09 and 2010-02-10 .. 2010-03-31.
SPLIT = date(2010, 2, 10)
TWO = RosterEpochs(labels=("e00", "e01"), starts=(FIRST, SPLIT), last_day=LAST)
ONE = RosterEpochs(labels=("e00",), starts=(FIRST,), last_day=LAST)
EARLY = datetime(2010, 1, 20, 6, 0, 13, tzinfo=UTC)
LATE = datetime(2010, 3, 3, 6, 0, 13, tzinfo=UTC)
SPLIT_SECOND = int(datetime(2010, 2, 10, tzinfo=UTC).timestamp())
END_SECOND = int(datetime(2010, 4, 1, tzinfo=UTC).timestamp())
FIRST_SECOND = int(datetime(2010, 1, 1, tzinfo=UTC).timestamp())


@pytest.fixture(scope="module")
def index() -> ArchiveIndex:
    return _index(np.random.default_rng(20261206))


def _match(index: ArchiveIndex, start: datetime, seed: int, epochs: RosterEpochs | None) -> object:
    return match_window(
        start,
        T,
        tau=TAU,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        occupancy=Occupancy(),
        rng=np.random.default_rng(seed),
        epochs=epochs,
    )


class TestOneEpochIsNoRestriction:
    @pytest.mark.parametrize("start", [EARLY, LATE])
    @pytest.mark.parametrize("seed", [0, 1, 2])
    def test_the_draw_is_the_default_s(
        self, index: ArchiveIndex, start: datetime, seed: int
    ) -> None:
        assert _match(index, start, seed, ONE) == _match(index, start, seed, None)


class TestThePoolIsTheEpoch:
    @pytest.mark.parametrize(
        ("start", "lo", "hi"),
        [(EARLY, FIRST_SECOND, SPLIT_SECOND), (LATE, SPLIT_SECOND, END_SECOND)],
        ids=["first-epoch", "second-epoch"],
    )
    def test_the_pool_is_the_by_hand_pool_in_the_window_s_epoch(
        self, index: ArchiveIndex, start: datetime, lo: int, hi: int
    ) -> None:
        pool, without_coverage, without_share, _ = _pool_by_hand(index, start, T, TAU, Occupancy())
        kept = {s for s in pool if lo <= s < hi}
        assert 0 < len(kept) < len(pool)  # the restriction has something to remove
        m = match_window(
            start,
            T,
            tau=TAU,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(3),
            epochs=TWO,
        )
        assert m.pool_size == len(kept)
        assert m.pool_size_without_coverage == len({s for s in without_coverage if lo <= s < hi})
        assert m.pool_size_without_share == len({s for s in without_share if lo <= s < hi})
        drawn = {int(b.timestamp()) for b in m.baselines}
        assert drawn and drawn <= kept

    def test_the_epoch_s_end_is_open(self, index: ArchiveIndex) -> None:
        """A window at 00:00:00 a week before the boundary: the candidate at the boundary's first
        second, 2010-02-10 00:00:00, is in §4.5's pool by hand, and it starts the next epoch, so
        the era match leaves it out."""
        start = datetime(2010, 2, 3, 0, 0, 0, tzinfo=UTC)
        pool, _, _, _ = _pool_by_hand(index, start, T, TAU, Occupancy())
        assert SPLIT_SECOND in pool  # the boundary case is live
        m = match_window(
            start,
            T,
            tau=TAU,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(5),
            epochs=TWO,
        )
        assert m.pool_size == len({s for s in pool if FIRST_SECOND <= s < SPLIT_SECOND})

    def test_a_contrast_matches_each_window_in_its_own_epoch(self, index: ArchiveIndex) -> None:
        from gcpsig.acquisition.registry import EventRegistry

        matched = match_contrast(
            [(EARLY, T), (LATE, T)],
            tau=TAU,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            registry=EventRegistry(events=()),
            rng=np.random.default_rng(4),
            epochs=TWO,
        )
        early, late = ({int(b.timestamp()) for b in m.baselines} for m in matched)
        assert early and all(s < SPLIT_SECOND for s in early)
        assert late and all(s >= SPLIT_SECOND for s in late)
        default = match_contrast(
            [(EARLY, T), (LATE, T)],
            tau=TAU,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            registry=EventRegistry(events=()),
            rng=np.random.default_rng(4),
        )
        assert any(  # the positive control: §4.5's own match crosses the boundary
            int(b.timestamp()) >= SPLIT_SECOND for b in default[0].baselines
        ) or any(int(b.timestamp()) < SPLIT_SECOND for b in default[1].baselines)

    def test_a_window_outside_the_epochs_is_refused(self, index: ArchiveIndex) -> None:
        short = RosterEpochs(labels=("e00",), starts=(SPLIT,), last_day=LAST)
        with pytest.raises(ValueError):
            _match(index, EARLY, 0, short)
