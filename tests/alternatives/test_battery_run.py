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

import json
import math
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import pytest

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.timing_archive as ta
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.network.phase5_run import Phase5Config
from gcpsig.paths.features import phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import supplementaries_run as sr
from tests.network.test_phase5_run import _event as _registry_event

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


def test_an_artefact_free_set_s_section_6_9_4_report_says_why_and_keeps_the_ratio() -> None:
    """Round 8, K2, the branch the end-to-end run cannot reach: no window misses a trial, so the
    evaluation runs no test (p = 1) and the report says why. Oracle, by hand: §6.9.4's ratio with
    both counts zero is Haldane–Anscombe's (½/n_e)/(½/n_b) = n_b/n_e, here 2, with twice the
    baseline seconds."""
    data = be.new_battery_data()
    for k in range(6):
        t = T0 + timedelta(days=k)
        baselines = [_synthetic(t + timedelta(hours=h), 60) for h in (1, 2)]
        be.add_event(data, k, _synthetic(t, 60), baselines, lambda e, w: FAMILY[e], tau=3, depth=5)
    units = {e: (e, 0.0, float(e)) for e in EGGS}
    record = br.run_primary(
        "central",
        central=data,
        period=None,
        coding={k: CATEGORIES[k % 3] for k in range(6)},
        site_of=lambda egg, when: units[egg],
        log_pop={r: {u: 1.0 + 0.1 * u[0] for u in units.values()} for r in (50.0, 100.0, 200.0)},
        c_phi=0.5,
        minimums=PROVISIONAL_MINIMUMS,
        seeds={"boot": 1, "timing": 2},
        half="keep",
    )
    report = record["timing_report"]
    assert record["timing_p"] == 1.0
    assert (report["run"], report["reason"]) == (False, br.ARTEFACT_FREE)
    assert (report["B"], report["joint"], report["per_metric"]) == (None, None, None)
    diagnostic = report["out_of_bound_diagnostic"]
    assert diagnostic["event_exposure"] * 2 == diagnostic["baseline_exposure"] == 12 * 60 * 12
    assert (diagnostic["event_out_of_bound_count"], diagnostic["baseline_out_of_bound_count"]) == (
        0,
        0,
    )
    assert diagnostic["rate_ratio"] == pytest.approx(2.0, rel=1e-12)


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


class TestTheDemotionReasons:
    """The reasons a test carries no verdict, one derivation shared by the record's writer and the
    main-set composer's audit. Oracle: §9.4 (K's surviving tests) and §10 (a failed dataset
    demotes the tests reading it), each reason given where both apply."""

    AUX: ClassVar[dict[str, str]] = {"§6.9.2": "§10: the population raster fails (§11)"}

    def test_each_reason_that_applies_is_given(self) -> None:
        both = br.demotion_reason("§6.9.2", surviving_tests=("§6.9.1",), auxiliary=self.AUX)
        assert both == f"{br.K_DEMOTED}; {self.AUX['§6.9.2']}"
        assert (
            br.demotion_reason("§6.9.2", surviving_tests=("§6.9.2",), auxiliary=self.AUX)
            == (self.AUX["§6.9.2"])
        )
        assert br.demotion_reason("§6.9.1", surviving_tests=(), auxiliary={}) == br.K_DEMOTED
        assert br.demotion_reason("§6.9.1", surviving_tests=("§6.9.1",), auxiliary={}) is None

    def test_section_6_9_9_is_unread_on_a_failed_egg_host_file_and_undefined_otherwise(
        self,
    ) -> None:
        failed = {"egghosts": "fails its sha256"}
        egghosts = br.mask_auxiliary(failed)
        assert egghosts is not None and egghosts == aux.demotions(failed)["§6.9.9"]
        assert br.mask_auxiliary({"raster": "fails its sha256"}) is None
        kept = ("§6.9.9",)
        assert (
            br.mask_demotion_reason(surviving_tests=kept, auxiliary=None, undefined=False) is None
        )
        assert br.mask_demotion_reason(surviving_tests=kept, auxiliary=None, undefined=True) == (
            br.UNDEFINED_READING
        )
        # An unread test has no statistic, defined or not.
        assert br.mask_demotion_reason(surviving_tests=(), auxiliary=egghosts, undefined=True) == (
            f"{br.K_DEMOTED}; {egghosts}"
        )

    def test_the_levels_are_alpha_and_alpha_over_four_under_the_fallback(self) -> None:
        assert br.entry_levels(fallback_adopted=False) == ("0.05",)
        assert br.entry_levels(fallback_adopted=True) == ("0.05", "0.0125")


class TestTheEntries:
    SURVIVING = ("§6.9.1", "§6.9.2", "§6.9.4")

    def test_a_demoted_test_carries_its_reason_and_no_verdict(self) -> None:
        got = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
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
            auxiliary={},
        )
        yes = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=True,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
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
            auxiliary={},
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
                auxiliary={},
            )
        with pytest.raises(ValueError):
            br.primary_entries(
                _record(device_family="maybe"),
                surviving_tests=self.SURVIVING,
                fallback_adopted=False,
                minimums=PROVISIONAL_MINIMUMS,
                auxiliary={},
            )


class TestAFailedDatasetDemotesItsReaders:
    """§10 through the entries: a test a failed dataset reads carries no verdict and the reason."""

    SURVIVING = ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4")
    REASON = (
        "§10: the GPW population raster fails its hash: its SHA-256 is not the frozen one (§11)"
    )

    def _entries(self, auxiliary: dict[str, str], surviving: tuple[str, ...]) -> Any:
        return br.primary_entries(
            _record(),
            surviving_tests=surviving,
            fallback_adopted=True,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary=auxiliary,
        )

    def test_only_the_named_test_is_demoted_and_the_others_are_as_they_were(self) -> None:
        clean = self._entries({}, self.SURVIVING)
        got = self._entries({"§6.9.2": self.REASON}, self.SURVIVING)
        assert got["population_density"] == {
            "section": "§6.9.2",
            "verdicts": None,
            "demoted": self.REASON,
        }
        assert clean["population_density"]["verdicts"] is not None
        for test in ("device_family", "event_category", "timing_archive"):
            assert got[test] == clean[test]

    def test_a_test_k_and_a_dataset_both_demoted_carries_both_reasons(self) -> None:
        got = self._entries({"§6.9.3": self.REASON}, ("§6.9.1", "§6.9.2", "§6.9.4"))
        demoted = got["event_category"]["demoted"]
        assert demoted == f"{br.K_DEMOTED}; {self.REASON}"


# ------------------------------------------------------------------------------------- coding


class TestTheCoding:
    """§6.9.3's coding: three files or none, the locked one the sheets' reconciliation, κ beside."""

    S = ("§6.9.1", "§6.9.3")

    @pytest.mark.parametrize(
        "given",
        [(True, False, False), (False, True, True), (True, True, False), (False, False, True)],
    )
    def test_some_files_without_the_others_are_refused(self, given: tuple[bool, ...]) -> None:
        for frozen in (True, False):
            assert br.coding_refusal(given, frozen=frozen, surviving_tests=self.S) is not None

    def test_none_given_is_refused_only_where_a_coding_is_frozen_and_section_6_9_3_survives(
        self,
    ) -> None:
        none = (False, False, False)
        assert br.coding_refusal(none, frozen=True, surviving_tests=self.S) is not None
        assert br.coding_refusal(none, frozen=False, surviving_tests=self.S) is None
        assert br.coding_refusal(none, frozen=True, surviving_tests=("§6.9.1",)) is None
        for frozen in (True, False):
            assert br.coding_refusal((True,) * 3, frozen=frozen, surviving_tests=self.S) is None

    FIRST: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "diffuse_onset",
        3: "scheduled_low_broadcast",
    }
    SECOND: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "scheduled_low_broadcast",
        3: "scheduled_low_broadcast",
    }
    # Their reconciliation by §6.9.3's rule, written out: event 2 disagrees, so unclassifiable.
    LOCKED: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "unclassifiable",
        3: "scheduled_low_broadcast",
    }

    def test_the_sheets_reconciliation_coding_every_event_read_passes(self) -> None:
        assert br.coding_failure(self.LOCKED, self.FIRST, self.SECOND, [1, 2, 3, 3]) is None

    def test_a_locked_coding_that_is_not_the_reconciliation_fails(self) -> None:
        for event, category in ((2, "diffuse_onset"), (1, "unclassifiable")):
            locked = {**self.LOCKED, event: category}
            assert br.coding_failure(locked, self.FIRST, self.SECOND, [1]) is not None
        fewer = {k: v for k, v in self.LOCKED.items() if k != 3}
        assert br.coding_failure(fewer, self.FIRST, self.SECOND, [1]) is not None

    def test_an_event_the_run_reads_that_nobody_coded_fails(self) -> None:
        assert br.coding_failure(self.LOCKED, self.FIRST, self.SECOND, [1, 4]) is not None

    def test_sheets_that_coded_different_events_fail_the_check(self) -> None:
        second = {**self.SECOND, 4: "diffuse_onset"}
        assert br.coding_failure(self.LOCKED, self.FIRST, second, [1]) is not None

    def test_kappa_is_cohens_on_the_tuning_set_and_on_every_coded_event_each_labelled(
        self,
    ) -> None:
        """Round 8, S2. Oracle: §9.4, κ "is computed on the tuning-set events", by hand. On all
        three: p_o = 2/3; first's counts B1 D1 S1, second's B1 S2: p_e = (1 + 2) / 9 = 1/3,
        κ = (2/3 − 1/3) / (1 − 1/3) = 1/2. On the tuning set, events 1 and 2: p_o = 1/2; first's
        B1 D1, second's B1 S1: p_e = 1/4, κ = (1/2 − 1/4) / (3/4) = 1/3."""
        got = br.kappa_entry(self.FIRST, self.SECOND, [1, 2])
        assert set(got) == {"tuning_set", "all_coded"}
        tuning, every = got["tuning_set"], got["all_coded"]
        assert (tuning["events"], tuning["undefined"]) == (2, None)
        assert math.isclose(tuning["kappa"], 1 / 3, rel_tol=1e-12)
        assert (every["events"], every["undefined"]) == (3, None)
        assert math.isclose(every["kappa"], 0.5, rel_tol=1e-12)

    def test_kappa_undefined_is_reported_with_its_reason(self) -> None:
        one = dict.fromkeys((1, 2), "diffuse_onset")
        got = br.kappa_entry(one, one, [1])
        assert all(got[k]["kappa"] is None and got[k]["undefined"] for k in got)
        # A tuning-set event no rater coded leaves §9.4's κ undefined; the whole sheet's is read.
        uncoded = br.kappa_entry(self.FIRST, self.SECOND, [1, 4])
        assert uncoded["tuning_set"]["kappa"] is None and uncoded["tuning_set"]["undefined"]
        assert uncoded["all_coded"]["undefined"] is None

    def test_the_tuning_set_events_are_the_plan_s_at_the_headline_duration(self) -> None:
        """Oracle: the tuning set is 1998-08-01 to 1999-12-31 (``gcpsig.config.TUNING_SET``)."""
        registry = EventRegistry(
            events=(
                _registry_event(0, date(1999, 6, 1), 3),
                _registry_event(1, date(2010, 1, 25), 3),
            )
        )
        assert br.tuning_event_ids(registry) == [1]

    def test_with_no_coding_read_every_event_reads_unclassifiable(self) -> None:
        assert br.unread_coding([3, 1, 3]) == {1: "unclassifiable", 3: "unclassifiable"}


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


#: No event read and no pair left out: the excesses the stand-in tests are handed.
_NONE = mf.PairExcesses((), 0)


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
            _NONE, surviving_tests=self.SURVIVING, seed=1, exploratory_reason=None, auxiliary=None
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
            _NONE, surviving_tests=("§6.9.1",), seed=1, exploratory_reason=None, auxiliary=None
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
            _NONE, surviving_tests=self.SURVIVING, seed=1, exploratory_reason=None, auxiliary=None
        )
        assert kept["verdict"] == "demoted" and "result" not in kept
        assert kept["demoted"] == br.UNDEFINED_READING
        assert kept["undefined"] == "§6.9.9 reads no deterministic pair or no any-Mindsong pair"
        # K's demotion, where there is one, is the reason recorded; the undefined beside it.
        demoted = br.mask_family_entry(
            _NONE, surviving_tests=("§6.9.1",), seed=1, exploratory_reason=None, auxiliary=None
        )
        assert demoted["verdict"] == "demoted" and "§9.4" in demoted["demoted"]
        assert demoted["undefined"]

    def test_a_failed_egg_host_file_reads_demoted_and_is_not_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def never(*a: Any, **kw: Any) -> Any:
            raise AssertionError("§6.9.9 run without its families")

        monkeypatch.setattr(mf, "run_mask_family_test", never)
        reason = "§10: the locked egg-host file fails its hash (§11)"
        kept = br.mask_family_entry(
            _NONE, surviving_tests=self.SURVIVING, seed=1, exploratory_reason=None, auxiliary=reason
        )
        assert kept["verdict"] == "demoted" and kept["demoted"] == reason
        assert "result" not in kept and kept["undefined"] is None
        both = br.mask_family_entry(
            _NONE, surviving_tests=("§6.9.1",), seed=1, exploratory_reason=None, auxiliary=reason
        )
        assert both["demoted"] == f"{br.K_DEMOTED}; {reason}"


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
        "events": [3, 1, 2],
        "period_events": [1, 2],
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
            {"events": ["3", 1, 2]},
            {"period_events": [1, True]},
        ],
        ids=["kind", "verdict", "commit", "span", "registry", "event-as-text", "event-as-bool"],
    )
    def test_each_field_changed_alone_is_refused(self, change: dict[str, Any]) -> None:
        assert len(_failures(_phase5_doc(**change))) == 1

    @pytest.mark.parametrize(
        "reading",
        [{"reading": {"carrier": "combined"}}, {"reading": {"carrier": None}}, {}],
        ids=["neither-rule", "none", "no-reading"],
    )
    def test_a_carrier_that_is_not_a_rule_is_refused(self, reading: dict[str, Any]) -> None:
        """§6.9.9 reads the windows of the rule that carried Phase 5, so a record naming none is
        refused here, where the supplementaries' reader passes it (it reads ``None`` as no
        carrier). A carrier neither rule, or none to read, the supplementaries' checks refuse too."""
        failures = _failures(_phase5_doc(primary=reading))
        assert failures and all("carr" in f for f in failures)
        assert sr.phase5_record_failures(
            _phase5_doc(primary=reading),
            synthetic_stand_in=False,
            phase1_verdict=HOLD,
            span=SPAN,
            registry_sha256="a" * 64,
            config=CONFIG5,
        ) == ([] if reading == {"reading": {"carrier": None}} else failures[:1])

    def test_the_record_s_events_and_carrier_are_read_as_the_supplementaries_read_them(
        self, tmp_path: Any
    ) -> None:
        path = tmp_path / "phase5_record.json"
        path.write_text(json.dumps(_phase5_doc()), encoding="utf-8")
        got = br.read_phase5_carrier(
            path,
            synthetic_stand_in=False,
            phase1_verdict=HOLD,
            span=SPAN,
            registry_sha256="a" * 64,
            config=CONFIG5,
        )
        assert (got.carrier, got.event_ids, got.period_event_ids) == ("central", (3, 1, 2), (1, 2))
        assert got == sr.read_phase5_carrier(
            path,
            synthetic_stand_in=False,
            phase1_verdict=HOLD,
            span=SPAN,
            registry_sha256="a" * 64,
            config=CONFIG5,
        )

    @pytest.mark.parametrize(
        ("where", "spelled"),
        [
            (("synthetic_stand_in",), 0),
            (("provenance", "config", "B"), 99.0),
            (("provenance", "config", "effect_floor"), "0.001"),
            (("provenance", "import_manifest", "clean"), 1),
        ],
        ids=["kind-as-int", "count-as-float", "number-as-text", "clean-as-int"],
    )
    def test_a_value_spelled_as_another_type_is_refused(
        self, where: tuple[str, ...], spelled: Any
    ) -> None:
        """Each value is read by its type, as the main-set composer reads a record's numbers and
        counts: a bool is not ``0`` or ``1``, a count not a float, a number not its text. ``==``
        reads the first two as the value they spell; ``float()`` would read the third."""
        doc = _phase5_doc()
        node = doc
        for key in where[:-1]:
            node = node[key]
        node[where[-1]] = spelled
        assert len(_failures(doc)) == 1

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


def test_with_no_coding_read_section_6_9_5_reports_no_composition_and_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import gcpsig.alternatives.day_of_week as dow
    import gcpsig.alternatives.spectral_band as sb

    monkeypatch.setattr(dow, "run_day_of_week_analysis", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(sb, "run_spectral_band_analysis", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(br, "asdict", lambda result: {})
    events = [_event(1, T0)]
    read = br.exploratory_entries(
        events, coding={1: "scheduled"}, coding_unread=None, c_phi=0.5, seeds=br.run_seeds()
    )
    assert read["§6.9.5"]["composition"] == br.stratum_composition(events, {1: "scheduled"})
    assert read["§6.9.5"]["composition_unread"] is None
    unread = br.exploratory_entries(
        events,
        coding=br.unread_coding([1]),
        coding_unread="the locked event-category coding fails its hash",
        c_phi=0.5,
        seeds=br.run_seeds(),
    )
    assert unread["§6.9.5"]["composition"] is None
    assert (
        unread["§6.9.5"]["composition_unread"] == "the locked event-category coding fails its hash"
    )


def test_a_run_with_no_headline_events_records_each_refusal() -> None:
    entries = br.exploratory_entries(
        [], coding={}, coding_unread=None, c_phi=0.5, seeds=br.run_seeds()
    )
    assert set(entries) == {"§6.9.5", "§6.9.6"}
    for entry in entries.values():
        assert entry["refused"] and set(entry) == {"reading", "refused"}


# ----------------------------------------------------------------------------- the network tie


def _network(rng: np.random.Generator, *, shift: float = 0.0) -> be.BatteryData:
    """Eight events and three baselines each, as their headline features (depth 5) stand."""
    dim = sum(4**n for n in range(1, HEADLINE_DEPTH + 1))
    data = be.new_battery_data()
    for event in range(8):
        data.event_ids.append(event)
        data.baseline_owners.extend([event] * 3)
        data.network_events.append(rng.standard_normal(dim) + shift)
        data.network_baselines.extend(list(rng.standard_normal((3, dim))))
    return data


def test_the_central_battery_is_held_to_test_a_s_statistic_within_its_tolerance() -> None:
    """Round 8, R4. Oracle: Test A's statistic, the unbiased linear MMD² of the φ-weighted rows
    (``linear_mmd_squared``), and the estimator terms' scale, the larger arm's mean squared norm
    summed row by row. The tie passes the statistic itself and anything within
    :data:`br.NETWORK_TIE_RTOL` of that scale, and refuses a statistic twice as far, a contrast
    with one event's row moved, and a stratum with no MMD²."""
    data = _network(np.random.default_rng(4), shift=0.05)
    events = phi_weight(np.asarray(data.network_events), c=0.5, depth=HEADLINE_DEPTH)
    baselines = phi_weight(np.asarray(data.network_baselines), c=0.5, depth=HEADLINE_DEPTH)
    statistic = float(linear_mmd_squared(events, baselines))
    scale = max(sum(float(r @ r) for r in rows) / len(rows) for rows in (events, baselines))
    step = br.NETWORK_TIE_RTOL * scale

    def tie(network: float | None, stated: float) -> str | None:
        return br.network_tie_failure(data, network, stated, c_phi=0.5)

    assert tie(statistic, statistic) is None
    assert tie(statistic, statistic + 0.5 * step) is None
    assert tie(statistic, statistic - 0.5 * step) is None
    assert isinstance(tie(statistic, statistic + 2 * step), str)
    assert isinstance(tie(statistic, statistic - 2 * step), str)
    assert isinstance(tie(None, statistic), str)
    other = _network(np.random.default_rng(4), shift=0.05)
    other.network_events[0] = other.network_events[0] + 0.1
    moved = float(
        linear_mmd_squared(
            phi_weight(np.asarray(other.network_events), c=0.5, depth=HEADLINE_DEPTH), baselines
        )
    )
    assert isinstance(tie(moved, statistic), str)
