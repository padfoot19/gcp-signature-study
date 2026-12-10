"""The second window rule on a synthetic archive: blocks, readings, the locus and Test D's moves.

Oracles, by part:

- **Blocks**: shadow weeks worked by hand from the registry's occupancy and the archive's held
  days; a block's sums against each tile's feature built directly through ``build_window`` and
  ``window_feature``; the two ways an event leaves the rule, each built to happen.
- **Moves**: ``Window``'s own duration arithmetic on a built window; each admission rule on a tile
  placed by hand on either side of it.
- **Readings**: the run's p against :func:`gcpsig.supervised.period_rule.run_period_test` on the
  sums reweighted at c, which its own tests check; Test D's labels against §6.4's twelve.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from itertools import pairwise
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
from gcpsig.eventset.matching import registered_occupancy
from gcpsig.paths.features import window_feature
from gcpsig.paths.window import build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3 import period as pp
from gcpsig.supervised.test_d import PERTURBATION_LABELS

UTC = timezone.utc
FIRST, LAST = date(2007, 1, 22), date(2007, 5, 6)
#: A day the archive does not hold: event 5 sits on it.
MISSING = date(2007, 4, 4)
#: A quarter hour over §4.2's bar: event 2's first tile's shadow a week before, 28 February 09:00.
SPARSE = (date(2007, 2, 28), 9 * 3600, 9 * 3600 + 900)
#: Event 3's tile, 13 March 18:00, where eggs 2 and 3 report 60% of seconds: with egg 1 the tile
#: is under §4.2's bar (about 27% null), without it over (40%).
LEANING = (date(2007, 3, 13), 18 * 3600, 18 * 3600 + 900)
TAU = 3
REASON = "unit test of the period rule on an archive"


def _event(i: int, windows: list[tuple[datetime, int]]) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=tuple((s, s + timedelta(seconds=n - 1)) for s, n in windows),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def _t(y: int, m: int, d: int, h: int, mi: int = 0) -> datetime:
    return datetime(y, m, d, h, mi, tzinfo=UTC)


EVENTS = (
    _event(1, [(_t(2007, 3, 5, 12), 900)]),
    _event(2, [(_t(2007, 3, 7, 9), 1_800)]),
    _event(3, [(_t(2007, 3, 13, 18), 900)]),
    # Event #223's shape: the same quarter hour on seven Saturdays.
    _event(4, [(_t(2007, 2, 3, 6) + timedelta(weeks=k), 900) for k in range(7)]),
    _event(5, [(datetime(MISSING.year, MISSING.month, MISSING.day, 10, tzinfo=UTC), 900)]),
    # After the index's last day; its shadows, five weeks before it, are inside.
    _event(6, [(_t(2007, 5, 8, 10), 900)]),
    # Registered time only: half an hour after event 1's first shadow tile, 26 February 12:00.
    _event(7, [(_t(2007, 2, 26, 12, 30), 300)]),
)


#: Round 1's measured case (invariants I1): the sparse quarter hour's first 300 s reported by no
#: egg and the rest as any other quarter hour, in place of :data:`SPARSE`'s half-reported 900 s.
#: Event 2's first position still leaves the unperturbed reading (its week −1 shadow tile is a
#: third null, over §4.2's 30%), but under three of the four deciding perturbations that tile has
#: under 30% null, so a perturbation admitting afresh reads the position the reading dropped.
SPARSE_HEAD_SECONDS = 300


def _write_archive(d: Path, *, sparse_head_only: bool) -> None:
    """The fixture's archive: :data:`SPARSE` half reported, or its first 300 s unreported."""
    rng = np.random.default_rng(5)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        if day != MISSING:
            valid = rng.random((86_400, 3)) < 0.98
            if day == SPARSE[0] and sparse_head_only:
                valid[SPARSE[1] : SPARSE[1] + SPARSE_HEAD_SECONDS] = False
            elif day == SPARSE[0]:
                valid[SPARSE[1] : SPARSE[2]] = rng.random((900, 3)) < 0.5
            if day == LEANING[0]:
                valid[LEANING[1] : LEANING[2], 1:] = rng.random((900, 2)) < 0.6
            t, e = np.nonzero(valid)
            seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
            writer.write_table(
                pa.table(
                    {
                        "timestamp": pa.array(seconds[t]),
                        "egg_id": np.asarray((1, 2, 3), dtype=np.int32)[e],
                        "trial_sum": rng.binomial(200, 0.5, size=t.size).astype(np.float32),
                        "out_of_bound": np.zeros(t.size, dtype=bool),
                        "rotten": np.zeros(t.size, dtype=bool),
                    },
                    schema=PARQUET_SCHEMA,
                )
            )
        day += timedelta(days=1)
    writer.close()


def _setting(d: Path, *, sparse_head_only: bool) -> dict[str, Any]:
    _write_archive(d, sparse_head_only=sparse_head_only)
    registry = EventRegistry(events=EVENTS)
    index = build_archive_index(d, FIRST, LAST)
    blocks = pp.prepare_period_blocks(
        d, registry, [1, 2, 3, 4, 5, 6], index=index, first_day=FIRST, last_day=LAST, tau=TAU
    )
    return {"dir": d, "registry": registry, "index": index, "blocks": blocks}


@pytest.fixture(scope="module")
def setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return _setting(tmp_path_factory.mktemp("archive"), sparse_head_only=False)


@pytest.fixture(scope="module")
def readmitting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Round 1's measured case (:data:`SPARSE_HEAD_SECONDS`), the archive its probe built."""
    return _setting(tmp_path_factory.mktemp("archive_readmitting"), sparse_head_only=True)


def test_the_blocks_hold_the_events_with_five_weeks_and_a_kept_position(
    setting: dict[str, Any],
) -> None:
    blocks = setting["blocks"]
    assert blocks.event_ids == (1, 2, 3)
    assert blocks.left == {
        4: "fewer_than_five_weeks",
        5: "no_kept_position",  # its own tile is on the missing day
        6: "no_kept_position",  # its own tile is after the index's last day
    }
    # Event 2's first position: its tile passes, its week −1 shadow's is over the bar.
    assert blocks.sums.n_tiles.tolist() == [1, 1, 1]
    assert [k.tolist() for k in blocks.kept] == [[True], [False, True], [True]]


def test_each_events_weeks_are_its_five_nearest_admissible(setting: dict[str, Any]) -> None:
    """By hand: every week within six either side is held and free, but event 2's +4 is the
    missing day, beyond its fifth week anyway; none of 1, 2, 3 meets another event's time."""
    assert setting["blocks"].weeks == ((-1, 1, -2, 2, -3),) * 3


#: Amendment 2026-12-09, seventh entry (the owner's decisions of 2026-12-09, item 21 (b)): two
#: events added to :data:`EVENTS` whose tiles are tiles of blocks read before them. Event 9 is event
#: 1's quarter hour five weeks on and a quarter hour more, so its first position's week −3 shadow
#: (19 March 12:00) is event 1's week +2 shadow, and its second's (12:15) starts where that one
#: ends, sharing no second. Event 10 registers event 2's second quarter hour, so its one tile is
#: that tile, in every schedule. Neither moves another event's weeks: event 9 sits at event 1's week
#: +5 and event 10 inside event 2's registered time.
SHARING = (
    _event(9, [(_t(2007, 4, 9, 12), 1_800)]),
    _event(10, [(_t(2007, 3, 7, 9, 15), 900)]),
)


@pytest.fixture(scope="module")
def sharing(setting: dict[str, Any]) -> pp.PeriodBlocks:
    """The rule through its entry point on :data:`EVENTS` and :data:`SHARING`, given out of
    registry order so the rule's order is its own."""
    return pp.prepare_period_blocks(
        setting["dir"],
        EventRegistry(events=EVENTS + SHARING),
        [10, 9, 3, 2, 1, 6, 5, 4],
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
    )


def test_a_tile_two_events_share_is_read_by_the_first_in_registry_order(
    setting: dict[str, Any], sharing: pp.PeriodBlocks
) -> None:
    """Event 10 leaves, its one position event 2's; event 9 keeps its second position alone; the
    events before them read as they read without them; and the record names each position taken
    out, with the block that read its tiles first and which of its tiles those are."""
    assert sharing.event_ids == (9, 3, 2, 1)
    assert sharing.left == {
        10: "tiles_read_once",
        6: "no_kept_position",
        5: "no_kept_position",
        4: "fewer_than_five_weeks",
    }
    assert sharing.weeks == ((-1, 1, -2, 2, -3),) * 4
    by_id = dict(zip(sharing.event_ids, sharing.kept, strict=True))
    assert by_id[9].tolist() == [False, True]
    alone = dict(zip(setting["blocks"].event_ids, setting["blocks"].kept, strict=True))
    for event in (1, 2, 3):
        assert by_id[event].tolist() == alone[event].tolist()
    assert sharing.sharing_record() == {
        "read_once": [
            {
                "event": 9,
                "position": 0,
                "start": "2007-04-09T12:00:00+00:00",
                "read_by": [1],
                "event_tile": False,
                "shadow_tiles": 1,
            },
            {
                "event": 10,
                "position": 0,
                "start": "2007-03-07T09:15:00+00:00",
                "read_by": [2],
                "event_tile": True,
                "shadow_tiles": 5,
            },
        ],
        "partial_overlaps": [],
    }


#: Amendment 2026-12-09 (seventh entry)'s order and its partial overlaps, through the entry point.
#: Event 11 registers 11 April 09:00, event 2's first quarter hour five weeks on. Its week −1 (4
#: April) is the missing day, so its weeks are (1, −2, 2, −3, 3), and its week −3 shadow (21 March
#: 09:00) is event 2's week +2 shadow, at event 2's first position, the one §4.2's bar drops (its
#: week −1 shadow is :data:`SPARSE`). Event 12 registers 5 March 12:05, five minutes after event 1's
#: tile, so each of its six tiles overlaps event 1's by 600 s. Event 13 registers 20 March 10:00:
#: its week +2 shadow (3 April 10:00) is event 6's week −5 shadow (event 6 takes −1 to −5, its later
#: weeks past the index), at event 6's one position, whose own tile lies past the set. None moves
#: another event's weeks.
ORDERED = (
    _event(11, [(_t(2007, 4, 11, 9), 900)]),
    _event(12, [(_t(2007, 3, 5, 12, 5), 900)]),
    _event(13, [(_t(2007, 3, 20, 10), 900)]),
)


@pytest.fixture(scope="module")
def ordered(setting: dict[str, Any]) -> pp.PeriodBlocks:
    return pp.prepare_period_blocks(
        setting["dir"],
        EventRegistry(events=EVENTS + ORDERED),
        [13, 12, 11, 3, 2, 1, 6, 5, 4],
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
    )


def test_a_position_the_bar_later_drops_still_reads_its_tiles_first(
    setting: dict[str, Any], ordered: pp.PeriodBlocks
) -> None:
    """Amendment 2026-12-09 (seventh entry): "read on the schedules alone, before §4.2's bar and the
    sub-path admission ... A position it keeps can still leave at the bar or the admission". Event
    2's first position is kept by the pass and dropped by the bar, as without event 11; it read the
    21 March tile first, so event 11, whose own tiles all pass the bar, leaves with its one
    position."""
    by_id = dict(zip(ordered.event_ids, ordered.kept, strict=True))
    assert by_id[2].tolist() == [False, True]
    assert 11 not in by_id and ordered.left[11] == "tiles_read_once"
    assert ordered.sharing_record()["read_once"] == [
        {
            "event": 11,
            "position": 0,
            "start": "2007-04-11T09:00:00+00:00",
            "read_by": [2],
            "event_tile": False,
            "shadow_tiles": 1,
        }
    ]
    alone = dict(zip(setting["blocks"].event_ids, setting["blocks"].kept, strict=True))
    for event in (1, 2, 3):
        assert by_id[event].tolist() == alone[event].tolist()


def test_a_position_outside_the_set_reads_no_tile_first(ordered: pp.PeriodBlocks) -> None:
    """The pass reads the positions whose every tile lies in the set (amendment 2026-12-09 (seventh
    entry)'s count: "A position is kept where every schedule's tile lies in its set"). Event 6's one
    position lies past the index, so it reads no tile: event 13, later in registry order, keeps
    the position whose shadow is event 6's, and event 6 leaves with no kept position."""
    by_id = dict(zip(ordered.event_ids, ordered.kept, strict=True))
    assert by_id[13].tolist() == [True]
    assert ordered.left[6] == "no_kept_position"
    assert all(t["event"] != 13 for t in ordered.sharing_record()["read_once"])


def test_a_tile_that_partly_overlaps_one_read_is_kept_and_disclosed(
    ordered: pp.PeriodBlocks,
) -> None:
    """Amendment 2026-12-09 (seventh entry): "A tile that only partly overlaps one already read is
    kept", and the record lists "each pair of blocks whose kept tiles share seconds, with how many":
    event 12's six tiles each share 600 s with event 1's, 6 · 600 = 3,600 by hand."""
    by_id = dict(zip(ordered.event_ids, ordered.kept, strict=True))
    assert by_id[12].tolist() == [True] and by_id[1].tolist() == [True]
    assert ordered.sharing_record()["partial_overlaps"] == [
        {"event": 12, "other": 1, "tile_pairs": 6, "seconds": 3_600}
    ]


def test_the_blocks_read_no_second_twice_and_sum_only_the_tiles_they_keep(
    sharing: pp.PeriodBlocks, setting: dict[str, Any]
) -> None:
    """Every tile the blocks read, schedule by schedule, against every other: none share a second
    (|t − u| < 900 s), here, where no kept tiles partly overlap. And event 9's sums are its kept
    tile's features, built directly."""
    read = sorted(
        int((s + timedelta(weeks=w)).timestamp())
        for b, starts in enumerate(sharing.tile_starts)
        for w in (0, *sharing.weeks[b])
        for s, k in zip(starts, sharing.kept[b], strict=True)
        if k
    )
    assert len(read) == 6 * int(sum(k.sum() for k in sharing.kept)) == 6 * 4
    assert all(b - a >= 900 for a, b in pairwise(read))
    b = sharing.event_ids.index(9)
    assert sharing.sums.n_tiles[b] == 1
    for j, week in enumerate((0, *sharing.weeks[b])):
        start = _t(2007, 4, 9, 12, 15) + timedelta(weeks=week)
        want = window_feature(build_window(setting["dir"], start, 900), tau=TAU, depth=5)
        np.testing.assert_allclose(sharing.sums.sums[b, j], want, rtol=1e-12)


def test_a_blocks_sums_are_its_tiles_features_built_directly(setting: dict[str, Any]) -> None:
    blocks, d = setting["blocks"], setting["dir"]
    for b, starts in enumerate(blocks.tile_starts):
        kept = [s for s, k in zip(starts, blocks.kept[b], strict=True) if k]
        for j, week in enumerate((0, *blocks.weeks[b])):
            features = [
                window_feature(build_window(d, s + timedelta(weeks=week), 900), tau=TAU, depth=5)
                for s in kept
            ]
            np.testing.assert_allclose(blocks.sums.sums[b, j], np.sum(features, axis=0), rtol=1e-12)
            groups = pr.feature_groups(5)
            squares = [sum(float(f[g] @ f[g]) for f in features) for g in groups]
            np.testing.assert_allclose(blocks.sums.squares[b, j], squares, rtol=1e-12)


#: The second of every tile no egg reports in :func:`test_a_blocks_netvars_read_the_seconds_some_
#: egg_reports`: the sub-path over seconds 450–452 holds it, and 450 and 452 are reported.
GAP_SECOND = 451


def _text_netvar(window: Any, *, complete_only: bool = False) -> float:
    """By hand: a tile's mean z_net(t)² over the seconds some egg reports (amendment 2026-12-08,
    eighth entry), z_net(t) = Σ_e (x − 100)/√50 over the N(t) eggs reporting, over √N(t). With
    ``complete_only``, over the seconds of its complete τ-second sub-paths instead, as its §5.1
    feature reads it."""
    valid = np.asarray(window.valid_mask)
    n = valid.sum(axis=1)
    x = np.asarray(window.trial_sums, dtype=np.float64)
    total = np.where(valid, (x - 100.0) / np.sqrt(50.0), 0.0).sum(axis=1)
    some = n > 0
    if complete_only:
        some = np.repeat(some.reshape(-1, TAU).all(axis=1), TAU)
    return float(np.mean((total[some] / np.sqrt(n[some])) ** 2))


def test_a_blocks_netvars_read_the_seconds_some_egg_reports(setting: dict[str, Any]) -> None:
    """Amendment 2026-12-08, eighth entry, decided as drafted on 2026-12-09: a kept tile with a
    second no egg reports enters S "as that admission admits it, its netvar the mean of z_net(t)²
    over the seconds some egg reports". Every tile here is read with :data:`GAP_SECOND` reported
    by no egg, through the run's own window source, so its neighbours 450 and 452 sit in a
    sub-path that is not complete. Oracle: each kept tile's netvar by hand from its cells, summed
    and averaged per schedule; and the reading over the complete sub-paths, the tile's feature's,
    which the blocks are not. Until 2026-12-10 the blocks held no netvars and S read the
    feature's (review round 3)."""
    from dataclasses import replace

    d = setting["dir"]

    def gapped(start: datetime, duration: int) -> Any:
        window = build_window(d, start, duration)
        valid, x = np.array(window.valid_mask), np.array(window.trial_sums)
        valid[GAP_SECOND], x[GAP_SECOND] = False, np.nan
        return replace(window, trial_sums=x, valid_mask=valid)

    blocks = pp.prepare_period_blocks(
        None,
        setting["registry"],
        [1, 2, 3, 4, 5, 6],
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
        window_of=gapped,
    )
    assert blocks.event_ids == setting["blocks"].event_ids
    assert blocks.netvars is not None
    shape = (len(blocks.event_ids), 6)
    sums, text, complete_only = np.zeros(shape), np.zeros(shape), np.zeros(shape)
    for b, (starts, weeks, keep) in enumerate(
        zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
    ):
        for j, schedule in enumerate([starts, *(pr.moved(starts, k) for k in weeks)]):
            windows = [gapped(t, 900) for t, k in zip(schedule, keep, strict=True) if k]
            values = [_text_netvar(w) for w in windows]
            sums[b, j], text[b, j] = np.sum(values), np.mean(values)
            complete_only[b, j] = np.mean([_text_netvar(w, complete_only=True) for w in windows])
    np.testing.assert_allclose(blocks.netvars, sums, rtol=1e-12)
    np.testing.assert_allclose(blocks.schedule_netvars(), text, rtol=1e-12)
    # The premise: the two readings differ here, at every schedule.
    assert np.all(np.abs(text - complete_only) > 1e-9 * text)


def test_an_arms_blocks_hold_the_arms_own_netvars(
    setting: dict[str, Any], flagged: dict[str, Any]
) -> None:
    """§8's arm re-reads every kept tile, so its netvars are its trials' and not the primary's
    carried over. Oracle: each kept tile's netvar by hand on the arm's trials."""
    blocks = setting["blocks"]
    arm = pp.period_arm_blocks(blocks, flagged["some"], arm="out_of_bound_excluded", tau=TAU)
    assert arm.netvars is not None and blocks.netvars is not None
    for b, (starts, weeks, keep) in enumerate(
        zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
    ):
        for j, schedule in enumerate([starts, *(pr.moved(starts, k) for k in weeks)]):
            want = sum(
                _text_netvar(build_window(flagged["some"], t, 900).without_out_of_bound())
                for t, k in zip(schedule, keep, strict=True)
                if k
            )
            np.testing.assert_allclose(arm.netvars[b, j], want, rtol=1e-12)
    assert not np.allclose(arm.netvars, blocks.netvars)


def test_the_reading_is_the_rule_on_the_sums_at_the_selected_c(setting: dict[str, Any]) -> None:
    blocks = setting["blocks"]
    got = pp.period_reading(blocks, c_phi=0.5, n_permutations=99, exploratory_reason=REASON)
    want = pr.run_period_test(
        blocks.sums.at_c(0.5, depth=5), depth=5, n_permutations=99, exploratory_reason=REASON
    )
    assert got == want


def test_the_locus_reads_one_row_a_schedule(setting: dict[str, Any]) -> None:
    result = pp.period_locus_result(
        setting["blocks"], c_phi=0.5, n_permutations=99, tau=TAU, exploratory_reason=REASON
    )
    blocks = setting["blocks"]
    assert (result.n_event_paths, result.n_baseline_paths) == (3, 15)
    # Oracle: Test B's own entry point on each schedule's mean tile feature, assembled by hand.
    from gcpsig.supervised.test_b import run_test_b_on_features

    rows = [blocks.sums.sums[b] / blocks.sums.n_tiles[b] for b in range(3)]
    want = run_test_b_on_features(
        np.stack([r[0] for r in rows]),
        np.concatenate([r[1:] for r in rows]),
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        B=99,
        seed=None,
        exploratory_reason=REASON,
        tau=TAU,
    )
    assert result.level_share == want.level_share
    assert result.odd_share == want.odd_share


def test_test_d_reads_the_pair_under_each_of_the_twelve(setting: dict[str, Any]) -> None:
    out = pp.period_test_d(
        setting["dir"],
        setting["blocks"],
        setting["registry"],
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
        c_phi=0.5,
        n_permutations=99,
        exploratory_reason=REASON,
    )
    assert tuple(out) == PERTURBATION_LABELS
    assert all(0.0 < move.p_pair <= 1.0 for move in out.values())
    # By hand, three positions of three blocks stand unmoved. Half an hour later event 1's week −1
    # shadow tile lands on event 7 and its block leaves. A quarter or half an hour later event 2's
    # first shadow tile clears the sparse quarter hour, but that position is one the unperturbed
    # reading dropped, so it stays out and the block keeps its one position (amendment 2026-12-08,
    # twelfth entry, the owner's decision of 2026-12-08, item 5(a)). Until then these read (2, 3)
    # and (3, 4): the dropped position came back.
    assert (out["start+1800s"].n_blocks, out["start+1800s"].n_positions) == (2, 2)
    assert (out["start+900s"].n_blocks, out["start+900s"].n_positions) == (3, 3)
    # Halved about its centre, event 2's first shadow tile stays inside the sparse quarter hour.
    assert (out["duration*0.5"].n_blocks, out["duration*0.5"].n_positions) == (3, 3)


def test_test_ds_pair_is_the_rule_on_the_moved_tiles_built_directly(
    setting: dict[str, Any],
) -> None:
    """Oracle: the moved tiles' features built through ``build_window`` at the positions worked out
    by hand for ``duration*0.5`` (450 s about each tile's centre), then the rule's own test."""
    out = pp.period_test_d(
        setting["dir"],
        setting["blocks"],
        setting["registry"],
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
        c_phi=0.5,
        n_permutations=99,
        exploratory_reason=REASON,
    )
    blocks, d = setting["blocks"], setting["dir"]
    kept_by_hand = [[0], [1], [0]]
    feats = []
    for b, starts in enumerate(blocks.tile_starts):
        rows = []
        for week in (0, *blocks.weeks[b]):
            rows.append(
                [
                    window_feature(
                        build_window(d, starts[i] + timedelta(weeks=week, seconds=225), 450),
                        tau=TAU,
                        depth=5,
                    )
                    for i in kept_by_hand[b]
                ]
            )
        feats.append(np.asarray(rows))
    want = pr.run_period_test(
        pr.block_sums(feats, pr.feature_groups(5)).at_c(0.5, depth=5),
        depth=5,
        n_permutations=99,
        exploratory_reason=REASON,
    )
    assert out["duration*0.5"].p_pair == want.p_pair


def test_a_position_the_unperturbed_reading_dropped_is_moved_under_no_perturbation(
    readmitting: dict[str, Any],
) -> None:
    """Round 1's measured case (invariants I1), through Test D's entry point.

    §6.4 under two rules, the owner's decision of 2026-12-08, item 5(a) (amendment 2026-12-08,
    twelfth entry): each perturbation moves only the positions the unperturbed reading keeps, as the
    central rule's perturbations read only the events its unperturbed contrast holds.

    Oracles: the shape is shown live first, by §4.2's bar and §5.1's sub-path read on the index
    (``period_rule.tile_passes``): event 2's first position fails unperturbed, at its week −1
    shadow, and every one of its six moved tiles passes under ``start+60s``, ``duration*0.75`` and
    ``duration*1.25``. So a perturbation admitting afresh reads four positions there, as it did
    until 2026-12-09 (p 0.498 against 0.896 confined at +60 s, 999 permutations). Then the pair's
    p at +60 s against the rule run on the moved tiles' features built directly through
    ``build_window`` at the positions kept by hand, as the unperturbed reading keeps them.
    """
    blocks, index, d = readmitting["blocks"], readmitting["index"], readmitting["dir"]
    assert blocks.event_ids == (1, 2, 3)
    assert [k.tolist() for k in blocks.kept] == [[True], [False, True], [True]]
    first = blocks.tile_starts[1][0]
    shadows = [first, *(first + timedelta(weeks=k) for k in blocks.weeks[1])]

    def passes(start: datetime, duration: int) -> bool:
        return pr.tile_passes(index.window(start, duration), tau=TAU)

    assert not passes(first - timedelta(weeks=1), 900)
    readmitting_labels = ("start+60s", "duration*0.75", "duration*1.25")
    for label in readmitting_labels:
        assert all(passes(*pp.moved_span(t, label)) for t in shadows), label
    out = pp.period_test_d(
        d,
        blocks,
        readmitting["registry"],
        index=index,
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
        c_phi=0.5,
        n_permutations=999,
        exploratory_reason=REASON,
    )
    from gcpsig.supervised.test_d import ROBUSTNESS_LABELS

    assert set(readmitting_labels) < set(ROBUSTNESS_LABELS)
    for label in ROBUSTNESS_LABELS:
        assert (out[label].n_blocks, out[label].n_positions) == (3, 3), label
    kept_by_hand = [[0], [1], [0]]
    feats = []
    for b, starts in enumerate(blocks.tile_starts):
        feats.append(
            np.asarray(
                [
                    [
                        window_feature(
                            build_window(d, starts[i] + timedelta(weeks=week, seconds=60), 900),
                            tau=TAU,
                            depth=5,
                        )
                        for i in kept_by_hand[b]
                    ]
                    for week in (0, *blocks.weeks[b])
                ]
            )
        )
    want = pr.run_period_test(
        pr.block_sums(feats, pr.feature_groups(5)).at_c(0.5, depth=5),
        depth=5,
        n_permutations=999,
        exploratory_reason=REASON,
    )
    # Not equality: three blocks give the permutations few distinct statistics, so ties are many,
    # and the oracle's squared norms differ from the module's by rounding alone (5.7e-14, the
    # summation order), which moved one tie: 0.902 here against the module's 0.896 (measured
    # 2026-12-09). The defect moves the p by 0.40 (to 0.498), twenty times this tolerance.
    assert out["start+60s"].p_pair == pytest.approx(want.p_pair, abs=0.02)


@pytest.mark.parametrize("label", PERTURBATION_LABELS)
def test_a_moved_tile_is_where_test_d_moves_a_window(setting: dict[str, Any], label: str) -> None:
    """Oracle: Test D's own span of a 900-s window at the tile's start (``test_d._perturbed_span``,
    what Test D reads before it re-slices), not a restatement of its anchor. Until round 1 (reuse
    R1) this pin typed ``anchor="centre"`` itself and the tiles re-typed it too, so Test D's anchor
    changed alone left every period test green; now the tiles must move as Test D's windows do."""
    from gcpsig.supervised import test_d

    start = _t(2007, 3, 5, 12)
    window = build_window(setting["dir"], start, 900)
    kind, magnitude = test_d.perturbation_spec(label)
    assert pp.moved_span(start, label) == test_d._perturbed_span(window, kind, magnitude)


def test_a_moved_shadow_tile_on_registered_time_is_refused_and_an_event_tile_is_not(
    setting: dict[str, Any],
) -> None:
    occupancy = registered_occupancy(setting["registry"])
    common: dict[str, Any] = {
        "occupancy": occupancy,
        "index": setting["index"],
        "first_day": FIRST,
        "last_day": LAST,
        "tau": TAU,
    }
    on_event_1 = (_t(2007, 3, 5, 11, 50), 900)
    assert not pp._moved_admitted(on_event_1, shadow=True, **common)
    assert pp._moved_admitted(on_event_1, shadow=False, **common)
    clear = (_t(2007, 3, 5, 11, 45), 900)
    assert pp._moved_admitted(clear, shadow=True, **common)


def test_a_moved_tile_off_the_held_days_or_the_index_is_refused(setting: dict[str, Any]) -> None:
    occupancy = registered_occupancy(setting["registry"])
    common: dict[str, Any] = {
        "occupancy": occupancy,
        "index": setting["index"],
        "first_day": FIRST,
        "last_day": LAST,
        "tau": TAU,
    }
    eve = datetime(MISSING.year, MISSING.month, MISSING.day, tzinfo=UTC)
    # Ten seconds into the missing day: its null cells alone stay under §4.2's bar.
    assert not pp._moved_admitted((eve - timedelta(seconds=890), 900), shadow=True, **common)
    assert pp._moved_admitted((eve - timedelta(seconds=900), 900), shadow=True, **common)
    start = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)
    assert not pp._moved_admitted((start - timedelta(seconds=60), 900), shadow=False, **common)


def test_no_event_keeping_a_position_is_refused(setting: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        pp.prepare_period_blocks(
            setting["dir"],
            setting["registry"],
            [4, 5],
            index=setting["index"],
            first_day=FIRST,
            last_day=LAST,
            tau=TAU,
        )


def test_a_moved_tile_reading_another_sets_day_is_refused() -> None:
    """An index over both sides of the main set's first midnight, every cell valid: only §4.3's
    set rule can refuse the tile that crosses it."""
    from gcpsig.eventset.index import ArchiveIndex, DayCells
    from gcpsig.eventset.matching import Occupancy

    cells = np.packbits(np.ones((3, 86_400), dtype=bool), axis=1)
    days = {
        d: DayCells(day=d, egg_ids=(1, 2, 3), packed=cells)
        for d in (date(1999, 12, 31), date(2000, 1, 1))
    }
    index = ArchiveIndex(first_day=date(1999, 12, 31), last_day=date(2000, 1, 1), days=days)
    common: dict[str, Any] = {
        "occupancy": Occupancy(),
        "index": index,
        "first_day": date(1999, 12, 31),
        "last_day": date(2000, 1, 1),
        "tau": TAU,
    }
    midnight = datetime(2000, 1, 1, tzinfo=UTC)
    assert not pp._moved_admitted((midnight - timedelta(seconds=10), 900), shadow=True, **common)
    assert pp._moved_admitted((midnight, 900), shadow=True, **common)


def test_the_test_c_contrast_holds_one_row_a_schedule_owned_by_its_event(
    setting: dict[str, Any],
) -> None:
    blocks = setting["blocks"]
    contrast = pp.period_test_c_contrast(blocks)
    means = blocks.sums.schedule_means()
    assert contrast.arm == "period"
    assert contrast.event_ids == (1, 2, 3)
    assert contrast.baseline_event_ids == (1,) * 5 + (2,) * 5 + (3,) * 5
    np.testing.assert_array_equal(contrast.events, means[:, 0, :])
    for b in range(3):
        np.testing.assert_array_equal(contrast.baselines[5 * b : 5 * b + 5], means[b, 1:, :])
    events, baselines = contrast.at_depth(5)
    assert events.shape == (3, 1364) and baselines.shape == (15, 1364)


# ---------------------------------------------------------------------------------------------
# §6.8.6's gate on the archive (amendments 2026-11-25 and 2026-11-26)
# ---------------------------------------------------------------------------------------------

from gcpsig.alternatives.timing_archive import data_handling_feature, from_window  # noqa: E402
from gcpsig.controls import period_gate as pgate  # noqa: E402
from gcpsig.supervised.phase3 import gate as gm  # noqa: E402
from gcpsig.supervised.phase3.run import Phase3Config  # noqa: E402

GATE_CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=1e-9,
    period_floor_flip=1e-9,
    period_auc_floor=0.5241,
    B=99,
    exploratory_reason=REASON,
)


def test_an_eggs_share_is_its_share_of_the_valid_cells(setting: dict[str, Any]) -> None:
    """Oracle: each window built from the archive, its valid cells counted egg by egg."""
    spans = [(_t(2007, 3, 5, 12), 900), (_t(2007, 3, 7, 9, 15), 900)]
    windows = [build_window(setting["dir"], s, d) for s, d in spans]
    total = sum(int(w.valid_mask.sum()) for w in windows)
    for egg in (1, 2, 3):
        mine = sum(int(w.valid_mask[:, w.egg_ids.index(egg)].sum()) for w in windows)
        assert gm.cell_share(setting["index"], egg, spans) == pytest.approx(mine / total)


def test_integrity_metrics_are_the_mean_of_each_windows_three(setting: dict[str, Any]) -> None:
    spans = [(_t(2007, 3, 5, 12), 900), (_t(2007, 2, 28, 9), 900)]
    rows = [
        data_handling_feature(from_window(build_window(setting["dir"], s, d))) for s, d in spans
    ]
    np.testing.assert_allclose(gm.integrity_metrics(setting["dir"], spans), np.mean(rows, axis=0))


def test_each_leave_out_draws_its_own_matching_stream() -> None:
    one = gm.gate_rng(GATE_CONFIG, 1).integers(0, 2**31, size=4)
    assert np.array_equal(one, gm.gate_rng(GATE_CONFIG, 1).integers(0, 2**31, size=4))
    assert not np.array_equal(one, gm.gate_rng(GATE_CONFIG, 2).integers(0, 2**31, size=4))


def test_the_period_gate_reads_each_eggs_blocks_rebuilt_without_it(setting: dict[str, Any]) -> None:
    """Oracle: the blocks prepared from the index and the windows without the egg."""
    blocks = setting["blocks"]
    report = gm.period_gate_on_archive(
        setting["dir"],
        setting["registry"],
        blocks,
        "keep",
        GATE_CONFIG,
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
    )
    assert report.es_full == pytest.approx(
        pgate.half_statistic(blocks.sums.at_c(0.5, depth=5), "keep", depth=5)
    )
    by_name = {s.name: s for s in report.subsets}
    for egg in (1, 2, 3):
        reduced = setting["index"].without_egg(egg)
        rebuilt = pp.prepare_period_blocks(
            setting["dir"],
            setting["registry"],
            blocks.event_ids,
            index=reduced,
            first_day=FIRST,
            last_day=LAST,
            tau=TAU,
            excluded_eggs=reduced.excluded_eggs,
        )
        want = pgate.half_statistic(rebuilt.sums.at_c(0.5, depth=5), "keep", depth=5)
        assert by_name[f"egg-{egg}"].es_without == pytest.approx(want)
        kept = [
            (t, 900)
            for b in range(3)
            for t, k in zip(blocks.tile_starts[b], blocks.kept[b], strict=True)
            if k
        ]
        assert by_name[f"egg-{egg}"].event_window_share == pytest.approx(
            gm.cell_share(setting["index"], egg, kept)
        )
    # Without egg 1, event 3's only tile is over §4.2's bar, so its block leaves the egg's re-run.
    without_one = pp.prepare_period_blocks(
        setting["dir"],
        setting["registry"],
        blocks.event_ids,
        index=setting["index"].without_egg(1),
        first_day=FIRST,
        last_day=LAST,
        tau=TAU,
        excluded_eggs=setting["index"].without_egg(1).excluded_eggs,
    )
    assert without_one.event_ids == (1, 2) and without_one.left == {3: "no_kept_position"}
    # Every event is in 2007, so leaving the year out leaves none: nothing is left of the effect.
    assert by_name["year-2007"].es_without == 0.0
    assert by_name["year-2007"].event_window_share == 1.0


def test_an_events_count_is_its_mean_active_eggs_over_its_tiles(setting: dict[str, Any]) -> None:
    """Three eggs report in every tile; on an index without one, two do."""
    spans = [(_t(2007, 3, 5, 12), 900), (_t(2007, 3, 7, 9), 900)]
    assert gm.mean_active_eggs(setting["index"], spans) == 3.0
    assert gm.mean_active_eggs(setting["index"].without_egg(2), spans) == 2.0


# --- §8's arms on the period rule (amendment 2026-11-26, second entry) -------------------------


def _flag(source: Any, target: Any, rule: Any) -> None:
    """Copy the archive one day at a time, ``out_of_bound`` set where ``rule`` holds."""
    reader = pq.ParquetFile(source / "2007.parquet")
    writer = pq.ParquetWriter(target / "2007.parquet", PARQUET_SCHEMA)
    for i in range(reader.num_row_groups):
        table = reader.read_row_group(i)
        flags = rule(table.column("timestamp").to_pandas(), table.column("trial_sum").to_numpy())
        writer.write_table(
            table.set_column(
                table.schema.get_field_index("out_of_bound"),
                "out_of_bound",
                pa.array(np.asarray(flags, dtype=bool)),
            )
        )
    writer.close()


@pytest.fixture(scope="module")
def flagged(setting: dict[str, Any], tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The archive with every trial of 110 or more flagged, and one with event 1's tile all flagged."""
    some = tmp_path_factory.mktemp("flagged_some")
    _flag(setting["dir"], some, lambda ts, x: x >= 110)
    tile = tmp_path_factory.mktemp("flagged_tile")
    lo, hi = pd.Timestamp(_t(2007, 3, 5, 12)), pd.Timestamp(_t(2007, 3, 5, 12, 15))
    _flag(setting["dir"], tile, lambda ts, x: ((ts >= lo) & (ts < hi)).to_numpy())
    return {"some": some, "tile": tile}


def _arm_oracle(blocks: Any, directory: Any, *, remove: bool) -> list[np.ndarray]:
    out = []
    for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        rows = []
        for s in schedules:
            total: Any = 0.0
            for t, k in zip(s, keep, strict=True):
                if k:
                    w = build_window(directory, t, 900)
                    total = total + window_feature(
                        w.without_out_of_bound() if remove else w, tau=TAU, depth=5
                    )
            rows.append(total)
        out.append(np.stack(rows))
    return out


def test_an_arms_blocks_are_the_primarys_positions_with_the_arms_trials(
    setting: dict[str, Any], flagged: dict[str, Any]
) -> None:
    blocks = setting["blocks"]
    arm = pp.period_arm_blocks(blocks, flagged["some"], arm="out_of_bound_excluded", tau=TAU)
    assert arm.event_ids == blocks.event_ids and arm.weeks == blocks.weeks
    assert all(np.array_equal(a, b) for a, b in zip(arm.kept, blocks.kept, strict=True))
    assert np.array_equal(arm.sums.n_tiles, blocks.sums.n_tiles)
    oracle = _arm_oracle(blocks, flagged["some"], remove=True)
    for got, want in zip(arm.sums.sums, oracle, strict=True):
        np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-15)
    # The removal mattered: the arm's sums are not the primary's.
    assert not np.allclose(arm.sums.sums, blocks.sums.sums)


def test_the_error_list_arm_reads_its_own_archive_with_out_of_bound_trials_kept(
    setting: dict[str, Any], flagged: dict[str, Any]
) -> None:
    """The flagged copy holds the primary's trials: kept, they give the primary's sums."""
    blocks = setting["blocks"]
    arm = pp.period_arm_blocks(blocks, flagged["some"], arm="error_list", tau=TAU)
    np.testing.assert_allclose(arm.sums.sums, blocks.sums.sums, rtol=1e-12, atol=1e-15)
    np.testing.assert_allclose(arm.sums.squares, blocks.sums.squares, rtol=1e-12, atol=1e-15)


def test_a_tile_the_arms_removal_empties_refuses_the_arms_run(
    setting: dict[str, Any], flagged: dict[str, Any]
) -> None:
    """§8's refusal at a tile: the protocol's outcome, naming the tile it met (2026-12-06), in
    the arm-refusal family; the primary analysis on the same tile is an error, not a refusal.
    Oracle: the fixture's one emptied tile, event 1's at 12:00 on 5 March."""
    from gcpsig.supervised.phase3.features import ArmLeftNoSubpathError, ArmRunRefusedError

    with pytest.raises(ArmLeftNoSubpathError) as refused:
        pp.period_arm_blocks(
            setting["blocks"], flagged["tile"], arm="out_of_bound_excluded", tau=TAU
        )
    assert isinstance(refused.value, ArmRunRefusedError)
    assert (refused.value.arm, refused.value.unit, refused.value.tau) == (
        "out_of_bound_excluded",
        "tile",
        TAU,
    )
    assert refused.value.start == _t(2007, 3, 5, 12).isoformat()
    with pytest.raises(ValueError) as primary:
        pp.period_arm_blocks(setting["blocks"], flagged["tile"], arm="primary", tau=TAU)
    assert not isinstance(primary.value, ArmRunRefusedError)


def test_an_arms_test_c_contrast_is_grouped_by_event_as_the_headlines_is(
    setting: dict[str, Any],
) -> None:
    from gcpsig.supervised.phase3.run import (
        groups_for_test_c,
        is_period_contrast,
        period_arm_name,
    )

    name = period_arm_name("error_list")
    contrast = pp.period_test_c_contrast(setting["blocks"], arm=name)
    assert contrast.arm == name == "period_error_list"
    assert groups_for_test_c(contrast) == (
        contrast.event_ids,
        contrast.baseline_event_ids,
    )
    assert is_period_contrast("period") and is_period_contrast(name)
    assert not is_period_contrast("error_list") and not is_period_contrast("primary")


# --- The inline kept-position rule against the registered reference (owner, 2026-12-06) --------
#
# ``prepare_period_blocks`` writes §5.3's position rule inline; ``period_rule.kept_positions`` is
# the registered reference, which no production path calls. These tests tie the two together on
# built cells, so a change to either that the other does not share fails here.

#: A Wednesday: the long event's day. The archive holds only Wednesdays, 07:00 to 12:00.
LONG_DAY = date(2007, 3, 14)
LONG_FIRST, LONG_LAST = LONG_DAY - timedelta(weeks=6), LONG_DAY + timedelta(weeks=6)
#: Week +1 (21 March) is not held, so both events' shadows are weeks −1, −2, +2, −3 and +3.
LONG_WEEKS = (-1, -2, 2, -3, 3)
LONG_HOURS = (7 * 3600, 12 * 3600)
#: The faults, by (week, first second of the day, last second + 1, kind). The long event's
#: position i is its tile at 08:00 + 15 i minutes; schedule j is the event at 0, then LONG_WEEKS
#: in order. Every failing tile but the every-tenth one keeps complete sub-paths at both τ_s, so
#: a miswritten rule that kept it would still build its feature and be caught by the comparison,
#: not by the feature builder's own refusal.
LONG_FAULTS = (
    (0, 8 * 3600 + 900, 8 * 3600 + 1800, "sparse"),  # long position 1, the event's own tile
    (-2, 8 * 3600 + 2700, 9 * 3600, "sparse"),  # long position 3, one shadow's (j = 2)
    (3, 9 * 3600 + 1350, 9 * 3600 + 1800, "absent"),  # long position 5's last half, j = 5
    (0, 9 * 3600 + 1800, 9 * 3600 + 2700, "every_tenth"),  # long position 6, at τ_s = 10 only
    (-1, 10 * 3600 + 900, 10 * 3600 + 1800, "sparse"),  # long position 9, the last, j = 1
    (2, 11 * 3600, 11 * 3600 + 900, "sparse"),  # the two-window event's position 0, j = 3
    (-3, 11 * 3600 + 2700, 12 * 3600, "absent"),  # its position 2's last third, j = 4
)
LONG_EVENTS = (
    # Ten tiles, 08:00 to 10:30.
    _event(11, [(datetime(2007, 3, 14, 8, tzinfo=UTC), 9_000)]),
    # Two windows: one tile at 11:00, two at 11:20 and 11:35.
    _event(
        12,
        [
            (datetime(2007, 3, 14, 11, tzinfo=UTC), 900),
            (datetime(2007, 3, 14, 11, 20, tzinfo=UTC), 1_800),
        ],
    ),
)
#: By hand from LONG_FAULTS: a 50%-valid tile is half null, a tile with its last half or third
#: absent at least that null, each over §4.2's 30% bar; the every-tenth tile is 10% null with every
#: disjoint 10-second sub-path broken and its 3-second ones not.
LONG_KEPT_BY_HAND = {
    3: ([1, 0, 1, 0, 1, 0, 1, 1, 1, 0], [0, 1, 0]),
    10: ([1, 0, 1, 0, 1, 0, 0, 1, 1, 0], [0, 1, 0]),
}


@pytest.fixture(scope="module")
def long_setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("long_archive")
    rng = np.random.default_rng(11)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    lo, hi = LONG_HOURS
    for week in range(-6, 7):
        if week == 1:
            continue
        day = LONG_DAY + timedelta(weeks=week)
        valid = rng.random((hi - lo, 3)) < 0.98
        for fault_week, first, stop, kind in LONG_FAULTS:
            if fault_week != week:
                continue
            span = slice(first - lo, stop - lo)
            if kind == "sparse":
                valid[span] = rng.random((stop - first, 3)) < 0.5
            elif kind == "absent":
                valid[span] = False
            else:
                valid[span][np.arange(first, stop) % 10 == 0] = False
        t, e = np.nonzero(valid)
        seconds = pd.date_range(
            pd.Timestamp(day, tz="UTC") + pd.Timedelta(seconds=lo), periods=hi - lo, freq="s"
        )
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(seconds[t]),
                    "egg_id": np.asarray((1, 2, 3), dtype=np.int32)[e],
                    "trial_sum": rng.binomial(200, 0.5, size=t.size).astype(np.float32),
                    "out_of_bound": np.zeros(t.size, dtype=bool),
                    "rotten": np.zeros(t.size, dtype=bool),
                },
                schema=PARQUET_SCHEMA,
            )
        )
    writer.close()
    registry = EventRegistry(events=LONG_EVENTS)
    return {"dir": d, "registry": registry, "index": build_archive_index(d, LONG_FIRST, LONG_LAST)}


def _block_cells(setting: dict[str, Any], event_id: int) -> tuple[tuple[int, ...], list[Any]]:
    """Each schedule's tile cells, the schedule and shadows derived from the registry, not the
    blocks under test: ``cells[j][i]`` is schedule j's tile i, the event's at j = 0."""
    registry, index = setting["registry"], setting["index"]
    event = next(e for e in registry.events if e.id == event_id)
    starts = pr.schedule_tile_starts(event.windows)
    weeks = pr.shadow_weeks(starts, occupancy=registered_occupancy(registry), held_days=index.days)
    assert weeks is not None
    schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
    return weeks, [[index.window(t, pr.TILE_SECONDS) for t in s] for s in schedules]


@pytest.mark.parametrize("tau", sorted(LONG_KEPT_BY_HAND))
def test_phase_3s_kept_positions_are_the_registered_references(
    long_setting: dict[str, Any], tau: int
) -> None:
    """Oracles: :func:`period_rule.kept_positions` on the blocks' cells read from the index, and
    the mask worked by hand from the faults placed in the archive.

    A rule that dropped §5.1's half would keep the every-tenth tile at τ_s = 10, whose feature
    cannot be built, so ``prepare_period_blocks`` refuses before the comparison runs: that mutant
    is caught by the refusal, the others by the comparison.
    """
    blocks = pp.prepare_period_blocks(
        long_setting["dir"],
        long_setting["registry"],
        [11, 12],
        index=long_setting["index"],
        first_day=LONG_FIRST,
        last_day=LONG_LAST,
        tau=tau,
    )
    assert blocks.event_ids == (11, 12) and blocks.left == {}
    for b, event_id in enumerate(blocks.event_ids):
        weeks, cells = _block_cells(long_setting, event_id)
        assert weeks == blocks.weeks[b] == LONG_WEEKS
        reference = pr.kept_positions(cells, tau=tau)
        np.testing.assert_array_equal(blocks.kept[b], reference)
        np.testing.assert_array_equal(reference, np.asarray(LONG_KEPT_BY_HAND[tau][b], dtype=bool))
        assert blocks.sums.n_tiles[b] == int(reference.sum())


def test_the_long_fixture_tells_the_position_rules_mutants_apart(
    long_setting: dict[str, Any],
) -> None:
    """The fixture is not saturated: each plausible miswriting of the rule gives a different mask
    on the long event's cells, so the test above can tell it from the rule. Keep it that way."""
    from gcpsig.eventset.admission import exceeds_null_bar

    _, cells = _block_cells(long_setting, 11)
    for tau in LONG_KEPT_BY_HAND:
        right = pr.kept_positions(cells, tau=tau)
        passes = np.asarray([[pr.tile_passes(c, tau=tau) for c in s] for s in cells])
        assert not np.array_equal(passes.any(axis=0), right)  # any schedule, not every one
        assert not np.array_equal(passes[0], right)  # the event's tiles alone
        assert not np.array_equal(passes[1:].all(axis=0), right)  # the shadows alone
        assert not np.array_equal(passes[:-1].all(axis=0), right)  # the last shadow dropped
    bar_only = np.asarray([[not exceeds_null_bar(c) for c in s] for s in cells]).all(axis=0)
    assert not np.array_equal(bar_only, pr.kept_positions(cells, tau=10))  # §5.1's half dropped
    assert not np.array_equal(pr.kept_positions(cells, tau=3), pr.kept_positions(cells, tau=10))
