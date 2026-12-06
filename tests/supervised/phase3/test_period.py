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


@pytest.fixture(scope="module")
def setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(5)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        if day != MISSING:
            valid = rng.random((86_400, 3)) < 0.98
            if day == SPARSE[0]:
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
    registry = EventRegistry(events=EVENTS)
    index = build_archive_index(d, FIRST, LAST)
    blocks = pp.prepare_period_blocks(
        d, registry, [1, 2, 3, 4, 5, 6], index=index, first_day=FIRST, last_day=LAST, tau=TAU
    )
    return {"dir": d, "registry": registry, "index": index, "blocks": blocks}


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
    # shadow tile lands on event 7 and its block leaves; event 2's first shadow tile clears the
    # sparse quarter hour, so its block keeps both positions.
    assert (out["start+1800s"].n_blocks, out["start+1800s"].n_positions) == (2, 3)
    assert (out["start+900s"].n_blocks, out["start+900s"].n_positions) == (3, 4)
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


@pytest.mark.parametrize("label", PERTURBATION_LABELS)
def test_a_moved_tile_is_where_window_moves_a_window(setting: dict[str, Any], label: str) -> None:
    start = _t(2007, 3, 5, 12)
    window = build_window(setting["dir"], start, 900)
    from gcpsig.supervised.test_d import perturbation_spec

    kind, magnitude = perturbation_spec(label)
    want = (
        window.start_offset_span(int(magnitude))
        if kind == "start_offset"
        else window.duration_scale_span(magnitude, anchor="centre")
    )
    assert pp.moved_span(start, label) == want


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
