"""Tests for ``gcpsig.network.phase5_run`` — Phase 5 on an archive under both window rules.

The archive is a pseudo-archive of four eggs over six weeks of 2010 (the main set), three reporting
from 01:00 to 05:00 each day and the fourth all day. Fourteen events sit in those hours, two on each
day of the week of 2010-01-25, so each has room for its ten baselines and five shadow weeks, and
there are enough for the joint test's event bootstrap.
Oracles: the period rule's combination of the two readings' p; §7.4's zoning of the carrying
reading; the error-list arm on the same archive, which must equal the primary; ``build_window``
with out-of-bound trials removed, for that arm's windows.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.era_freeze import EraDecision
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as run
from gcpsig.network.inputs import central_windows
from gcpsig.paths.window import build_window
from gcpsig.supervised.outcome import read_phase5
from gcpsig.supervised.period_rule import combined_p
from gcpsig.supervised.phase3.period import prepare_period_blocks

FIRST, LAST = date(2010, 1, 4), date(2010, 2, 14)
REASON = "unit test of Phase 5's archive driver"


class _WithExtremes:
    """Binomial trials, and egg 1 at 150 every 97 seconds: out of bound (§4.2's ≥ 145)."""

    def generate(self, n_seconds: int, n_eggs: int, *, seed: int = 0) -> npt.NDArray[np.float32]:
        out = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed)
        out[::97, 0] = 150.0
        return np.asarray(out, dtype=np.float32)


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("processed")
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:18_000] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        FIRST, LAST, _WithExtremes(), seed=11
    )
    return out


EVENTS = [(i, date(2010, 1, 25) + timedelta(days=i // 2), 1 + 2 * (i % 2)) for i in range(14)]


def _event(i: int, day: date, hour: int) -> EventRecord:
    start = datetime(day.year, day.month, day.day, hour, tzinfo=UTC)
    return EventRecord(
        id=i + 1,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(seconds=899)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


@pytest.fixture(scope="module")
def setup(archive: Path) -> dict[str, Any]:
    registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
    index = build_archive_index(archive, FIRST, LAST)
    config = run.Phase5Config(
        effect_floor=1e-3,
        period_floor=1.437e-3,
        B=99,
        bootstrap_resamples=99,
        null_draws=30,
        exploratory_reason=REASON,
    )
    blocks = prepare_period_blocks(
        archive,
        registry,
        [i + 1 for i, _, _ in EVENTS],
        index=index,
        first_day=FIRST,
        last_day=LAST,
        tau=3,
    )
    prepared = run.prepare_phase5(
        registry, blocks, index=index, first_day=FIRST, last_day=LAST, config=config
    )
    return {"registry": registry, "index": index, "config": config, "prepared": prepared}


class TestPrepare:
    def test_every_admitted_window_draws_its_own_exact_set_baselines(
        self, setup: dict[str, Any]
    ) -> None:
        prepared = setup["prepared"]
        assert [w.event_id for w, _ in prepared.matched] == list(range(1, 15))
        assert all(m.baselines and m.exact_active_set is not None for _, m in prepared.matched)
        assert prepared.unmatched == () and len(prepared.period.event_ids) == 14

    def test_the_matching_stream_is_phase_5s_own(self, setup: dict[str, Any]) -> None:
        from dataclasses import replace

        def baselines(config: run.Phase5Config) -> list[Any]:
            p = run.prepare_phase5(
                setup["registry"],
                setup["prepared"].period,
                index=setup["index"],
                first_day=FIRST,
                last_day=LAST,
                config=config,
            )
            return [m.baselines for _, m in p.matched]

        config = setup["config"]
        assert baselines(config) == baselines(config)
        assert baselines(config) != baselines(replace(config, root_seed=config.root_seed + 1))
        # Not Phase 3's stream: the same preference on Test A's matching stream draws others.
        from gcpsig.eventset.matching import match_contrast

        prepared = setup["prepared"]
        test_a = match_contrast(
            [(w.t_start, 900) for w, _ in prepared.matched],
            tau=3,
            index=setup["index"],
            first_day=FIRST,
            last_day=LAST,
            registry=setup["registry"],
            rng=np.random.default_rng(
                np.random.SeedSequence(config.root_seed, spawn_key=(7_201, 900, 3, 0))
            ),
            prefer_exact_active_set=True,
        )
        assert [m.baselines for m in test_a] != baselines(config)


class TestRun:
    @pytest.fixture(scope="class")
    def result(self, setup: dict[str, Any], archive: Path) -> run.Phase5Run:
        return run.run_phase5_on_archive(
            setup["prepared"], setup["config"], archive, error_list_dir=archive
        )

    def test_the_decision_p_combines_the_two_readings_and_the_carrier_is_zoned(
        self, result: run.Phase5Run
    ) -> None:
        arm = result.primary
        central_p, period_p = float(arm.central.joint_headline.p_value), arm.period.p
        p, carrier = combined_p(central_p, period_p)
        assert (arm.reading.p, arm.reading.carrier) == (p, carrier)
        floor = 1e-3 if carrier == "central" else 1.437e-3
        assert arm.reading.floor == floor
        excludes = arm.reading.interval_excludes_null if p >= 0.20 else False
        want = read_phase5(
            p, arm.reading.statistic, effect_floor=floor, effect_ci_excludes_null=excludes
        )
        assert arm.zone == want
        assert arm.central.joint_interval is not None and arm.central.null_draws == 30

    def test_each_reading_carries_its_own_interval_and_its_fallbacks(
        self, setup: dict[str, Any], result: run.Phase5Run
    ) -> None:
        arm = result.primary
        expected = (
            arm.central.joint_interval if arm.reading.carrier == "central" else arm.period.interval
        )
        assert arm.reading.interval == expected
        fell = tuple(
            w.event_id for w, m in setup["prepared"].matched if m.exact_active_set is False
        )
        assert arm.fell_back == fell

    def test_the_out_of_bound_arm_reads_other_windows_than_the_primary(
        self, result: run.Phase5Run
    ) -> None:
        oob, primary = result.arms["out_of_bound_excluded"], result.primary
        assert oob.central.joint_headline.observed != primary.central.joint_headline.observed

    def test_the_error_list_arm_on_the_same_archive_is_the_primary(
        self, result: run.Phase5Run
    ) -> None:
        arm, primary = result.arms["error_list"], result.primary
        assert arm.reading == primary.reading and arm.zone == primary.zone
        assert "out_of_bound_excluded" in result.arms and result.refused_arms == {}

    def test_without_an_error_list_archive_that_arm_is_not_run(
        self, setup: dict[str, Any], archive: Path
    ) -> None:
        r = run.run_phase5_on_archive(setup["prepared"], setup["config"], archive)
        assert set(r.arms) == {"out_of_bound_excluded"} and set(r.refused_arms) == {"error_list"}

    def test_every_arm_records_section_6_7_s_per_summary_tests_as_computed_on_its_windows(
        self, setup: dict[str, Any], archive: Path, result: run.Phase5Run, tmp_path: Path
    ) -> None:
        """§6.7: "Report p-values for each summary statistic individually" (2026-12-07).

        ``Phase5Result.primary_p_values`` computed them and the record carried the joint's alone.
        Oracle: :func:`gcpsig.network.phase5.run_phase5` called here, on the central windows each
        arm reads (:func:`gcpsig.network.inputs.central_windows` on its window source) with the
        run's seed and counts, not the run's own result; each record's per-summary ``p`` is that
        call's ``primary_p_values``, its ``rbf_p`` the RBF companion's, and the joint's ``p`` the
        same call's joint.
        """
        import json

        from gcpsig.network.phase5 import SUMMARY_NAMES, run_phase5

        prepared, config = setup["prepared"], setup["config"]

        def direct(arm: str) -> Any:
            # The error-list arm's archive is this one (``result``'s ``error_list_dir``).
            source = run.window_source(archive, arm)
            central = central_windows(None, prepared.matched, window_of=source)
            return run_phase5(
                central.events,
                central.baselines,
                B=config.B,
                seed=run._run_seed(config, 0),
                exploratory_reason=config.exploratory_reason,
                active_set_shortfall_reason=run.arm_shortfall_reason(
                    arm, central.shortfall_reason()
                ),
                null_draws=config.null_draws,
                baseline_events=central.baseline_events,
                bootstrap_resamples=config.bootstrap_resamples,
                bootstrap_seed=run._run_seed(config, 1),
                short_windows="leave_out" if arm == "primary" else "refuse",
            )

        path = tmp_path / "phase5_record.json"
        run.write_phase5_record(run.phase5_record(result, prepared), path, config=config)
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["schema_version"] == run.RECORD_SCHEMA_VERSION == 9
        # §4.2 (the owner's decision of 2026-12-08, item 25 (a)): its 900 s events, an hour or a
        # day apart, register no window twice and overlap none.
        assert doc["window_sharing"] == {
            "read_once": [],
            "partial_overlaps": [],
            "period_tiles": {"read_once": [], "partial_overlaps": []},
        }
        blocks = {"primary": doc["primary"], **doc["arms"]}
        assert set(blocks) == {"primary", "out_of_bound_excluded", "error_list"}
        for arm, block in blocks.items():
            want = direct(arm)
            p_values = want.primary_p_values
            # The premise, so a p written under another summary's name cannot pass: all differ.
            assert len({p_values[name] for name in SUMMARY_NAMES}) == 3, arm
            recorded = block["central"]["summary_tests"]
            # The record is written with sorted keys, so the names are compared as a set.
            assert set(recorded) == set(SUMMARY_NAMES), arm
            for name in SUMMARY_NAMES:
                test = getattr(want, name)
                assert recorded[name] == {
                    "p": p_values[name],
                    "statistic": float(test.headline.observed),
                    "rbf_p": float(test.robustness.p_value),
                    "event_mean": test.event_mean,
                    "baseline_mean": test.baseline_mean,
                }, (arm, name)
            assert block["central"]["p"] == p_values["joint"], arm
        # The period reading has no per-summary test (§6.7 reads it by the joint alone).
        assert all("summary_tests" not in block["period"] for block in blocks.values())


class TestWindowSource:
    def test_the_out_of_bound_arm_reads_its_windows_without_those_trials(
        self, archive: Path
    ) -> None:
        start = datetime(2010, 1, 27, 1, 0, tzinfo=UTC)
        got = run.window_source(archive, "out_of_bound_excluded")(start, 900)
        want = build_window(archive, start, 900).without_out_of_bound()
        np.testing.assert_array_equal(got.valid_mask, want.valid_mask)
        np.testing.assert_array_equal(got.trial_sums, want.trial_sums)
        plain = run.window_source(archive)(start, 900)
        np.testing.assert_array_equal(
            plain.trial_sums, build_window(archive, start, 900).trial_sums
        )

    def test_an_unknown_arm_is_refused(self, archive: Path) -> None:
        with pytest.raises(ValueError):
            run.window_source(archive, "another")


def test_at_p_of_point_two_or_more_the_zone_reads_the_carrying_interval(
    setup: dict[str, Any], archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The two-rule reading set at the call site: p 0.5, an interval wholly above 0."""
    from gcpsig.network.period import Phase5Reading

    fixed = Phase5Reading(0.5, "central", 2e-3, 1e-3, (1e-4, 3e-3))
    monkeypatch.setattr(run, "phase5_two_rules", lambda *a, **kw: fixed)
    arm = run.read_arm(setup["prepared"], setup["config"], run.window_source(archive))
    assert arm.zone == read_phase5(0.5, 2e-3, effect_floor=1e-3, effect_ci_excludes_null=True)
    assert arm.zone != read_phase5(0.5, 2e-3, effect_floor=1e-3, effect_ci_excludes_null=False)


def test_a_central_interval_wholly_below_0_at_p_of_point_two_or_more_reads_the_clean_null(
    setup: dict[str, Any], archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Round 2's I1, decided 2026-12-08 (option (b)): Phase 5's interval is read one-sided, on the
    side its upper-tail p tests, whichever reading carries (Appendix A's Phase-5 interval row). The
    central reading set at the call site: p 0.5, its bootstrap interval wholly below 0. Oracle:
    §7.1's table, typed here: at p ≥ 0.20 an interval not wholly above its null value is the clean
    null, which §7.4 reads as Phase 5 null. Mirror: the two-sided reading's tension cell, no verdict,
    is not what the run records."""
    from gcpsig.network.period import Phase5Reading
    from gcpsig.supervised.combination import Zone
    from gcpsig.supervised.outcome import Phase5Resolution

    fixed = Phase5Reading(0.5, "central", -4e-4, 1e-3, (-7e-4, -1e-4))
    monkeypatch.setattr(run, "phase5_two_rules", lambda *a, **kw: fixed)
    arm = run.read_arm(setup["prepared"], setup["config"], run.window_source(archive))
    assert (arm.zone.zone, arm.zone.resolution) == (Zone.CLEAN_NULL, Phase5Resolution.NULL)
    assert arm.zone != read_phase5(0.5, -4e-4, effect_floor=1e-3, effect_ci_excludes_null=True)


def test_the_carrying_interval_is_read_only_at_p_of_point_two_or_more() -> None:
    """§7.1 consults the interval only at p ≥ 0.20, so below it a reading with none is zoned
    (:func:`run.zone_of_carrying`), and at it one with none is refused, never read as holding 0.
    Oracle: §7.1's table."""
    from gcpsig.network.period import Phase5Reading

    low = run.zone_of_carrying(Phase5Reading(0.1, "central", 1e-5, 1e-3, None))
    assert low == read_phase5(0.1, 1e-5, effect_floor=1e-3, effect_ci_excludes_null=False)
    with pytest.raises(ValueError):
        run.zone_of_carrying(Phase5Reading(0.2, "central", 1e-5, 1e-3, None))


def test_where_the_central_reading_carries_its_bootstrap_interval_is_read(
    setup: dict[str, Any], archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The period reading set at p = 1 at the call site, so the central reading carries."""
    from gcpsig.network.period import PeriodPhase5Result

    flat = PeriodPhase5Result(
        statistic=0.0, p=1.0, n_blocks=14, n_permutations=99, interval=(-1.0, 1.0)
    )
    monkeypatch.setattr(run, "period_phase5_test", lambda *a, **kw: flat)
    arm = run.read_arm(setup["prepared"], setup["config"], run.window_source(archive))
    assert arm.reading.carrier == "central" and arm.central.joint_interval is not None
    assert arm.reading.interval == arm.central.joint_interval


class TestTheRecord:
    def test_the_record_is_written_once_under_its_provenance(
        self, setup: dict[str, Any], archive: Path, tmp_path: Path
    ) -> None:
        import json

        result = run.run_phase5_on_archive(setup["prepared"], setup["config"], archive)
        body = run.phase5_record(result, setup["prepared"])
        path = tmp_path / "phase5_record.json"
        run.write_phase5_record(body, path, config=setup["config"])
        doc = json.loads(path.read_text(encoding="utf-8"))
        primary = result.primary
        assert doc["primary"]["reading"]["p"] == primary.reading.p
        assert doc["primary"]["reading"]["carrier"] == primary.reading.carrier
        assert doc["primary"]["zone"]["zone"] == primary.zone.zone
        assert doc["primary"]["period"]["p"] == primary.period.p
        assert doc["primary"]["central"]["p"] == float(primary.central.joint_headline.p_value)
        # D⁽²⁾ and 1/IPR, for §12.1's ledger: the run's own values.
        d2 = primary.central.second_moment
        assert d2.event_mean is not None and d2.baseline_mean is not None
        assert doc["primary"]["central"]["second_moment"] == {
            "p": float(d2.ran().p_value),
            "statistic": float(d2.ran().observed),
            "event_mean": float(d2.event_mean),
            "baseline_mean": float(d2.baseline_mean),
            "not_run": None,
            "event_pairs_left_out": list(d2.event_pairs_left_out),
            "baseline_pairs_left_out": list(d2.baseline_pairs_left_out),
            "event_windows_left_out": d2.event_windows_left_out,
            "baseline_windows_left_out": d2.baseline_windows_left_out,
        }
        # §6.7's per-window count (amendment 2026-12-04, third entry): one a window, as counted.
        central = doc["primary"]["central"]
        assert len(central["second_moment"]["event_pairs_left_out"]) == central["n_events"]
        assert len(central["second_moment"]["baseline_pairs_left_out"]) == central["n_baselines"]
        ipr = primary.central.diagnostics
        assert doc["primary"]["central"]["diagnostics"] == {
            "event_inverse_participation": float(ipr.event_inverse_participation),
            "baseline_inverse_participation": float(ipr.baseline_inverse_participation),
        }
        assert doc["not_run"] == {"error_list": result.refused_arms["error_list"]}
        assert doc["refused"] == {}
        assert doc["events"] == list(range(1, 15)) and doc["unmatched"] == []
        assert doc["provenance"]["config"]["exploratory_reason"] == REASON
        assert doc["provenance"]["streams"] == {"matching": 6_901, "run": 6_902}
        with pytest.raises(FileExistsError):
            run.write_phase5_record(body, path, config=setup["config"])

    def test_a_run_that_is_not_exploratory_refuses_a_tree_that_is_not_clean(
        self, setup: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from dataclasses import replace

        import gcpsig.controls.runners._verdict as verdict

        monkeypatch.setattr(verdict, "import_manifest", lambda: {"clean": False, "files": {}})
        path = tmp_path / "phase5_record.json"
        with pytest.raises(RuntimeError):
            run.write_phase5_record(
                {}, path, config=replace(setup["config"], exploratory_reason=None)
            )
        assert not path.exists()
        run.write_phase5_record({}, path, config=setup["config"])
        assert path.exists()


def _written_record(
    run_: run.Phase5Run, prepared: run.PreparedPhase5, path: Path, config: run.Phase5Config
) -> dict[str, Any]:
    """The record as the driver writes it and a reader reads it back."""
    import json

    run.write_phase5_record(run.phase5_record(run_, prepared), path, config=config)
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


#: A primary reading recorded not run: the shortfall report reads the matches alone.
_STAND_IN = run.Phase5Run(
    primary=run.Phase5Arm(
        central_result=None,
        period_result=None,
        carrying=None,
        zone=run.NOT_RUN_ZONE,
        fell_back=(),
        central_not_run=run.CentralNotRun("a stand-in", 0, 0),
        period_not_run="a stand-in",
    )
)


class TestTheBaselineShortfall:
    """§4.5's shortfall report on Phase 5's own match (round 14's K3).

    §4.5: "If the draw finds fewer than 10 matches, those it finds are used [...], and the event is
    listed by its registry id in the record, reported and deciding nothing" (amendment 2026-12-09,
    sixth entry, where it read "If fewer than 10 matches exist, the maximum available are used";
    amendment 2026-12-08, ninth entry, where it read "flagged in a sensitivity analysis
    stratum"), and "The number of events whose matched-baseline count falls below 10 because of
    criterion 5 specifically is reported [...] The number short of 10 because of criterion 6
    specifically is reported beside it (amendment 2026-11-28)". "In Phase 5, whose draw reads only
    the exact active-egg-set candidates where any exist (§6.7), each count reads the candidates the
    draw would read, the preference applied with and without the criterion" (amendment
    2026-12-09, sixth entry). §6.7 makes Phase 5's own draw, falling back to §4.5's ±2 count "with
    its shortfall flag".
    """

    def test_each_event_short_of_ten_is_flagged_with_its_causes_and_counted(
        self, setup: dict[str, Any], tmp_path: Path
    ) -> None:
        """Oracle: §4.5's rule applied by hand to the capacities typed here, as ``MatchedWindow``
        documents its causes (the owner's decision of 2026-12-09, item 20 (a); amendment
        2026-12-09, sixth entry, as decided for the code on 2026-12-11, the delta round's PB-K1).
        Each cause reads the candidates the draw read and would read: short because of criterion
        c where at most nine fit among them and ten or more with c alone lifted; by the draw's
        order where ten fit among them and the draw found fewer. Where the draw read the exact set
        (``exact_active_set`` true) those are the exact set's capacities; on the ±2 fallback, the
        pool's, and with c lifted the exact set's without c where it holds a candidate.

        Each cause sits at its boundary: event 4's pool without criterion 6 and event 6's exact set
        without criterion 5 hold room for exactly ten (a cause), event 5's nine without either
        (neither) and nine baselines (short), event 2's ten baselines (not short). Events 8 and 13
        are the draw's order on the exact set, event 7 on the ±2 pool; event 9's exact set holds
        room for six, though its ±2 pool holds fifteen: no cause the protocol names. The three
        events the ±2 pool's reading gets wrong: event 10 (the exact set fits six, ten without
        criterion 5, while the pool's 40 names nothing), event 11 (the pool fits nine and 90
        without criterion 5, the exact set nine either way) and event 12 (on the fallback, the
        preference without criterion 5 reads the exact set's four, not the pool's 30). Every
        candidate count is 121, which the reading before item 20 (a) compared with ten and flagged
        under both criteria. The three counts differ, so none can be written under another's
        name."""
        from dataclasses import replace

        from gcpsig.eventset.matching import MatchedWindow
        from gcpsig.eventset.plan import PlannedWindow

        t0 = datetime(2010, 1, 25, 1, tzinfo=UTC)

        def pair(
            event: int,
            drawn: int,
            caps: tuple[int, int, int],
            exact: bool,
            exact_caps: tuple[int, int, int],
        ) -> tuple[PlannedWindow, MatchedWindow]:
            start = t0 + timedelta(days=event)
            planned = PlannedWindow(event, 900, start, "main", False, False)
            baselines = tuple(start + timedelta(hours=h) for h in range(1, drawn + 1))
            exact_pool = drawn if exact else 0
            match = MatchedWindow(
                start,
                900,
                3,
                baselines,
                121,
                121,
                121,
                exact,
                exact_pool,
                pool_capacity=caps[0],
                pool_capacity_without_coverage=caps[1],
                pool_capacity_without_share=caps[2],
                exact_pool_capacity=exact_caps[0],
                exact_pool_capacity_without_coverage=exact_caps[1],
                exact_pool_capacity_without_share=exact_caps[2],
            )
            return planned, match

        none = (0, 0, 0)
        matched = (
            pair(1, 3, (3, 40, 3), True, (3, 40, 3)),  # short because of criterion 5 alone
            pair(2, 10, (50, 50, 50), True, (50, 50, 50)),  # ten: not short
            pair(3, 4, (4, 4, 12), True, (4, 4, 12)),  # short because of criterion 6 alone
            pair(4, 2, (2, 11, 10), False, none),  # short because of both, on the ±2 fallback
            pair(5, 9, (9, 9, 9), True, (9, 9, 9)),  # short because of neither
            pair(6, 1, (1, 10, 1), True, (1, 10, 1)),  # short because of criterion 5 alone
            pair(7, 6, (15, 15, 15), False, none),  # by the draw's order, on the ±2 pool
            pair(8, 5, (15, 15, 15), True, (12, 12, 12)),  # by the draw's order, on the exact set
            pair(9, 4, (15, 15, 15), True, (6, 6, 6)),  # the exact set holds room for six: no cause
            pair(10, 4, (40, 40, 40), True, (6, 10, 6)),  # criterion 5, on the exact set
            pair(11, 4, (9, 90, 9), True, (9, 9, 9)),  # no cause: the exact set fits nine either way
            pair(12, 2, (2, 30, 2), False, (0, 4, 0)),  # no cause: the preference reads four
            pair(13, 7, (20, 20, 20), True, (10, 10, 10)),  # by the draw's order, on the exact set
        )  # fmt: skip
        prepared = replace(setup["prepared"], matched=matched)
        doc = _written_record(_STAND_IN, prepared, tmp_path / "phase5_record.json", setup["config"])

        def entry(
            event: int,
            drawn: int,
            causes: tuple[bool, bool, bool],
            exact: bool,
            caps: tuple[int, int, int],
            exact_caps: tuple[int, int, int],
        ) -> dict[str, Any]:
            return {
                "event": event,
                "baselines": drawn,
                "because_of_criterion_5": causes[0],
                "because_of_criterion_6": causes[1],
                "by_draw_order": causes[2],
                "pool_capacity": caps[0],
                "pool_capacity_without_criterion_5": caps[1],
                "pool_capacity_without_criterion_6": caps[2],
                "exact_active_set": exact,
                "exact_pool_size": drawn if exact else 0,
                "exact_pool_capacity": exact_caps[0],
                "exact_pool_capacity_without_criterion_5": exact_caps[1],
                "exact_pool_capacity_without_criterion_6": exact_caps[2],
                "pool_size": 121,
                "pool_size_without_criterion_5": 121,
                "pool_size_without_criterion_6": 121,
            }

        assert doc["baseline_shortfall"] == {
            "events": [
                entry(1, 3, (True, False, False), True, (3, 40, 3), (3, 40, 3)),
                entry(3, 4, (False, True, False), True, (4, 4, 12), (4, 4, 12)),
                entry(4, 2, (True, True, False), False, (2, 11, 10), none),
                entry(5, 9, (False, False, False), True, (9, 9, 9), (9, 9, 9)),
                entry(6, 1, (True, False, False), True, (1, 10, 1), (1, 10, 1)),
                entry(7, 6, (False, False, True), False, (15, 15, 15), none),
                entry(8, 5, (False, False, True), True, (15, 15, 15), (12, 12, 12)),
                entry(9, 4, (False, False, False), True, (15, 15, 15), (6, 6, 6)),
                entry(10, 4, (True, False, False), True, (40, 40, 40), (6, 10, 6)),
                entry(11, 4, (False, False, False), True, (9, 90, 9), (9, 9, 9)),
                entry(12, 2, (False, False, False), False, (2, 30, 2), (0, 4, 0)),
                entry(13, 7, (False, False, True), True, (20, 20, 20), (10, 10, 10)),
            ],
            "short_matches": 12,
            "short_because_of_criterion_5": 4,
            "short_because_of_criterion_6": 2,
            "short_by_draw_order": 3,
        }

    def test_the_causes_read_the_candidates_phase_5_s_draw_read(
        self, setup: dict[str, Any], tmp_path: Path
    ) -> None:
        """Through the production chain: ``match_window(..., prefer_exact_active_set=True)`` on
        the cause cases' archives (:data:`tests.eventset.test_matching.P5_CASES`), each match
        written into the record by :func:`run.baseline_shortfall` (via :func:`run.phase5_record`
        and :func:`run.write_phase5_record`) and read back.

        Oracle: §4.5's Phase-5 sentence, read on each case by hand in ``test_matching.py``
        (``TestPhase5CausesReadTheCandidatesTheDrawReads``): the exact set thin by criterion 5, and
        by 6, counts under that criterion though the ±2 pool fits 81; the converse, a ±2 pool of
        nine and 90 without criterion 5 over an exact set of nine either way, counts under none;
        on the fallback, the preference without criterion 5 reads the exact set's nine and counts
        none, and with no exact-set candidate either way reads the pool's 90 and counts criterion 5.
        The ±2 pool's reading would count criterion 5 three times and criterion 6 never."""
        from dataclasses import replace

        from gcpsig.eventset.plan import PlannedWindow
        from tests.eventset.test_matching import (
            P5_CASES,
            P5_START,
            P5_T,
            phase5_cause_index,
            phase5_cause_match,
        )

        names = sorted(P5_CASES)
        matched = tuple(
            (
                PlannedWindow(event, P5_T, P5_START, "main", False, False),
                phase5_cause_match(name, phase5_cause_index(name)),
            )
            for event, name in enumerate(names, start=1)
        )
        prepared = replace(setup["prepared"], matched=matched)
        doc = _written_record(_STAND_IN, prepared, tmp_path / "phase5_record.json", setup["config"])
        shortfall = doc["baseline_shortfall"]
        causes = ("because_of_criterion_5", "because_of_criterion_6", "by_draw_order")
        assert [e["event"] for e in shortfall["events"]] == list(range(1, len(names) + 1))
        for name, e in zip(names, shortfall["events"], strict=True):
            on_exact, designed = P5_CASES[name][1]
            assert e["exact_active_set"] is on_exact
            assert tuple(e[c] for c in causes) == designed, name
        assert (
            shortfall["short_matches"],
            shortfall["short_because_of_criterion_5"],
            shortfall["short_because_of_criterion_6"],
            shortfall["short_by_draw_order"],
        ) == (5, 2, 1, 0)

    def test_phase_5_s_own_draw_short_of_ten_reaches_the_record(
        self, setup: dict[str, Any], tmp_path: Path
    ) -> None:
        """Through :func:`run.prepare_phase5` on the archive: over one week each event's
        exact-set draw is short of ten, and every one is flagged with its count. Oracle: the
        baselines each match drew, counted. Mirror: the six weeks give each its ten, and the record
        flags none."""
        week = run.prepare_phase5(
            setup["registry"],
            setup["prepared"].period,
            index=setup["index"],
            first_day=date(2010, 1, 25),
            last_day=date(2010, 1, 31),
            config=setup["config"],
        )
        drawn = {w.event_id: len(m.baselines) for w, m in week.matched}
        assert len(drawn) == 14 and all(0 < n < 10 for n in drawn.values())
        doc = _written_record(_STAND_IN, week, tmp_path / "week.json", setup["config"])
        shortfall = doc["baseline_shortfall"]
        assert {e["event"]: e["baselines"] for e in shortfall["events"]} == drawn
        assert [e["event"] for e in shortfall["events"]] == doc["events"]
        assert shortfall["short_matches"] == 14
        full = setup["prepared"]
        assert all(len(m.baselines) == 10 for _, m in full.matched)
        doc = _written_record(_STAND_IN, full, tmp_path / "full.json", setup["config"])
        assert doc["baseline_shortfall"] == {
            "events": [],
            "short_matches": 0,
            "short_because_of_criterion_5": 0,
            "short_because_of_criterion_6": 0,
            "short_by_draw_order": 0,
        }


def test_the_job_reads_the_blocks_phase_3_reads_and_writes_its_record(
    setup: dict[str, Any], archive: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The script end to end on the pseudo-archive, its registry given at the loader.

    The registered file is a valid one of K's form, read through the loader; the config built from
    it is then swapped for the fixture's exploratory one at the constructor, since K's fixed
    B = 10,000 is too slow for a unit test. The constructor itself is tested below.
    """
    import json
    import sys

    from gcpsig.registered import RegisteredValues
    from tests.test_registered import _document, _written

    module = _job()
    monkeypatch.setattr(module, "load_event_registry", lambda _: setup["registry"])
    registered = _written(_document(), tmp_path)
    loaded: list[RegisteredValues] = []

    def constructor(values: RegisteredValues) -> run.Phase5Config:
        loaded.append(values)
        config: run.Phase5Config = setup["config"]
        return config

    monkeypatch.setattr(run.Phase5Config, "from_registered", staticmethod(constructor))
    read: list[Any] = []
    real = run.prepare_phase5

    def recording(registry: Any, blocks: Any, **kw: Any) -> run.PreparedPhase5:
        read.append(blocks)
        return real(registry, blocks, **kw)

    monkeypatch.setattr(run, "prepare_phase5", recording)
    out = tmp_path / "out"
    registry_file = tmp_path / "registry.html"
    registry_file.write_bytes(b"a planted registry")
    argv = ["x", "--processed", str(archive), "--registry", str(registry_file)]
    argv += ["--registered", str(registered)]
    argv += ["--out", str(out), "--first", FIRST.isoformat(), "--last", LAST.isoformat()]
    monkeypatch.setattr(sys, "argv", [*argv, "--synthetic-stand-in"])
    assert module.main() == 0
    assert [v.floors.period_phase5 for v in loaded] == [1.437e-3]  # the file named, loaded
    doc = json.loads((out / "phase5_record.json").read_text(encoding="utf-8"))
    assert doc["synthetic_stand_in"] is True and doc["phase1_verdict"] is None
    # The span and the registry read, as Phase 3's record carries them.
    assert doc["span"] == {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()}
    assert doc["registry"] == {
        "path": str(registry_file.resolve()),
        "sha256": hashlib.sha256(b"a planted registry").hexdigest(),
    }
    assert (
        doc["primary"]["reading"]["p"]
        == run.run_phase5_on_archive(setup["prepared"], setup["config"], archive).primary.reading.p
    )
    # The blocks the job read are the headline's: the set's planned events at T and τ_s.
    assert read[0].event_ids == setup["prepared"].period.event_ids
    with pytest.raises(SystemExit):
        module.main()  # a second run refuses before reading


#: What the era check's hold hands a released run, stood in here: the hold, which a real run meets
#: after the Phase-1 hold and the cleaning's check, has its own tests (``test_phase5_era_match.py``).
ERA_RELEASED = EraDecision(adopted=False, epochs=None, record={"stood_in": True})


def _era_released(module: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "committed_freeze", lambda _repo: b"")
    monkeypatch.setattr(module, "admit_era_verdict", lambda *_a, **_k: ERA_RELEASED)


def _job() -> Any:
    import importlib.util

    script = Path(__file__).parents[2] / "scripts" / "study1_phase5_run.py"
    spec = importlib.util.spec_from_file_location("study1_phase5_run", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestFromRegistered:
    """Oracle: a registered file whose every Phase-5 value is distinct from every other."""

    def test_every_field_is_the_file_s(self, tmp_path: Path) -> None:
        from gcpsig.config import RNG_SEED
        from gcpsig.registered import load_registered
        from tests.test_registered import _document, _set, _written

        document = _set(
            _set(_document(), "floors.phase5_joint_rbf", 3.3e-3), "floors.period_phase5", 2.2e-3
        )
        config = run.Phase5Config.from_registered(load_registered(_written(document, tmp_path)))
        assert (config.effect_floor, config.period_floor) == (3.3e-3, 2.2e-3)
        assert (config.B, config.bootstrap_resamples, config.null_draws) == (10_000, 10_000, 1_000)
        assert config.root_seed == RNG_SEED and config.exploratory_reason is None

    def test_an_undefined_phase5_floor_reads_as_none(self, tmp_path: Path) -> None:
        from gcpsig.registered import load_registered
        from tests.test_registered import _document, _set, _written

        document = _set(_document(), "floors.phase5_joint_rbf", None)
        config = run.Phase5Config.from_registered(load_registered(_written(document, tmp_path)))
        assert config.effect_floor is None

    @pytest.mark.parametrize("kind", ["missing", "json", "off_grid"])
    def test_a_file_that_is_not_k_s_form_refuses_before_any_read(
        self, kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json
        import sys

        from tests.test_registered import _document, _set, _written

        module = _job()
        monkeypatch.setattr(
            module, "load_event_registry", lambda _: (_ for _ in ()).throw(AssertionError("read"))
        )
        path = tmp_path / "absent.yaml"
        if kind == "json":
            path = tmp_path / "phase5.json"
            path.write_text(
                json.dumps({"effect_floor": 1e-3, "period_floor": 1e-3}), encoding="utf-8"
            )
        elif kind == "off_grid":
            path = _written(_set(_document(), "c_phi", 0.7), tmp_path)
        argv = ["x", "--processed", str(tmp_path), "--registry", "r", "--registered", str(path)]
        monkeypatch.setattr(
            sys, "argv", [*argv, "--out", str(tmp_path / "out"), "--synthetic-stand-in"]
        )
        with pytest.raises(SystemExit) as refused:
            module.main()
        assert refused.value.code not in (0, None)


@pytest.fixture(scope="module")
def error_list_archive(archive: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The archive with egg 2 masked rotten on 2010-01-25, as the cleaner masks it: events 1
    and 2 lose an egg their baselines, on other days, keep."""
    import shutil

    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = tmp_path_factory.mktemp("error_list")
    shutil.copy(archive / "2010.metadata.json", out / "2010.metadata.json")
    source = archive / "2010.parquet"
    frame = pd.read_parquet(source)
    hit = (frame["timestamp"].dt.date == date(2010, 1, 25)) & (frame["egg_id"] == 2)
    frame.loc[hit, "trial_sum"] = np.nan
    frame.loc[hit, "rotten"] = True
    table = pa.Table.from_pandas(frame, schema=pq.read_schema(source), preserve_index=False)
    pq.write_table(table, out / "2010.parquet")
    return out


def test_an_arm_that_takes_a_window_off_its_events_set_is_read_and_records_it(
    setup: dict[str, Any], archive: Path, error_list_archive: Path
) -> None:
    """The arm reads the primary's matches (amendment 2026-11-26, second entry), so its removal
    can take a baseline off its event's set: recorded, never a refusal of the run."""
    start = datetime(2010, 1, 25, 1, tzinfo=UTC)
    assert (
        build_window(error_list_archive, start, 900).egg_ids
        != build_window(archive, start, 900).egg_ids
    )
    r = run.run_phase5_on_archive(
        setup["prepared"], setup["config"], archive, error_list_dir=error_list_archive
    )
    arm = r.arms["error_list"]
    assert arm.central.baselines_off_event_set is not None
    assert arm.central.baselines_off_event_set > (r.primary.central.baselines_off_event_set or 0)
    assert arm.central.active_set_shortfall is not None and "error_list" in (
        arm.central.active_set_shortfall
    )
    assert (
        r.primary.central.active_set_shortfall
        == central_windows(
            None, setup["prepared"].matched, window_of=run.window_source(archive)
        ).shortfall_reason()
    )


def test_the_job_carries_the_post_lock_guards() -> None:
    """The post-lock jobs' pattern (``scripts/hpc/phase3/study1_phase3_run.pbs``)."""
    job = Path(__file__).parents[2] / "scripts" / "hpc" / "phase5" / "study1_phase5_run.pbs"
    code = "\n".join(
        ln for ln in job.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#")
    )
    assert "set -euo pipefail" in code and "DRIVER=scripts/study1_phase5_run.py" in code
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        assert f"export {var}=1" in code
    assert 'export PYTHONPATH="$REPO/src"' in code
    assert 'PRECOMMIT_SHA="set-at-R"' in code
    assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
    assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
    assert 'REGISTERED="${REGISTERED:-configs/registered.yaml}"' in code
    assert "git ls-files --error-unmatch configs/registered.yaml" in code
    assert "git diff --quiet HEAD -- configs/registered.yaml" in code
    assert '--registered "$REGISTERED"' in code and "CONFIG" not in code
    assert ': "${PHASE1_VERDICT:?set PHASE1_VERDICT' in code
    assert ': "${ERA_VERDICT:?set ERA_VERDICT' in code
    assert (
        'KIND_ARGS=(--real --phase1-verdict "$PHASE1_VERDICT" --era-verdict "$ERA_VERDICT")' in code
    )
    assert "KIND_ARGS=(--synthetic-stand-in)" in code and '"${KIND_ARGS[@]}"' in code
    assert "a real run reads K's configs/registered.yaml" in code


def test_below_the_floor_without_a_reason_the_run_refuses_before_reading(
    setup: dict[str, Any], archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    from gcpsig.mmd.permutation import ProtocolViolationError

    def no_read(*a: Any, **kw: Any) -> Any:
        raise AssertionError("a window was read")

    monkeypatch.setattr(run, "build_window", no_read)
    config = replace(setup["config"], exploratory_reason=None)
    with pytest.raises(ProtocolViolationError):
        run.run_phase5_on_archive(setup["prepared"], config, archive)


class TestThePhase1Hold:
    """§11's hold on a real run (amendment 2026-11-29, eighth entry), through the script's entry.

    Oracle: the shared hold's own refusals (:func:`gcpsig.acquisition.phase1_run.require_reproduced`),
    reached through Phase 3's admission at the call site; no archive file is read before it.
    """

    def _argv(self, tmp_path: Path, *kind: str) -> list[str]:
        from tests.test_registered import _document, _written

        registered = _written(_document(), tmp_path)
        registry = tmp_path / "registry.html"
        registry.write_bytes(b"a planted registry")
        argv = [
            "x",
            "--processed",
            str(tmp_path),
            "--registry",
            str(registry),
            "--registered",
            str(registered),
        ]
        return [*argv, "--out", str(tmp_path / "out"), *kind]

    def _no_read(self, module: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        def read(*a: Any, **kw: Any) -> Any:
            raise AssertionError("the archive was read before the hold")

        monkeypatch.setattr(module, "build_archive_index", read)
        monkeypatch.setattr(module, "load_event_registry", read)
        monkeypatch.setattr(module, "start_state", lambda _: "a" * 40)

    @pytest.mark.parametrize("verdict", [None, "unreadable"])
    def test_a_real_run_without_a_releasing_verdict_exits_3_before_any_read(
        self, verdict: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sys

        module = _job()
        self._no_read(module, monkeypatch)
        kind = ["--real"]
        if verdict is not None:
            bad = tmp_path / "phase1_reproduction.json"
            bad.write_text("not a verdict", encoding="utf-8")
            kind += ["--phase1-verdict", str(bad)]
        monkeypatch.setattr(sys, "argv", self._argv(tmp_path, *kind))
        with pytest.raises(SystemExit) as held:
            module.main()
        assert held.value.code == module.ORDER_REFUSED == 3

    def test_a_dry_run_given_a_verdict_is_refused_but_not_as_the_hold(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sys

        module = _job()
        self._no_read(module, monkeypatch)
        argv = self._argv(tmp_path, "--synthetic-stand-in", "--phase1-verdict", str(tmp_path / "v"))
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit) as refused:
            module.main()
        assert refused.value.code not in (0, None, 3)

    def test_a_real_run_names_its_commit_to_the_hold_and_records_what_released_it(
        self, setup: dict[str, Any], archive: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The hold set at the call site, so the run's own wiring is what is tested. The archive is
        a copy of the fixture's, made Phase 1's primary cleaning at the run's commit, and the
        verdict the hold hands on names its record, so the run reads it (2026-12-06)."""
        import json
        import shutil
        import sys

        from tests.acquisition.phase1_days import write_phase1_verdict, write_primary_cleaning

        module = _job()
        monkeypatch.setattr(module, "load_event_registry", lambda _: setup["registry"])
        monkeypatch.setattr(module, "start_state", lambda _: "c" * 40)
        monkeypatch.setattr(
            run.Phase5Config, "from_registered", staticmethod(lambda values: setup["config"])
        )
        _era_released(module, monkeypatch)
        cleaned = tmp_path / "cleaned"
        shutil.copytree(archive, cleaned)
        named = write_primary_cleaning(cleaned, "c" * 40, stand_in_year=None)
        verdict = write_phase1_verdict(
            tmp_path / "phase1_reproduction.json", "c" * 40, clean_record_sha256=named
        )
        released = {
            "verdict": str(verdict),
            "sha256": hashlib.sha256(verdict.read_bytes()).hexdigest(),
            "git_commit": "c" * 40,
        }
        seen: list[tuple[Any, ...]] = []

        def hold(verdict: Path | None, *, synthetic_stand_in: bool, git_head: str | None) -> Any:
            seen.append((verdict, synthetic_stand_in, git_head))
            return dict(released)

        monkeypatch.setattr(module, "admit_archive_run", hold)
        argv = self._argv(tmp_path, "--real", "--phase1-verdict", str(verdict))
        argv[argv.index("--processed") + 1] = str(cleaned)
        argv += ["--first", FIRST.isoformat(), "--last", LAST.isoformat()]
        monkeypatch.setattr(sys, "argv", argv)
        assert module.main() == 0
        assert seen == [(verdict, False, "c" * 40)]
        doc = json.loads((tmp_path / "out" / "phase5_record.json").read_text(encoding="utf-8"))
        assert doc["synthetic_stand_in"] is False
        assert doc["phase1_verdict"] == released
        assert doc["era_check"] == ERA_RELEASED.record
        # The cleaning it read, by its record's sha256 hashed here (2026-12-06); no error-list
        # archive was given, so that arm names none and is recorded not run.
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD

        cleaning = doc["phase1_cleaning"]
        assert (
            cleaning["primary"]["record_sha256"]
            == hashlib.sha256((cleaned / CLEAN_RECORD).read_bytes()).hexdigest()
        )
        assert cleaning["primary"]["arm"] == "primary"
        assert cleaning["error_list"] is None and "error_list" in doc["not_run"]

    def test_a_real_run_given_the_error_list_archive_records_both_cleanings(
        self,
        setup: dict[str, Any],
        archive: Path,
        error_list_archive: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The mirror of the error-list refusals (:class:`TestTheArchiveIsTheCleaningTheVerdictNames`)
        run to its record: both archives Phase 1's cleanings at the run's commit, the verdict naming
        each, the hold real. The arm runs, and the record names each cleaning by its record's
        sha256 hashed here."""
        import json
        import shutil
        import sys

        from gcpsig.acquisition.phase1_run import CLEAN_RECORD
        from tests.acquisition.phase1_days import (
            write_error_list_cleaning,
            write_phase1_verdict,
            write_primary_cleaning,
        )

        commit = "c" * 40
        module = _job()
        monkeypatch.setattr(module, "load_event_registry", lambda _: setup["registry"])
        monkeypatch.setattr(module, "start_state", lambda _: commit)
        monkeypatch.setattr(
            run.Phase5Config, "from_registered", staticmethod(lambda values: setup["config"])
        )
        _era_released(module, monkeypatch)
        cleaned, el = tmp_path / "cleaned", tmp_path / "el"
        shutil.copytree(archive, cleaned)
        shutil.copytree(error_list_archive, el)
        verdict = write_phase1_verdict(
            tmp_path / "phase1_reproduction.json",
            commit,
            clean_record_sha256=write_primary_cleaning(cleaned, commit, stand_in_year=None),
            error_list_clean_record_sha256=write_error_list_cleaning(
                el, commit, stand_in_year=None
            ),
        )
        argv = self._argv(tmp_path, "--real", "--phase1-verdict", str(verdict))
        argv[argv.index("--processed") + 1] = str(cleaned)
        argv += ["--first", FIRST.isoformat(), "--last", LAST.isoformat(), "--error-list", str(el)]
        monkeypatch.setattr(sys, "argv", argv)
        assert module.main() == 0
        doc = json.loads((tmp_path / "out" / "phase5_record.json").read_text(encoding="utf-8"))
        for arm, where in (("primary", cleaned), ("error_list", el)):
            named = doc["phase1_cleaning"][arm]
            assert (
                named["record_sha256"]
                == hashlib.sha256((where / CLEAN_RECORD).read_bytes()).hexdigest()
            )
            assert named["arm"] == arm
        assert "error_list" in doc["arms"] and "error_list" not in doc["not_run"]


class _ReachedError(Exception):
    """Raised at the run's first read after its admission: every guard before it passed."""


class TestTheArchiveIsTheCleaningTheVerdictNames:
    """A released real run reads the cleaning its Phase-1 verdict reproduced on (2026-12-06).

    Through the script's ``main``, the hold real (:func:`gcpsig.acquisition.phase1_run.
    require_reproduced` on a verdict written at the run's commit) and the reads after it stubbed:
    the registry's parse and the archive's index raise :class:`_ReachedError`. The archive is Phase
    1's primary cleaning at that commit (:func:`tests.acquisition.phase1_days.write_primary_cleaning`)
    and the verdict names its record by sha256, the field ``reproduce`` names its cleaning by. Each
    case breaks one of the two, and the run stops before the read with the driver's refusal (a
    message, status 1), not the hold's 3; its mirror reaches the read. Nothing is written. The era
    check's hold, which a real run meets after this check, is stood in as released
    (:data:`ERA_RELEASED`; its own tests are ``test_phase5_era_match.py``).
    """

    COMMIT = "a" * 40

    def _run(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        *kind: str,
        commit: str | None = None,
    ) -> SystemExit | None:
        import sys

        from tests.test_registered import _document, _written

        module = _job()

        def reached(*a: Any, **kw: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(module, "load_event_registry", reached)
        monkeypatch.setattr(module, "build_archive_index", reached)
        monkeypatch.setattr(module, "start_state", lambda _: commit or self.COMMIT)
        _era_released(module, monkeypatch)
        registered = _written(_document(), tmp_path)
        argv = [
            "x",
            "--processed",
            str(tmp_path / "processed"),
            "--registry",
            str(tmp_path / "registry.html"),
            "--registered",
            str(registered),
            "--out",
            str(tmp_path / "out"),
            *kind,
        ]
        (tmp_path / "registry.html").write_bytes(b"a planted registry")
        monkeypatch.setattr(sys, "argv", argv)
        try:
            module.main()
        except SystemExit as stopped:
            return stopped
        raise AssertionError("main returned without reading or refusing")

    def _verdict(self, tmp_path: Path, named: str | None) -> Path:
        from tests.acquisition.phase1_days import write_phase1_verdict

        return write_phase1_verdict(
            tmp_path / "p1" / "phase1_reproduction.json", self.COMMIT, clean_record_sha256=named
        )

    def test_the_cleaning_the_verdict_names_reaches_the_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from tests.acquisition.phase1_days import write_primary_cleaning

        named = write_primary_cleaning(tmp_path / "processed", self.COMMIT)
        verdict = self._verdict(tmp_path, named)
        with pytest.raises(_ReachedError):
            self._run(tmp_path, monkeypatch, "--real", "--phase1-verdict", str(verdict))

    @pytest.mark.parametrize(
        "broken", ["another_cleaning", "names_none", "no_record", "another_commit", "parquet"]
    )
    def test_an_archive_the_verdict_does_not_name_is_refused_before_it_is_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
    ) -> None:
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD
        from tests.acquisition.phase1_days import write_primary_cleaning

        archive = tmp_path / "processed"
        commit = "b" * 40 if broken == "another_commit" else self.COMMIT
        named: str | None = write_primary_cleaning(archive, commit)
        if broken == "another_cleaning":
            named = hashlib.sha256(b"another cleaning's record").hexdigest()
        elif broken == "names_none":
            named = None
        elif broken == "no_record":
            (archive / CLEAN_RECORD).unlink()
        elif broken == "parquet":
            (archive / "2000.parquet").write_bytes(b"a year cleaned again")
        verdict = self._verdict(tmp_path, named)
        stopped = self._run(tmp_path, monkeypatch, "--real", "--phase1-verdict", str(verdict))
        assert stopped is not None
        # A verdict that names no cleaning is the hold's to refuse (3): its release names both.
        assert stopped.code == 3 if broken == "names_none" else isinstance(stopped.code, str)
        assert not (tmp_path / "out").exists()

    @pytest.mark.parametrize(
        ("changes", "reaches"),
        [
            ({"configs/era_freeze.json": "{}\n"}, True),
            ({"configs/era_freeze.json": "{}\n", "src/gcpsig/__init__.py": "X = 1\n"}, False),
        ],
        ids=["the_freeze_only", "the_freeze_and_code"],
    )
    def test_a_cleaning_made_before_the_freeze_s_commit_is_read_at_it(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        changes: dict[str, str],
        reaches: bool,
    ) -> None:
        """The era check's commit chain (the owner's decision of 2026-12-06): Phase 1 cleans at C,
        §7.8-D2's freeze is committed at F, and the reproduction and this run are made at F. The
        cleaning made at C is read at F when F differs from C by the freeze alone, and not when it
        differs by anything else (``tests/audit/test_post_lock_freeze.py``, the whole table). C and
        F are commits of a scratch repository, which the chain reads."""
        from gcpsig.audit import post_lock_freeze
        from tests.acquisition.phase1_days import write_phase1_verdict, write_primary_cleaning
        from tests.acquisition.test_phase1_run import _Repo

        repo = _Repo(tmp_path / "repo")
        c = repo.commit("C")
        for rel, text in changes.items():
            (repo.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo.root / rel).write_text(text)
        f = repo.commit("F")
        monkeypatch.setattr(post_lock_freeze, "_REPO_ROOT", repo.root)
        named = write_primary_cleaning(tmp_path / "processed", c)
        verdict = write_phase1_verdict(
            tmp_path / "p1" / "phase1_reproduction.json", f, clean_record_sha256=named
        )
        argv = ("--real", "--phase1-verdict", str(verdict))
        if reaches:
            with pytest.raises(_ReachedError):
                self._run(tmp_path, monkeypatch, *argv, commit=f)
        else:
            stopped = self._run(tmp_path, monkeypatch, *argv, commit=f)
            assert stopped is not None and isinstance(stopped.code, str)

    def test_a_dry_run_reads_no_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "processed").mkdir()
        with pytest.raises(_ReachedError):
            self._run(tmp_path, monkeypatch, "--synthetic-stand-in")

    # §8's error-list arm's archive (--error-list), 2026-12-06: where a real run is given one, it
    # is the arm's cleaning the same verdict names, checked before either archive is read.

    def _both(self, tmp_path: Path, *, el_commit: str | None = None) -> tuple[str, Path, str]:
        """The primary's cleaning and the arm's (at ``el_commit``, else the run's), each as Phase 1
        leaves it; return the primary's record sha256, the arm's archive and its record sha256."""
        from tests.acquisition.phase1_days import write_error_list_cleaning, write_primary_cleaning

        primary = write_primary_cleaning(tmp_path / "processed", self.COMMIT)
        el = tmp_path / "error_list"
        return primary, el, write_error_list_cleaning(el, el_commit or self.COMMIT)

    def _named_both(self, tmp_path: Path, primary: str, error_list: str | None) -> Path:
        from tests.acquisition.phase1_days import write_phase1_verdict

        return write_phase1_verdict(
            tmp_path / "p1" / "phase1_reproduction.json",
            self.COMMIT,
            clean_record_sha256=primary,
            error_list_clean_record_sha256=error_list,
        )

    def test_the_error_list_cleaning_the_verdict_names_reaches_the_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        primary, el, named = self._both(tmp_path)
        verdict = self._named_both(tmp_path, primary, named)
        with pytest.raises(_ReachedError):
            self._run(
                tmp_path,
                monkeypatch,
                "--real",
                "--phase1-verdict",
                str(verdict),
                "--error-list",
                str(el),
            )

    @pytest.mark.parametrize(
        "broken",
        [
            "another_cleaning",
            "names_none",
            "no_record",
            "another_commit",
            "parquet",
            "record_rewritten",
            "the_primary_given_as_the_arm",
        ],
    )
    def test_an_error_list_archive_the_verdict_does_not_name_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
    ) -> None:
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD

        primary, el, named = self._both(
            tmp_path, el_commit="b" * 40 if broken == "another_commit" else None
        )
        given: str | None = named
        if broken == "another_cleaning":
            given = hashlib.sha256(b"another cleaning's record").hexdigest()
        elif broken == "names_none":
            given = None
        elif broken == "no_record":
            (el / CLEAN_RECORD).unlink()
        elif broken == "parquet":
            (el / "2000.parquet").write_bytes(b"a year cleaned again")
        elif broken == "record_rewritten":
            (el / CLEAN_RECORD).write_text((el / CLEAN_RECORD).read_text() + "\n")
        elif broken == "the_primary_given_as_the_arm":
            el = tmp_path / "processed"
        verdict = self._named_both(tmp_path, primary, given)
        stopped = self._run(
            tmp_path,
            monkeypatch,
            "--real",
            "--phase1-verdict",
            str(verdict),
            "--error-list",
            str(el),
        )
        assert stopped is not None
        assert stopped.code == 3 if broken == "names_none" else isinstance(stopped.code, str)
        assert not (tmp_path / "out").exists()

    def test_a_dry_run_reads_no_record_of_the_error_list_archive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "processed").mkdir()
        (tmp_path / "error_list").mkdir()
        with pytest.raises(_ReachedError):
            self._run(
                tmp_path,
                monkeypatch,
                "--synthetic-stand-in",
                "--error-list",
                str(tmp_path / "error_list"),
            )
