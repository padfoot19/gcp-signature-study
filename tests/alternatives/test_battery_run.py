"""The battery's archive run (``gcpsig.alternatives.battery_run``).

Oracles, by part:

- **The windows read**: the planned events and their matched baselines (central), the kept tiles
  and their five shadows at ``period_rule.moved`` (period), each built with §4.2's unsynchronised
  eggs absent, recorded at the window source.
- **The log population**: worked by hand, a zero population left out.
- **§6.9.5's composition**: each stratum's categories counted by hand from the events' UTC weekdays;
  a run with no events records each section's refusal and no result.
- **§6.9.4's p**: production's ``run_timing_archive_test``'s ``joint_linear_p`` on the same windows.
- **The entries**: the agreed form, against the rule: a demoted test's reason and no verdict, both
  levels only under the fallback, an underpowered test's minimums, §6.9.4 never underpowered.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.timing_archive as ta
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.network.phase5_run import Phase5Config
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr

EGGS = tuple(range(1, 13))
FAMILY = {e: FAMILIES[(e - 1) // 4] for e in EGGS}
T0 = datetime(2005, 1, 3, tzinfo=UTC)


def _synthetic(start: datetime, seconds: int) -> Window:
    rng = np.random.default_rng(int(start.timestamp()) % 2**32)
    sums = rng.binomial(200, 0.5, size=(seconds, len(EGGS))).astype(np.float32)
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=start,
        duration_seconds=seconds,
        egg_ids=EGGS,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=EGGS,
    )


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[datetime, int, frozenset[int]]]:
    seen: list[tuple[datetime, int, frozenset[int]]] = []

    def build(directory: Any, start: datetime, seconds: int, *, excluded_eggs: Any) -> Window:
        seen.append((start, seconds, frozenset(excluded_eggs)))
        return _synthetic(start, seconds)

    monkeypatch.setattr(br, "build_window", build)
    return seen


def test_the_central_data_reads_each_event_and_its_matched_baselines(
    reads: list[tuple[datetime, int, frozenset[int]]], tmp_path: Any
) -> None:
    matched = []
    for k in range(3):
        t = T0 + timedelta(days=k)
        planned = SimpleNamespace(event_id=10 + k, t_start=t, duration_seconds=60)
        match = SimpleNamespace(
            baselines=(t + timedelta(hours=1), t + timedelta(hours=2)), duration_seconds=60
        )
        matched.append((planned, match))
    prepared = SimpleNamespace(headline_matched=tuple(matched))
    events = br.headline_events(tmp_path, prepared)  # type: ignore[arg-type]
    want = [(s, 60) for p, m in matched for s in (p.t_start, *m.baselines)]
    assert [(s, n) for s, n, _ in reads] == want
    assert [(e.event_id, e.t_start, len(e.baselines)) for e in events] == [
        (10 + k, T0 + timedelta(days=k), 2) for k in range(3)
    ]
    data = br.central_battery_data(events, lambda egg, when: FAMILY[egg], min_family_eggs=4)
    assert len(reads) == len(want)  # read once: the evaluation reads the windows it is handed
    assert {e for _, _, e in reads} == {frozenset(UNSYNCHRONISED_EGGS)}
    assert data.event_ids == [10, 11, 12] and data.baseline_owners == [10, 10, 11, 11, 12, 12]
    assert len(data.network_events) == 3 and len(data.artefact_baselines) == 6


def test_the_period_accumulator_reads_each_kept_tile_and_its_shadows(
    reads: list[tuple[datetime, int, frozenset[int]]], tmp_path: Any
) -> None:
    starts = tuple(T0 + timedelta(seconds=pr.TILE_SECONDS * i) for i in range(3))
    weeks = (-2, -1, 1, 2, 3)
    blocks = SimpleNamespace(
        event_ids=(7,),
        tile_starts=(starts,),
        weeks=(weeks,),
        kept=(np.array([True, False, True]),),
    )
    acc = br.period_accumulator(
        tmp_path,
        blocks,  # type: ignore[arg-type]
        lambda egg, when: FAMILY[egg],
        lambda egg, when: None,
        min_family_eggs=4,
    )
    want = [
        (s, pr.TILE_SECONDS)
        for i in (0, 2)
        for s in (starts[i], *(pr.moved(starts, k)[i] for k in weeks))
    ]
    assert [(s, n) for s, n, _ in reads] == want
    assert acc.event_ids == [7]


def test_the_log_population_is_each_site_s_at_each_radius_a_zero_left_out() -> None:
    units = [(1, 10.0, 20.0), (2, 11.0, 21.0), (1, 10.0, 20.0)]

    def population(lat: float, lon: float, radius: float) -> float:
        return 0.0 if lat == 11.0 and radius == 50.0 else 1_000.0 * radius

    got = br.log_population(units, population)
    assert set(got) == {50.0, 100.0, 200.0}
    assert got[100.0] == {
        (1, 10.0, 20.0): math.log10(100_000.0),
        (2, 11.0, 21.0): math.log10(100_000.0),
    }
    assert got[50.0] == {(1, 10.0, 20.0): math.log10(50_000.0)}


def test_section_6_9_4_s_p_is_production_s_joint_linear_p(
    reads: list[tuple[datetime, int, frozenset[int]]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
) -> None:
    events = [ta.from_window(_synthetic(T0 + timedelta(days=k), 60)) for k in range(6)]
    baselines = [ta.from_window(_synthetic(T0 + timedelta(days=k, hours=1), 60)) for k in range(12)]
    data = SimpleNamespace(artefact_events=events, artefact_baselines=baselines)
    got = br.production_timing_p(5)(data)  # type: ignore[arg-type]
    want = ta.run_timing_archive_test(events, baselines, B=10_000, seed=5).joint_linear_p
    assert got == want


def test_run_primary_refuses_an_unknown_carrier_or_missing_data() -> None:
    common: dict[str, Any] = {
        "coding": {},
        "site_of": lambda e, t: None,
        "log_pop": {},
        "c_phi": 0.5,
        "minimums": PROVISIONAL_MINIMUMS,
        "seeds": {"boot": 1, "timing": 2},
        "half": "keep",
    }
    with pytest.raises(ValueError):
        br.run_primary("central", central=None, period=None, **common)
    with pytest.raises(ValueError):
        br.run_primary("period", central=None, period=None, **common)
    with pytest.raises(ValueError):
        br.run_primary("other", central=None, period=None, **common)


def _record(**verdicts: str) -> dict[str, Any]:
    at = {
        "device_family": "consistent",
        "population_density": "underpowered",
        "event_category": "not_supported",
        "timing_archive": "consistent",
        **verdicts,
    }
    return {
        "levels": {"0.05": dict(at), "0.0125": {**at, "device_family": "not_supported"}},
        "device_family_mmd2": {"Orion": 1e-4},
        "population_slope": None,
        "event_category_mmd2": {},
        "timing_p": 0.01,
    }


class TestTheEntries:
    SURVIVING = ("§6.9.1", "§6.9.2", "§6.9.4")

    def test_a_demoted_test_carries_its_reason_and_no_verdict(self) -> None:
        got = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
        )
        assert (
            got["event_category"]["verdicts"] is None and "§9.4" in got["event_category"]["demoted"]
        )

    def test_both_levels_only_under_the_fallback(self) -> None:
        no = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
        )
        yes = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=True,
            minimums=PROVISIONAL_MINIMUMS,
        )
        assert no["device_family"]["verdicts"] == {"0.05": "consistent"}
        assert yes["device_family"]["verdicts"] == {"0.05": "consistent", "0.0125": "not_supported"}
        assert yes["timing_archive"]["p"] == 0.01

    def test_an_underpowered_test_names_the_minimums_it_fell_short_of(self) -> None:
        got = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
        )
        assert got["population_density"]["underpowered"]["minimums"] == {
            "events_per_egg": PROVISIONAL_MINIMUMS["events_per_egg"],
            "contributing_eggs": PROVISIONAL_MINIMUMS["contributing_eggs"],
        }
        assert got["device_family"]["underpowered"] is None

    def test_section_6_9_4_is_never_underpowered_and_a_foreign_verdict_is_refused(self) -> None:
        with pytest.raises(ValueError):
            br.primary_entries(
                _record(timing_archive="underpowered"),
                surviving_tests=self.SURVIVING,
                fallback_adopted=False,
                minimums=PROVISIONAL_MINIMUMS,
            )
        with pytest.raises(ValueError):
            br.primary_entries(
                _record(device_family="maybe"),
                surviving_tests=self.SURVIVING,
                fallback_adopted=False,
                minimums=PROVISIONAL_MINIMUMS,
            )


# ------------------------------------------------------------------------------------- §6.9.9


def _mask_result(fires: bool) -> Any:
    from gcpsig.alternatives.attribution import MaskFamily
    from gcpsig.alternatives.mask_family import SIGN_TIER_GATED, MaskFamilyResult

    return MaskFamilyResult(
        statistic=0.01,
        p_value=0.004 if fires else 0.4,
        alpha=0.05,
        n_permutations=10_000,
        magnitude_fires=fires,
        sign_tier=SIGN_TIER_GATED,
        verdict=MaskFamily.MAGNITUDE_ONLY if fires else MaskFamily.NOT_SUPPORTED,
        classes={},
        statistic_interval=(0.0, 0.02),
        n_events=12,
        exploratory_reason=None,
    )


class TestSection699sEntry:
    SURVIVING = ("§6.9.1", "§6.9.9")

    def test_a_surviving_test_reads_its_verdict_tier_and_p_at_b_10000(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        asked: list[int] = []

        def run(excesses: Any, *, seed: int, n_permutations: int, exploratory_reason: Any) -> Any:
            asked.append(n_permutations)
            return _mask_result(True)

        monkeypatch.setattr(mf, "run_mask_family_test", run)
        entry = br.mask_family_entry(
            [], surviving_tests=self.SURVIVING, seed=1, exploratory_reason=None
        )
        assert asked == [10_000]
        assert (entry["verdict"], entry["sign_tier"], entry["p"]) == (
            "magnitude_only",
            "gated",
            0.004,
        )
        assert entry["demoted"] is None and entry["undefined"] is None
        assert entry["result"]["verdict"] == "magnitude_only"

    def test_a_demoted_test_reads_demoted_and_keeps_its_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mf, "run_mask_family_test", lambda *a, **kw: _mask_result(True))
        entry = br.mask_family_entry(
            [], surviving_tests=("§6.9.1",), seed=1, exploratory_reason=None
        )
        assert entry["verdict"] == "demoted" and "§9.4" in entry["demoted"]
        assert entry["result"]["p_value"] == 0.004

    def test_an_undefined_statistic_reads_demoted_with_its_reason(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The owner's decision of 2026-12-05: not evaluable reads demoted, never not_supported."""

        def undefined(*a: Any, **kw: Any) -> Any:
            raise ValueError("§6.9.9 reads no deterministic pair or no any-Mindsong pair")

        monkeypatch.setattr(mf, "run_mask_family_test", undefined)
        kept = br.mask_family_entry(
            [], surviving_tests=self.SURVIVING, seed=1, exploratory_reason=None
        )
        assert kept["verdict"] == "demoted" and "result" not in kept
        assert kept["demoted"] == br.UNDEFINED_READING
        assert kept["undefined"] == "§6.9.9 reads no deterministic pair or no any-Mindsong pair"
        # K's demotion, where there is one, is the reason recorded; the undefined beside it.
        demoted = br.mask_family_entry(
            [], surviving_tests=("§6.9.1",), seed=1, exploratory_reason=None
        )
        assert demoted["verdict"] == "demoted" and "§9.4" in demoted["demoted"]
        assert demoted["undefined"]


CONFIG5 = Phase5Config(
    effect_floor=1e-3, period_floor=1.4e-3, B=99, bootstrap_resamples=99, null_draws=30
)
SPAN = {"first_day": "2000-01-01", "last_day": "2015-12-31"}
HOLD = {"verdict": "/p1.json", "sha256": "d" * 64, "git_commit": "c" * 40}


def _phase5_doc(**change: Any) -> dict[str, Any]:
    from dataclasses import asdict

    doc: dict[str, Any] = {
        "synthetic_stand_in": False,
        "phase1_verdict": dict(HOLD),
        "span": dict(SPAN),
        "registry": {"path": "/r.html", "sha256": "a" * 64},
        "primary": {"reading": {"carrier": "central"}},
        "provenance": {"config": asdict(CONFIG5), "import_manifest": {"clean": True}},
    }
    doc.update(change)
    return doc


def _failures(doc: dict[str, Any], **kw: Any) -> list[str]:
    args: dict[str, Any] = {
        "synthetic_stand_in": False,
        "phase1_verdict": HOLD,
        "span": SPAN,
        "registry_sha256": "a" * 64,
        "config": CONFIG5,
        **kw,
    }
    return br.phase5_record_failures(doc, **args)


class TestThePhase5RecordIsThisRuns:
    def test_this_run_s_record_passes(self) -> None:
        assert _failures(_phase5_doc()) == []

    @pytest.mark.parametrize(
        "change",
        [
            {"synthetic_stand_in": True},
            {"phase1_verdict": {**HOLD, "sha256": "e" * 64}},
            {"phase1_verdict": {**HOLD, "git_commit": "b" * 40}},
            {"span": {**SPAN, "last_day": "2014-12-31"}},
            {"registry": {"path": "/r.html", "sha256": "b" * 64}},
            {"primary": {"reading": {"carrier": "combined"}}},
            {"primary": {}},
        ],
        ids=["kind", "verdict", "commit", "span", "registry", "carrier", "no-reading"],
    )
    def test_each_field_changed_alone_is_refused(self, change: dict[str, Any]) -> None:
        assert len(_failures(_phase5_doc(**change))) == 1

    def test_other_registered_values_or_a_dirty_tree_are_refused(self) -> None:
        from dataclasses import asdict, replace

        other = _phase5_doc()
        other["provenance"]["config"] = asdict(replace(CONFIG5, B=100))
        assert len(_failures(other)) == 1
        dirty = _phase5_doc()
        dirty["provenance"]["import_manifest"] = {"clean": False}
        assert len(_failures(dirty)) == 1
        # A dry run's record is read from any tree, and names no verdict.
        dry = _phase5_doc(synthetic_stand_in=True, phase1_verdict=None)
        dry["provenance"]["import_manifest"] = {"clean": False}
        assert _failures(dry, synthetic_stand_in=True, phase1_verdict=None) == []


# ------------------------------------------------------------------------------- §6.9.5, §6.9.6


def _event(event_id: int, start: datetime) -> Any:
    return br.HeadlineEvent(
        event_id=event_id,
        t_start=start,
        window=_synthetic(start, 60),
        baselines=(_synthetic(start + timedelta(hours=1), 60),),
    )


def test_each_stratum_s_composition_is_counted_by_its_utc_weekday() -> None:
    # T0 is a Monday. Events on Monday, Monday, Wednesday, Saturday and Sunday.
    assert T0.weekday() == 0
    days = {1: 0, 2: 0, 3: 2, 4: 5, 5: 6}
    coding = {1: "scheduled", 2: "unscheduled", 3: "scheduled", 4: "scheduled", 5: "unclassifiable"}
    events = [_event(e, T0 + timedelta(days=d, hours=3)) for e, d in days.items()]
    composition = br.stratum_composition(events, coding)
    assert composition["weekday"] == {"scheduled": 2, "unscheduled": 1}
    assert composition["weekend"] == {"scheduled": 1, "unclassifiable": 1}
    # Keyed as the stratification names its strata, so each composition sits beside its stratum.
    assert composition["Mon"] == {"scheduled": 1, "unscheduled": 1}
    assert composition["Wed"] == {"scheduled": 1}
    assert composition["Sat"] == {"scheduled": 1}
    assert composition["Sun"] == {"unclassifiable": 1}
    assert composition["Tue"] == composition["Thu"] == composition["Fri"] == {}
    assert len(composition) == 9


def test_a_run_with_no_headline_events_records_each_refusal() -> None:
    entries = br.exploratory_entries([], coding={}, c_phi=0.5, seeds=br.run_seeds())
    assert set(entries) == {"§6.9.5", "§6.9.6"}
    for entry in entries.values():
        assert entry["refused"] and set(entry) == {"reading", "refused"}
