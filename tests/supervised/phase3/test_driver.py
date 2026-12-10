"""Phase 3 end to end on a synthetic archive: prepare, Test C's blocks, run, and the record.

Oracles: a second ``prepare_phase3`` on the same inputs (Test C's blocks are composed against a
recomputed contrast, so preparing must be deterministic); ``compose_label_permutation`` (the
record's Test C p and interval must be the blocks' own); ``phase3_verdict`` on the record's own zones; and the
record's provenance as ``write_phase3_record`` states it.
"""

from __future__ import annotations

import json
from dataclasses import asdict as dataclasses_asdict
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_args

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.index import build_archive_index
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.period_rule import Rule
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3 import reports as rp_strata
from gcpsig.supervised.phase3.driver import NOT_RUN_ERROR_LIST, prepare_phase3, run_phase3
from gcpsig.supervised.phase3.features import ArmLeftNoSubpathError
from gcpsig.supervised.phase3.period import LeftReason
from gcpsig.supervised.phase3.run import Phase3Config, headline_test_c, phase3_verdict
from gcpsig.supervised.test_d import PERTURBATION_LABELS

if TYPE_CHECKING:
    from gcpsig.supervised.main_set_outcome import Phase3RecordReading as MainSetPhase3Reading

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
#: Egg 4 reports Monday to Thursday only, so the events of 5 to 8 and 19 March have four active
#: eggs and §8's stratum [4, 15) runs, while those of 9 to 11 March have three and enter no stratum
#: (amendment 2026-10-08, fourth entry). Over the headline events it holds about a sixth of the
#: cells, so §6.8.6's egg axis keeps no admissible subset (a share in (0, 10%]).
FOURTH_EGG_WEEKDAYS = (0, 1, 2, 3)


def _eggs_on(day: date) -> int:
    return 4 if day.weekday() in FOURTH_EGG_WEEKDAYS else 3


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


#: The hours GCP's error list (as this fixture's error-list archive applies it) marks every egg
#: rotten: event 1's whole window, so §8's error-list arm's removal leaves its central window with
#: no complete sub-path, and §8 refuses the arm's run there.
EMPTIED = (EVENT_DAYS[0], 12 * 3600, 14 * 3600)


@pytest.fixture(scope="module")
def setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The archive; beside it, the same trials with :data:`EMPTIED` marked rotten, as the arm's
    cleaning marks a listed egg (``error_list``)."""
    d = tmp_path_factory.mktemp("archive")
    el = tmp_path_factory.mktemp("error_list")
    rng = np.random.default_rng(2)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    el_writer = pq.ParquetWriter(el / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        n_eggs = _eggs_on(day)
        valid = rng.random((86_400, n_eggs)) < 0.98
        if day == SPARSE_EVENT[0]:
            a, b = SPARSE_SECONDS
            valid[a:b] = rng.random((b - a, n_eggs)) < 0.5
        t, e = np.nonzero(valid)
        seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
        trials = rng.binomial(200, 0.5, size=t.size).astype(np.float32)
        columns = {
            "timestamp": pa.array(seconds[t]),
            "egg_id": np.asarray((1, 2, 3, 4), dtype=np.int32)[e],
            "trial_sum": trials,
            # About 2% of trials flagged, so §8's out-of-bound arm reads other data than
            # the primary analysis, which keeps them (the flag is synthetic: §4.2's is
            # 145 or more and 55 or less).
            "out_of_bound": trials >= 115,
            "rotten": np.zeros(t.size, dtype=bool),
        }
        writer.write_table(pa.table(columns, schema=PARQUET_SCHEMA))
        rotten = (day == EMPTIED[0]) & (t >= EMPTIED[1]) & (t < EMPTIED[2])
        el_writer.write_table(
            pa.table(
                {
                    **columns,
                    "trial_sum": np.where(rotten, np.float32(np.nan), trials),
                    "rotten": rotten,
                },
                schema=PARQUET_SCHEMA,
            )
        )
        day += timedelta(days=1)
    writer.close()
    el_writer.close()
    registry = _registry()
    index = build_archive_index(d, FIRST, LAST)
    common: dict[str, Any] = {
        "index": index,
        "first_day": FIRST,
        "last_day": LAST,
        "config": CONFIG,
    }
    # Given the error-list arm's archive, as a real run given ERROR_LIST is: §8 refuses that arm
    # at event 1's window (test_preparing_twice_gives_the_same_contrasts), and the run's record
    # carries the refusal as the driver makes it.
    prepared = prepare_phase3(d, registry, error_list_dir=el, **common)
    return {
        "dir": d,
        "error_list": el,
        "registry": registry,
        "index": index,
        "prepared": prepared,
        "common": common,
    }


def test_preparing_twice_gives_the_same_contrasts(setting: dict[str, Any]) -> None:
    """The module's preparation was given the error-list arm's archive; the second is given none
    (one more prepare, not two: the contrasts do not read that archive). The contrasts and the
    out-of-bound arm are the same. Given the archive, §8 refuses the error-list arm at the window
    its removal left with no complete sub-path, **refused** and not **not run** (2026-12-06): the
    protocol's outcome on these archives. Given none, the arm is not run, and no arm is refused.
    Oracle: :data:`EMPTIED`, the hours the arm's archive marks rotten, and event 1's headline
    window, which they cover."""
    again = prepare_phase3(setting["dir"], setting["registry"], **setting["common"])
    first = setting["prepared"]
    assert {t: rec.contrast_fingerprint(c) for t, c in first.contrasts.items()} == {
        t: rec.contrast_fingerprint(c) for t, c in again.contrasts.items()
    }
    assert rec.contrast_fingerprint(
        first.arms["out_of_bound_excluded"]
    ) == rec.contrast_fingerprint(again.arms["out_of_bound_excluded"])
    assert set(first.contrasts) == {60, 300, 900, 3600}
    # Given no archive, the error-list arm is not run, and no arm is refused: the out-of-bound
    # arm's removal leaves every window a complete sub-path here.
    assert again.not_run_arms == {"error_list": NOT_RUN_ERROR_LIST}
    assert again.refused_arms == {}
    # Given the arm's archive, the arm is refused at event 1's headline window, which the emptied
    # hours cover, and is neither run nor recorded not run.
    (window,) = [p for p, _ in first.headline_matched if p.event_id == 1]
    day, lo, hi = EMPTIED
    opened = datetime(day.year, day.month, day.day, tzinfo=UTC)
    assert opened + timedelta(seconds=lo) <= window.t_start
    assert window.t_start + timedelta(seconds=window.duration_seconds) <= opened + timedelta(
        seconds=hi
    )
    assert first.not_run_arms == {} and set(first.arms) == {"out_of_bound_excluded"}
    assert set(first.refused_arms) == {"error_list"}
    refusal = first.refused_arms["error_list"]
    assert (refusal["unit"], refusal["start"], refusal["what"]) == (
        "window",
        window.t_start.isoformat(),
        "event 1's window",
    )
    assert "error_list" not in first.period_arms and "error_list" not in first.period_arm_test_c


def report_short_counts(report: dict[str, Any]) -> tuple[int, int, int]:
    """An exclusion report's three cause counts: criterion 5, criterion 6, the draw's order."""
    return (
        report["short_because_of_criterion_5"],
        report["short_because_of_criterion_6"],
        report["short_by_draw_order"],
    )


def test_the_short_causes_decide_nothing(
    setting: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """§4.5's causes are recorded and decide nothing (the owner's decision of 2026-12-09, item
    20 (a)): with every capacity the matcher reads replaced by zero, every contrast, and so every
    baseline and every p computed from them, is the module's. Oracle: the module's preparation,
    at the real capacities. The record's counts are read from what the matcher returned; here
    every capacity is zero, so no window is short because of a criterion or by the draw's order."""
    import gcpsig.eventset.matching as matching

    monkeypatch.setattr(matching, "capacity", lambda starts, duration_seconds: 0)
    zeroed = prepare_phase3(setting["dir"], setting["registry"], **setting["common"])
    first = setting["prepared"]
    assert {t: rec.contrast_fingerprint(c) for t, c in first.contrasts.items()} == {
        t: rec.contrast_fingerprint(c) for t, c in zeroed.contrasts.items()
    }
    assert rec.contrast_fingerprint(first.period_test_c) == rec.contrast_fingerprint(
        zeroed.period_test_c
    )
    for name, arm in first.arms.items():
        assert rec.contrast_fingerprint(arm) == rec.contrast_fingerprint(zeroed.arms[name])
    assert [(p, m.baselines) for p, m in first.headline_matched] == [
        (p, m.baselines) for p, m in zeroed.headline_matched
    ]
    assert all(m.pool_capacity == 0 for _, m in zeroed.headline_matched)
    assert all(report_short_counts(r) == (0, 0, 0) for r in zeroed.exclusions.values())


def test_the_record_lists_the_refused_arm_refused(ran: dict[str, Any]) -> None:
    """The run's record carries the refusal as prepare made it, under "refused", and the arm has
    no row: the table holds the out-of-bound arm's and the strata's rows alone."""
    arms = ran["body"]["arms"]
    assert arms["refused"] == ran["prepared"].refused_arms and set(arms["refused"]) == {
        "error_list"
    }
    assert arms["not_run"] == {}
    assert not any(row["arm"].startswith("error_list") for row in arms["rows"])


@pytest.fixture(scope="module")
def ran(setting: dict[str, Any]) -> dict[str, Any]:
    """Test C's blocks for every contrast, composed, and ``run_phase3``'s body on them."""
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
    return {
        "prepared": prepared,
        "headline": headline,
        "observed": observed,
        "read": read,
        "p": p,
        "period_contrast": period_contrast,
        "period_observed": period_observed,
        "period_read": period_read,
        "arm_reads": arm_reads,
        "body": body,
    }


def test_the_run_reads_the_blocks_p_and_its_own_zones(
    setting: dict[str, Any], ran: dict[str, Any], tmp_path: Path
) -> None:
    from gcpsig.supervised.phase3.run import period_arm_name

    prepared, headline, body = ran["prepared"], ran["headline"], ran["body"]
    observed, read, p = ran["observed"], ran["read"], ran["p"]
    period_contrast, period_observed = ran["period_contrast"], ran["period_observed"]
    period_read, arm_reads = ran["period_read"], ran["arm_reads"]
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
    # The null stratum's unmatched windows are reported under the same rule (round 12, I2); its
    # events are listed beside them, and none is a formal window at this T, so the headline's are
    # the rest.
    stratum_events = body["exclusions"]["900"]["null_stratum_events"]
    unmatched = [
        e
        for e in body["exclusions"]["900"]["excluded"]
        if e["rule"] == "no_matched_baseline" and e["event"] not in stratum_events
    ]
    assert all(e["event"] not in headline.event_ids for e in unmatched)
    assert len(headline.event_ids) + len(unmatched) == 8
    zones = [Zone(body["zones"][k]) for k in "ABC"]
    assert len(body["test_a_grid"]) == 24
    assert body["arms"]["count"] == len(body["arms"]["rows"])
    # The module run was given the error-list arm's archive, whose removal empties event 1's
    # window: §8 refuses the arm, so it is listed refused, not not run (2026-12-06).
    assert set(body["arms"]["refused"]) == {"error_list"} and body["arms"]["not_run"] == {}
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
    # Test B's decision p under the two rules (§6.2, §5.3): the carrying rule's family-wise p
    # under the registered control, read off the record's own Test B and period blocks. Nothing
    # pinned the table's B headline p until round 1 (reuse R2), so a change to the zone's rule left
    # it, and each arm's B p, on the superseded one.
    assert CONFIG.test_b_family_wise == "max_statistic"
    headline_b = (
        body["test_b"]["max_statistic_p_value"]
        if body["test_a_decision"]["carrier"] == "central"
        else body["period_rule"]["test_b_p"]
    )
    assert arm_rows_["B"]["headline_p"] == headline_b
    from gcpsig.supervised.phase3.run import headline_test_b as central_test_b

    arm_b = (
        central_test_b(
            prepared.arms["out_of_bound_excluded"], CONFIG, c_phi=CONFIG.c_phi
        ).max_statistic_p_value
        if arm_rows_["A"]["carrier"] == "central"
        else arm_period.test_b_p
    )
    assert arm_rows_["B"]["p_value"] == arm_b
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
    # Every event has six free weeks either side but Mondays 5 and 19 March, each the other's +2 or
    # -2 at the same hours. They share three shadow weeks, so the later in registry order, event 8,
    # reads no position and leaves the rule (item 21 (b);
    # test_the_record_discloses_the_windows_its_events_share). The ninth is in the rule though its
    # central window left the central contrast: the rule reads the plan's events, each by its own
    # positions.
    rule = body["period_rule"]
    assert 9 not in headline.event_ids
    assert rule["events"] == 8 and rule["left"] == {"8": "tiles_read_once"}
    assert 9 in rule["event_ids"] and 8 not in rule["event_ids"]
    assert rule["tiles"] == 8 * 8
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
        "egg-4",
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


# ------------------------------------------------- what the record carries for the outcome report


def test_the_record_carries_the_lag_readout_with_its_covariance(
    setting: dict[str, Any], ran: dict[str, Any], tmp_path: Path
) -> None:
    """§6.2: Test B reports the lag excesses "with their sampling covariance", and §7.8-C2 reads
    them on the carrying rule's Test B. Oracle: Test B's own results, recomputed here, and the lag
    reading of the result object, which the record's readout must give again after JSON."""
    from gcpsig.supervised.lag_structure import classify_lag_readout, classify_lag_structure
    from gcpsig.supervised.phase3.period import period_locus_result
    from gcpsig.supervised.phase3.run import LOCUS_C, headline_test_b

    body, prepared, headline = ran["body"], ran["prepared"], ran["headline"]
    central = headline_test_b(headline, CONFIG, c_phi=CONFIG.c_phi)
    np.testing.assert_array_equal(
        body["test_b"]["lag_excess_covariance"], central.lag_excess_covariance
    )
    carrier = body["test_a_decision"]["carrier"]
    locus = (
        headline_test_b(headline, CONFIG, c_phi=LOCUS_C)
        if carrier == "central"
        else period_locus_result(
            prepared.period,
            c_phi=LOCUS_C,
            n_permutations=CONFIG.B,
            tau=3,
            exploratory_reason=CONFIG.exploratory_reason,
        )
    )
    carrying = body["test_b_carrying_locus"]
    assert carrying["rule"] == carrier == body["test_b_locus_rule"]
    assert carrying["lag_excess"] == locus.lag_excess
    np.testing.assert_array_equal(carrying["lag_excess_covariance"], locus.lag_excess_covariance)
    assert np.asarray(carrying["lag_excess_covariance"]).shape == (3, 3)
    path = tmp_path / "phase3_record.json"
    rec.write_phase3_record(body, path, config=CONFIG)
    back = json.loads(path.read_text())
    readout = back["test_b_carrying_locus"]
    excess = {int(k): v for k, v in readout["lag_excess"].items()}
    assert classify_lag_readout(
        excess, np.asarray(readout["lag_excess_covariance"])
    ) is classify_lag_structure(locus)
    assert back["tau_rung"]["test_b"]["lag_excess_covariance"] == "read at tau_s = 3 only"


def test_the_record_carries_the_gates_per_axis_report(ran: dict[str, Any]) -> None:
    """§6.8.6, "Reporting. Per axis". Oracle: the rule read here from the record's own subsets:
    R_s = ES_without / ES_full; a subset is admissible when its family can trigger and its share
    is in (0, 10%]; an axis with none admissible is non-triggering by construction, its minimum
    over admissible subsets undefined."""
    gate = ran["body"]["gate"]
    axes = {a["axis"]: a for a in gate["axes"]}
    assert set(axes) == {"network_composition", "egg_identity", "temporal", "instrumental"}
    rows = [row for a in gate["axes"] for row in a["rows"]]
    assert sorted((r["family"], r["name"], r["share"], r["es_without"]) for r in rows) == sorted(
        (s["family"], s["name"], s["share"], s["es_without"]) for s in gate["subsets"]
    )
    triggering = {"single_egg", "calendar_year", "integrity_sliver"}
    for axis in gate["axes"]:
        for row in axis["rows"]:
            assert row["admissible"] is (row["family"] in triggering and 0.0 < row["share"] <= 0.10)
            if gate["es_full"] > 0.0:
                assert row["attenuation"] == pytest.approx(row["es_without"] / gate["es_full"])
        admissible = [r["es_without"] for r in axis["rows"] if r["admissible"]]
        if admissible:
            assert axis["min_es_without"] == min(admissible)
        else:
            assert axis["status"] == "non_triggering_by_construction"
            assert axis["min_es_without"] is None
        assert axis["min_es_without_all_subsets"] == min(r["es_without"] for r in axis["rows"])
    # Four eggs, each above a tenth of the cells (egg 4, Monday to Thursday only, about a sixth),
    # and one year holding every event: the egg and
    # temporal axes have no admissible subset on this archive.
    assert axes["egg_identity"]["status"] == "non_triggering_by_construction"
    assert axes["temporal"]["status"] == "non_triggering_by_construction"


def test_the_record_discloses_the_windows_its_events_share(ran: dict[str, Any]) -> None:
    """§4.2 (the owner's decision of 2026-12-08, item 25 (a)): the record carries the prepared
    run's read-once events and partial overlaps; and the period rule's tiles read once (amendment
    2026-12-09, seventh entry). Oracles: this registry's events, each on its own day or hours apart,
    so none registers another's window and none overlaps another. And the shadow weeks of Mondays 5
    and 19 March, worked by hand from §5.3's nearest five free weeks, the earlier first. 5 March
    takes -1, +1, -2, -3 and +3 (26 Feb, 12 Mar, 19 Feb, 12 Feb, 26 Mar; +2 is event 8's day). 19
    March takes -1, +1, +2, -3 and +3 (12 Mar, 26 Mar, 2 Apr, 26 Feb, 9 Apr; -2 is event 1's). Both
    are at 12:00, so at each of the eight positions three of event 8's shadow tiles are event 1's
    (26 Feb, 12 Mar, 26 Mar), and no event tile: each position of event 8's is taken out, read
    first by event 1. No other two events share a weekday at one hour, so no kept tiles overlap."""
    assert ran["body"]["window_sharing"] == ran["prepared"].window_sharing
    first = datetime(2007, 3, 19, 12, tzinfo=UTC)
    assert ran["body"]["window_sharing"] == {
        "read_once": [],
        "partial_overlaps": [],
        "period_tiles": {
            "read_once": [
                {
                    "event": 8,
                    "position": i,
                    "start": (first + timedelta(minutes=15 * i)).isoformat(),
                    "read_by": [1],
                    "event_tile": False,
                    "shadow_tiles": 3,
                }
                for i in range(8)
            ],
            "partial_overlaps": [],
        },
    }


def test_the_record_lists_each_event_short_of_ten_baselines_by_its_registry_id(
    setting: dict[str, Any], ran: dict[str, Any], tmp_path: Path
) -> None:
    """§4.5's shortfall, listed: an event drawn fewer than ten baselines is named in the record by
    its registry id, with the number drawn, reported and deciding nothing (round 1, commitments
    K3; the owner's decision of 2026-12-08, item 2(a), amendment 2026-12-08, ninth entry). Until
    2026-12-09 the record carried the count alone.

    First, the module run's record, written by ``write_phase3_record``: each T's exclusion report
    is prepare's, list and all. Every event of this fixture draws ten at every T (measured
    2026-12-09), so those lists are empty. Then a tenth event on the span's first Monday, prepared
    on the same archive: at T = 3600 its candidates lie on the Mondays within §4.5's 45 days of
    it, which events 1 and 8, before it in registry order, draw from too, and it is short (three
    baselines, measured 2026-12-09); at the shorter T it draws ten. Oracle: §4.5's
    matcher (``match_contrast``) on the plan's admitted 3600-s windows under the contrast's own
    stream, each match's baselines counted.
    """
    from gcpsig.eventset.admission import admit_windows
    from gcpsig.eventset.matching import N_BASELINE, match_contrast, short_causes
    from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
    from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
    from gcpsig.supervised.phase3.run import matching_rng

    written = rec.write_phase3_record(ran["body"], tmp_path / "phase3_record.json", config=CONFIG)
    doc = json.loads((tmp_path / "phase3_record.json").read_text())
    assert written["exclusions"] == ran["body"]["exclusions"]
    want = json.loads(json.dumps({str(t): r for t, r in ran["prepared"].exclusions.items()}))
    assert doc["exclusions"] == want
    assert all(want[str(t)]["short_match_events"] == [] for t in LOCKED_DURATIONS)

    start = datetime(FIRST.year, FIRST.month, FIRST.day, 12, tzinfo=UTC)
    edge = replace(
        setting["registry"].events[0],
        id=10,
        description="the span's first Monday",
        windows=((start, start + timedelta(hours=2) - timedelta(seconds=1)),),
    )
    registry = EventRegistry(events=(*setting["registry"].events, edge))
    prepared = prepare_phase3(setting["dir"], registry, **{**setting["common"]})
    windows = admit_windows(
        plan_event_windows(registry, durations=LOCKED_DURATIONS).of("main", 3600),
        setting["index"],
        tau=SUBPATH_TAU_HEADLINE,
    ).formal
    matches = match_contrast(
        [(w.t_start, 3600) for w in windows],
        tau=SUBPATH_TAU_HEADLINE,
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        registry=registry,
        rng=matching_rng(CONFIG, 3600, SUBPATH_TAU_HEADLINE, 0),
    )
    # Each with its causes as the matcher reads them (item 20 (a)); their reading is
    # ``tests/eventset/test_matching.py``'s, against its own oracles.
    short = [
        {"event": w.event_id, "baselines": len(m.baselines), **short_causes(m)}
        for w, m in zip(windows, matches, strict=True)
        if 0 < len(m.baselines) < N_BASELINE
    ]
    assert [e["event"] for e in short] == [10]
    assert report_short_counts(prepared.exclusions[3600]) == (
        sum(e["because_of_criterion_5"] is True for e in short),
        sum(e["because_of_criterion_6"] is True for e in short),
        sum(e["by_draw_order"] is True for e in short),
    )
    report = prepared.exclusions[3600]
    assert report["short_match_events"] == short
    assert report["short_matches"] == len(short)
    assert all(prepared.exclusions[t]["short_match_events"] == [] for t in (60, 300, 900))


def _stratum_by_hand(setting: dict[str, Any]) -> tuple[list[int], list[int]]:
    """§4.2's stratum at the headline T and §4.5's matcher on it, by hand: the stratum's events,
    and those the matcher drew no baseline for, on the stratum's own stream."""
    from gcpsig.eventset.admission import admit_windows
    from gcpsig.eventset.matching import match_contrast
    from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
    from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
    from gcpsig.supervised.phase3.driver import _NULL_STRATUM_CONTRAST
    from gcpsig.supervised.phase3.run import matching_rng

    stratum = admit_windows(
        plan_event_windows(setting["registry"], durations=LOCKED_DURATIONS).of("main", 900),
        setting["index"],
        tau=SUBPATH_TAU_HEADLINE,
    ).null_stratum
    matches = match_contrast(
        [(w.t_start, 900) for w in stratum],
        tau=SUBPATH_TAU_HEADLINE,
        index=setting["index"],
        first_day=FIRST,
        last_day=LAST,
        registry=setting["registry"],
        rng=matching_rng(CONFIG, 900, SUBPATH_TAU_HEADLINE, _NULL_STRATUM_CONTRAST),
    )
    return [w.event_id for w in stratum], [
        w.event_id for w, m in zip(stratum, matches, strict=True) if not m.baselines
    ]


def _no_baseline(report: dict[str, Any]) -> list[tuple[int, int, int | None]]:
    return [
        (e["event"], e["duration_seconds"], e.get("tau"))
        for e in report["excluded"]
        if e["rule"] == "no_matched_baseline"
    ]


def test_a_null_stratum_window_no_candidate_matches_is_reported_unmatched(
    setting: dict[str, Any],
) -> None:
    """§4.2's stratum, contrasted at the headline T only (amendment 2026-12-08, tenth entry): a
    window over the bar that no candidate matches leaves the stratum's contrast and is reported, by
    registry id, under §4.5's ``no_matched_baseline`` at the T and τ_s it was matched at, as the
    headline's unmatched windows are (round 12, I2). Until 2026-12-09 it left with no reason
    recorded.

    Oracle: the sparse event's central 900 s are half null (:data:`SPARSE_SECONDS`), so its
    coverage is about 0.5 where every other window of its weekday and season sits near 0.98:
    outside criterion 5's ±0.10. §4.5's matcher run by hand on the stratum, on the stratum's own
    stream, draws it nothing. At the shorter T the event is over the bar too and listed in the
    stratum, but the stratum is not contrasted there, so nothing is matched and nothing is
    reported unmatched for it.
    """
    stratum, unmatched = _stratum_by_hand(setting)
    sparse = len(EVENT_DAYS) + 1
    assert stratum == [sparse] and unmatched == [sparse], "the case is live"
    prepared = setting["prepared"]
    assert prepared.null_stratum is not None and prepared.null_stratum.event_ids == ()
    report = prepared.exclusions[900]
    assert report["null_stratum_events"] == [sparse]
    assert [e for e in _no_baseline(report) if e[0] == sparse] == [(sparse, 900, 3)]
    for t in (60, 300):
        assert sparse in prepared.exclusions[t]["null_stratum_events"]
        assert not [e for e in _no_baseline(prepared.exclusions[t]) if e[0] == sparse]


def test_the_record_reports_the_null_stratums_unmatched_window(
    ran: dict[str, Any], tmp_path: Path
) -> None:
    """The record, written by ``write_phase3_record``, names the stratum's unmatched event under
    ``no_matched_baseline`` at T = 900 beside the stratum's ids, and its stratum block reads no
    event contrasted (round 12, I2)."""
    rec.write_phase3_record(ran["body"], tmp_path / "phase3_record.json", config=CONFIG)
    doc = json.loads((tmp_path / "phase3_record.json").read_text())
    sparse = len(EVENT_DAYS) + 1
    report = doc["exclusions"]["900"]
    assert report["null_stratum_events"] == [sparse]
    assert [e for e in _no_baseline(report) if e[0] == sparse] == [(sparse, 900, 3)]
    assert doc["null_stratum"] == {"events": [], "n_baselines": 0, "test_a": None}


def test_the_record_names_its_span_and_the_period_rules_events(ran: dict[str, Any]) -> None:
    body = ran["body"]
    assert body["span"] == {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()}
    assert body["period_rule"]["event_ids"] == list(ran["prepared"].period.event_ids)
    assert len(body["period_rule"]["event_ids"]) == body["period_rule"]["events"]


def test_the_test_d_curve_names_each_headline_event_by_its_registry_id(
    ran: dict[str, Any],
) -> None:
    """§6.4 reports "the excluded events, each with the rule that excluded it, and each perturbed
    window's matched-baseline count ... per perturbation". Oracle: the headline contrast's own
    events, by registry id (``headline_matched``, 1 onward here, so no id is its own position).
    At each perturbation every one is either counted (asked for baselines) or excluded before it
    was asked, and an event counted 0 is the one excluded as unmatched. Until round 1
    (invariants I3) the curve keyed exclusions by position and wrote no count."""
    ids = [planned.event_id for planned, _ in ran["prepared"].headline_matched]
    assert len(ids) > 2 and len(set(ids)) == len(ids)
    named = {str(e) for e in ids}
    curve = ran["body"]["test_d"]["curve"]
    assert [row["perturbation"] for row in curve] == ["registered", *PERTURBATION_LABELS]
    for row in curve[1:]:
        counted, excluded = row["baseline_counts"], row["excluded"]
        assert set(counted) | set(excluded) == named, row["perturbation"]
        for event, n in counted.items():
            assert (n == 0) == (excluded.get(event) == "no_baseline_match"), row["perturbation"]
            assert event not in excluded or n == 0, row["perturbation"]
    assert any(n > 0 for row in curve[1:] for n in row["baseline_counts"].values())


#: K's configuration, as a real run's record states it: the unit test's at §6.1's B and with no
#: exploratory reason.
REAL_CONFIG = replace(CONFIG, B=10_000, exploratory_reason=None)


def _composer_reading(
    body: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> MainSetPhase3Reading:
    """The composer's Phase-3 reader on ``body``, a record this driver wrote. The fields a real run
    writes otherwise are set as it writes them: its kind, the Phase-1 verdict it was released on,
    the registry it read, K's configuration (:data:`REAL_CONFIG`), the main set's span, the era
    decision its era hold released it on (``admit_era_verdict``'s own record) and a clean manifest.
    Every other field is the driver's, so the reader reads the driver's own shape
    (testing_instructions §2.8)."""
    import gcpsig.controls.runners._verdict as verdict_module
    from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
    from gcpsig.config import MAIN_SET
    from gcpsig.supervised.main_set_outcome import read_phase3_record
    from tests.supervised.main_set_records import era_decision

    config = REAL_CONFIG
    real = {
        **body,
        "config": dataclasses_asdict(config),
        "span": {"first_day": MAIN_SET[0].isoformat(), "last_day": MAIN_SET[1].isoformat()},
        "synthetic_stand_in": False,
        "phase1_verdict": {"git_commit": "a" * 40, "sha256": "b" * 64},
        # Run given the error-list arm's archive, as ``ran`` was: it names both cleanings.
        "phase1_cleaning": {
            "primary": {"record_sha256": "e" * 64, "arm": "primary"},
            "error_list": {"record_sha256": "f" * 64, "arm": "error_list"},
        },
        "registry": {"path": "/data/raw/pred_formal.html", "sha256": REGISTRY_SNAPSHOT_SHA256},
        "era_check": era_decision(tmp_path / "era"),
    }
    manifest = {"files": {"src/gcpsig/__init__.py": "c" * 40}, "driver": None, "clean": True}
    monkeypatch.setattr(verdict_module, "import_manifest", lambda: manifest)
    path = tmp_path / "phase3_record.json"
    rec.write_phase3_record(real, path, config=config)
    return read_phase3_record(json.loads(path.read_text()), config=config)


def test_the_outcome_composers_reader_reads_the_drivers_record(
    ran: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The composer's Phase-3 reader on the record this driver wrote (:func:`_composer_reading`)."""
    body = ran["body"]
    reading = _composer_reading(body, tmp_path, monkeypatch)
    assert reading.verdict.value == body["verdict"]
    assert [z.value for z in (reading.test_a_zone, reading.test_b_zone, reading.test_c_zone)] == [
        body["zones"][k] for k in "ABC"
    ]
    assert reading.carrier == body["test_a_decision"]["carrier"]
    assert reading.genuineness_gate.value == body["gate"]["verdict"]
    assert reading.period_event_ids == tuple(body["period_rule"]["event_ids"])
    assert reading.lag_excess == body["test_b_carrying_locus"]["lag_excess"]
    assert len(reading.arms) == body["arms"]["count"]
    # §8's refusal, as the driver records it, is read as refused (2026-12-06).
    assert reading.arms_refused == body["arms"]["refused"] and reading.arms_not_run == {}
    # §8's strata pass the reader's audits on the driver's own record: one stratum run, its row
    # in the table, and the events under 4 counted.
    strata = body["active_egg_strata"]
    assert reading.strata.n_below_4 == strata["below_4"]["n_events"] > 0
    assert [s.p_value is not None for s in reading.strata.strata] == [True, False, False]
    assert [r.arm for r in reading.arms if r.arm.startswith("active eggs")] == [
        "active eggs [4, 15)"
    ]


def test_the_record_carries_the_active_egg_strata(
    setting: dict[str, Any], ran: dict[str, Any]
) -> None:
    """§8: the primary analysis stratified by the event window's active-egg count into [4, 15),
    [15, 40) and 40 or more, each event against its own matched baselines; events under 4 enter
    none and are counted (amendment 2026-10-08, fourth entry). Oracles: each headline event's
    count is its window's ``Window.egg_ids`` read by ``build_window``, and the eggs written for
    its weekday (:data:`FOURTH_EGG_WEEKDAYS`); its stratum is cut by hand on that count; the
    stratum's Test A is ``run_test_a_on_features`` on its events' rows and their own baselines'
    rows, on ``SeedSequence(root_seed, (7401, 0))``."""
    from gcpsig.paths.window import build_window
    from gcpsig.supervised.test_a import run_test_a_on_features

    body, headline, prepared = ran["body"], ran["headline"], ran["prepared"]
    block = body["active_egg_strata"]
    starts = {w.event_id: w.t_start for w, _ in prepared.headline_matched}
    counts = {}
    for event in headline.event_ids:
        window = build_window(setting["dir"], starts[event], 900)
        counts[event] = len(window.egg_ids)
        assert counts[event] == _eggs_on(starts[event].date())
    assert block["events"] == [{"event": e, "active_eggs": counts[e]} for e in headline.event_ids]
    four = tuple(e for e in headline.event_ids if counts[e] == 4)
    three = tuple(e for e in headline.event_ids if counts[e] == 3)
    assert len(four) >= 2 and len(three) >= 2 and len(four) + len(three) == len(headline.event_ids)
    assert block["below_4"] == {"n_events": len(three), "event_ids": list(three)}
    assert block["n_events"] == len(headline.event_ids)
    assert (block["rule"], block["T_seconds"], block["depth"], block["kernel"], block["tau"]) == (
        "central",
        900,
        5,
        "linear",
        3,
    )
    low, middle, top = block["strata"]
    assert (low["event_ids"], middle["event_ids"], top["event_ids"]) == (list(four), [], [])
    assert (middle["not_run"], top["not_run"]) == (rp_strata.STRATUM_EMPTY,) * 2
    assert (middle["n_baselines"], top["n_baselines"]) == (0, 0)
    events, baselines = headline.at_depth(5)
    ev = [i for i, e in enumerate(headline.event_ids) if e in four]
    bl = [i for i, e in enumerate(headline.baseline_event_ids) if e in four]
    sequence = np.random.SeedSequence(CONFIG.root_seed, spawn_key=(7_401, 0))
    direct = run_test_a_on_features(
        events[ev],
        baselines[bl],
        depth=5,
        T_seconds=900,
        c_phi=CONFIG.c_phi,
        kernel="linear",
        B=CONFIG.B,
        seed=int(sequence.generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason=CONFIG.exploratory_reason,
    )
    assert (low["statistic"], low["p_value"], low["not_run"]) == (
        direct.mmd_squared,
        direct.p_value,
        None,
    )
    assert (low["n_events"], low["n_baselines"]) == (len(four), len(bl))
    # Read beside the central rule's p, and in §8's table as one row, after the arm's.
    central_p = body["test_a_decision"]["central_p"]
    assert block["headline_p"] == central_p
    rows = [r for r in body["arms"]["rows"] if r["arm"].startswith("active eggs")]
    assert rows == [
        {
            "arm": "active eggs [4, 15)",
            "test": "A",
            "statistic": direct.mmd_squared,
            "p_value": direct.p_value,
            "n_events": len(four),
            "n_baselines": len(bl),
            "headline_p": central_p,
            "reading": rp_strata.arms_reading(direct.p_value, central_p),
            "carrier": "central",
        }
    ]
    assert body["arms"]["rows"][-1]["arm"] == "active eggs [4, 15)"


def test_the_composer_fixtures_record_has_the_drivers_shape(ran: dict[str, Any]) -> None:
    """``tests/supervised/main_set_records.phase3_body`` types the Phase-3 record's other keys by
    hand; this holds it to the driver's: the same top-level keys, and the same shape in every block
    the composer's reader reads. Shapes, not values: a key the driver does not write, or one it
    writes that the fixture lacks, fails here."""
    from tests.supervised.main_set_records import phase3_body, shape, shapes_agree

    real = json.loads(json.dumps(ran["body"], default=rec._jsonable))
    # The fixture's arms at the run's partition (the error-list arm refused at a window), so the
    # refusal's fields are compared too; its default, the arm not run, is the other partition.
    refusal = ArmLeftNoSubpathError("error_list", "window", "2007-03-05T12:52:30+00:00", 3, "w")
    fake = json.loads(
        json.dumps(
            phase3_body(
                config=CONFIG, not_run_arms={}, refused_arms={"error_list": refusal.record()}
            ),
            default=rec._jsonable,
        )
    )
    assert set(fake) == set(real)
    read = (
        "span",
        "config",
        "zones",
        "verdict",
        "window_robust",
        "test_a_decision",
        "locus",
        "test_b",
        "test_b_carrying_locus",
        "test_b_locus_rule",
        "gate",
        "arms",
        # Read by the composer since 2026-12-04: §6.1's table of 24 and the τ_s = 15 rung; and
        # §8's active-egg strata.
        "test_a_grid",
        "tau_rung",
        "active_egg_strata",
    )
    for key in read:
        assert shapes_agree(shape(fake[key]), shape(real[key])), key
    # ``left`` is keyed by event, so its keys are data, not shape: each is an event's id beside a
    # reason the rule gives. The run leaves one (event 8, its tiles read once), the fixture none.
    period = {k: v for k, v in real["period_rule"].items() if k not in ("test_d", "left")}
    assert shapes_agree(
        shape({k: v for k, v in fake["period_rule"].items() if k not in ("test_d", "left")}),
        shape(period),
    )
    reasons = set(get_args(LeftReason))
    assert real["period_rule"]["left"]
    for left in (fake["period_rule"]["left"], real["period_rule"]["left"]):
        assert all(k.isdigit() and v in reasons for k, v in left.items())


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


@pytest.fixture(scope="module")
def ran_marginal(setting: dict[str, Any], ran: dict[str, Any]) -> dict[str, Any]:
    """``run_phase3`` again on ``ran``'s inputs and Test C reads, with Test A's zone read as
    marginal. That is a rejecting zone (§7.4), so the driver takes the signed shift's branch.
    Only the zone is forced; the branch's inputs are the run's own."""
    import gcpsig.supervised.phase3.driver as driver_module
    from gcpsig.supervised.phase3.run import read_two_rules as real

    def marginal(*args: Any, **kwargs: Any) -> Any:
        return replace(real(*args, **kwargs), test_a=Zone.MARGINAL)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(driver_module, "read_two_rules", marginal)
        body: dict[str, Any] = run_phase3(
            setting["prepared"],
            CONFIG,
            processed_dir=setting["dir"],
            index=setting["index"],
            registry=setting["registry"],
            first_day=FIRST,
            last_day=LAST,
            test_c_reads={"primary": ran["read"], "period": ran["period_read"], **ran["arm_reads"]},
        )
    return body


@pytest.fixture(scope="module")
def ran_other_carrier(setting: dict[str, Any], ran: dict[str, Any]) -> dict[str, Any]:
    """``ran_marginal`` with the carrying rule forced to the one the run's own reading did not
    pick, so between them S is read through the driver under both rules (amendment 2026-12-08,
    eighth entry)."""
    import gcpsig.supervised.phase3.driver as driver_module
    from gcpsig.supervised.phase3.run import read_two_rules as real

    other: Rule = "period" if ran["body"]["test_a_decision"]["carrier"] == "central" else "central"

    def marginal(*args: Any, **kwargs: Any) -> Any:
        two = real(*args, **kwargs)
        return replace(two, test_a=Zone.MARGINAL, reading=replace(two.reading, carrier=other))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(driver_module, "read_two_rules", marginal)
        body: dict[str, Any] = run_phase3(
            setting["prepared"],
            CONFIG,
            processed_dir=setting["dir"],
            index=setting["index"],
            registry=setting["registry"],
            first_day=FIRST,
            last_day=LAST,
            test_c_reads={"primary": ran["read"], "period": ran["period_read"], **ran["arm_reads"]},
        )
    return body


class TestTheSignedShiftThroughTheDriver:
    """§7.4 (Outcome 1's direction disclosure, and Outcome 8's note (iii); amendment 2026-07-19):
    whenever Test A rejects, the signed aggregate shift S is reported. It is read on the windows of
    the rule carrying Test A (amendment 2026-12-08, eighth entry, the owner's decision of
    2026-12-08, item 1 (a)): the headline echo's windows at T = 900 s, with both one-sided p's from
    one stream of B permutations; or the period rule's schedules, one row each, with its block
    permutations.

    Oracle: that statement, through ``signed_shift`` and ``period_signed_shift``. The protocol
    fixes the inputs: the echo rows of the headline contrast and T, or the period rule's blocks and
    τ_s* = 3; the config's B and S's own stream (``signed_shift_seed``). The statistic itself is
    pinned independently, against mean z², by ``test_reports.py``. The counts are the echo's own
    rows, or the blocks and their shadows."""

    @staticmethod
    def _want(
        rule: str, setting: dict[str, Any], ran: dict[str, Any]
    ) -> tuple[Any, tuple[int, int]]:
        from gcpsig.supervised.phase3.reports import (
            period_signed_shift,
            signed_shift,
            signed_shift_seed,
        )

        kw: dict[str, Any] = {
            "B": CONFIG.B,
            "seed": signed_shift_seed(CONFIG),
            "exploratory_reason": CONFIG.exploratory_reason,
        }
        if rule == "central":
            headline = ran["headline"]
            counts = (headline.echo_events.shape[0], headline.echo_baselines.shape[0])
            return signed_shift(
                headline.echo_events, headline.echo_baselines, T_seconds=900, **kw
            ), counts
        blocks = setting["prepared"].period
        counts = (len(blocks.event_ids), 5 * len(blocks.event_ids))
        return period_signed_shift(blocks, **kw), counts

    @pytest.mark.parametrize("which", ["own", "other"])
    def test_a_rejecting_zone_reports_s_on_the_carrying_rules_windows(
        self, which: str, setting: dict[str, Any], ran: dict[str, Any], request: Any
    ) -> None:
        body = request.getfixturevalue("ran_marginal" if which == "own" else "ran_other_carrier")
        assert body["zones"]["A"] == Zone.MARGINAL.value
        rule = body["test_a_decision"]["carrier"]
        if which == "other":
            assert rule != ran["body"]["test_a_decision"]["carrier"]
        want, counts = self._want(rule, setting, ran)
        got = body["signed_shift"]
        assert got == dataclasses_asdict(want)
        assert (got["n_events"], got["n_baselines"], got["B"], got["rule"]) == (
            *counts,
            CONFIG.B,
            rule,
        )

    def test_on_the_period_rule_s_reads_each_tile_over_the_seconds_some_egg_reports(
        self,
        setting: dict[str, Any],
        ran_marginal: dict[str, Any],
        ran_other_carrier: dict[str, Any],
    ) -> None:
        """Amendment 2026-12-08, eighth entry, decided as drafted on 2026-12-09: where the period
        rule carries, "A kept tile with a second no egg reports enters as that admission admits it,
        its netvar the mean of z_net(t)² over the seconds some egg reports, Z_net being undefined
        at N = 0 (§5.1)".

        Oracle: that sentence by hand on the archive's trials. Each kept tile's cells are read
        once (``build_window``); z_net(t) is Σ_e (x − 100)/√50 over the eggs reporting at t, over
        √N(t); the tile's netvar is the mean of z_net² over the seconds with N ≥ 1; a schedule's
        row is its kept tiles' mean; S is the event schedules' mean less the shadows'. The sparse
        event's tiles hold seconds no egg reports beside reported seconds in the same 3-s
        sub-path, so a reading over the complete sub-paths alone, the tile's §5.1 feature, gives
        another S. The driver read it so until 2026-12-10 (review round 3, the lead off the
        surface), and this test is the one that tells the two apart."""
        from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
        from gcpsig.paths.window import build_window
        from gcpsig.supervised import period_rule as pr

        body = next(
            b
            for b in (ran_marginal, ran_other_carrier)
            if b["test_a_decision"]["carrier"] == "period"
        )
        blocks = setting["prepared"].period
        tau = 3
        text = np.zeros((len(blocks.event_ids), 6))
        complete_only = np.zeros_like(text)
        for b, (starts, weeks, keep) in enumerate(
            zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
        ):
            for j, schedule in enumerate([starts, *(pr.moved(starts, k) for k in weeks)]):
                by_text, by_subpath = [], []
                for start in (s for s, kept in zip(schedule, keep, strict=True) if kept):
                    window = build_window(
                        setting["dir"], start, pr.TILE_SECONDS, excluded_eggs=UNSYNCHRONISED_EGGS
                    )
                    valid = np.asarray(window.valid_mask)
                    n = valid.sum(axis=1)
                    x = np.asarray(window.trial_sums, dtype=np.float64)
                    z = np.where(valid, (x - 100.0) / np.sqrt(50.0), 0.0)
                    some = n > 0
                    z_net = np.zeros(n.size)
                    z_net[some] = z[some].sum(axis=1) / np.sqrt(n[some])
                    by_text.append(float(np.mean(z_net[some] ** 2)))
                    whole = np.repeat(some.reshape(-1, tau).all(axis=1), tau)
                    by_subpath.append(float(np.mean(z_net[whole] ** 2)))
                text[b, j], complete_only[b, j] = np.mean(by_text), np.mean(by_subpath)
        want = text[:, 0].mean() - text[:, 1:].mean()
        other = complete_only[:, 0].mean() - complete_only[:, 1:].mean()
        got = body["signed_shift"]["statistic"]
        tol = 1e-12 * float(text.mean())
        # The premise: the two readings differ here by far more than the tolerance.
        assert abs(want - other) > 1e6 * tol
        assert got == pytest.approx(want, rel=0, abs=tol)

    def test_the_two_rules_read_s_on_different_windows(
        self, ran_marginal: dict[str, Any], ran_other_carrier: dict[str, Any]
    ) -> None:
        """The premise of the test above: S under one rule is not S under the other."""
        own, other = ran_marginal["signed_shift"], ran_other_carrier["signed_shift"]
        assert own["statistic"] != other["statistic"]
        assert (own["n_events"], own["n_baselines"]) != (other["n_events"], other["n_baselines"])

    def test_a_zone_that_does_not_reject_reports_none(self, ran: dict[str, Any]) -> None:
        from gcpsig.supervised.phase3.run import TEST_A_REJECTING_ZONES

        assert Zone(ran["body"]["zones"]["A"]) not in TEST_A_REJECTING_ZONES
        assert ran["body"]["signed_shift"] is None

    def test_the_outcome_composers_reader_reads_the_drivers_s(
        self, ran_marginal: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The composer's Phase-3 reader (:func:`_composer_reading`) on the record the driver wrote
        with Test A rejecting: it is read with no failure, so S's block is the shape the reader
        reads and its direction the one §7.4's rule gives on its own numbers, and S is the
        driver's. The run's B is the unit test's 20 and the record states K's 10,000, as
        :data:`REAL_CONFIG` does, so S's B is stated with it; every other field of S is the
        driver's."""
        shift = {**ran_marginal["signed_shift"], "B": REAL_CONFIG.B}
        reading = _composer_reading({**ran_marginal, "signed_shift": shift}, tmp_path, monkeypatch)
        assert reading.test_a_zone is Zone.MARGINAL
        assert reading.signed_shift is not None
        assert dataclasses_asdict(reading.signed_shift) == shift

    def test_the_composer_fixtures_s_has_the_drivers_fields(
        self, ran_marginal: dict[str, Any]
    ) -> None:
        """``tests/supervised/main_set_records.signed_shift_block`` types S's block by hand; this
        holds it to the driver's, read back from JSON: the same fields, each of the same type."""
        from tests.supervised.main_set_records import signed_shift_block

        real = json.loads(json.dumps(ran_marginal["signed_shift"]))
        for direction in ("excess", "deficit", "indeterminate"):
            fake = signed_shift_block(direction, B=CONFIG.B)
            assert {k: type(v) for k, v in fake.items()} == {k: type(v) for k, v in real.items()}, (
                direction
            )
