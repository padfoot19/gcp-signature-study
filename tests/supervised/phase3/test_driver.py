"""Phase 3 end to end on a synthetic archive: prepare, Test C's blocks, run, and the record.

Oracles: a second ``prepare_phase3`` on the same inputs (Test C's blocks are composed against a
recomputed contrast, so preparing must be deterministic); ``compose_label_permutation`` (the
record's Test C p and interval must be the blocks' own); ``phase3_verdict`` on the record's own zones; and the
record's provenance as ``write_phase3_record`` states it.
"""

from __future__ import annotations

import json
from dataclasses import replace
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
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.driver import prepare_phase3, run_phase3
from gcpsig.supervised.phase3.run import Phase3Config, headline_test_c, phase3_verdict

#: About 17 minutes before the second window rule: Test C's nested CV and Test D's twelve
#: contrasts on a synthetic archive. The rule adds its tiles' features, 2 hours of tiles for each of
#: six schedules an event, under the registered windows and each of Test D's twelve perturbations.
pytestmark = pytest.mark.slow

UTC = timezone.utc
#: Fourteen weeks about the events, so each has six weeks either side for its shadow schedules
#: (§5.3, amendment 2026-11-25, second entry); the central contrasts match within the same span.
FIRST, LAST = date(2007, 1, 22), date(2007, 4, 29)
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
#: Seven weekdays and one repeat (Mondays 5 and 19 March), so each event has free days of its own
#: weekday to match on, and the two Mondays compete for theirs.
EVENT_DAYS = tuple(date(2007, 3, d) for d in (5, 6, 7, 8, 9, 10, 11, 19))
#: A ninth event, 21 March 18:00 to 20:00, whose central 900 s (18:52:30 to 19:07:30) has half its
#: cells null: over §4.2's bar, so it leaves the central contrast for the null stratum, while each
#: tile, a quarter of it in that span, stays under the bar and stays in the second window rule.
SPARSE_EVENT = (date(2007, 3, 21), 18 * 3600)
SPARSE_SECONDS = (18 * 3600 + 3150, 18 * 3600 + 3150 + 900)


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
    day, second = SPARSE_EVENT
    start = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(seconds=second)
    events.append(
        EventRecord(
            id=len(events) + 1,
            asterisk=False,
            description="sparse centre",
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
def setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(2)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        valid = rng.random((86_400, 3)) < 0.98
        if day == SPARSE_EVENT[0]:
            a, b = SPARSE_SECONDS
            valid[a:b] = rng.random((b - a, 3)) < 0.5
        t, e = np.nonzero(valid)
        seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
        trials = rng.binomial(200, 0.5, size=t.size).astype(np.float32)
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(seconds[t]),
                    "egg_id": np.asarray((1, 2, 3), dtype=np.int32)[e],
                    "trial_sum": trials,
                    # About 2% of trials flagged, so §8's out-of-bound arm reads other data than
                    # the primary analysis, which keeps them (the flag is synthetic: §4.2's is
                    # 145 or more and 55 or less).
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
    common: dict[str, Any] = {
        "index": index,
        "first_day": FIRST,
        "last_day": LAST,
        "config": CONFIG,
    }
    prepared = prepare_phase3(d, registry, **common)
    return {"dir": d, "registry": registry, "index": index, "prepared": prepared, "common": common}


def test_preparing_twice_gives_the_same_contrasts(setting: dict[str, Any]) -> None:
    again = prepare_phase3(setting["dir"], setting["registry"], **setting["common"])
    first = setting["prepared"]
    assert {t: rec.contrast_fingerprint(c) for t, c in first.contrasts.items()} == {
        t: rec.contrast_fingerprint(c) for t, c in again.contrasts.items()
    }
    assert rec.contrast_fingerprint(
        first.arms["out_of_bound_excluded"]
    ) == rec.contrast_fingerprint(again.arms["out_of_bound_excluded"])
    assert set(first.contrasts) == {60, 300, 900, 3600}
    assert first.refused_arms == {"error_list": first.refused_arms["error_list"]}


def test_the_run_reads_the_blocks_p_and_its_own_zones(
    setting: dict[str, Any], tmp_path: Path
) -> None:
    prepared = setting["prepared"]
    headline = prepared.contrasts[900]
    blocks = [
        rec.run_permutation_block(headline, CONFIG, b) for b in rec.permutation_blocks(20, 10)
    ]
    observed = headline_test_c(headline, CONFIG).full_signature_auc
    read = rec.compose_label_permutation(
        blocks, contrast=headline, observed_auc=observed, config=CONFIG
    )
    p = read.p
    # The second window rule's Test C contrast, one row a schedule, its blocks permuted within
    # each event (§6.3, amendment 2026-11-25).
    period_contrast = prepared.period_test_c
    period_blocks = [
        rec.run_permutation_block(period_contrast, CONFIG, b)
        for b in rec.permutation_blocks(20, 10)
    ]
    period_observed = headline_test_c(period_contrast, CONFIG).full_signature_auc
    period_read = rec.compose_label_permutation(
        period_blocks, contrast=period_contrast, observed_auc=period_observed, config=CONFIG
    )
    # §8's out-of-bound arm, on both rules (amendment 2026-11-26, second entry): its central and
    # its period Test C contrasts, each read from its own blocks.
    from gcpsig.supervised.phase3.run import period_arm_name

    arm_reads = {}
    for name, contrast in (
        ("out_of_bound_excluded", prepared.arms["out_of_bound_excluded"]),
        (
            period_arm_name("out_of_bound_excluded"),
            prepared.period_arm_test_c["out_of_bound_excluded"],
        ),
    ):
        arm_blocks = [
            rec.run_permutation_block(contrast, CONFIG, b) for b in rec.permutation_blocks(20, 10)
        ]
        arm_reads[name] = rec.compose_label_permutation(
            arm_blocks,
            contrast=contrast,
            observed_auc=headline_test_c(contrast, CONFIG).full_signature_auc,
            config=CONFIG,
        )
    body = run_phase3(
        prepared,
        CONFIG,
        processed_dir=setting["dir"],
        index=setting["index"],
        registry=setting["registry"],
        first_day=FIRST,
        last_day=LAST,
        test_c_reads={"primary": read, "period": period_read, **arm_reads},
    )
    assert body["test_c"]["label_permutation_p"] == p
    # §6.3's interval is the permutation shift on the same blocks (amendment 2026-11-19), and the
    # zone reads it: at p ≥ 0.20 Test C is a clean null whatever the per-fold interval says.
    assert body["test_c"]["interval"] == list(read.interval)
    assert body["test_c"]["interval_rule"].startswith("permutation_shift")
    assert body["test_c"]["chance_consistent"] == (read.interval[0] <= 0.5 <= read.interval[1])
    from gcpsig.supervised.combination import zone_of
    from gcpsig.supervised.test_c import auc_interval_above_chance

    # Test C is zoned on the reading with the smaller p, against that reading's floor and interval.
    decision_c = body["test_c"]["decision"]
    assert body["test_c"]["period"]["label_permutation_p"] == period_read.p
    assert body["test_c"]["period"]["auc"] == period_observed
    assert decision_c["p"] == min(1.0, 2.0 * min(p, period_read.p))
    c_carrier = "central" if p <= period_read.p else "period"
    assert decision_c["carrier"] == c_carrier
    assert decision_c["auc"] == (observed if c_carrier == "central" else period_observed)
    assert decision_c["floor"] == (
        CONFIG.auc_floor if c_carrier == "central" else CONFIG.period_auc_floor
    )
    assert Zone(body["zones"]["C"]) == zone_of(
        decision_c["p"],
        effect_exceeds_threshold=decision_c["auc"] > decision_c["floor"],
        effect_ci_excludes_null=auc_interval_above_chance(decision_c["interval"]),
    )
    assert period_contrast.event_ids == prepared.period.event_ids
    # An event no candidate matches leaves the contrast and is reported (§4.5, the design's step 5).
    unmatched = [
        e for e in body["exclusions"]["900"]["excluded"] if e["rule"] == "no_matched_baseline"
    ]
    assert all(e["event"] not in headline.event_ids for e in unmatched)
    assert len(headline.event_ids) + len(unmatched) == 8
    zones = [Zone(body["zones"][k]) for k in "ABC"]
    assert len(body["test_a_grid"]) == 24
    assert body["arms"]["count"] == len(body["arms"]["rows"])
    assert "error_list" in body["arms"]["not_run"]
    assert {r["arm"] for r in body["arms"]["rows"]} >= {"out_of_bound_excluded"}
    # The arm re-runs both rules as the headline reads them, beside the headline's decision p's:
    # its period blocks are the primary's positions with the flagged trials removed.
    from gcpsig.supervised.phase3 import reports as rp
    from gcpsig.supervised.phase3.period import period_arm_blocks, period_reading

    assert set(prepared.period_arms) == {"out_of_bound_excluded"}
    arm_blocks_ = prepared.period_arms["out_of_bound_excluded"]
    assert arm_blocks_.event_ids == prepared.period.event_ids
    rebuilt_arm = period_arm_blocks(
        prepared.period, setting["dir"], arm="out_of_bound_excluded", tau=3
    )
    np.testing.assert_array_equal(arm_blocks_.sums.sums, rebuilt_arm.sums.sums)
    assert not np.allclose(arm_blocks_.sums.sums, prepared.period.sums.sums)
    np.testing.assert_array_equal(
        prepared.period_arm_test_c["out_of_bound_excluded"].events,
        rebuilt_arm.sums.schedule_means()[:, 0, :],
    )
    arm_period = period_reading(
        rebuilt_arm,
        c_phi=CONFIG.c_phi,
        n_permutations=CONFIG.B,
        exploratory_reason=CONFIG.exploratory_reason,
    )

    arm_rows_ = {r["test"]: r for r in body["arms"]["rows"] if r["arm"] == "out_of_bound_excluded"}
    assert set(arm_rows_) == {"A", "B", "C"}
    arm_events, arm_baselines = prepared.arms["out_of_bound_excluded"].at_depth(5)
    arm_central = rp._headline_test_a(arm_events, arm_baselines, CONFIG)
    pair = arm_period.p_pair
    assert (
        pair != body["period_rule"]["p_pair"]
        or arm_period.statistic_keep != body["period_rule"]["statistic_keep"]
    )
    assert arm_rows_["A"]["p_value"] == min(1.0, 2.0 * min(arm_central.p_value, pair))
    assert arm_rows_["A"]["carrier"] == ("central" if arm_central.p_value <= pair else "period")
    assert arm_rows_["A"]["headline_p"] == body["test_a_decision"]["p"]
    assert arm_rows_["C"]["headline_p"] == body["test_c"]["decision"]["p"]
    arm_c = arm_reads["out_of_bound_excluded"].p
    arm_period_c = arm_reads[period_arm_name("out_of_bound_excluded")].p
    assert arm_rows_["C"]["p_value"] == min(1.0, 2.0 * min(arm_c, arm_period_c))
    assert all(
        r["carrier"] == "central" for r in body["arms"]["rows"] if r["arm"].startswith("active")
    )
    assert body["tau_rung"]["test_a"]["T_seconds"] == 900
    path = tmp_path / "phase3.json"
    doc = rec.write_phase3_record(body, path, config=CONFIG)
    assert json.loads(path.read_text())["verdict"] == body["verdict"]
    assert doc["provenance"]["streams"] == rec.STREAMS
    assert "files" in doc["provenance"]["import_manifest"]
    with pytest.raises(FileExistsError):
        rec.write_phase3_record(body, path, config=CONFIG)
    # The verdict is §7.2's reading of the record's own zones and Test D's robustness, with the
    # carrying rule's locus.
    from gcpsig.supervised.phase3.period import period_locus_result
    from gcpsig.supervised.phase3.run import LOCUS_C, headline_test_b

    locus = (
        headline_test_b(headline, CONFIG, c_phi=LOCUS_C)
        if body["test_b_locus_rule"] == "central"
        else period_locus_result(
            prepared.period,
            c_phi=LOCUS_C,
            n_permutations=CONFIG.B,
            tau=3,
            exploratory_reason=CONFIG.exploratory_reason,
        )
    )
    again = phase3_verdict(*zones, window_robust=body["window_robust"], locus_result=locus)
    assert again.verdict.value == body["verdict"]
    # Test A under the two window rules: twice the smaller p, the carrying reading's zone, and the
    # carrying rule's own p under Test D's four smallest perturbations.
    decision = body["test_a_decision"]
    assert decision["p"] == min(1.0, 2.0 * min(decision["central_p"], decision["period_pair_p"]))
    carrier = "central" if decision["central_p"] <= decision["period_pair_p"] else "period"
    assert body["test_b_locus_rule"] == carrier
    assert decision["period_pair_p"] == body["period_rule"]["p_pair"]
    assert Zone(body["zones"]["A"]) == zone_of(
        decision["p"],
        effect_exceeds_threshold=decision["statistic"] > decision["floor"],
        effect_ci_excludes_null=decision["interval"][0] > 0,
    )
    four = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")
    period_d = body["period_rule"]["test_d"]
    assert len(period_d) == 12
    assert body["window_robust"] == (
        body["test_d"]["is_robust"]
        if carrier == "central"
        else all(period_d[label]["p_pair"] < 0.05 for label in four)
    )
    # Every event has six free weeks either side but Monday 5 March, whose +2 is Monday 19's event.
    # The ninth is in the rule though its central window left the central contrast: the rule reads
    # the plan's events, each by its own positions.
    rule = body["period_rule"]
    assert 9 not in headline.event_ids
    assert rule["events"] == 9 and rule["left"] == {}
    assert rule["tiles"] == 9 * 8
    # §6.8.6's gate ran on the carrying reading, with every pre-named subset re-run.
    from gcpsig.controls.genuineness import GateVerdict

    gate = body["gate"]
    headline_windows = [w for w, _ in prepared.headline_matched]
    assert gate["rule"] == carrier
    assert GateVerdict(gate["verdict"]) in set(GateVerdict)
    names = {row["name"] for row in gate["subsets"]}
    assert names == {
        "egg-1",
        "egg-2",
        "egg-3",
        "year-2007",
        "leverage-decile",
        "count-tertile-1",
        "count-tertile-2",
        "count-tertile-3",
        "integrity-tertile-1",
        "integrity-tertile-2",
        "integrity-tertile-3",
        "integrity-sliver",
    }
    by_name = {row["name"]: row for row in gate["subsets"]}
    assert by_name["year-2007"]["es_without"] == 0.0  # every event is in 2007
    # The cap's disclosure (the owner's decision of 2026-12-03): every subset of a triggering
    # family over 10% of the evidence, by §6.8.6's admissibility typed here; 2007 holds it all.
    by_hand = [
        {"family": row["family"], "name": row["name"], "share": row["share"]}
        for row in gate["subsets"]
        if row["family"] in {"single_egg", "calendar_year", "integrity_sliver"}
        and row["share"] > 0.10
    ]
    assert gate["cap_excluded"] == by_hand
    assert {"family": "calendar_year", "name": "year-2007", "share": 1.0} in by_hand
    # The central rule's gate, run here whichever rule carried the record's: its full statistic
    # is the headline's, and egg 1's leave-out, the first re-run, is the pipeline's own steps on
    # an index without the egg, on the gate's first stream, its windows read without the egg.
    from gcpsig.eventset.admission import admit_windows
    from gcpsig.eventset.matching import match_contrast
    from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
    from gcpsig.supervised.phase3 import gate as gm
    from gcpsig.supervised.phase3.features import contrast_features

    central = gm.central_gate(
        setting["dir"],
        setting["registry"],
        prepared.headline_matched,
        headline,
        prepared.active_eggs,
        CONFIG,
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
    )
    headline_row = next(
        r
        for r in body["test_a_grid"]
        if (r["T_seconds"], r["depth"], r["kernel"]) == (900, 5, "linear")
    )
    assert central.es_full == pytest.approx(headline_row["mmd_squared"])
    assert central.es_floor == CONFIG.effect_threshold
    central_rows = {row.name: row for row in central.subsets}
    assert set(central_rows) == names
    reduced = setting["index"].without_egg(1)
    planned = plan_event_windows(setting["registry"], durations=LOCKED_DURATIONS).of("main", 900)
    admitted = admit_windows(planned, reduced, tau=3)
    matches = match_contrast(
        [(w.t_start, 900) for w in admitted.formal],
        tau=3,
        index=reduced,
        first_day=FIRST,
        last_day=LAST,
        registry=setting["registry"],
        rng=gm.gate_rng(CONFIG, 1),
    )
    kept = [(w, m) for w, m in zip(admitted.formal, matches, strict=True) if m.baselines]
    rebuilt = contrast_features(setting["dir"], kept, tau=3, excluded_eggs=reduced.excluded_eggs)
    assert central_rows["egg-1"].es_without == pytest.approx(gm.effect_size(rebuilt, 0.5))
    spans = [(w.t_start, 900) for w in headline_windows]
    assert central_rows["egg-1"].event_window_share == pytest.approx(
        gm.cell_share(setting["index"], 1, spans)
    )
    assert 0.0 < central_rows["egg-1"].event_window_share < 1.0
    assert central_rows["year-2007"].es_without == 0.0
    weeks = dict(zip(prepared.period.event_ids, prepared.period.weeks, strict=True))
    assert weeks[1] == (-1, 1, -2, -3, 3)
    assert weeks[2] == (-1, 1, -2, 2, -3)


def test_blocks_from_another_contrast_or_with_a_gap_are_refused(setting: dict[str, Any]) -> None:
    headline = setting["prepared"].contrasts[900]
    blocks = [
        rec.run_permutation_block(headline, CONFIG, b) for b in rec.permutation_blocks(20, 10)
    ]
    other = replace(headline, events=headline.events + 1e-9)
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(blocks, contrast=other, observed_auc=0.5, config=CONFIG)
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(
            blocks[:1], contrast=headline, observed_auc=0.5, config=CONFIG
        )
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(
            blocks + blocks[:1], contrast=headline, observed_auc=0.5, config=CONFIG
        )


def test_a_contrast_round_trips_through_its_file(setting: dict[str, Any], tmp_path: Path) -> None:
    headline = setting["prepared"].contrasts[900]
    rec.save_contrast(headline, tmp_path / "c.npz")
    back = rec.load_contrast(tmp_path / "c.npz")
    assert rec.contrast_fingerprint(back) == rec.contrast_fingerprint(headline)
    assert back.echo_event_rows == headline.echo_event_rows
    np.testing.assert_array_equal(back.echo_baselines, headline.echo_baselines)
    with pytest.raises(FileExistsError):
        rec.save_contrast(headline, tmp_path / "c.npz")
