"""Generator routing at the zones (lock-in reminder 17; amendment 2026-11-14, third entry).

Oracles: the controls' own spec builder at their own grids (an arm must rebuild the replicates the
α = 0.05 routing counted), ``_run_replicate`` on the same spec (the record's shared fields), the
production entry points on the replicate's later children (Test C, the bootstrap), and §7.4's
text for the outcome a hand-built record must reach on each Phase-4 branch.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.anchor import bracket_grid, rho_window_equivalent
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_CURVE,
    _ARM_O8_VERDICT,
    _ARM_TYPE_I,
    OUTCOME8_GRID_MULTIPLES,
    _curve_specs,
    _ReplicateSpec,
    _run_replicate,
    simulate_replicate,
)
from gcpsig.mmd.bootstrap import event_bootstrap_interval
from gcpsig.paths.features import phi_weight
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.test_c import run_test_c_on_features

GEOMETRY: dict[str, Any] = {
    # §6.8.7's M = 465 (amendment 2026-11-30, third entry; the nominal 450 until then).
    "m_events": 465,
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

    def test_a_null_record_holds_test_c_only(self) -> None:
        null_spec = replace(SMALL, arm=_ARM_TYPE_I, rho=0.0, c_phi=1.0, with_phase5=False)
        record = gr.routing_replicate(null_spec, label=gr.NULL_LABEL)
        assert set(record) == {"arm", "replicate", "rho", "c_phi", "test_c_fold_aucs"}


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
    from gcpsig.supervised.outcome import Phase5Resolution

    weak = {"p5_joint_p": 0.5, "p5_joint_mmd": 1e-5}
    holding = gr.route_replicate(_record(**weak, p5_interval=[-1e-3, 1e-3]), zones=ZONES, null=NULL)
    excluding = gr.route_replicate(
        _record(**weak, p5_interval=[1e-4, 1e-3]), zones=ZONES, null=NULL
    )
    assert holding.phase5 == Phase5Resolution.NULL.value
    assert excluding.phase5 == Phase5Resolution.NO_VERDICT.value
