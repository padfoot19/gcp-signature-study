"""Generator routing at the zones (lock-in reminder 17; amendment 2026-11-14, third entry).

Oracles: the controls' own spec builder at their own grids (an arm must rebuild the replicates the
α = 0.05 routing counted), ``_run_replicate`` on the same spec (the record's shared fields), the
production entry points on the replicate's later children (Test C, the bootstrap), and §7.4's
text for the outcome a hand-built record must reach on each Phase-4 branch.

The pre-R pilot (design notes 2026-12-05, sixth entry): its seed's roots against the lock-in run's,
written out by hand; a timed replicate against the same replicate untimed; and the record audit
against the producer's own records and a planted fault each.
"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.anchor import bracket_grid, rho_window_equivalent
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_CURVE,
    _ARM_O8_VERDICT,
    _ARM_TYPE_I,
    DEFAULT_FEATURE_FORM,
    OUTCOME8_GRID_MULTIPLES,
    _curve_specs,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    simulate_replicate,
)
from gcpsig.mmd.bootstrap import event_bootstrap_interval
from gcpsig.paths.features import phi_weight
from gcpsig.paths.polynomial_feature import feature_form_echo
from gcpsig.supervised import main_set_outcome as mso
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.outcome import Phase5Resolution, read_phase5
from gcpsig.supervised.test_c import run_test_c_on_features

GEOMETRY: dict[str, Any] = {
    # §6.8.7's M = 467 (the owner's decision of 2026-12-08, item 20 (a); 465 from amendment
    # 2026-11-30, third entry, and the nominal 450 before).
    "m_events": 467,
    "n_baseline_per_event": 10,
    "T_seconds": 900,
    "n_eggs": 30,
    "depth": 5,
    "B": 10_000,
    "chunk_size": 500,
    "sub_window_tau": 3,
}


class TestTheArmsRebuildTheirControlsReplicates:
    def test_ii_is_the_bracket_curves_point_at_rho_w(self) -> None:
        grid = bracket_grid(n_eggs=30, T_w_seconds=900.0)
        curve = _curve_specs(
            master_seed=7,
            arm=_ARM_CURVE,
            grid=grid,
            c_phi=0.5,
            n_replicates=3,
            with_phase5=True,
            feature_form=DEFAULT_FEATURE_FORM,
            **GEOMETRY,
        )
        at_rho_w = [s for s in curve if abs(s.rho - rho_window_equivalent(30, 900.0)) < 1e-15]
        assert gr.arm_specs("ii", c_phi=0.5, seed=7, n_replicates=3) == at_rho_w

    def test_v_is_the_outcome_8_controls_point_at_rho_w(self) -> None:
        rho_w = rho_window_equivalent(30, 900.0)
        control = _curve_specs(
            master_seed=7,
            arm=_ARM_O8_VERDICT,
            grid=[rho_w * f for f in OUTCOME8_GRID_MULTIPLES],
            c_phi=0.5,
            n_replicates=2,
            with_phase5=True,
            injection="sign_balanced",
            feature_form=DEFAULT_FEATURE_FORM,
            **GEOMETRY,
        )
        assert gr.arm_specs("v", c_phi=0.5, seed=7, n_replicates=2) == [
            s for s in control if s.rho == rho_w
        ]

    def test_the_null_is_the_type_i_arms_and_the_counts_are_the_controls(self) -> None:
        null = gr.arm_specs(gr.NULL_LABEL, c_phi=0.5, seed=7)
        assert len(null) == gr.N_NULL_REPLICATES
        assert {(s.arm, s.rho, s.c_phi, s.with_phase5) for s in null} == {
            (_ARM_TYPE_I, 0.0, 1.0, False)
        }
        assert len(gr.arm_specs("ii", c_phi=0.5)) == 800
        assert len(gr.arm_specs("iii", c_phi=0.5)) == 900
        with pytest.raises(ValueError):
            gr.arm_specs("iv", c_phi=0.5)


SMALL = _ReplicateSpec(
    master_seed=41,
    arm=_ARM_CURVE,
    rho=0.05,
    c_phi=0.5,
    replicate=0,
    m_events=10,
    n_baseline_per_event=3,
    T_seconds=60,
    n_eggs=6,
    depth=5,
    B=199,
    chunk_size=64,
    with_phase5=True,
    sub_window_tau=3,
)


@pytest.fixture(scope="module")
def small_record() -> dict[str, Any]:
    return gr.routing_replicate(SMALL, label="ii")


@pytest.fixture(scope="module")
def small_null_record() -> dict[str, Any]:
    null_spec = replace(SMALL, arm=_ARM_TYPE_I, rho=0.0, c_phi=1.0, with_phase5=False)
    return gr.routing_replicate(null_spec, label=gr.NULL_LABEL)


class TestTheReplicateRecord:
    def test_its_shared_fields_are_the_controls(self, small_record: dict[str, Any]) -> None:
        control = _run_replicate(SMALL)
        assert small_record["test_a_p"] == control.test_a_p
        assert small_record["test_a_mmd"] == control.test_a_mmd
        assert small_record["p5_joint_p"] == control.p5_joint_p
        assert small_record["test_b_p_fwer"] == list(control.test_b_p_fwer or ())

    def test_its_new_draws_are_the_later_children(self, small_record: dict[str, Any]) -> None:
        draws = simulate_replicate(SMALL)
        c_seq, boot_seq, _, _ = draws.seed_seq.spawn(4)

        def seed_of(s: np.random.SeedSequence) -> int:
            return int(s.generate_state(1, dtype=np.uint32)[0])

        production = run_test_c_on_features(draws.X, draws.Y, depth=5, seed=seed_of(c_seq))
        assert np.mean(small_record["test_c_fold_aucs"]) == pytest.approx(
            production.full_signature_auc, abs=1e-15
        )
        assert small_record["effect_interval"] == list(
            event_bootstrap_interval(
                phi_weight(draws.X, c=0.5, depth=5),
                phi_weight(draws.Y, c=0.5, depth=5),
                n_boot=10_000,
                seed=seed_of(boot_seq),
            )
        )
        assert (small_record["locus"] is not None) == (small_record["test_a_p"] < 0.05)

    def test_a_null_record_holds_test_c_only(self, small_null_record: dict[str, Any]) -> None:
        assert set(small_null_record) == {
            "arm",
            "replicate",
            "rho",
            "c_phi",
            "test_c_fold_aucs",
            "feature_form",
            "feature_digest",
        }


ZONES = gr.ZoneValues(effect_threshold=1e-4, auc_floor=0.54, phase5_floor=2e-3)
#: The real shared null's size, so its smallest p, 1/801, is below §7.1's 0.005.
NULL = np.linspace(0.45, 0.55, gr.N_NULL_REPLICATES)


def _record(**over: Any) -> dict[str, Any]:
    """A replicate every test rejects cleanly, with the correlation locus and Phase 5 relational."""
    record: dict[str, Any] = {
        "arm": "ii",
        "replicate": 0,
        "test_a_p": 1e-4,
        "test_a_mmd": 1e-3,
        "test_b_p_unadjusted": [0.5, 1e-4, 0.5, 0.5, 0.5],
        "test_b_p_fwer": [0.6, 2e-4, 0.6, 0.6, 0.6],
        "effect_interval": [5e-4, 2e-3],
        "test_c_fold_aucs": [0.62, 0.60, 0.61, 0.63, 0.59],
        "p5_joint_p": 1e-4,
        "p5_joint_mmd": 5e-3,
        "p5_interval": [1e-3, 9e-3],
        "locus": "correlation",
        **feature_form_echo(DEFAULT_FEATURE_FORM, tau=3),
    }
    record.update(over)
    return record


class TestTheRouting:
    def test_phase_4_decides_outcome_1_against_4(self) -> None:
        """§7.4: Outcome 1 is a rejection with the correlation locus, Phase-4 enrichment and Phase 5
        relational; without the enrichment the same pattern is Outcome 4."""
        routed = gr.route_replicate(_record(), zones=ZONES, null=NULL)
        assert routed.zones == (Zone.CLEAN_REJECTION,) * 3
        assert (routed.with_enrichment, routed.without_enrichment) == ("Outcome 1", "Outcome 4")
        assert routed.alpha_routing == "both"

    def test_a_clean_null_beside_a_relational_phase_5_is_outcome_8_or_the_mixed_pattern(
        self,
    ) -> None:
        """§7.4 Outcome 8 needs no Phase-4 enrichment; with it Outcomes 8 and 13 are both met, a
        mixed pattern (§7.5, amendment 2026-11-13, second entry)."""
        record = _record(
            test_a_p=0.6,
            test_a_mmd=-1e-5,
            test_b_p_unadjusted=[0.6] * 5,
            test_b_p_fwer=[0.9] * 5,
            effect_interval=[-2e-4, 1e-4],
            test_c_fold_aucs=[0.50, 0.49, 0.51, 0.50, 0.50],
            locus=None,
        )
        routed = gr.route_replicate(record, zones=ZONES, null=NULL)
        assert routed.zones[0] is Zone.CLEAN_NULL
        assert routed.without_enrichment == "Outcome 8"
        assert routed.with_enrichment.startswith("§7.5")
        assert routed.alpha_routing == "P5 only"

    def test_bonferroni_reads_the_unadjusted_p_values(self) -> None:
        record = _record(
            test_b_p_unadjusted=[0.5, 0.004, 0.5, 0.5, 0.5],
            test_b_p_fwer=[0.6, 0.004, 0.6, 0.6, 0.6],
        )
        by_max = gr.route_replicate(record, zones=ZONES, null=NULL)
        by_bon = gr.route_replicate(
            record, zones=replace(ZONES, test_b_family_wise="bonferroni"), null=NULL
        )
        assert by_max.zones[1] is Zone.CLEAN_REJECTION
        assert by_bon.zones[1] is Zone.MARGINAL  # 5 × 0.004 = 0.02

    def test_test_c_reads_its_p_and_its_interval_off_the_shared_null(self) -> None:
        """Oracle: §6.3 and §7.1 as amended 2026-11-19. The mean AUC 0.53 sits inside the null's
        spread and below the floor 0.54, so p > 0.2. Its folds agree exactly, so the per-fold
        interval is (0.53, 0.53), wholly above 0.5, and read the tension cell until then. The
        permutation shift on the same null holds 0.5, so the zone is a clean null."""
        record = _record(test_c_fold_aucs=[0.53] * 5)
        routed = gr.route_replicate(record, zones=ZONES, null=NULL)
        p = (1 + int(np.sum(NULL >= 0.53))) / (NULL.size + 1)
        assert p > 0.2
        assert routed.zones[2] is Zone.CLEAN_NULL

    def test_a_rejecting_test_a_without_a_locus_is_refused(self) -> None:
        with pytest.raises(ValueError):
            gr.route_replicate(_record(locus=None), zones=ZONES, null=NULL)

    def test_the_table_counts_one_generator_arm(self) -> None:
        table = gr.routing_table([_record(), _record(replicate=1)], zones=ZONES, null=NULL)
        assert table["enrichment_present"] == {"Outcome 1": 2}
        assert table["enrichment_absent"] == {"Outcome 4": 2}
        assert table["alpha_0_05"] == {"both": 2}
        with pytest.raises(ValueError):
            gr.routing_table([_record(), _record(arm="v")], zones=ZONES, null=NULL)
        with pytest.raises(ValueError):
            gr.null_aucs([_record()])


def test_phase_5_reads_its_interval_at_p_above_0_20() -> None:
    """§7.4's preamble: at p ≥ 0.20 Phase 5's interval separates its clean null (an interval
    holding 0) from the tension cell, which gives no verdict."""
    weak = {"p5_joint_p": 0.5, "p5_joint_mmd": 1e-5}
    holding = gr.route_replicate(_record(**weak, p5_interval=[-1e-3, 1e-3]), zones=ZONES, null=NULL)
    excluding = gr.route_replicate(
        _record(**weak, p5_interval=[1e-4, 1e-3]), zones=ZONES, null=NULL
    )
    assert holding.phase5 == Phase5Resolution.NULL.value
    assert excluding.phase5 == Phase5Resolution.NO_VERDICT.value


#: Phase 5's interval against 0, and the resolution §7.1 gives at p ≥ 0.20 reading it one-sided,
#: on the side its upper-tail p tests (the owner's decision of 2026-12-08 on review round 2's I1,
#: option (b); Appendix A's Phase-5 interval row): typed by hand.
_P5_SIDES: dict[str, tuple[list[float], Phase5Resolution]] = {
    "wholly-below": ([-1e-3, -1e-4], Phase5Resolution.NULL),
    "holds-0": ([-1e-3, 1e-3], Phase5Resolution.NULL),
    "wholly-above": ([1e-4, 1e-3], Phase5Resolution.NO_VERDICT),
}


@pytest.mark.parametrize("p", [0.2, 0.5, 0.1], ids=["p-0.2", "p-0.5", "p-0.1"])
@pytest.mark.parametrize("side", sorted(_P5_SIDES))
def test_phase_5_is_zoned_on_the_side_the_run_and_the_composer_read(p: float, side: str) -> None:
    """Round 2's I1: the routing read Phase 5's interval two-sided, the archive run and the
    outcome composer's audit one-sided, so an interval wholly below 0 at p ≥ 0.20 was the tension
    cell (no verdict) here and the clean null (Phase 5 null, Outcome 6's) there.

    Oracles, neither the routing's code: the resolution typed by hand (:data:`_P5_SIDES`; below
    p = 0.20 the interval is not read, so every side gives one resolution), and the composer's
    audit (:func:`gcpsig.supervised.main_set_outcome._zone_of_arm`), which derives the zone from
    the record's numbers by its own code and refuses a recorded zone that is not it: the routing's
    zone is accepted there. Mirror: at p ≥ 0.20 the two-sided zone of the wholly-below interval is
    refused, so the audit can tell the two sides apart."""
    interval, one_sided = _P5_SIDES[side]
    routed = gr.route_replicate(
        _record(p5_joint_p=p, p5_joint_mmd=1e-5, p5_interval=interval), zones=ZONES, null=NULL
    )
    if p >= 0.2:
        assert routed.phase5 == one_sided.value
    else:
        below = gr.route_replicate(
            _record(p5_joint_p=p, p5_joint_mmd=1e-5, p5_interval=[-1e-3, -1e-4]),
            zones=ZONES,
            null=NULL,
        )
        assert routed.phase5 == below.phase5 == Phase5Resolution.NO_VERDICT.value
    reading = {
        "p": p,
        "carrier": "central",
        "statistic": 1e-5,
        "floor": ZONES.phase5_floor,
        "interval": interval,
    }

    def recorded(excludes: bool) -> dict[str, Any]:
        zone = read_phase5(
            p, 1e-5, effect_floor=ZONES.phase5_floor, effect_ci_excludes_null=excludes
        )
        written: dict[str, Any] = json.loads(json.dumps(asdict(zone)))
        return written

    two_sided = p >= 0.2 and (interval[0] > 0.0 or interval[1] < 0.0)
    above = p >= 0.2 and interval[0] > 0.0
    accepted = mso._zone_of_arm({"zone": recorded(above), "reading": reading})
    assert accepted.resolution.value == routed.phase5
    if two_sided != above:
        with pytest.raises(ValueError):
            mso._zone_of_arm({"zone": recorded(two_sided), "reading": reading})


# ------------------------------------------------------------- the pre-R pilot (a dated measurement)
# docs/preregistration_design_notes.md 2026-12-05, sixth entry.

#: The two master seeds, written out by hand: the pilot's, and RNG_SEED's (gcpsig.config).
PILOT_SEED = 2026120503
LOCK_IN_SEED = 20_260_506
#: Each arm's slot in the controls' seeding, by hand (event_set_calibration's _ARM_* values).
SLOTS = {"null": 3, "ii": 1, "iii": 9, "v": 7}


def _root(spec: _ReplicateSpec) -> tuple[int, ...]:
    """The replicate's root entropy, as the controls seed it (a list: their roots are lists)."""
    entropy: Any = _replicate_seed_seq(spec).entropy
    assert isinstance(entropy, list)
    return tuple(int(v) for v in entropy)


class TestTheMeasurementSeed:
    def test_the_pilots_seed_is_its_own(self) -> None:
        assert gr.MEASUREMENT_SEED == PILOT_SEED != LOCK_IN_SEED

    def test_the_pilot_draws_none_of_the_lock_in_runs_roots(self) -> None:
        """Every pilot task's root is ``[2026120503, slot, ρ, c, replicate]``, and none is among the
        3,400 roots the lock-in run draws, each ``[20260506, …]``."""
        lock_in = {_root(s) for label in SLOTS for s in gr.arm_specs(label, c_phi=0.5, seed=None)}
        assert len(lock_in) == 3_400
        assert {root[0] for root in lock_in} == {LOCK_IN_SEED}
        for label, slot in SLOTS.items():
            c = 1.0 if label == "null" else 0.5
            for spec in gr.arm_specs(label, c_phi=0.5, seed=gr.MEASUREMENT_SEED, n_replicates=2):
                root = _root(spec)
                assert root[:2] == (PILOT_SEED, slot)
                assert root[3:] == (round(c * 1e6), spec.replicate)
                assert root not in lock_in


def _stub_test_c(x: Any, y: Any, *, depth: int, seed: int) -> Any:
    """A Test C that reads what it is given: its AUCs move with the draws and the seed."""
    base = (float(np.sum(x)) + float(np.sum(y)) + seed % 1000) % 1.0
    return np.full(5, 0.25 + base / 2.0)


class TestThePieceTimings:
    """Oracle: the same replicate untimed. Test C, minutes at this geometry and called the same way
    timed or not, is a stand-in that reads its draws and seed, so the comparison still sees them."""

    def test_a_timed_generator_replicate_records_what_an_untimed_one_does(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(gr, "full_signature_fold_aucs", _stub_test_c)
        untimed = gr.routing_replicate(SMALL, label="ii")
        timings: dict[str, float] = {}
        timed = gr.routing_replicate(SMALL, label="ii", timings=timings)
        assert timed == untimed
        ran = set(gr.PIECES) if timed["locus"] is not None else set(gr.PIECES) - {"locus"}
        assert set(timings) == ran
        assert all(np.isfinite(t) and t >= 0.0 for t in timings.values())

    def test_a_null_replicate_times_its_two_pieces(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(gr, "full_signature_fold_aucs", _stub_test_c)
        null_spec = replace(SMALL, arm=_ARM_TYPE_I, rho=0.0, c_phi=1.0, with_phase5=False)
        timings: dict[str, float] = {}
        timed = gr.routing_replicate(null_spec, label=gr.NULL_LABEL, timings=timings)
        assert timed == gr.routing_replicate(null_spec, label=gr.NULL_LABEL)
        assert set(timings) == {"draws", "test_c"}


def _audited(**over: Any) -> dict[str, Any]:
    """:func:`_record` with the fields the producer writes and the routing does not read."""
    record = _record(rho=0.01, c_phi=0.5, level_mmds=[1e-4] * 5, p5_summary_ps=[0.5] * 3)
    record.update(over)
    return record


def _null(**over: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "arm": "null",
        "replicate": 0,
        "rho": 0.0,
        "c_phi": 1.0,
        "test_c_fold_aucs": [0.5] * 5,
        **feature_form_echo(DEFAULT_FEATURE_FORM, tau=3),
    }
    record.update(over)
    return record


def _without(key: str) -> dict[str, Any]:
    record = _audited()
    del record[key]
    return record


class TestTheRecordAudit:
    """``record_failures``: the composer's own audit of one record. Oracle: the producer's records
    pass it; each planted fault is one the routing would read wrongly or not at all."""

    def test_the_producers_records_pass(
        self, small_record: dict[str, Any], small_null_record: dict[str, Any]
    ) -> None:
        assert gr.record_failures(small_record) == []
        assert gr.record_failures(small_null_record) == []
        assert set(small_record) == gr.GENERATOR_RECORD_KEYS
        assert set(small_null_record) == gr.NULL_RECORD_KEYS

    def test_well_formed_records_pass(self) -> None:
        """The control for the faults below."""
        assert gr.record_failures(_audited()) == []
        assert gr.record_failures(_audited(measurement_seed=PILOT_SEED)) == []
        assert gr.record_failures(_audited(test_a_p=0.3, locus=None)) == []
        assert gr.record_failures(_null()) == []

    @pytest.mark.parametrize(
        "record",
        [
            [1, 2],
            _audited(arm="iv"),
            _without("p5_interval"),
            _audited(note="extra"),
            _audited(measurement_seed=7),
            _audited(measurement_seed=LOCK_IN_SEED),
            _audited(replicate="0"),
            _audited(replicate=-1),
            _audited(replicate=True),
            _audited(rho="0.01"),
            _audited(test_c_fold_aucs=[0.6] * 4),
            _audited(test_c_fold_aucs=[1.2, 0.6, 0.6, 0.6, 0.6]),
            _audited(test_a_p=0.0, locus="correlation"),
            _audited(p5_joint_p=float("nan")),
            _audited(test_a_mmd=float("inf")),
            _audited(level_mmds=[]),
            _audited(test_b_p_fwer=[0.5] * 4),
            _audited(test_b_p_unadjusted=[1.5] * 5),
            _audited(p5_summary_ps=[0.5] * 2),
            _audited(effect_interval=[2e-3, 5e-4]),
            _audited(p5_interval=[None, None]),
            _audited(locus="elsewhere"),
            _audited(test_a_p=0.3),
            _audited(locus=None),
            _null(c_phi=0.5),
            _null(rho=0.01),
        ],
        ids=[
            "not-an-object",
            "an-arm-not-run",
            "a-field-missing",
            "a-field-extra",
            "another-measurement-seed",
            "rng-seed-as-a-measurement",
            "replicate-a-string",
            "replicate-negative",
            "replicate-a-bool",
            "rho-a-string",
            "four-folds",
            "an-auc-above-1",
            "a-p-of-0",
            "a-p-nan",
            "an-mmd-infinite",
            "no-levels",
            "test-b-short-a-level",
            "test-b-p-above-1",
            "phase-5-two-summaries",
            "an-interval-reversed",
            "an-interval-withheld",
            "not-a-locus",
            "a-locus-at-p-above-0.05",
            "no-locus-at-p-below-0.05",
            "the-null-at-the-generators-c",
            "the-null-injected",
        ],
    )
    def test_a_planted_fault_is_named(self, record: Any) -> None:
        assert gr.record_failures(record) != []
