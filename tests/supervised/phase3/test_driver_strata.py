"""§8's active-egg strata through the Phase-3 driver, on an archive whose egg counts are set by day.

§8 reports the primary analysis "stratified by the event window's number of active eggs into
[4, 15), [15, 40) and 40 or more, each event against its own matched baselines as §6.9.5 reads its
strata; events with fewer than 4 active eggs enter no stratum, and their count is reported"
(amendment 2026-10-08, fourth entry). The archive holds a different number of eggs on each weekday,
every day of seven weeks, so each event's window has the count set here and its baselines, matched
on its weekday, share it.

Oracles:

- **each event's count** is its headline window's ``Window.egg_ids``, read by
  :func:`gcpsig.paths.window.build_window` from the archive (§4.5 criterion 3's count), and the count
  written for its weekday;
- **each stratum** is cut by hand from §8's text on those counts (:data:`BY_HAND`): the events at
  2 and 3 eggs enter none; 4 and 14 are [4, 15); 15 and 39 are [15, 40); 40 alone is 40 or more;
- **each baseline** shares its event's count within §4.5's ±2, read by ``build_window`` too;
- **each stratum's Test A** is ``run_test_a_on_features`` on the contrast's rows of the stratum's
  events and of the baselines matched to them, on ``SeedSequence(root_seed, (7401, k))``.

:func:`gcpsig.supervised.phase3.driver.prepare_phase3` builds the contrasts and counts the eggs;
the strata are :func:`gcpsig.supervised.phase3.reports.active_egg_strata` on them, the call
:func:`~gcpsig.supervised.phase3.driver.run_phase3` makes, whose own call is driven end to end in
``tests/supervised/phase3/test_driver.py``.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.index import build_archive_index
from gcpsig.paths.window import build_window
from gcpsig.supervised.phase3 import reports as rp
from gcpsig.supervised.phase3.driver import prepare_phase3
from gcpsig.supervised.phase3.run import Phase3Config
from gcpsig.supervised.test_a import run_test_a_on_features

pytestmark = pytest.mark.slow

UTC = timezone.utc
#: Seven weeks, Monday 12 February to Sunday 1 April 2007; the events are the middle week's, so
#: each has three weeks either side for its baselines and its shadow schedules (§5.3).
FIRST, LAST = date(2007, 2, 12), date(2007, 4, 1)
EVENT_DAYS = tuple(date(2007, 3, d) for d in range(5, 12))
#: The eggs reporting on each weekday, Monday first: one count on each side of every edge of §8's
#: strata, and two under 4.
EGGS_BY_WEEKDAY = (2, 3, 4, 14, 15, 39, 40)
#: The events are 12:00 to 14:00. Their windows, their candidates within an hour of each window's
#: start, and their tiles all lie in 11:30 to 14:30, the only seconds the archive holds.
HELD = (11 * 3600 + 1800, 14 * 3600 + 1800)
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=20,
    exploratory_reason="unit test",
)
#: §8's strata cut by hand on the counts above: event i is on EVENT_DAYS[i - 1], a Monday first.
BY_HAND = {"under 4": (1, 2), "[4, 15)": (3, 4), "[15, 40)": (5, 6), ">= 40": (7,)}


def _registry() -> EventRegistry:
    events = []
    for i, day in enumerate(EVENT_DAYS, start=1):
        start = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
        events.append(
            EventRecord(
                id=i,
                asterisk=False,
                description=f"e{i}",
                windows=((start, start + timedelta(hours=2) - timedelta(seconds=1)),),
                resolution="1-sec",
                recipe="Stouffer Z Meanshift",
                statistic="Chisquare 600 df weight",
                include_status="accepted",
                include_note=None,
                include_hedged=False,
                is_excluded=False,
            )
        )
    return EventRegistry(events=tuple(events))


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(4)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    seconds = HELD[1] - HELD[0]
    day = FIRST
    while day <= LAST:
        n_eggs = EGGS_BY_WEEKDAY[day.weekday()]
        t, e = np.nonzero(np.ones((seconds, n_eggs), dtype=bool))
        stamps = pd.date_range(
            pd.Timestamp(day, tz="UTC") + pd.Timedelta(seconds=HELD[0]), periods=seconds, freq="s"
        )
        trials = rng.binomial(200, 0.5, size=t.size).astype(np.float32)
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(stamps[t]),
                    "egg_id": (e + 1).astype(np.int32),
                    "trial_sum": trials,
                    "out_of_bound": trials >= 115,
                    "rotten": np.zeros(t.size, dtype=bool),
                },
                schema=PARQUET_SCHEMA,
            )
        )
        day += timedelta(days=1)
    writer.close()
    registry = _registry()
    index = build_archive_index(d, FIRST, LAST)
    prep = prepare_phase3(d, registry, index=index, first_day=FIRST, last_day=LAST, config=CONFIG)
    headline = prep.contrasts[900]
    strata = rp.active_egg_strata(headline, CONFIG, active_eggs=prep.active_eggs, headline_p=0.5)
    return {"dir": d, "prepared": prep, "headline": headline, "strata": strata}


def _egg_ids(directory: Path, start: datetime) -> tuple[int, ...]:
    return tuple(build_window(directory, start, 900).egg_ids)


def test_each_events_count_is_its_windows_eggs(prepared: dict[str, Any]) -> None:
    """The driver's count is the headline window's ``Window.egg_ids``, and the count written for
    the event's weekday."""
    prep, headline = prepared["prepared"], prepared["headline"]
    assert headline.event_ids == (1, 2, 3, 4, 5, 6, 7)
    for window, _ in prep.headline_matched:
        by_window = len(_egg_ids(prepared["dir"], window.t_start))
        by_day = EGGS_BY_WEEKDAY[EVENT_DAYS[window.event_id - 1].weekday()]
        assert prep.active_eggs[window.event_id] == by_window == by_day


def test_each_baseline_shares_its_events_count(prepared: dict[str, Any]) -> None:
    """§4.5 criterion 3: a baseline's active eggs are within ±2 of its event's; here, on its
    event's weekday, they are equal. The strata's baselines travel with their events."""
    prep = prepared["prepared"]
    for window, match in prep.headline_matched:
        assert match.baselines
        for start in match.baselines:
            assert len(_egg_ids(prepared["dir"], start)) == prep.active_eggs[window.event_id]


def test_the_strata_are_cut_on_the_events_own_counts(prepared: dict[str, Any]) -> None:
    strata = prepared["strata"]
    assert [s.event_ids for s in strata.strata] == [
        BY_HAND["[4, 15)"],
        BY_HAND["[15, 40)"],
        BY_HAND[">= 40"],
    ]
    assert strata.below_4 == BY_HAND["under 4"]
    record: dict[str, Any] = strata.record()
    assert record["below_4"] == {"n_events": 2, "event_ids": [1, 2]}
    assert sum(s["n_events"] for s in record["strata"]) + 2 == record["n_events"] == 7
    assert {entry["event"]: entry["active_eggs"] for entry in record["events"]} == {
        i: EGGS_BY_WEEKDAY[day.weekday()] for i, day in enumerate(EVENT_DAYS, start=1)
    }


def test_each_stratum_run_is_test_a_on_its_events_and_their_baselines(
    prepared: dict[str, Any],
) -> None:
    headline, strata = prepared["headline"], prepared["strata"]
    events, baselines = headline.at_depth(5)
    for k, key in enumerate(("[4, 15)", "[15, 40)")):
        members = BY_HAND[key]
        ev = [i for i, e in enumerate(headline.event_ids) if e in members]
        bl = [i for i, e in enumerate(headline.baseline_event_ids) if e in members]
        sequence = np.random.SeedSequence(CONFIG.root_seed, spawn_key=(7_401, k))
        direct = run_test_a_on_features(
            events[ev],
            baselines[bl],
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=20,
            seed=int(sequence.generate_state(1, dtype=np.uint32)[0]),
            exploratory_reason="unit test",
        )
        stratum = strata.strata[k]
        assert stratum.n_baselines == len(bl) >= 2
        assert (stratum.statistic, stratum.p_value) == (direct.mmd_squared, direct.p_value)
    rows = strata.rows()
    assert [(r.arm, r.n_events) for r in rows] == [
        ("active eggs [4, 15)", 2),
        ("active eggs [15, 40)", 2),
    ]


def test_the_event_at_40_alone_is_not_run_with_its_count(prepared: dict[str, Any]) -> None:
    top = prepared["strata"].strata[2]
    assert top.event_ids == (7,)
    assert top.n_baselines >= 2
    assert (top.statistic, top.p_value, top.not_run) == (None, None, rp.STRATUM_TOO_FEW)
