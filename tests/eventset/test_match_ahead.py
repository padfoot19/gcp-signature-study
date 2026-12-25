"""A match whose candidates were read ahead is the registered match: every field, every draw.

The oracle is :func:`gcpsig.eventset.matching.match_contrast` on the matcher suite's made-up index
(``tests/eventset/test_matching.py``), where every one of §4.5's criteria fails somewhere.
"""

from __future__ import annotations

import os
import types
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset import match_ahead as ahead_module
from gcpsig.eventset import matching
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.match_ahead import matches_by_event
from gcpsig.eventset.matching import MatchedWindow, match_contrast
from gcpsig.many_core import Ahead, ManyCore, run_ahead
from tests.eventset.test_matching import FIRST, LAST, _event, _index

UTC = timezone.utc
WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))
caller = types.ModuleType("caller")

#: Saturdays at one hour, more of them than there is room for, so each draw takes candidates from
#: the next; the second and third stand on the first's grid, so each is a candidate of the first.
#: Then other weekdays, one of them near midnight, and one on the day of outages.
WINDOWS = [
    *((datetime(2010, 1, 9, 12, 0, 17, tzinfo=UTC) + timedelta(days=7 * k), 900) for k in range(9)),
    (datetime(2010, 1, 9, 12, 20, 17, tzinfo=UTC), 900),
    (datetime(2010, 3, 28, 23, 15, 42, tzinfo=UTC), 900),
    (datetime(2010, 1, 6, 0, 0, 0, tzinfo=UTC), 900),
    (datetime(2010, 1, 23, 18, 0, 0, tzinfo=UTC), 900),
]
EPOCHS = RosterEpochs(labels=("e00", "e01"), starts=(FIRST, date(2010, 2, 10)), last_day=LAST)


@pytest.fixture(scope="module")
def index() -> ArchiveIndex:
    return _index(np.random.default_rng(20261226))


@pytest.fixture(scope="module")
def registry() -> EventRegistry:
    seconds = timedelta(seconds=899)
    return EventRegistry(
        events=tuple(_event(i, t, t + seconds) for i, (t, _) in enumerate(WINDOWS[:4]))
    )


@pytest.fixture(scope="module")
def pool() -> Iterator[ManyCore]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("OMP_NUM_THREADS", "1")
        mp.setenv("OPENBLAS_NUM_THREADS", "1")
        with ManyCore(WORKERS) as opened:
            yield opened


def _run(windows: Any, tau: int, seed: int, options: dict[str, Any]) -> tuple[Any, float]:
    """Match two contrasts from one call each, as a caller that names ``match_contrast`` does."""
    rng = np.random.default_rng(seed)
    matched = vars(caller)["match_contrast"](windows, tau=tau, rng=rng, **options)
    return matched, float(rng.random())


def _both(pool: ManyCore, windows: Any, tau: int, options: dict[str, Any]) -> tuple[Any, Any]:
    vars(caller)["match_contrast"] = match_contrast
    want = _run(windows, tau, 5, options)
    got = run_ahead(
        pool,
        lambda: _run(windows, tau, 5, options),
        [Ahead(caller, "match_contrast", lambda *_, **__: (), by=matches_by_event)],
    )
    return want, got


@pytest.mark.parametrize("tau", [3, 15])
@pytest.mark.parametrize(
    "more",
    [{}, {"prefer_exact_active_set": True}, {"epochs": EPOCHS}],
    ids=["section-4.5", "phase-5", "era"],
)
def test_every_field_and_the_stream_are_the_registered_match_s(
    pool: ManyCore, index: ArchiveIndex, registry: EventRegistry, tau: int, more: dict[str, Any]
) -> None:
    options = {"index": index, "registry": registry, "first_day": FIRST, "last_day": LAST, **more}
    want, got = _both(pool, WINDOWS, tau, options)
    assert got == want
    tally = pool.tallies[-1]
    assert (tally.noted, tally.read, tally.in_place) == (1, 1, 0)
    matches: tuple[MatchedWindow, ...] = want[0]
    # The case has what it is meant to: events left short by the draws before them.
    assert any(len(m.baselines) == matching.N_BASELINE for m in matches)
    assert any((m.pool_capacity or 0) < matching.N_BASELINE for m in matches)


def test_an_event_s_own_window_is_read_whole_after_it_was_a_candidate(
    index: ArchiveIndex, registry: EventRegistry
) -> None:
    """The fourth Saturday is a kept candidate of the first, and its own were not kept.

    It is matched as registered, from its window's cells: a candidate has none to give.
    """
    alone: dict[str, Any] = {"tau": 3, "first_day": FIRST, "last_day": LAST}
    windows = [WINDOWS[0], WINDOWS[3]]
    held = {WINDOWS[0]: ahead_module._kept(WINDOWS[0], index, alone)}
    assert matching._seconds(windows[1][0]) in held[windows[0]].starts.tolist()
    options = {**alone, "index": index, "registry": registry}
    got = ahead_module._drawn(windows, held, **options, rng=np.random.default_rng(1))
    assert got == match_contrast(windows, **options, rng=np.random.default_rng(1))


def test_the_kept_candidates_are_all_the_matcher_would_use(index: ArchiveIndex) -> None:
    """Around nothing, by the registered criteria one by one: those that pass 5 or 6, no others."""
    window = WINDOWS[0]
    target = index.window(*window)
    passed = []
    starts = matching.candidate_starts(*window, FIRST, LAST)
    for start in starts:
        cells = index.window(matching._at(start), window[1])
        if matching.active_eggs_match(
            len(target.active_egg_ids), len(cells.active_egg_ids)
        ) and matching._has_complete_subpath(cells, 3):
            coverage = matching._coverage_matches(
                matching.coverage_fraction(cells), matching.coverage_fraction(target)
            )
            share = matching._shares_match(
                matching.complete_shares(cells), matching.complete_shares(target)
            )
            if coverage or share:
                passed.append((start, coverage, share, cells.active_egg_ids))
    kept = ahead_module._kept(window, index, {"tau": 3, "first_day": FIRST, "last_day": LAST})
    got = zip(kept.starts, kept.coverage_ok, kept.share_ok, kept.eggs, strict=True)
    assert [(int(s), bool(c), bool(w), kept.egg_sets[e]) for s, c, w, e in got] == passed
    assert 0 < len(passed) < len(starts), "no candidate was passed over: the check is vacuous"


def test_a_match_that_raises_raises_in_its_own_place(
    pool: ManyCore, index: ArchiveIndex, registry: EventRegistry
) -> None:
    outside = [*WINDOWS[:2], (datetime(2011, 1, 1, tzinfo=UTC), 900)]
    options: dict[str, Any] = {
        "index": index,
        "registry": registry,
        "first_day": FIRST,
        "last_day": LAST,
    }
    with pytest.raises(ValueError) as registered:
        match_contrast(outside, tau=3, rng=np.random.default_rng(5), **options)
    vars(caller)["match_contrast"] = match_contrast
    with pytest.raises(type(registered.value)):
        run_ahead(
            pool,
            lambda: _run(outside, 3, 5, options),
            [Ahead(caller, "match_contrast", lambda *_, **__: (), by=matches_by_event)],
        )


def test_the_matcher_s_names_are_put_back(index: ArchiveIndex, registry: EventRegistry) -> None:
    names = ("match_window", "candidate_starts", "coverage_fraction", "_shares_match")
    before = {n: getattr(matching, n) for n in names}
    alone = {"tau": 3, "first_day": FIRST, "last_day": LAST}
    ahead_module._kept(WINDOWS[0], index, alone)
    options = {**alone, "index": index, "registry": registry, "rng": np.random.default_rng(1)}
    ahead_module._drawn(WINDOWS[:1], {}, **options)
    assert {n: getattr(matching, n) for n in names} == before
