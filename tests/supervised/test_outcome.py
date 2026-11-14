"""Tests for ``gcpsig.supervised.outcome`` — the §7.4/§7.7 base-outcome assembly.

Oracle: the pre-registration text, quoted in each test that depends on a clause. §7.4 is
normative over the proposal's decision tree and §7.7's rules are normative (``docs/amendments.md``
2026-07-08), so the transcription target is those two sections and nothing in ``proposal_v2.tex``.

The exhaustive enumeration is the counterpart of ``test_combination.py``'s 128-cell test: its
per-outcome counts are **change-detectors** (``docs/testing_instructions.md`` §5) over the whole
input space, so a routing change that is not intended fails here rather than silently moving
Study 1's reported outcome. What they do *not* establish is that the routing is right — the
per-clause tests above them carry that, and the "exactly" tests beside them read each route's
conjuncts over the whole space.
"""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pytest

from gcpsig.controls.genuineness import GateVerdict
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.network.phase5 import Phase5Result, run_phase5
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.window import Window
from gcpsig.supervised.combination import FinalStatus, Verdict, Zone, final_verdict
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import (
    BATTERY_OVERLAY_OUTCOMES,
    PHASE5_NOT_RUN,
    REJECTION_VERDICTS,
    SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A,
    SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A,
    SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A,
    SECTION_7_5_GATE_NOT_APPLICABLE,
    SECTION_7_5_NO_PHASE5_VERDICT,
    SECTION_7_5_OUTCOMES_8_AND_13,
    SECTION_7_5_REPLICATION_REOPENED,
    UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH,
    UNDETERMINED_UNLOCALISED_REJECTION,
    UNDETERMINED_VERDICT_AGAINST_ZONES,
    BaseOutcome,
    GenuinenessGate,
    OutcomeInputs,
    Phase5Reading,
    Phase5Resolution,
    assemble_base_outcome,
    locus_for,
    phase5_resolution,
    read_phase5,
    read_phase5_result,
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
        "test_b_zone": Zone.CLEAN_REJECTION,
        "test_c_zone": Zone.CLEAN_REJECTION,
        "locus": LevelLocus.CORRELATION,
        "phase4_enrichment": True,
        "phase4_event_independent_anomalies": False,
        "phase5": Phase5Resolution.RELATIONAL,
        "genuineness_gate": GenuinenessGate.SURVIVED,
        "phase1_integrity_reproduced": True,
    }
    return OutcomeInputs(**(base | overrides))  # type: ignore[arg-type]


#: §7.2's Suggestive-null cell with nothing else in it: every test clean null, Phases 4 and 5 quiet.
_ALL_CLEAN_NULL: dict[str, object] = {
    "verdict": Verdict.SUGGESTIVE_NULL,
    "test_a_zone": Zone.CLEAN_NULL,
    "test_b_zone": Zone.CLEAN_NULL,
    "test_c_zone": Zone.CLEAN_NULL,
    "locus": None,
    "phase4_enrichment": False,
    "phase5": Phase5Resolution.NULL,
    "genuineness_gate": GenuinenessGate.NOT_APPLICABLE,
}
#: §7.2's Inconclusive cell with nothing else in it: every test indeterminate.
_ALL_INDETERMINATE: dict[str, object] = _ALL_CLEAN_NULL | {
    "verdict": Verdict.INCONCLUSIVE,
    "test_a_zone": Zone.INDETERMINATE,
    "test_b_zone": Zone.INDETERMINATE,
    "test_c_zone": Zone.INDETERMINATE,
}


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
            _inputs(**(_ALL_CLEAN_NULL | {"phase5": Phase5Resolution.RELATIONAL}))
        )
        assert result.outcome is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
        assert result.battery_overlay_applies is True

    def test_outcome_13_is_enrichment_without_a_supervised_rejection(self) -> None:
        result = assemble_base_outcome(
            _inputs(**(_ALL_INDETERMINATE | {"phase4_enrichment": True}))
        )
        assert result.outcome is BaseOutcome.LABEL_FREE_ENRICHMENT
        assert result.battery_overlay_applies is False

    def test_outcome_5_needs_anomalies_that_do_not_enrich(self) -> None:
        shared = _ALL_CLEAN_NULL | {"phase4_event_independent_anomalies": True}
        assert (
            assemble_base_outcome(_inputs(**shared)).outcome
            is BaseOutcome.EVENT_INDEPENDENT_ANOMALY
        )
        # With enrichment the same anomalies are Outcome 13, not Outcome 5 (§7.4 items 5 and 13).
        assert (
            assemble_base_outcome(_inputs(**(shared | {"phase4_enrichment": True}))).outcome
            is BaseOutcome.LABEL_FREE_ENRICHMENT
        )

    def test_outcome_2_needs_the_section_11_reproduction(self) -> None:
        """§7.4 Outcome 2: 'original Stouffer Z = 7.31 nonetheless reproduced'."""
        assert (
            assemble_base_outcome(
                _inputs(**_ALL_CLEAN_NULL, phase1_integrity_reproduced=True)
            ).outcome
            is BaseOutcome.FULL_NULL
        )
        refused = assemble_base_outcome(
            _inputs(**_ALL_CLEAN_NULL, phase1_integrity_reproduced=False)
        )
        assert refused.outcome is None and "§11" in (refused.undetermined or "")

    def test_outcome_11_is_the_residual_of_the_non_rejection_path(self) -> None:
        assert (
            assemble_base_outcome(_inputs(**_ALL_INDETERMINATE)).outcome
            is BaseOutcome.INSUFFICIENT_RESOLUTION
        )


class TestTheResidualShortOfARejection:
    """§7.4 as amended 2026-11-06. Outcomes 2 and 11 were read off the verdict alone, so an
    indeterminate B or C read "all tests clean null" and a clean one read "no clean rejection"."""

    @pytest.mark.parametrize("field", ["test_b_zone", "test_c_zone"])
    @pytest.mark.parametrize("zone", [Zone.INDETERMINATE, Zone.POWER_ESTIMATION_TENSION])
    def test_a_suggestive_null_short_of_all_clean_null_is_outcome_11(
        self, field: str, zone: Zone
    ) -> None:
        """Oracle: §7.4 Outcome 2, "all tests clean null", and §7.2's "**Suggestive null** toward
        Outcome 2/11". The §7.1 gap cell "is neither a clean null nor a rejection"."""
        result = assemble_base_outcome(_inputs(**(_ALL_CLEAN_NULL | {field: zone})))
        assert result.outcome is BaseOutcome.INSUFFICIENT_RESOLUTION

    @pytest.mark.parametrize(
        ("a", "b", "c"),
        [
            (Zone.CLEAN_NULL, Zone.MARGINAL, Zone.CLEAN_NULL),
            (Zone.CLEAN_NULL, Zone.CLEAN_NULL, Zone.MARGINAL),
            (Zone.MARGINAL, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            (Zone.INDETERMINATE, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            (Zone.POWER_ESTIMATION_TENSION, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
        ],
    )
    def test_a_clean_null_beside_a_weak_test_is_outcome_11(self, a: Zone, b: Zone, c: Zone) -> None:
        """The cells "all primary tests in marginal or indeterminate zones" left to no outcome: one
        clean null among them. §7.2 reads each Inconclusive."""
        result = assemble_base_outcome(
            _inputs(**_ALL_INDETERMINATE | {"test_a_zone": a, "test_b_zone": b, "test_c_zone": c})
        )
        assert result.outcome is BaseOutcome.INSUFFICIENT_RESOLUTION

    def test_outcome_11_does_not_read_the_section_11_reproduction(self) -> None:
        """Only Outcome 2 has that conjunct."""
        result = assemble_base_outcome(
            _inputs(**_ALL_INDETERMINATE, phase1_integrity_reproduced=False)
        )
        assert result.outcome is BaseOutcome.INSUFFICIENT_RESOLUTION

    @pytest.mark.parametrize(
        "a", [Zone.CLEAN_NULL, Zone.INDETERMINATE, Zone.POWER_ESTIMATION_TENSION]
    )
    @pytest.mark.parametrize(
        ("b", "c"),
        [(Zone.CLEAN_REJECTION, Zone.CLEAN_NULL), (Zone.CLEAN_NULL, Zone.CLEAN_REJECTION)],
    )
    def test_a_clean_b_or_c_without_test_a_goes_to_section_7_5(
        self, a: Zone, b: Zone, c: Zone
    ) -> None:
        """Oracle: §7.2, "Test A is required for any rejection verdict", and the §7.4 preamble."""
        result = assemble_base_outcome(
            _inputs(**_ALL_INDETERMINATE | {"test_a_zone": a, "test_b_zone": b, "test_c_zone": c})
        )
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A
        assert result.section_7_5_label == "mixed patterns"
        assert result.battery_overlay_applies is False
        assert result.phase4_corroborated is None, "§7.2 did not reject"

    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            (
                {"phase5": Phase5Resolution.RELATIONAL},
                BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE,
            ),
            ({"phase4_enrichment": True}, BaseOutcome.LABEL_FREE_ENRICHMENT),
            ({"phase4_event_independent_anomalies": True}, BaseOutcome.EVENT_INDEPENDENT_ANOMALY),
        ],
        ids=["outcome-8", "outcome-13", "outcome-5"],
    )
    def test_a_named_outcome_keeps_a_clean_b_or_c(
        self, overrides: dict[str, object], expected: BaseOutcome
    ) -> None:
        """Outcomes 5, 8 and 13 name Phase 4, Phase 5 and Test A, and no B or C conjunct."""
        shared = _ALL_INDETERMINATE | {
            "test_a_zone": Zone.CLEAN_NULL,
            "test_b_zone": Zone.CLEAN_REJECTION,
        }
        assert assemble_base_outcome(_inputs(**(shared | overrides))).outcome is expected

    @pytest.mark.parametrize(
        "a", [Zone.MARGINAL, Zone.INDETERMINATE, Zone.POWER_ESTIMATION_TENSION]
    )
    def test_a_clean_phase_5_beside_a_weak_test_a_goes_to_section_7_5(self, a: Zone) -> None:
        """Oracle: amendment 2026-11-12, the owner's decision on lock-in reminder 16. Outcome 11's
        "no primary test in the clean-rejection zone" reads Phase 5's joint test too, and Outcome 8
        needs Test A in the null zone, so a clean Phase 5 beside a Test A that neither rejects nor
        is null is a mixed pattern, as a clean B or C is."""
        weak = _ALL_INDETERMINATE | {"test_a_zone": a}
        result = assemble_base_outcome(_inputs(**weak | {"phase5": Phase5Resolution.RELATIONAL}))
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A
        assert result.section_7_5_label == "mixed patterns"
        assert result.battery_overlay_applies is False
        # The control: the same pattern with Phase 5 short of a clean rejection is Outcome 11.
        for short in (Phase5Resolution.NULL, Phase5Resolution.NO_VERDICT):
            control = assemble_base_outcome(_inputs(**weak | {"phase5": short}))
            assert control.outcome is BaseOutcome.INSUFFICIENT_RESOLUTION

    @pytest.mark.parametrize(
        ("a", "overrides", "expected"),
        [
            (Zone.INDETERMINATE, {"phase4_enrichment": True}, BaseOutcome.LABEL_FREE_ENRICHMENT),
            (
                Zone.MARGINAL,
                {"phase4_event_independent_anomalies": True},
                BaseOutcome.EVENT_INDEPENDENT_ANOMALY,
            ),
            (
                Zone.CLEAN_NULL,
                {"verdict": Verdict.SUGGESTIVE_NULL},
                BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE,
            ),
        ],
        ids=["outcome-13", "outcome-5", "outcome-8"],
    )
    def test_a_named_outcome_keeps_a_clean_phase_5(
        self, a: Zone, overrides: dict[str, object], expected: BaseOutcome
    ) -> None:
        """The §7.5 route is what the named outcomes leave: Outcomes 5 and 13 have no Phase-5
        conjunct, and a null-zone Test A beside a clean Phase 5 is Outcome 8."""
        inputs = _ALL_INDETERMINATE | {"test_a_zone": a} | overrides
        result = assemble_base_outcome(_inputs(**inputs | {"phase5": Phase5Resolution.RELATIONAL}))
        assert result.outcome is expected

    def test_a_phase_5_with_no_verdict_does_not_keep_a_result_from_outcome_2(self) -> None:
        """Oracle: amendment 2026-11-12, the owner's decision on lock-in reminder 21, kept as
        2026-11-06 and 2026-11-10 (sixth entry) read it: "all tests" are the three §7.2 zones, and a
        marginal or indeterminate Phase 5, or one in the tension cell, gives no verdict."""
        result = assemble_base_outcome(
            _inputs(**_ALL_CLEAN_NULL | {"phase5": Phase5Resolution.NO_VERDICT})
        )
        assert result.outcome is BaseOutcome.FULL_NULL

    @pytest.mark.parametrize("c", [Zone.CLEAN_NULL, Zone.MARGINAL])
    @pytest.mark.parametrize("anomalies", [True, False])
    def test_enrichment_beside_a_marginal_test_a_goes_to_section_7_5(
        self, c: Zone, anomalies: bool
    ) -> None:
        """Oracle: §7.4 Outcome 13, "in the **null or indeterminate zone**", and Outcome 11 as
        amended, which does not take an enriched scan. Enriched, the anomalies are not Outcome 5's."""
        result = assemble_base_outcome(
            _inputs(
                **_ALL_INDETERMINATE
                | {
                    "test_a_zone": Zone.MARGINAL,
                    "test_c_zone": c,
                    "phase4_enrichment": True,
                    "phase4_event_independent_anomalies": anomalies,
                }
            )
        )
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A
        assert result.section_7_5_label == "mixed patterns"
        assert result.battery_overlay_applies is False

    def test_the_gap_cell_is_indeterminate_for_outcome_13(self) -> None:
        """§7.1: the gap cell "is treated as **indeterminate**" for the combination."""
        result = assemble_base_outcome(
            _inputs(
                **_ALL_INDETERMINATE
                | {"test_a_zone": Zone.POWER_ESTIMATION_TENSION, "phase4_enrichment": True}
            )
        )
        assert result.outcome is BaseOutcome.LABEL_FREE_ENRICHMENT

    @pytest.mark.parametrize(
        ("verdict", "a", "b", "c"),
        [
            # §7.2's "Clean null | Z | **Suggestive null**": no Inconclusive here.
            (Verdict.INCONCLUSIVE, Zone.CLEAN_NULL, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            # "Clean null | P or Q | **Inconclusive**", on each side of the pair.
            (Verdict.SUGGESTIVE_NULL, Zone.CLEAN_NULL, Zone.CLEAN_REJECTION, Zone.CLEAN_NULL),
            (Verdict.SUGGESTIVE_NULL, Zone.CLEAN_NULL, Zone.CLEAN_NULL, Zone.MARGINAL),
            # A suggestive null needs a clean-null Test A.
            (Verdict.SUGGESTIVE_NULL, Zone.INDETERMINATE, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            # "Clean rejection | … | **Suggestive confirmation**", or fragile; never these.
            (Verdict.INCONCLUSIVE, Zone.CLEAN_REJECTION, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            (Verdict.SUGGESTIVE_NULL, Zone.CLEAN_REJECTION, Zone.CLEAN_NULL, Zone.CLEAN_NULL),
            # "Marginal | P | **Suggestive confirmation**", or fragile.
            (Verdict.INCONCLUSIVE, Zone.MARGINAL, Zone.CLEAN_REJECTION, Zone.CLEAN_NULL),
        ],
    )
    def test_a_verdict_the_table_does_not_give_is_refused(
        self, verdict: Verdict, a: Zone, b: Zone, c: Zone
    ) -> None:
        """Outcome 2 reads the zones and §7.2 the verdict, so neither may be picked over the other."""
        result = assemble_base_outcome(
            _inputs(
                **_ALL_CLEAN_NULL
                | {"verdict": verdict, "test_a_zone": a, "test_b_zone": b, "test_c_zone": c}
            )
        )
        assert result.outcome is None
        assert result.undetermined == UNDETERMINED_VERDICT_AGAINST_ZONES

    def test_the_refusal_comes_before_outcome_8(self) -> None:
        """A contradiction is not read through to the Test-A conjunct Outcome 8 reads."""
        result = assemble_base_outcome(
            _inputs(
                **_ALL_CLEAN_NULL
                | {"verdict": Verdict.INCONCLUSIVE, "phase5": Phase5Resolution.RELATIONAL}
            )
        )
        assert result.undetermined == UNDETERMINED_VERDICT_AGAINST_ZONES

    @pytest.mark.parametrize("verdict", [Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION])
    def test_a_rejection_does_not_read_b_or_c(self, verdict: Verdict) -> None:
        """§7.3 downgrades a strong rejection to a suggestive one on the same zones, so the table
        cannot check a rejection's verdict; the rejection outcomes have no B or C conjunct."""
        result = assemble_base_outcome(
            _inputs(verdict=verdict, test_b_zone=Zone.CLEAN_NULL, test_c_zone=Zone.CLEAN_NULL)
        )
        assert result.outcome is BaseOutcome.STRONG_CONFIRMATION


#: §7.2's Suggestive-confirmation cell a below-floor effect can reach: A marginal, class P, D robust.
_BELOW_THE_FLOOR = {
    "verdict": Verdict.SUGGESTIVE_CONFIRMATION,
    "test_a_zone": Zone.MARGINAL,
}


class TestTheReplicationSetReopensANullMain:
    """§7.3: a null or inconclusive main "stands as final only if the replication set does not
    itself reach suggestive confirmation, and a replication rejection reopens the result under
    §7.5". The assembly read no replication input until the ``supervised/`` round's chunk 2,
    lens 1 (K2), so a reopened full null read Outcome 2.

    Oracle: the clause, through ``combination.final_verdict`` as the caller composes it.
    """

    @pytest.mark.parametrize(
        ("main", "expected_base"),
        [
            (_ALL_CLEAN_NULL, BaseOutcome.FULL_NULL),
            (_ALL_INDETERMINATE, BaseOutcome.INSUFFICIENT_RESOLUTION),
        ],
        ids=["full-null", "insufficient-resolution"],
    )
    @pytest.mark.parametrize(
        "replication", [Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION]
    )
    def test_a_replication_rejection_reopens_it(
        self, main: dict[str, object], expected_base: BaseOutcome, replication: Verdict
    ) -> None:
        verdict, status = final_verdict(main["verdict"], replication)  # type: ignore[arg-type]
        assert status is FinalStatus.REOPENED
        result = assemble_base_outcome(
            _inputs(**main | {"verdict": verdict, "replication": status})
        )
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_REPLICATION_REOPENED
        assert result.section_7_5_label == "mixed patterns"
        assert result.base_pattern is expected_base
        # The control: without the replication reading, the same main is its named outcome.
        assert assemble_base_outcome(_inputs(**main)).outcome is expected_base

    @pytest.mark.parametrize(
        "replication",
        [Verdict.FRAGILE_SIGNAL, Verdict.SUGGESTIVE_NULL, Verdict.INCONCLUSIVE],
    )
    def test_a_replication_short_of_a_rejection_lets_it_stand(self, replication: Verdict) -> None:
        """A replication fragile signal does not reopen it (amendment 2026-11-13, second entry):
        §7.2 caps a fragile rejection, and §7.3's downgrade branch does not let a fragile
        replication save a strong rejection either."""
        verdict, status = final_verdict(Verdict.SUGGESTIVE_NULL, replication)
        assert status is FinalStatus.STANDS
        result = assemble_base_outcome(
            _inputs(**_ALL_CLEAN_NULL | {"verdict": verdict, "replication": status})
        )
        assert result.outcome is BaseOutcome.FULL_NULL

    def test_reopening_a_rejection_is_refused(self) -> None:
        with pytest.raises(ValueError):
            assemble_base_outcome(_inputs(replication=FinalStatus.REOPENED))

    def test_a_replication_that_is_not_a_final_status_is_refused(self) -> None:
        with pytest.raises(TypeError):
            _inputs(replication="reopened")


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
        [{"phase5": Phase5Resolution.NO_VERDICT}],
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
            (_ALL_CLEAN_NULL, BaseOutcome.FULL_NULL),
            (_ALL_INDETERMINATE, BaseOutcome.INSUFFICIENT_RESOLUTION),
            ({"verdict": Verdict.FRAGILE_SIGNAL}, BaseOutcome.FRAGILE_SIGNAL),
        ],
        ids=["null", "inconclusive", "failed-test-d"],
    )
    def test_it_routes_as_a_gate_that_does_not_apply(
        self, overrides: dict[str, object], expected: BaseOutcome
    ) -> None:
        shared = {"phase5": Phase5Resolution.NULL} | overrides
        triggered = assemble_base_outcome(
            _inputs(**(shared | {"genuineness_gate": GenuinenessGate.TRIGGERED}))
        )
        assert triggered.outcome is expected
        assert triggered == assemble_base_outcome(
            _inputs(**(shared | {"genuineness_gate": GenuinenessGate.NOT_APPLICABLE}))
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
            ("test_b_zone", "clean_null"),
            ("test_b_zone", None),
            ("test_c_zone", "clean_null"),
            ("test_c_zone", None),
            ("verdict", "fragile_signal"),
        ],
    )
    def test_each_is_refused(self, field: str, value: object) -> None:
        with pytest.raises(TypeError):
            _inputs(**{field: value})

    def test_a_locus_may_be_absent(self) -> None:
        assert _inputs(locus=None).locus is None

    @pytest.mark.parametrize("omitted", ["test_b_zone", "test_c_zone"])
    def test_a_zone_has_no_default(self, omitted: str) -> None:
        """An unrun Test C defaulted to a clean null decides Outcome 2 against Outcome 11
        (``docs/phase6_diagnostics.md`` 2026-10-10, corrected 2026-10-23), so a caller must say so."""
        fields = {
            "verdict": Verdict.SUGGESTIVE_NULL,
            "test_a_zone": Zone.CLEAN_NULL,
            "test_b_zone": Zone.CLEAN_NULL,
            "test_c_zone": Zone.CLEAN_NULL,
            "locus": None,
            "phase4_enrichment": False,
            "phase4_event_independent_anomalies": False,
            "phase5": Phase5Resolution.NULL,
            "genuineness_gate": GenuinenessGate.NOT_APPLICABLE,
            "phase1_integrity_reproduced": True,
        }
        OutcomeInputs(**fields)  # type: ignore[arg-type]
        del fields[omitted]
        with pytest.raises(TypeError):
            OutcomeInputs(**fields)  # type: ignore[arg-type]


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
        null_side = assemble_base_outcome(_inputs(**_ALL_CLEAN_NULL))
        assert null_side.outcome is BaseOutcome.FULL_NULL
        assert null_side.phase4_corroborated is None

    def test_a_correlation_rejection_without_phase_5_goes_to_section_7_5(self) -> None:
        """§7.4 as amended: 'With no Phase-5 verdict none of the three is satisfied, and the
        result is reported under whatever other named outcome it satisfies or, failing that,
        under §7.5, with its Phase-3 localisation stated.' Settled — not a refusal."""
        result = assemble_base_outcome(_inputs(phase5=Phase5Resolution.NO_VERDICT))
        assert result.outcome is None and result.undetermined is None
        assert result.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT
        assert "localisation" in result.section_7_5
        # §7.5: between Outcomes 1, 4 and 6, which it meets but for the Phase-5 verdict.
        assert result.section_7_5_label == "mixed patterns"
        # Without enrichment as well it goes to §7.5, reported as not corroborated (2026-09-26).
        both = assemble_base_outcome(
            _inputs(phase5=Phase5Resolution.NO_VERDICT, phase4_enrichment=False)
        )
        assert both.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT
        assert both.phase4_corroborated is False

    def test_inconsistent_inputs_are_refused_rather_than_resolved(self) -> None:
        result = assemble_base_outcome(_inputs(test_a_zone=Zone.CLEAN_NULL))
        assert result.outcome is None and "mutually inconsistent" in (result.undetermined or "")


_WEAK_ZONES = (Zone.INDETERMINATE, Zone.POWER_ESTIMATION_TENSION)


def _non_rejecting(inputs: OutcomeInputs) -> bool:
    """Whether §7.2's table gives this suggestive null or inconclusive verdict for these zones.

    Oracle: the table's rows, restated here apart from ``combined_verdict``, which
    ``test_combination.py`` pins on its 128 cells. Test D gates only the rejecting rows.
    """
    a, b, c = inputs.test_a_zone, inputs.test_b_zone, inputs.test_c_zone
    clean = Zone.CLEAN_REJECTION in (b, c)
    marginal = Zone.MARGINAL in (b, c)
    if a is Zone.CLEAN_REJECTION or (a is Zone.MARGINAL and clean):
        return False
    if a is Zone.CLEAN_NULL and not clean and not marginal:
        return inputs.verdict is Verdict.SUGGESTIVE_NULL
    return inputs.verdict is Verdict.INCONCLUSIVE


def _outcome_8_takes_it(inputs: OutcomeInputs) -> bool:
    """Outcome 8's two conjuncts, which come first on the non-rejection path."""
    return inputs.test_a_zone is Zone.CLEAN_NULL and inputs.phase5 is Phase5Resolution.RELATIONAL


def _all_clean_null(inputs: OutcomeInputs) -> bool:
    return (inputs.test_a_zone, inputs.test_b_zone, inputs.test_c_zone) == (Zone.CLEAN_NULL,) * 3


class TestExhaustiveEnumeration:
    """Change-detector over the whole input space (see the module docstring)."""

    @staticmethod
    def _space() -> Iterator[OutcomeInputs]:
        return (
            OutcomeInputs(v, a, b, c, locus, enrich, anomalies, p5, gate, reproduced)
            for v, a, b, c, locus, enrich, anomalies, p5, gate, reproduced in itertools.product(
                Verdict,
                Zone,
                Zone,
                Zone,
                [*LevelLocus, None],
                (True, False),
                (True, False),
                Phase5Resolution,
                GenuinenessGate,
                (True, False),
            )
        )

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
        # half of each of Outcomes 1, 4, 6 and 12, 320 of the 7,200 cells. Lens 3, I2 read a trigger
        # only on a rejection surviving Test D. Amendment 2026-11-06 added the B and C zones, 25
        # pairs, so a rejection's count is 25 times what it was, and 91 of the 250 non-rejecting
        # (verdict, zones) triples are ones §7.2's table gives. Amendment 2026-11-12 sent 1,152 of
        # Outcome 11's 4,176 cells to §7.5: a clean Phase 5 beside a weak Test A. Its second entry
        # sent 1,200 of Outcome 8's 2,400 there: Outcome 13 satisfied beside it.
        assert dict(sorted(counts.items())) == {
            1: 800,
            2: 24,
            3: 36000,
            4: 800,
            5: 5952,
            6: 1600,
            7: 19200,
            8: 1200,
            11: 3024,
            12: 4800,
            13: 9600,
        }
        assert sum(counts.values()) == 83000

    def test_refusal_cell_counts(self) -> None:
        refusals = Counter(
            (result.undetermined or "")[:40]
            for result in map(assemble_base_outcome, self._space())
            if result.undetermined is not None
        )
        # Amendment 2026-09-26 (fourth entry) settled a fifth reason, Outcome 3's Phase-4 arm: its
        # 512 cells became 192 more Outcome 12, 64 more Outcome 6, 64 more §7.5, and 192 more of the
        # unlocalised question.
        # Lens 3 of the controls/ round: I2's mismatch refusal now comes before the gate, so a
        # trigger on a null-zone rejection is refused, and a read of the gate on a null reaches
        # Outcome 2's reason; I7 sent 192 of the unlocalised cells to §7.5, and amendment 2026-11-05
        # (second entry) brought them back.
        # Amendment 2026-11-06: 159 of the 250 non-rejecting triples are not §7.2's, at 288 cells
        # each, and Outcome 2's reason falls to the one triple it reads.
        assert sorted(refusals.values(), reverse=True) == [45792, 14400, 9600, 9600, 24]
        assert sum(refusals.values()) == 79416
        assert len(refusals) == 5, "five distinct refusal reasons, each a protocol question"

    def test_section_7_5_cell_count(self) -> None:
        """17,584 cells: 11,200 are §7.7's, 4,032 amendment 2026-11-06's, 1,152 2026-11-12's and
        1,200 2026-11-13's (Outcomes 8 and 13 both satisfied).

        Amendment 2026-11-12 took the last from Outcome 11, which fell from 4,176 cells to 3,024: a
        clean Phase 5 beside a Test A that neither rejects nor is null, with no clean B or C and no
        Phase-4 outcome to take it.

        Of the 7,200 cells before the B and C zones, 64 had no Phase-5 verdict and 384 a gate with
        no verdict, 25 times over now. The first are a correlation-localised rejection the gate
        survived, enriched or not: until amendment 2026-10-30 (eighth entry, then lens 3, I7) they
        included the gate's. The second are a rejection with its locus read and localised: amendment
        2026-11-05 (second entry) returned the 192 "neither dominant" cells to the refusal their
        surviving-gate twins have.
        """
        routed = [r for r in map(assemble_base_outcome, self._space()) if r.section_7_5]
        by_reason = Counter(r.section_7_5 for r in routed)
        assert by_reason == {
            SECTION_7_5_NO_PHASE5_VERDICT: 1600,
            SECTION_7_5_GATE_NOT_APPLICABLE: 9600,
            SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A: 2304,
            SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A: 1728,
            SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A: 1152,
            SECTION_7_5_OUTCOMES_8_AND_13: 1200,
        }
        no_phase5 = [r for r in routed if r.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT]
        no_gate = [r for r in routed if r.section_7_5 == SECTION_7_5_GATE_NOT_APPLICABLE]
        assert [r.phase4_corroborated for r in no_phase5].count(False) == 800
        assert [r.base_pattern for r in no_gate].count(None) == 1600  # no Phase-5 verdict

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
        rejects", and §7.7, "the 1 / 8 split is fixed by the Test A verdict": a verdict §7.2 gives
        short of a rejection is Outcome 8 on those two conjuncts, and no other cell is."""
        for inputs in self._space():
            named = (
                assemble_base_outcome(inputs).outcome
                is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
            )
            assert named == (
                _non_rejecting(inputs)
                and _outcome_8_takes_it(inputs)
                and not inputs.phase4_enrichment
            )

    def test_the_outcomes_8_and_13_route_is_exactly_both_satisfied(self) -> None:
        """Oracle: amendment 2026-11-13 (second entry) and the §7.4 preamble: Outcome 8's two
        conjuncts and Outcome 13's (enrichment, Test A in the null zone) both hold, and neither set
        contains the other."""
        for inputs in self._space():
            routed = assemble_base_outcome(inputs).section_7_5 == SECTION_7_5_OUTCOMES_8_AND_13
            assert routed == (
                _non_rejecting(inputs) and _outcome_8_takes_it(inputs) and inputs.phase4_enrichment
            )

    def test_q_is_carried_beside_every_routed_result(self) -> None:
        """Oracle: amendment 2026-11-13 (second entry): Outcome 5's criterion is reported beside
        every other outcome, a rejection's included; a refusal carries nothing."""
        for inputs in self._space():
            result = assemble_base_outcome(inputs)
            expected = (
                None
                if result.undetermined is not None
                else inputs.phase4_event_independent_anomalies
            )
            assert result.phase4_q_above_band is expected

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

    def test_the_zones_refusal_is_exactly_a_non_rejecting_verdict_the_table_does_not_give(
        self,
    ) -> None:
        """Oracle: §7.2's table, restated in :func:`_non_rejecting`. A rejection or a fragile signal
        is not refused here, since §7.3 can move its verdict off the table's."""
        for inputs in self._space():
            refused = assemble_base_outcome(inputs).undetermined == (
                UNDETERMINED_VERDICT_AGAINST_ZONES
            )
            assert refused == (
                inputs.verdict in (Verdict.SUGGESTIVE_NULL, Verdict.INCONCLUSIVE)
                and not _non_rejecting(inputs)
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
                _non_rejecting(inputs)
                and not _outcome_8_takes_it(inputs)
                and not inputs.phase4_enrichment
                and inputs.phase4_event_independent_anomalies
            )

    def test_outcome_13_is_exactly_enrichment_with_test_a_null_or_indeterminate(self) -> None:
        """Oracle: §7.4 Outcome 13, "in the **null or indeterminate zone** (§7.1)", with §7.1's gap
        cell treated as indeterminate, after Outcome 8."""
        for inputs in self._space():
            named = assemble_base_outcome(inputs).outcome is BaseOutcome.LABEL_FREE_ENRICHMENT
            assert named == (
                _non_rejecting(inputs)
                and not _outcome_8_takes_it(inputs)
                and inputs.phase4_enrichment
                and inputs.test_a_zone in (Zone.CLEAN_NULL, *_WEAK_ZONES)
            )

    def test_the_enrichment_route_is_exactly_a_marginal_test_a(self) -> None:
        """Oracle: the complement of Outcome 13's zones among the verdicts short of a rejection."""
        for inputs in self._space():
            routed = assemble_base_outcome(inputs).section_7_5 == (
                SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A
            )
            assert routed == (
                _non_rejecting(inputs)
                and inputs.phase4_enrichment
                and inputs.test_a_zone is Zone.MARGINAL
            )

    def test_outcome_2_is_exactly_all_three_clean_null(self) -> None:
        """Oracle: §7.4 Outcome 2, "all tests clean null; original Stouffer Z = 7.31 nonetheless
        reproduced", after Outcomes 8, 13 and 5. It was read off the verdict, whose class Z takes an
        indeterminate B or C (amendment 2026-11-06)."""
        for inputs in self._space():
            named = assemble_base_outcome(inputs).outcome is BaseOutcome.FULL_NULL
            assert named == (
                inputs.verdict is Verdict.SUGGESTIVE_NULL
                and _all_clean_null(inputs)
                and inputs.phase5 is not Phase5Resolution.RELATIONAL
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
                and inputs.phase1_integrity_reproduced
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
                and _all_clean_null(inputs)
                and inputs.phase5 is not Phase5Resolution.RELATIONAL
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
                and not inputs.phase1_integrity_reproduced
            )

    def test_the_clean_b_or_c_route_is_exactly_what_the_named_outcomes_leave(self) -> None:
        """Oracle: §7.2, which reads this Inconclusive, and the §7.4 preamble: Outcome 11 has no
        clean rejection, and Outcomes 5, 8 and 13 come first."""
        for inputs in self._space():
            routed = assemble_base_outcome(inputs).section_7_5 == (
                SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A
            )
            assert routed == (
                _non_rejecting(inputs)
                and Zone.CLEAN_REJECTION in (inputs.test_b_zone, inputs.test_c_zone)
                and not _outcome_8_takes_it(inputs)
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
            )

    def test_the_clean_phase_5_route_is_exactly_what_the_named_outcomes_leave(self) -> None:
        """Oracle: amendment 2026-11-12 and the §7.4 preamble: Outcome 11 has no clean rejection,
        Phase 5's included, and Outcomes 5, 8 and 13 come first. A clean B or C is routed first."""
        for inputs in self._space():
            routed = assemble_base_outcome(inputs).section_7_5 == (
                SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A
            )
            assert routed == (
                _non_rejecting(inputs)
                and inputs.phase5 is Phase5Resolution.RELATIONAL
                and Zone.CLEAN_REJECTION not in (inputs.test_b_zone, inputs.test_c_zone)
                and not _outcome_8_takes_it(inputs)
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
            )

    def test_outcome_11_is_exactly_the_residual_short_of_a_clean_rejection(self) -> None:
        """Oracle: §7.4 Outcome 11 as amended 2026-11-06 and 2026-11-12: no primary test in the
        clean-rejection zone, Phase 5's joint test included, not all of them clean null, no Phase-4
        enrichment, no other named outcome satisfied."""
        for inputs in self._space():
            named = assemble_base_outcome(inputs).outcome is BaseOutcome.INSUFFICIENT_RESOLUTION
            assert named == (
                _non_rejecting(inputs)
                and Zone.CLEAN_REJECTION not in (inputs.test_b_zone, inputs.test_c_zone)
                and inputs.phase5 is not Phase5Resolution.RELATIONAL
                and not _all_clean_null(inputs)
                and not _outcome_8_takes_it(inputs)
                and not inputs.phase4_enrichment
                and not inputs.phase4_event_independent_anomalies
            )


#: A floor for the reading's tests. The value is §6.7's provisional one; any positive number serves.
_P5_FLOOR = 2.239e-3


def _phase5_result_on_null_windows() -> Phase5Result:
    """A real ``run_phase5`` result, on null windows at a sub-floor B."""
    generator = BinomialNullGenerator()

    def windows(n: int, seed0: int) -> list[Window]:
        return [
            Window(
                t_start=datetime(2000, 1, 1, tzinfo=timezone.utc),
                duration_seconds=200,
                egg_ids=tuple(range(1, 7)),
                trial_sums=generator.generate(200, 6, seed=seed0 + k),
                valid_mask=np.ones((200, 6), dtype=bool),
            )
            for k in range(n)
        ]

    return run_phase5(
        windows(5, 10),
        windows(5, 900),
        B=100,
        seed=3,
        exploratory_reason="unit test: which field of the result the reading zones",
    )


class TestPhase5Reading:
    """Amendment 2026-11-10 (sixth entry): Phase 5's verdict is the §7.1 zone of its joint test.

    Oracle: §7.4's preamble, quoted in each test, and §7.1's zone table. The expected values are
    typed here from that text and not read from the function.
    """

    #: §7.4 preamble: "Where an outcome says Phase 5 *rejects*, *confirms* or is *relational* ...
    #: that test is in the **clean-rejection** zone. Where it says the Phase 5 pairwise tests are
    #: *null* ... it is in the **clean-null** zone. In the marginal or indeterminate zone, or the
    #: §7.1 tension cell, Phase 5 gives no verdict".
    _MAP = (
        (Zone.CLEAN_REJECTION, Phase5Resolution.RELATIONAL),
        (Zone.CLEAN_NULL, Phase5Resolution.NULL),
        (Zone.MARGINAL, Phase5Resolution.NO_VERDICT),
        (Zone.INDETERMINATE, Phase5Resolution.NO_VERDICT),
        (Zone.POWER_ESTIMATION_TENSION, Phase5Resolution.NO_VERDICT),
    )

    @pytest.mark.parametrize(("zone", "expected"), _MAP)
    def test_each_zone_reads_as_the_preamble_says(
        self, zone: Zone, expected: Phase5Resolution
    ) -> None:
        assert phase5_resolution(zone) is expected

    def test_the_table_above_names_every_zone(self) -> None:
        """A sixth zone would be read by the map's last line without this noticing."""
        assert {zone for zone, _ in self._MAP} == set(Zone)

    def test_a_phase_5_that_was_not_run_has_no_verdict(self) -> None:
        assert phase5_resolution(None) is Phase5Resolution.NO_VERDICT

    @pytest.mark.parametrize("value", ["clean_rejection", "clean_null", 1, True])
    def test_a_zone_that_is_not_a_zone_is_refused(self, value: object) -> None:
        """``Zone`` is a ``str`` enum, so the string compares equal to the member and would
        otherwise fall to "no verdict" by identity."""
        with pytest.raises(TypeError):
            phase5_resolution(value)  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        ("p_value", "statistic", "zone", "resolution"),
        [
            # §7.1: "p < 0.005 and effect size exceeds the ... threshold".
            (0.004, 2 * _P5_FLOOR, Zone.CLEAN_REJECTION, Phase5Resolution.RELATIONAL),
            # At the floor is not over it, and p = 0.005 is not under 0.005.
            (0.004, _P5_FLOOR, Zone.MARGINAL, Phase5Resolution.NO_VERDICT),
            (0.004, _P5_FLOOR / 2, Zone.MARGINAL, Phase5Resolution.NO_VERDICT),
            (0.005, 2 * _P5_FLOOR, Zone.MARGINAL, Phase5Resolution.NO_VERDICT),
            (0.0499, 2 * _P5_FLOOR, Zone.MARGINAL, Phase5Resolution.NO_VERDICT),
            (0.05, 2 * _P5_FLOOR, Zone.INDETERMINATE, Phase5Resolution.NO_VERDICT),
            (0.1999, 2 * _P5_FLOOR, Zone.INDETERMINATE, Phase5Resolution.NO_VERDICT),
            (0.2, 2 * _P5_FLOOR, Zone.CLEAN_NULL, Phase5Resolution.NULL),
            # The unbiased MMD² can be negative, and a null often is.
            (0.9, -1e-4, Zone.CLEAN_NULL, Phase5Resolution.NULL),
        ],
    )
    def test_the_test_is_zoned_on_its_p_and_the_floor(
        self, p_value: float, statistic: float, zone: Zone, resolution: Phase5Resolution
    ) -> None:
        reading = read_phase5(
            p_value, statistic, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False
        )
        assert reading.zone is zone
        assert reading.resolution is resolution

    def test_the_tension_cell_is_not_a_null(self) -> None:
        """§7.1: p ≥ 0.20 with an interval that excludes 0 is the tension cell, and §7.4 gives
        "null" to the clean-null zone alone."""
        reading = read_phase5(0.5, 1e-3, effect_floor=_P5_FLOOR, effect_ci_excludes_null=True)
        assert reading.zone is Zone.POWER_ESTIMATION_TENSION
        assert reading.resolution is Phase5Resolution.NO_VERDICT

    def test_with_no_floor_phase_5_cannot_be_relational(self) -> None:
        """§7.4 preamble: "where it cannot exist (§6.8, "Replicate counts"), Phase 5 has no
        clean-rejection zone"."""
        reading = read_phase5(1e-4, 1.0, effect_floor=None, effect_ci_excludes_null=False)
        assert reading.zone is Zone.MARGINAL
        assert reading.resolution is Phase5Resolution.NO_VERDICT
        assert reading.effect_floor is None

    @pytest.mark.parametrize("p_value", [0.001, 0.03, 0.1, 0.6])
    def test_zone_p_and_statistic_are_reported_whichever_zone_it_is(self, p_value: float) -> None:
        """§7.4 preamble: "Phase 5's zone, p and joint-RBF MMD² are reported whichever zone it
        is"."""
        reading = read_phase5(
            p_value, 0.0125, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False
        )
        assert reading.was_run
        assert reading.zone is not None
        assert reading.p_value == p_value
        assert reading.joint_mmd2 == 0.0125
        assert reading.effect_floor == _P5_FLOOR

    def test_a_phase_5_not_run_is_told_apart_from_one_with_no_verdict(self) -> None:
        """Both route alike, and the report must still say which it was."""
        marginal = read_phase5(0.03, 0.01, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False)
        assert marginal.resolution is PHASE5_NOT_RUN.resolution is Phase5Resolution.NO_VERDICT
        assert marginal.was_run and not PHASE5_NOT_RUN.was_run
        assert marginal.zone is Zone.MARGINAL and PHASE5_NOT_RUN.zone is None
        assert PHASE5_NOT_RUN.p_value is None and PHASE5_NOT_RUN.joint_mmd2 is None

    @pytest.mark.parametrize(
        "fields",
        [
            # A resolution its zone does not give.
            {"zone": Zone.MARGINAL, "p_value": 0.03, "resolution": Phase5Resolution.RELATIONAL},
            {"zone": Zone.CLEAN_NULL, "p_value": 0.5, "resolution": Phase5Resolution.NO_VERDICT},
            {
                "zone": None,
                "p_value": None,
                "joint_mmd2": None,
                "resolution": Phase5Resolution.NULL,
            },
            # A zone its numbers do not give: the p, the statistic at the floor, and no floor.
            {"zone": Zone.CLEAN_REJECTION, "p_value": 0.03},
            {"zone": Zone.CLEAN_REJECTION, "p_value": 0.001, "joint_mmd2": _P5_FLOOR},
            {"zone": Zone.CLEAN_REJECTION, "p_value": 0.001, "effect_floor": None},
            {"zone": Zone.CLEAN_NULL, "p_value": 0.1, "resolution": Phase5Resolution.NULL},
            # Half a reading.
            {"zone": None, "p_value": 0.5, "joint_mmd2": None},
            {"zone": None, "p_value": None, "joint_mmd2": 0.01},
            {"zone": Zone.MARGINAL, "p_value": None, "resolution": Phase5Resolution.NO_VERDICT},
            {"zone": Zone.MARGINAL, "p_value": 0.03, "joint_mmd2": None},
        ],
    )
    def test_a_reading_whose_fields_disagree_is_refused(self, fields: dict[str, object]) -> None:
        """A reading typed by hand could otherwise carry "relational" beside a marginal zone."""
        base: dict[str, object] = {
            "zone": Zone.CLEAN_REJECTION,
            "p_value": 0.001,
            "joint_mmd2": 2 * _P5_FLOOR,
            "effect_floor": _P5_FLOOR,
        }
        merged = base | fields
        merged.setdefault(
            "resolution",
            Phase5Resolution.RELATIONAL
            if merged["zone"] is Zone.CLEAN_REJECTION
            else Phase5Resolution.NO_VERDICT,
        )
        with pytest.raises(ValueError):
            Phase5Reading(**merged)  # type: ignore[arg-type]

    def test_the_base_of_the_refusal_cases_is_itself_accepted(self) -> None:
        """Control for the test above: its unmodified pattern is a valid reading."""
        reading = Phase5Reading(
            zone=Zone.CLEAN_REJECTION,
            p_value=0.001,
            joint_mmd2=2 * _P5_FLOOR,
            effect_floor=_P5_FLOOR,
            resolution=Phase5Resolution.RELATIONAL,
        )
        assert reading == read_phase5(
            0.001, 2 * _P5_FLOOR, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False
        )

    @pytest.mark.parametrize("floor", [0.0, -1e-3, float("nan"), float("inf")])
    def test_a_floor_that_is_not_a_positive_number_is_refused(self, floor: float) -> None:
        """A NaN floor compares False with every statistic and would read as no floor at all."""
        with pytest.raises(ValueError):
            read_phase5(0.001, 1.0, effect_floor=floor, effect_ci_excludes_null=False)

    @pytest.mark.parametrize("statistic", [float("nan"), float("inf"), -float("inf")])
    def test_a_statistic_that_is_not_finite_is_refused(self, statistic: float) -> None:
        with pytest.raises(ValueError):
            read_phase5(0.001, statistic, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"joint_mmd2": None},
            {"joint_mmd2": "0.01"},
            {"joint_mmd2": True},
            {"effect_floor": "0.002"},
            {"effect_floor": True},
            {"effect_ci_excludes_null": None},
            {"effect_ci_excludes_null": "False"},
            {"p_value": None},
        ],
    )
    def test_an_input_of_the_wrong_type_is_refused(self, kwargs: dict[str, object]) -> None:
        call: dict[str, object] = {
            "p_value": 0.001,
            "joint_mmd2": 1.0,
            "effect_floor": _P5_FLOOR,
            "effect_ci_excludes_null": False,
        } | kwargs
        with pytest.raises(TypeError):
            read_phase5(**call)  # type: ignore[arg-type]

    @pytest.mark.parametrize("p_value", [-0.01, 1.01, float("nan")])
    def test_a_p_that_is_not_a_probability_is_refused(self, p_value: float) -> None:
        with pytest.raises(ValueError):
            read_phase5(p_value, 1.0, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False)

    def test_the_result_reader_zones_the_joint_rbf_headline(self) -> None:
        """§6.7: the joint RBF test on the triple is the headline §7.1 zones, with the linear
        kernel alongside."""
        computed = _phase5_result_on_null_windows()
        # Without distinct values the assertions below could not tell the headline from its
        # companion. At B = 100 their p's can tie, and on CI's platform they did (both 4/101), so
        # the p's are set apart here rather than left to the platform's arithmetic.
        result = replace(
            computed,
            joint_headline=replace(computed.joint_headline, p_value=0.31),
            joint_robustness=replace(computed.joint_robustness, p_value=0.73),
        )
        assert result.joint_headline.observed != pytest.approx(result.joint_robustness.observed)
        reading = read_phase5_result(result, effect_floor=_P5_FLOOR, effect_ci_excludes_null=False)
        assert reading.p_value == result.joint_headline.p_value
        assert reading.joint_mmd2 == result.joint_headline.observed
        assert reading == read_phase5(
            result.joint_headline.p_value,
            result.joint_headline.observed,
            effect_floor=_P5_FLOOR,
            effect_ci_excludes_null=False,
        )


class TestPhase5ReadingRoutesTheOutcomes:
    """The reading through ``assemble_base_outcome``, the path a report takes.

    Oracle: §7.4's preamble and Outcomes 1, 4, 6 and 8 as amended 2026-11-10 (sixth entry).
    """

    _CLEAN = (0.001, 2 * _P5_FLOOR)
    _MARGINAL_BY_P = (0.03, 2 * _P5_FLOOR)
    _MARGINAL_BY_FLOOR = (0.001, _P5_FLOOR / 2)
    _INDETERMINATE = (0.1, 2 * _P5_FLOOR)
    _NULL = (0.6, 1e-5)

    @staticmethod
    def _phase5(p_and_statistic: tuple[float, float], *, tension: bool = False) -> Phase5Resolution:
        return read_phase5(
            *p_and_statistic, effect_floor=_P5_FLOOR, effect_ci_excludes_null=tension
        ).resolution

    def test_a_clean_rejection_makes_outcome_1_and_without_enrichment_outcome_4(self) -> None:
        """Outcomes 1 and 4: "Phase 5 confirms the level-2 elevation is genuine inter-egg
        correlation", which the preamble reads as the clean-rejection zone."""
        p5 = self._phase5(self._CLEAN)
        assert assemble_base_outcome(_inputs(phase5=p5)).outcome is BaseOutcome.STRONG_CONFIRMATION
        assert (
            assemble_base_outcome(_inputs(phase5=p5, phase4_enrichment=False)).outcome
            is BaseOutcome.LOCALISED_TO_CORRELATION
        )

    def test_a_clean_null_makes_outcome_6(self) -> None:
        """Outcome 6: "yet the Phase 5 pairwise tests are null", the clean-null zone."""
        result = assemble_base_outcome(_inputs(phase5=self._phase5(self._NULL)))
        assert result.outcome is BaseOutcome.AGGREGATE_WITHOUT_COORDINATION

    @pytest.mark.parametrize(
        ("p_and_statistic", "tension"),
        [
            (_MARGINAL_BY_P, False),
            (_MARGINAL_BY_FLOOR, False),
            (_INDETERMINATE, False),
            (_NULL, True),
        ],
        ids=["marginal-by-p", "marginal-by-floor", "indeterminate", "tension-cell"],
    )
    def test_any_other_zone_sends_a_correlation_rejection_to_section_7_5(
        self, p_and_statistic: tuple[float, float], tension: bool
    ) -> None:
        """Preamble: "a correlation-localised rejection is then reported as Outcome 4's paragraph
        states for one with no Phase-5 verdict". A p of 0.03, or of 0.001 under the floor, made
        Outcome 1 under the reading not taken."""
        result = assemble_base_outcome(
            _inputs(phase5=self._phase5(p_and_statistic, tension=tension))
        )
        assert result.outcome is None
        assert result.section_7_5 == SECTION_7_5_NO_PHASE5_VERDICT

    def test_only_a_clean_rejection_beside_a_null_test_a_is_outcome_8(self) -> None:
        """Preamble: "a Test A in the null zone is read by the other outcomes' own conditions, not
        as Outcome 8". Here those conditions are Outcome 2's, every test clean null."""
        clean = assemble_base_outcome(
            _inputs(**(_ALL_CLEAN_NULL | {"phase5": self._phase5(self._CLEAN)}))
        )
        assert clean.outcome is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
        for p_and_statistic in (self._MARGINAL_BY_P, self._MARGINAL_BY_FLOOR, self._INDETERMINATE):
            other = assemble_base_outcome(
                _inputs(**(_ALL_CLEAN_NULL | {"phase5": self._phase5(p_and_statistic)}))
            )
            assert other.outcome is BaseOutcome.FULL_NULL
