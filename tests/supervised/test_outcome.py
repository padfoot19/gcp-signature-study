"""Tests for ``gcpsig.supervised.outcome`` — the §7.4/§7.7 base-outcome assembly.

Oracle: the pre-registration text, quoted in each test that depends on a clause. §7.4 is
normative over the proposal's decision tree and §7.7's rules are normative (``docs/amendments.md``
2026-07-08), so the transcription target is those two sections and nothing in ``proposal_v2.tex``.

The exhaustive enumeration is the counterpart of ``test_combination.py``'s 128-cell test: its
per-outcome counts are **change-detectors** (``docs/testing_instructions.md`` §5) over the whole
input space, so a routing change that is not intended fails here rather than silently moving
Study 1's reported outcome. What they do *not* establish is that the routing is right — the
per-clause tests above them carry that.
"""

from __future__ import annotations

import itertools
from collections import Counter

import numpy as np
import pytest

from gcpsig.controls.genuineness import GateVerdict
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.combination import Verdict, Zone
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import (
    BATTERY_OVERLAY_OUTCOMES,
    REJECTION_VERDICTS,
    SECTION_7_5_GATE_NOT_APPLICABLE,
    SECTION_7_5_NO_PHASE5_VERDICT,
    UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH,
    UNDETERMINED_UNLOCALISED_REJECTION,
    BaseOutcome,
    GenuinenessGate,
    OutcomeInputs,
    Phase5Resolution,
    assemble_base_outcome,
    locus_for,
)
from gcpsig.supervised.test_b import run_test_b_on_features

from .conftest import SUB_FLOOR_TEST


@pytest.mark.parametrize(
    "field",
    ["phase4_enrichment", "phase4_event_independent_anomalies", "phase1_integrity_reproduced"],
)
@pytest.mark.parametrize("value", [None, 0, 1, "False"])
def test_a_boolean_input_that_is_not_a_bool_is_refused(field: str, value: object) -> None:
    """The Phase-4 run reports Outcome 5's input as None when unread, and None read as falsy gave
    Outcome 2 (review, controls/runners chunk 6, S5)."""
    with pytest.raises(TypeError):
        _inputs(**{field: value})


def _inputs(**overrides: object) -> OutcomeInputs:
    """A full Outcome-1 pattern, with fields overridden per test."""
    base = {
        "verdict": Verdict.STRONG_REJECTION,
        "test_a_zone": Zone.CLEAN_REJECTION,
        "locus": LevelLocus.CORRELATION,
        "phase4_enrichment": True,
        "phase4_event_independent_anomalies": False,
        "phase5": Phase5Resolution.RELATIONAL,
        "genuineness_gate": GenuinenessGate.SURVIVED,
        "phase1_integrity_reproduced": True,
    }
    return OutcomeInputs(**(base | overrides))  # type: ignore[arg-type]


class TestTheOutcomesItAssembles:
    def test_outcome_1_is_the_conjunction_of_all_three_sources(self) -> None:
        """§7.7: 'Outcome 1 is the conjunction across all three sources … the intersection'."""
        result = assemble_base_outcome(_inputs())
        assert result.outcome is BaseOutcome.STRONG_CONFIRMATION
        assert result.battery_overlay_applies is True

    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({"locus": LevelLocus.DIRECTIONAL}, BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR),
            ({"phase5": Phase5Resolution.NULL}, BaseOutcome.AGGREGATE_WITHOUT_COORDINATION),
            ({"verdict": Verdict.FRAGILE_SIGNAL}, BaseOutcome.FRAGILE_SIGNAL),
            ({"genuineness_gate": GenuinenessGate.TRIGGERED}, BaseOutcome.INSTRUMENTAL_CONFOUNDS),
        ],
    )
    def test_one_changed_reading_moves_the_outcome(
        self, overrides: dict[str, object], expected: BaseOutcome
    ) -> None:
        assert assemble_base_outcome(_inputs(**overrides)).outcome is expected

    def test_outcome_8_is_a_null_test_a_with_phase_5_rejecting(self) -> None:
        """§7.4 Outcome 8; §7.7: 'the split … is fixed by the Test A (aggregate) verdict'."""
        result = assemble_base_outcome(
            _inputs(
                verdict=Verdict.SUGGESTIVE_NULL,
                test_a_zone=Zone.CLEAN_NULL,
                locus=None,
                phase4_enrichment=False,
                phase5=Phase5Resolution.RELATIONAL,
                genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
            )
        )
        assert result.outcome is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
        assert result.battery_overlay_applies is True

    def test_outcome_13_is_enrichment_without_a_supervised_rejection(self) -> None:
        result = assemble_base_outcome(
            _inputs(
                verdict=Verdict.INCONCLUSIVE,
                test_a_zone=Zone.INDETERMINATE,
                locus=None,
                phase4_enrichment=True,
                phase5=Phase5Resolution.NULL,
                genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
            )
        )
        assert result.outcome is BaseOutcome.LABEL_FREE_ENRICHMENT
        assert result.battery_overlay_applies is False

    def test_outcome_5_needs_anomalies_that_do_not_enrich(self) -> None:
        shared = {
            "verdict": Verdict.SUGGESTIVE_NULL,
            "test_a_zone": Zone.CLEAN_NULL,
            "locus": None,
            "phase5": Phase5Resolution.NULL,
            "genuineness_gate": GenuinenessGate.NOT_APPLICABLE,
            "phase4_event_independent_anomalies": True,
        }
        assert (
            assemble_base_outcome(_inputs(**shared, phase4_enrichment=False)).outcome
            is BaseOutcome.EVENT_INDEPENDENT_ANOMALY
        )
        # With enrichment the same anomalies are Outcome 13, not Outcome 5 (§7.4 items 5 and 13).
        assert (
            assemble_base_outcome(_inputs(**shared, phase4_enrichment=True)).outcome
            is BaseOutcome.LABEL_FREE_ENRICHMENT
        )

    def test_outcome_2_needs_the_section_11_reproduction(self) -> None:
        """§7.4 Outcome 2: 'original Stouffer Z = 7.31 nonetheless reproduced'."""
        shared = {
            "verdict": Verdict.SUGGESTIVE_NULL,
            "test_a_zone": Zone.CLEAN_NULL,
            "locus": None,
            "phase4_enrichment": False,
            "phase5": Phase5Resolution.NULL,
            "genuineness_gate": GenuinenessGate.NOT_APPLICABLE,
        }
        assert (
            assemble_base_outcome(_inputs(**shared, phase1_integrity_reproduced=True)).outcome
            is BaseOutcome.FULL_NULL
        )
        refused = assemble_base_outcome(_inputs(**shared, phase1_integrity_reproduced=False))
        assert refused.outcome is None and "§11" in (refused.undetermined or "")

    def test_outcome_11_is_the_residual_of_the_non_rejection_path(self) -> None:
        assert (
            assemble_base_outcome(
                _inputs(
                    verdict=Verdict.INCONCLUSIVE,
                    test_a_zone=Zone.INDETERMINATE,
                    locus=None,
                    phase4_enrichment=False,
                    phase5=Phase5Resolution.NULL,
                    genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
                )
            ).outcome
            is BaseOutcome.INSUFFICIENT_RESOLUTION
        )


#: §7.2's Suggestive-confirmation cell a below-floor effect can reach: A marginal, class P, D robust.
_BELOW_THE_FLOOR = {
    "verdict": Verdict.SUGGESTIVE_CONFIRMATION,
    "test_a_zone": Zone.MARGINAL,
}


class TestARejectionTheGateHasNoVerdictOn:
    """§7.7: below the floor, 'reported as a mixed pattern (§7.5)' (amendment 2026-10-30, eighth).

    ``GenuinenessGate.NOT_APPLICABLE`` routed exactly as ``SURVIVED`` until this entry, so Outcome 6
    came back with a basis reading "gate survived" for a gate with no verdict.
    """

    @pytest.mark.parametrize(
        ("overrides", "base"),
        [
            ({}, BaseOutcome.STRONG_CONFIRMATION),
            ({"phase4_enrichment": False}, BaseOutcome.LOCALISED_TO_CORRELATION),
            ({"phase5": Phase5Resolution.NULL}, BaseOutcome.AGGREGATE_WITHOUT_COORDINATION),
            ({"locus": LevelLocus.DIRECTIONAL}, BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR),
        ],
    )
    def test_no_named_rejection_outcome_is_reached(
        self, overrides: dict[str, object], base: BaseOutcome
    ) -> None:
        shared = _BELOW_THE_FLOOR | overrides
        survived = assemble_base_outcome(_inputs(**shared))
        assert survived.outcome is base, "the gate's verdict alone must decide this"
        assert survived.base_pattern is None

        result = assemble_base_outcome(
            _inputs(**shared, genuineness_gate=GenuinenessGate.NOT_APPLICABLE)
        )
        assert result.outcome is None
        assert result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE
        assert result.section_7_5_label == "mixed patterns"
        assert result.base_pattern is base, "the report names the pattern it could not call"
        assert result.battery_overlay_applies is False

    @pytest.mark.parametrize("enriched", [True, False])
    @pytest.mark.parametrize("locus", [LevelLocus.CORRELATION, LevelLocus.NEITHER])
    def test_phase_4_corroboration_is_carried_to_the_report(
        self, enriched: bool, locus: LevelLocus
    ) -> None:
        """Oracle: amendment 2026-09-26 (fourth entry): a rejection states whether Phase 4
        corroborated it, and an unlocalised one is a rejection too."""
        result = assemble_base_outcome(
            _inputs(
                **_BELOW_THE_FLOOR,
                locus=locus,
                phase4_enrichment=enriched,
                genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
            )
        )
        assert result.phase4_corroborated is enriched

    @pytest.mark.parametrize(
        "overrides",
        [{"phase5": Phase5Resolution.NOT_RUN}],
        ids=["no-phase-5-verdict"],
    )
    def test_a_pattern_with_no_base_pattern_takes_the_gate_s_route_too(
        self, overrides: dict[str, object]
    ) -> None:
        """§7.7 settles it however the rest reads, so no clause is in tension (lens 3, I7). *(This
        held for "neither dominant" too until amendment 2026-11-05, second entry.)*"""
        result = assemble_base_outcome(
            _inputs(
                **(_BELOW_THE_FLOOR | overrides),
                genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
            )
        )
        assert result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE
        assert result.base_pattern is None

    @pytest.mark.parametrize(
        "gate", [GenuinenessGate.SURVIVED, GenuinenessGate.NOT_APPLICABLE], ids=lambda g: g.value
    )
    @pytest.mark.parametrize("enriched", [True, False])
    def test_an_unlocalised_rejection_is_refused_whatever_the_gate_reads(
        self, gate: GenuinenessGate, enriched: bool
    ) -> None:
        """Oracle: amendment 2026-11-05 (second entry): §7.6's "neither dominant" has no base
        pattern and no clause assigns it, and a gate with no verdict localises nothing. It still
        states whether Phase 4 corroborated it (amendment 2026-09-26, fourth entry)."""
        result = assemble_base_outcome(
            _inputs(
                **_BELOW_THE_FLOOR,
                locus=LevelLocus.NEITHER,
                phase4_enrichment=enriched,
                genuineness_gate=gate,
            )
        )
        assert result.outcome is None
        assert result.undetermined == UNDETERMINED_UNLOCALISED_REJECTION
        assert result.section_7_5 is None
        assert result.phase4_corroborated is enriched

    def test_a_caller_who_gave_no_locus_is_still_refused(self) -> None:
        """A rejection with no locus is the caller's error, not a pattern §7.7 reads."""
        result = assemble_base_outcome(
            _inputs(**_BELOW_THE_FLOOR, locus=None, genuineness_gate=GenuinenessGate.NOT_APPLICABLE)
        )
        assert result.undetermined is not None
        assert result.section_7_5 is None

    def test_a_fragile_signal_is_not_a_rejection_the_gate_reads(self) -> None:
        """§7.7 runs the gate on a rejection surviving Test D, so this cell has no gate verdict."""
        result = assemble_base_outcome(
            _inputs(
                verdict=Verdict.FRAGILE_SIGNAL,
                genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
            )
        )
        assert result.outcome is BaseOutcome.FRAGILE_SIGNAL


class TestAGateThatTriggeredOutsideItsAntecedent:
    """§7.7 reads the gate on a rejection surviving Test D; "a null is not routed to Outcome 7"."""

    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            (
                {
                    "verdict": Verdict.SUGGESTIVE_NULL,
                    "test_a_zone": Zone.CLEAN_NULL,
                    "locus": None,
                    "phase4_enrichment": False,
                },
                BaseOutcome.FULL_NULL,
            ),
            (
                {
                    "verdict": Verdict.INCONCLUSIVE,
                    "test_a_zone": Zone.INDETERMINATE,
                    "locus": None,
                    "phase4_enrichment": False,
                },
                BaseOutcome.INSUFFICIENT_RESOLUTION,
            ),
            ({"verdict": Verdict.FRAGILE_SIGNAL}, BaseOutcome.FRAGILE_SIGNAL),
        ],
        ids=["null", "inconclusive", "failed-test-d"],
    )
    def test_it_routes_as_a_gate_that_does_not_apply(
        self, overrides: dict[str, object], expected: BaseOutcome
    ) -> None:
        shared = {"phase5": Phase5Resolution.NULL} | overrides
        triggered = assemble_base_outcome(
            _inputs(**shared, genuineness_gate=GenuinenessGate.TRIGGERED)
        )
        assert triggered.outcome is expected
        assert triggered == assemble_base_outcome(
            _inputs(**shared, genuineness_gate=GenuinenessGate.NOT_APPLICABLE)
        )

    def test_it_does_not_mask_the_verdict_and_zone_mismatch(self) -> None:
        result = assemble_base_outcome(
            _inputs(test_a_zone=Zone.CLEAN_NULL, genuineness_gate=GenuinenessGate.TRIGGERED)
        )
        assert result.undetermined == UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH

    @pytest.mark.parametrize("verdict", [Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION])
    @pytest.mark.parametrize("locus", [*LevelLocus, None])
    def test_it_gives_outcome_7_on_any_rejection_surviving_test_d(
        self, verdict: Verdict, locus: LevelLocus | None
    ) -> None:
        result = assemble_base_outcome(
            _inputs(
                verdict=verdict,
                test_a_zone=Zone.MARGINAL,
                locus=locus,
                genuineness_gate=GenuinenessGate.TRIGGERED,
            )
        )
        assert result.outcome is BaseOutcome.INSTRUMENTAL_CONFOUNDS


class TestInputsOfTheWrongType:
    """A JSON value or the gate's own enum matched no ``is`` and read as Outcome 1 (lens 3, I1)."""

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("genuineness_gate", GateVerdict.TRIGGERED),
            ("genuineness_gate", "triggered"),
            ("genuineness_gate", None),
            ("phase5", "null"),
            ("phase5", None),
            ("locus", "neither"),
            ("test_a_zone", "clean_null"),
            ("verdict", "fragile_signal"),
        ],
    )
    def test_each_is_refused(self, field: str, value: object) -> None:
        with pytest.raises(TypeError):
            _inputs(**{field: value})

    def test_a_locus_may_be_absent(self) -> None:
        assert _inputs(locus=None).locus is None


class TestPrecedence:
    def test_the_genuineness_gate_runs_first(self) -> None:
        """§7.7: 'the §6.8.6 genuineness gate runs first — before the §6.9 attribution rules'."""
        result = assemble_base_outcome(_inputs(genuineness_gate=GenuinenessGate.TRIGGERED))
        assert result.outcome is BaseOutcome.INSTRUMENTAL_CONFOUNDS
        assert result.battery_overlay_applies is False

    def test_outcomes_1_and_4_differ_only_on_phase_4_enrichment(self) -> None:
        """§7.4 as amended 2026-09-18 (third entry): 'a correlation-localised rejection satisfies
        Outcome 1 or 4 when Phase 5 is relational — 1 with Phase-4 enrichment, 4 without'."""
        assert assemble_base_outcome(_inputs()).outcome is BaseOutcome.STRONG_CONFIRMATION
        partial = assemble_base_outcome(_inputs(phase4_enrichment=False))
        assert partial.outcome is BaseOutcome.LOCALISED_TO_CORRELATION
        assert partial.battery_overlay_applies is True

    def test_outcome_4_is_the_unenriched_relational_correlation_cell(self) -> None:
        """§7.4 Outcome 4: correlation locus, Phase 5 relational, not corroborated by Phase 4.

        Until 2026-09-26 it held this cell by precedence over Outcome 3's "fails Phase 4
        enrichment" arm; the fourth entry of that date removed the arm, so it holds it directly.
        """
        result = assemble_base_outcome(_inputs(phase4_enrichment=False))
        assert result.outcome is BaseOutcome.LOCALISED_TO_CORRELATION
        assert result.undetermined is None and result.section_7_5 is None
        assert result.phase4_corroborated is False
        assert "Outcome 3" not in result.basis

    def test_test_d_fragility_caps_a_rejection_before_any_locus_is_read(self) -> None:
        result = assemble_base_outcome(
            _inputs(verdict=Verdict.FRAGILE_SIGNAL, locus=LevelLocus.DIRECTIONAL)
        )
        assert result.outcome is BaseOutcome.FRAGILE_SIGNAL


class TestTheLocusIsRead:
    """The wiring this module exists for: §7.6's verdict reaches the outcome."""

    def test_a_test_b_result_flows_through_the_rule_into_the_outcome(self) -> None:
        """End to end: features → Test B → §7.6 → §7.4, with nothing transcribed in between."""
        rng = np.random.default_rng(0)
        baseline = np.vstack(
            [
                subpath_expected_signature(rng.standard_normal(300), tau=3, depth=5)
                for _ in range(40)
            ]
        )
        shifted = np.vstack(
            [
                subpath_expected_signature(rng.standard_normal(300) + 0.1, tau=3, depth=5)
                for _ in range(40)
            ]
        )
        result = run_test_b_on_features(
            shifted,
            baseline,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            tau=3,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        locus = locus_for(result, test_a_rejected=True)
        assert locus is LevelLocus.DIRECTIONAL
        assert (
            assemble_base_outcome(_inputs(locus=locus)).outcome
            is BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR
        )

    def test_the_locus_is_not_read_without_a_rejection(self) -> None:
        """§7.6 is headed "conditional on rejection"."""
        rng = np.random.default_rng(1)
        rows = np.vstack(
            [subpath_expected_signature(rng.standard_normal(300), tau=3, depth=5) for _ in range(8)]
        )
        result = run_test_b_on_features(
            rows[:4],
            rows[4:],
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert locus_for(result, test_a_rejected=False) is None
        assert locus_for(None, test_a_rejected=True) is None

    def test_the_locus_alone_separates_outcomes_1_and_12(self) -> None:
        correlation = assemble_base_outcome(_inputs(locus=LevelLocus.CORRELATION))
        directional = assemble_base_outcome(_inputs(locus=LevelLocus.DIRECTIONAL))
        assert correlation.outcome is BaseOutcome.STRONG_CONFIRMATION
        assert directional.outcome is BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR

    def test_an_unlocalised_rejection_is_refused_rather_than_guessed(self) -> None:
        result = assemble_base_outcome(_inputs(locus=LevelLocus.NEITHER))
        assert result.outcome is None
        assert "neither dominant" in (result.undetermined or "")

    def test_a_rejection_without_a_locus_is_refused(self) -> None:
        result = assemble_base_outcome(_inputs(locus=None))
        assert result.outcome is None and "§7.6" in (result.undetermined or "")


class TestRefusals:
    """Each refusal names the clauses in tension; none of them invents a routing."""

    @pytest.mark.parametrize(
        ("locus", "phase5", "expected"),
        [
            (LevelLocus.DIRECTIONAL, p5, BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR)
            for p5 in Phase5Resolution
        ]
        + [
            (
                LevelLocus.CORRELATION,
                Phase5Resolution.NULL,
                BaseOutcome.AGGREGATE_WITHOUT_COORDINATION,
            ),
            (
                LevelLocus.CORRELATION,
                Phase5Resolution.RELATIONAL,
                BaseOutcome.LOCALISED_TO_CORRELATION,
            ),
        ],
    )
    def test_a_rejection_the_scan_does_not_enrich_keeps_its_mechanism_outcome(
        self, locus: LevelLocus, phase5: Phase5Resolution, expected: BaseOutcome
    ) -> None:
        """Amendment 2026-09-26 (fourth entry): failing Phase-4 enrichment is an absence of
        corroboration, reported, not fragility — Outcome 3 means failing Test D.

        Oracle: §7.4 as amended — directional → 12, correlation with a null Phase 5 → 6, with a
        relational one → 4. Until the amendment these cells (bar Outcome 4's) were refused.
        """
        result = assemble_base_outcome(_inputs(locus=locus, phase5=phase5, phase4_enrichment=False))
        assert result.outcome is expected
        assert result.phase4_corroborated is False

    def test_the_same_rejection_enriched_is_corroborated(self) -> None:
        result = assemble_base_outcome(
            _inputs(locus=LevelLocus.DIRECTIONAL, phase4_enrichment=True)
        )
        assert result.outcome is BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR
        assert result.phase4_corroborated is True

    def test_an_unlocalised_rejection_is_refused_enriched_or_not(self) -> None:
        """The separate §7.6 'neither dominant' question is untouched by the amendment."""
        for enriched in (True, False):
            result = assemble_base_outcome(
                _inputs(locus=LevelLocus.NEITHER, phase4_enrichment=enriched)
            )
            assert result.outcome is None and result.undetermined is not None
            assert "neither" in result.undetermined

    def test_corroboration_is_reported_only_for_rejections(self) -> None:
        null_side = assemble_base_outcome(_inputs(verdict=Verdict.SUGGESTIVE_NULL, locus=None))
        assert null_side.phase4_corroborated is None

    def test_a_correlation_rejection_without_phase_5_goes_to_section_7_5(self) -> None:
        """§7.4 as amended: 'With no Phase-5 verdict none of the three is satisfied, and the
        result is reported under whatever other named outcome it satisfies or, failing that,
        under §7.5, with its Phase-3 localisation stated.' Settled — not a refusal."""
        result = assemble_base_outcome(_inputs(phase5=Phase5Resolution.NOT_RUN))
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT
        assert "localisation" in result.section_7_5
        # §7.5: between Outcomes 1, 4 and 6, which it meets but for the Phase-5 verdict.
        assert result.section_7_5_label == "mixed patterns"
        # Without enrichment as well it goes to §7.5, reported as not corroborated (2026-09-26).
        both = assemble_base_outcome(
            _inputs(phase5=Phase5Resolution.NOT_RUN, phase4_enrichment=False)
        )
        assert both.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT
        assert both.phase4_corroborated is False

    def test_inconsistent_inputs_are_refused_rather_than_resolved(self) -> None:
        result = assemble_base_outcome(_inputs(test_a_zone=Zone.CLEAN_NULL))
        assert result.outcome is None and "mutually inconsistent" in (result.undetermined or "")


class TestExhaustiveEnumeration:
    """Change-detector over the whole input space (see the module docstring)."""

    @staticmethod
    def _space() -> list[OutcomeInputs]:
        return [
            OutcomeInputs(v, z, locus, enrich, anomalies, p5, gate, reproduced)
            for v, z, locus, enrich, anomalies, p5, gate, reproduced in itertools.product(
                Verdict,
                Zone,
                [*LevelLocus, None],
                (True, False),
                (True, False),
                Phase5Resolution,
                GenuinenessGate,
                (True, False),
            )
        ]

    def test_the_function_is_total_and_exclusive(self) -> None:
        for inputs in self._space():
            result = assemble_base_outcome(inputs)
            set_fields = [result.outcome, result.undetermined, result.section_7_5]
            assert sum(f is not None for f in set_fields) == 1
            # §7.5 reports a routed pattern under one of its two labels, and nothing else has one.
            assert (result.section_7_5 is None) == (result.section_7_5_label is None)
            assert result.base_pattern is None or (
                result.section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE
            )
            assert result.basis
            if result.outcome is not None:
                assert result.battery_overlay_applies == (
                    result.outcome in BATTERY_OVERLAY_OUTCOMES
                )

    def test_per_outcome_cell_counts(self) -> None:
        counts = Counter(
            result.outcome.value
            for result in map(assemble_base_outcome, self._space())
            if result.outcome is not None
        )
        # Amendment 2026-10-30 (eighth entry) sent a rejection the gate has no verdict on to §7.5:
        # half of each of Outcomes 1, 4, 6 and 12, 320 cells. Lens 3, I2 read a trigger only on a
        # rejection surviving Test D, so Outcome 7's 2,400 cells held 1,440 with no rejection.
        assert dict(sorted(counts.items())) == {
            1: 32,
            2: 168,
            3: 1440,
            4: 32,
            5: 672,
            6: 64,
            7: 768,
            8: 192,
            11: 336,
            12: 192,
            13: 1344,
        }
        assert sum(counts.values()) == 5240

    def test_refusal_cell_counts(self) -> None:
        refusals = Counter(
            (result.undetermined or "")[:40]
            for result in map(assemble_base_outcome, self._space())
            if result.undetermined is not None
        )
        # Amendment 2026-09-26 (fourth entry) settled the fifth reason, Outcome 3's Phase-4 arm:
        # its 512 cells became 192 more Outcome 12, 64 more Outcome 6, 64 more §7.5, and 192 more
        # of the unlocalised question.
        # Lens 3 of the controls/ round: I2's mismatch refusal now comes before the gate, so a
        # trigger on a null-zone rejection is refused, and a read of the gate on a null reaches
        # Outcome 2's reason; I7 sent 192 of the unlocalised cells to §7.5, and amendment 2026-11-05
        # (second entry) brought them back.
        assert sorted(refusals.values(), reverse=True) == [576, 384, 384, 168]
        assert sum(refusals.values()) == 1512
        assert len(refusals) == 4, "four distinct refusal reasons, each a protocol question"

    def test_section_7_5_cell_count(self) -> None:
        """448 cells: 64 with no Phase-5 verdict, and 384 the gate has no verdict on.

        The first are a correlation-localised rejection the gate survived, enriched or not: until
        amendment 2026-10-30 (eighth entry, then lens 3, I7) they included the gate's. The second
        are a rejection with its locus read and localised: amendment 2026-11-05 (second entry)
        returned the 192 "neither dominant" cells to the refusal their surviving-gate twins have.
        """
        routed = [r for r in map(assemble_base_outcome, self._space()) if r.section_7_5]
        no_phase5 = [r for r in routed if r.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT]
        no_gate = [r for r in routed if r.section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE]
        assert len(no_phase5) == 64
        assert len(no_gate) == 384
        assert len(routed) == 448
        assert [r.phase4_corroborated for r in no_phase5].count(False) == 32
        assert [r.base_pattern for r in no_gate].count(None) == 64  # no Phase-5 verdict

    def test_every_outcome_this_layer_assembles_has_a_cell(self) -> None:
        """Pinned because Outcome 4 had none until amendment 2026-09-18 (third entry)."""
        reached = {
            result.outcome
            for result in map(assemble_base_outcome, self._space())
            if result.outcome is not None
        }
        assert set(BaseOutcome) - reached == set()

    def test_outcome_8_is_exactly_a_null_zone_with_phase_5_rejecting(self) -> None:
        """Oracle: §7.4 Outcome 8, "the network-path test is in the null zone (§7.1) ... yet Phase 5
        rejects", and §7.7, "the 1 / 8 split is fixed by the Test A verdict": a cell without a
        rejection or a Test-D failure is Outcome 8 on those two conjuncts, and no other cell is."""
        for inputs in self._space():
            named = (
                assemble_base_outcome(inputs).outcome
                is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
            )
            assert named == (
                inputs.verdict not in REJECTION_VERDICTS
                and inputs.verdict is not Verdict.FRAGILE_SIGNAL
                and inputs.test_a_zone is Zone.CLEAN_NULL
                and inputs.phase5 is Phase5Resolution.RELATIONAL
            )

    def test_the_mismatch_refusal_is_exactly_a_rejection_in_the_null_zone(self) -> None:
        """Oracle: §7.2's verdict against §7.1's zone. A rejection in the null zone disagrees, and a
        rejection in any other zone is routed."""
        for inputs in self._space():
            refused = (
                assemble_base_outcome(inputs).undetermined
                == UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH
            )
            assert refused == (
                inputs.verdict in REJECTION_VERDICTS and inputs.test_a_zone is Zone.CLEAN_NULL
            )

    def test_outcome_4_is_exactly_the_trees_partial_leaf(self) -> None:
        """A rejection in the correlation locus, Phase 5 relational, failing Phase-4 enrichment —
        the proposal §8 tree's 'partial' edge — with the gate surviving (amendment 2026-10-30,
        eighth entry), and no other cell. *(This read each conjunct only where the outcome held, so
        its "and no other" had no assertion, and it allowed a gate with no verdict: the ``controls/``
        round, chunk 3, lens 8 pass B, L2.)*"""
        for inputs in self._space():
            named = assemble_base_outcome(inputs).outcome is BaseOutcome.LOCALISED_TO_CORRELATION
            assert named == (
                inputs.verdict in REJECTION_VERDICTS
                and inputs.test_a_zone is not Zone.CLEAN_NULL
                and inputs.locus is LevelLocus.CORRELATION
                and inputs.phase5 is Phase5Resolution.RELATIONAL
                and inputs.phase4_enrichment is False
                and inputs.genuineness_gate is GenuinenessGate.SURVIVED
            )

    def test_the_no_verdict_route_is_exactly_a_localised_rejection(self) -> None:
        """Oracle: §7.7 (amendment 2026-10-30, eighth entry; 2026-11-05, second entry): a rejection
        outside the null zone, its locus read and localised, with a gate of no verdict, in the clean
        and the marginal zone alike. Every test of this route used a marginal Test A, so reading it
        there alone gave a clean one Outcome 1 (lens 8 pass B, L2)."""
        for inputs in self._space():
            routed = assemble_base_outcome(inputs).section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE
            assert routed == (
                inputs.verdict in REJECTION_VERDICTS
                and inputs.test_a_zone is not Zone.CLEAN_NULL
                and inputs.genuineness_gate is GenuinenessGate.NOT_APPLICABLE
                and inputs.locus in (LevelLocus.CORRELATION, LevelLocus.DIRECTIONAL)
            )

    def test_outcome_5_is_exactly_anomalies_that_do_not_enrich_short_of_a_rejection(self) -> None:
        """Oracle: §7.4 Outcome 5, on whatever non-rejecting verdict, after Outcomes 8 and 13."""
        for inputs in self._space():
            named = assemble_base_outcome(inputs).outcome is BaseOutcome.EVENT_INDEPENDENT_ANOMALY
            assert named == (
                inputs.verdict not in REJECTION_VERDICTS
                and inputs.verdict is not Verdict.FRAGILE_SIGNAL
                and not (
                    inputs.test_a_zone is Zone.CLEAN_NULL
                    and inputs.phase5 is Phase5Resolution.RELATIONAL
                )
                and not inputs.phase4_enrichment
                and inputs.phase4_event_independent_anomalies
            )

    def test_the_reproduction_refusal_is_exactly_outcome_2_s(self) -> None:
        """Oracle: §7.4 Outcome 2's conjunct, "Z = 7.31 nonetheless reproduced". Outcome 11 has no
        such conjunct, so it does not refuse (lens 8 pass B, L2)."""
        for inputs in self._space():
            refused = "§7.4 Outcome 2 is written" in (
                assemble_base_outcome(inputs).undetermined or ""
            )
            assert refused == (
                inputs.verdict is Verdict.SUGGESTIVE_NULL
                and not inputs.phase1_integrity_reproduced
                and not (
                    inputs.test_a_zone is Zone.CLEAN_NULL
                    and inputs.phase5 is Phase5Resolution.RELATIONAL
                )
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
            )
