"""Tests for the lock-in join: an assembled §7.4 outcome read against the lock-in gate's demotions.

``s1-lock-in-exploratory-join``. Oracle: ``docs/pre_registration.md`` §10's first bullet, "an
outcome whose other conditions the data meet is reported as exploratory, naming the failed
control, not in a modified confirmatory form", and §10's table of which failing control demotes
which outcomes. The expected sets below are typed from that table, not read from the aggregator's
``_OUTCOMES_DEPENDING_ON``, so a test here fails if the gate and the document disagree as well as
if the join misreads the gate.

Two kinds of fixture, both the real types:

- **The real gate.** :func:`aggregate_verdicts` on the aggregator suite's all-pass verdict
  directory (its ``verdict_dir`` and ``config_path`` fixtures, imported), with one verdict file
  deleted: "a missing verdict never scores better than a failed one", so a deleted file demotes
  its row's set. This is the path a lock-in run takes.
- **A hand-built** :class:`LockInVerdict` for the record-integrity guards, which need records the
  gate never writes.

Every guard is driven through :func:`assemble_reported_outcome`, the entry point, with an input it
must reject and a mirror input it must accept (``docs/testing_instructions.md`` §2.5).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from gcpsig.controls.runners.aggregator import (
    OUTCOME8_SET_CONTROL_ID,
    PHASE4_ENRICHMENT_CONTROL_ID,
    LockInVerdict,
    aggregate_verdicts,
)
from gcpsig.controls.runners.event_set_calibration import GENERATOR_III_CONTROL_ID
from gcpsig.controls.runners.genuineness_validation import (
    CONTROL_ID as GENUINENESS_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.genuineness_validation_period import (
    CONTROL_ID as GENUINENESS_PERIOD_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import CONTROL_ID as XOR_ABLATION_CONTROL_ID
from gcpsig.supervised.combination import Verdict, Zone
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import (
    UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION,
    BaseOutcome,
    GenuinenessGate,
    LockInDemotions,
    LockInStanding,
    OutcomeInputs,
    Phase5Resolution,
    ReportedOutcome,
    Section75Reading,
    assemble_base_outcome,
    assemble_reported_outcome,
)
from tests.controls.runners import test_aggregator as _aggregator_suite

# The aggregator suite's all-pass fixture, reused so the gate read here is the gate it tests.
verdict_dir = _aggregator_suite.verdict_dir
config_path = _aggregator_suite.config_path

# ---------------------------------------------------------------------------
# Inputs: one pattern per outcome the assembly can name
# ---------------------------------------------------------------------------


def _inputs(**overrides: object) -> OutcomeInputs:
    """A full Outcome-1 pattern, with fields overridden per test (as ``test_outcome.py``)."""
    base: dict[str, object] = {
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


_CLEAN_NULL: dict[str, object] = {
    "verdict": Verdict.SUGGESTIVE_NULL,
    "test_a_zone": Zone.CLEAN_NULL,
    "test_b_zone": Zone.CLEAN_NULL,
    "test_c_zone": Zone.CLEAN_NULL,
    "locus": None,
    "phase4_enrichment": False,
    "phase5": Phase5Resolution.NULL,
    "genuineness_gate": GenuinenessGate.NOT_APPLICABLE,
}
_INDETERMINATE: dict[str, object] = _CLEAN_NULL | {
    "verdict": Verdict.INCONCLUSIVE,
    "test_a_zone": Zone.INDETERMINATE,
    "test_b_zone": Zone.INDETERMINATE,
    "test_c_zone": Zone.INDETERMINATE,
}

#: An input pattern for each outcome :func:`assemble_base_outcome` names. 9 and 10 belong to the
#: battery overlay and are never named by the assembly.
_PATTERNS: dict[int, dict[str, object]] = {
    1: {},
    2: _CLEAN_NULL,
    3: {"verdict": Verdict.FRAGILE_SIGNAL},
    4: {"phase4_enrichment": False},
    5: _CLEAN_NULL | {"phase4_event_independent_anomalies": True},
    6: {"phase5": Phase5Resolution.NULL},
    7: {"genuineness_gate": GenuinenessGate.TRIGGERED},
    8: _CLEAN_NULL | {"phase5": Phase5Resolution.RELATIONAL},
    11: _INDETERMINATE,
    12: {"locus": LevelLocus.DIRECTIONAL},
    13: _INDETERMINATE | {"phase4_enrichment": True},
}


def _pattern(outcome: int) -> OutcomeInputs:
    inputs = _inputs(**_PATTERNS[outcome])
    assert assemble_base_outcome(inputs).outcome is BaseOutcome(outcome), "the pattern drifted"
    return inputs


#: Outcomes the lock-in gate holds unreachable for no failed control: not yet implementable at the
#: gate. Of them the assembly names 7 only.
_NOT_IMPLEMENTABLE_AT_THE_GATE = frozenset({7, 9, 10})


# ---------------------------------------------------------------------------
# The real gate
# ---------------------------------------------------------------------------


def _gate(verdict_dir: Path, config_path: Path) -> LockInVerdict:
    return aggregate_verdicts(verdict_dir, config_path)


class TestTheJoinOnTheRealGate:
    """§10's table, row by row, through :func:`aggregate_verdicts` and the assembly."""

    #: §10's table, typed from the document: the file whose absence fails the row, the control the
    #: row names (its gate key in the verdict), and the outcomes it demotes. "A missing verdict
    #: never scores better than a failed one" (aggregator; amendment 2026-09-25, sixth entry).
    _ROWS = (
        # "§6.8(v) | ... a missing set-level verdict ... demotes 8"
        ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID, frozenset({8})),
        # "§6.8.3 generator (iii), ... or the set-level verdict missing | demotes 1, 4, 6"
        ("generator_iii.json", GENERATOR_III_CONTROL_ID, frozenset({1, 4, 6})),
        # "§6.8.4 | demotes 1, 4, 6, 12"
        ("xor_ablation.json", XOR_ABLATION_CONTROL_ID, frozenset({1, 4, 6, 12})),
        # "§6.8.6 gate-validation, either half of either arm (central or period), or either verdict
        # missing | demotes 1, 4, 6, 7, 12" (amendment 2026-11-30, third entry): the central arm,
        (
            "genuineness_validation.json",
            GENUINENESS_VALIDATION_CONTROL_ID,
            frozenset({1, 4, 6, 7, 12}),
        ),
        # and the period arm, named apart.
        (
            "genuineness_validation_period.json",
            GENUINENESS_PERIOD_CONTROL_ID,
            frozenset({1, 4, 6, 7, 12}),
        ),
        # "§6.8.5(a), Type-I, or the §6.8.5 verdict missing | demotes 1, 4, 5, 13"
        (
            "phase4_enrichment_control.json",
            PHASE4_ENRICHMENT_CONTROL_ID + ".type_i",
            frozenset({1, 4, 5, 13}),
        ),
    )

    def test_outcome_8_on_the_outcome_8_pattern_is_exploratory_when_the_gate_demotes_8(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The registry note's own example: the assembly names Outcome 8, and the gate, with
        §6.8(v)'s verdict missing, reports 8 unreachable. Reported exploratory, naming §6.8(v)."""
        (verdict_dir / "outcome8_set.json").unlink()
        gate = _gate(verdict_dir, config_path)
        assert gate.lock_in_permitted, "§6.8(v) demotes; it does not block lock-in"
        reported = assemble_reported_outcome(_pattern(8), gate)
        assert reported.standing is LockInStanding.EXPLORATORY
        assert reported.confirmatory is False
        assert reported.outcome is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
        assert reported.demoted_by == (OUTCOME8_SET_CONTROL_ID,)
        assert reported.unreachable_reasons == tuple(gate.unreachable_outcomes[8])

    def test_the_same_pattern_is_confirmatory_on_the_all_pass_gate(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The mirror: nothing failed, so Outcome 8 stands as the confirmatory outcome."""
        reported = assemble_reported_outcome(_pattern(8), _gate(verdict_dir, config_path))
        assert reported.standing is LockInStanding.CONFIRMATORY
        assert reported.confirmatory is True
        assert reported.demoted_by == ()
        assert reported.failed_controls == ()

    @pytest.mark.parametrize(("deleted", "control", "demoted"), _ROWS)
    def test_each_row_demotes_exactly_its_outcomes(
        self,
        verdict_dir: Path,
        config_path: Path,
        deleted: str,
        control: str,
        demoted: frozenset[int],
    ) -> None:
        """Every outcome the assembly names, under every row: exploratory naming the row's control
        exactly when the row demotes it, 7 undetermined where no row demotes it (below), and
        confirmatory otherwise. §6.8.6's validation row demotes 7 too (2026-11-28)."""
        (verdict_dir / deleted).unlink()
        gate = _gate(verdict_dir, config_path)
        assert gate.lock_in_permitted
        for outcome in sorted(_PATTERNS):
            reported = assemble_reported_outcome(_pattern(outcome), gate)
            assert reported.outcome is BaseOutcome(outcome), outcome
            assert reported.failed_controls == (control,), outcome
            if outcome in demoted:
                assert reported.standing is LockInStanding.EXPLORATORY, outcome
                assert reported.demoted_by == (control,), outcome
            elif outcome in _NOT_IMPLEMENTABLE_AT_THE_GATE:
                assert reported.standing is LockInStanding.UNDETERMINED, outcome
            else:
                assert reported.standing is LockInStanding.CONFIRMATORY, outcome
                assert reported.demoted_by == (), outcome

    def test_a_demoted_outcome_is_not_reported_in_a_modified_form(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§10: "not in a modified confirmatory form". The demoted Outcome 1 is the assembly's
        Outcome 1, routed and described exactly as it would be with nothing failed — not re-routed
        to an outcome the failed control does not touch, and not rewritten without the demoted
        phase's conjunct."""
        clean = assemble_reported_outcome(_pattern(1), _gate(verdict_dir, config_path))
        (verdict_dir / "phase4_enrichment_control.json").unlink()
        demoted = assemble_reported_outcome(_pattern(1), _gate(verdict_dir, config_path))
        assert demoted.standing is LockInStanding.EXPLORATORY
        assert demoted.base == clean.base == assemble_base_outcome(_pattern(1))

    def test_a_blocked_lock_in_reports_no_outcome(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§10: a Phase-3 calibration failure is "disqualifying rather than demoting ... No main-set
        analysis runs". With §6.8.1's verdict missing the gate blocks lock-in, and the join refuses
        rather than report an outcome on it."""
        (verdict_dir / "pseudorandom.json").unlink()
        gate = _gate(verdict_dir, config_path)
        assert not gate.lock_in_permitted
        with pytest.raises(ValueError):
            assemble_reported_outcome(_pattern(1), gate)

    def test_an_outcome_unreachable_for_no_failed_control_is_undetermined(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Outcome 7 by the gate triggering: the gate holds 7 unreachable as not yet implementable
        and names no control. §10 gives a reading only for a demotion, so the join refuses to call
        it either confirmatory or exploratory, and says why."""
        gate = _gate(verdict_dir, config_path)
        assert 7 in gate.unreachable_outcomes and 7 not in gate.demoted_by
        reported = assemble_reported_outcome(_pattern(7), gate)
        assert reported.standing is LockInStanding.UNDETERMINED
        assert reported.confirmatory is False
        assert reported.outcome is BaseOutcome.INSTRUMENTAL_CONFOUNDS
        assert reported.undetermined == UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION
        assert reported.demoted_by == ()
        assert reported.unreachable_reasons == tuple(gate.unreachable_outcomes[7])

    def test_a_result_with_no_named_outcome_is_passed_through(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§10's map is over named outcomes. A §7.5 routing and a refusal carry no standing, and
        the failed controls are still carried for the report."""
        (verdict_dir / "xor_ablation.json").unlink()
        gate = _gate(verdict_dir, config_path)
        for inputs in (
            _inputs(phase5=Phase5Resolution.NO_VERDICT),  # §7.5, no Phase-5 verdict
            _inputs(locus=LevelLocus.NEITHER),  # refused: an unlocalised rejection
        ):
            base = assemble_base_outcome(inputs)
            assert base.outcome is None
            reported = assemble_reported_outcome(inputs, gate)
            assert reported.standing is LockInStanding.NO_NAMED_OUTCOME
            assert reported.base == base
            assert reported.failed_controls == (XOR_ABLATION_CONTROL_ID,)

    def test_the_gate_satisfies_the_protocol_the_join_reads(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The join types its input structurally so the assembly does not import the aggregator,
        which imports ``gcpsig.controls.anchor`` (§7.8-D3's quarantine). mypy checks this
        assignment; the run checks the four fields are there."""
        gate: LockInDemotions = _gate(verdict_dir, config_path)
        assert isinstance(gate.lock_in_permitted, bool)
        assert set(gate.reachable_outcomes) | set(gate.unreachable_outcomes) == set(range(1, 14))


# ---------------------------------------------------------------------------
# Record integrity: records the gate never writes, refused at the entry point
# ---------------------------------------------------------------------------


def _record(
    *,
    demoted: Mapping[int, tuple[str, ...]] | None = None,
    permitted: Any = True,
    reachable: Mapping[int, Any] | None = None,
    unreachable: Mapping[int, list[str]] | None = None,
) -> LockInVerdict:
    """A hand-built gate record shaped as :func:`aggregate_verdicts` writes one."""
    demoted = dict(demoted or {})
    if unreachable is None:
        unreachable = {o: ["not yet implementable"] for o in _NOT_IMPLEMENTABLE_AT_THE_GATE}
        unreachable |= {o: [f"{key} failed" for key in keys] for o, keys in demoted.items()}
    if reachable is None:
        reachable = {o: True for o in range(1, 14) if o not in unreachable}
    return LockInVerdict(
        lock_in_permitted=permitted,
        lock_in_failure_reasons=[],
        verdict_files_read=[],
        verdicts={},
        reachable_outcomes=dict(reachable),
        unreachable_outcomes=dict(unreachable),
        config_audit_passed=True,
        config_audit_failures=[],
        git_commit_audit_passed=True,
        import_tie_passed=None,
        demoted_by=demoted,
    )


class TestRecordIntegrity:
    """Each guard has a refused input and an accepted mirror, both through the entry point.

    The refused records keep the outcome being assembled (Outcome 1) well-formed, so only the guard
    under test can refuse them: with the guard deleted the join returns Outcome 1 as confirmatory
    and the test fails (``docs/testing_instructions.md`` §2.6).
    """

    def test_a_well_formed_record_is_accepted(self) -> None:
        reported = assemble_reported_outcome(_pattern(1), _record())
        assert reported.standing is LockInStanding.CONFIRMATORY

    def test_a_record_that_does_not_permit_lock_in_is_refused(self) -> None:
        with pytest.raises(ValueError):
            assemble_reported_outcome(_pattern(1), _record(permitted=False))

    @pytest.mark.parametrize("permitted", [1, None, "True"])
    def test_a_permission_that_is_not_a_bool_is_refused(self, permitted: object) -> None:
        with pytest.raises(TypeError):
            assemble_reported_outcome(_pattern(1), _record(permitted=permitted))

    def test_a_record_missing_an_outcome_is_refused(self) -> None:
        """Outcome 13 is in neither map: the gate did not evaluate the whole of §7.4."""
        record = _record()
        reachable = {o: v for o, v in record.reachable_outcomes.items() if o != 13}
        with pytest.raises(ValueError):
            assemble_reported_outcome(_pattern(1), replace(record, reachable_outcomes=reachable))

    def test_a_record_with_an_outcome_both_reachable_and_unreachable_is_refused(self) -> None:
        record = _record()
        unreachable = dict(record.unreachable_outcomes) | {2: ["contradiction"]}
        with pytest.raises(ValueError):
            assemble_reported_outcome(
                _pattern(1), replace(record, unreachable_outcomes=unreachable)
            )

    def test_a_reachable_flag_that_is_not_true_is_refused(self) -> None:
        """The gate writes ``True`` for every reachable outcome; ``False`` there contradicts it."""
        record = _record()
        reachable = dict(record.reachable_outcomes) | {2: False}
        with pytest.raises(ValueError):
            assemble_reported_outcome(_pattern(1), replace(record, reachable_outcomes=reachable))

    def test_a_demotion_of_a_reachable_outcome_is_refused(self) -> None:
        record = _record()
        with pytest.raises(ValueError):
            assemble_reported_outcome(
                _pattern(1), replace(record, demoted_by={2: (XOR_ABLATION_CONTROL_ID,)})
            )

    def test_an_empty_demotion_is_refused(self) -> None:
        """A demotion names its controls; an empty one would read as "demoted by nothing"."""
        record = _record(demoted={8: (OUTCOME8_SET_CONTROL_ID,)})
        with pytest.raises(ValueError):
            assemble_reported_outcome(_pattern(1), replace(record, demoted_by={8: ()}))

    def test_a_demotion_by_several_controls_names_them_all(self) -> None:
        """§10: "naming the failed control" — each, where several failed, in the gate's order."""
        keys = (XOR_ABLATION_CONTROL_ID, GENUINENESS_VALIDATION_CONTROL_ID)
        reported = assemble_reported_outcome(_pattern(12), _record(demoted={12: keys}))
        assert reported.standing is LockInStanding.EXPLORATORY
        assert reported.demoted_by == keys
        assert reported.failed_controls == tuple(sorted(keys))


class TestReportedOutcomeInvariants:
    """The result's fields agree with its standing; a hand-typed disagreement is refused."""

    _BASE = assemble_base_outcome(_inputs())

    def test_exploratory_needs_the_controls_it_names(self) -> None:
        with pytest.raises(ValueError):
            ReportedOutcome(base=self._BASE, standing=LockInStanding.EXPLORATORY)

    def test_confirmatory_names_no_control(self) -> None:
        with pytest.raises(ValueError):
            ReportedOutcome(
                base=self._BASE,
                standing=LockInStanding.CONFIRMATORY,
                demoted_by=(XOR_ABLATION_CONTROL_ID,),
            )

    def test_undetermined_says_why(self) -> None:
        with pytest.raises(ValueError):
            ReportedOutcome(base=self._BASE, standing=LockInStanding.UNDETERMINED)

    def test_a_named_outcome_cannot_be_read_as_none(self) -> None:
        with pytest.raises(ValueError):
            ReportedOutcome(base=self._BASE, standing=LockInStanding.NO_NAMED_OUTCOME)

    def test_a_standing_must_be_a_standing(self) -> None:
        with pytest.raises(TypeError):
            ReportedOutcome(base=self._BASE, standing="confirmatory")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# A §7.5 result states its demotions, and they never change where it routes
# ---------------------------------------------------------------------------

#: Test A in the null zone, Phase 5 clean, Phase 4 enriched: Outcomes 8 and 13 both satisfied,
#: incomparable conjunct sets, so §7.5 (§7.4 preamble; amendment 2026-11-13, second entry).
_EIGHT_AND_THIRTEEN = _CLEAN_NULL | {
    "phase5": Phase5Resolution.RELATIONAL,
    "phase4_enrichment": True,
}


class TestSection75Demotions:
    """§7.5, as amended 2026-11-28 (seventh entry): "A result reported under §7.5 states every
    control §10 records as failed. Where its pattern satisfies more than one named outcome
    (Outcomes 8 and 13 together, §7.4 preamble), each one's reading is stated with its own
    standing ... A demotion never changes where a result routes". Oracle: that text and §10's
    table, through the real gate with one verdict deleted (8: §6.8(v); 13: §6.8.5)."""

    def _readings(self, reported: ReportedOutcome) -> dict[int, Section75Reading]:
        return {int(r.outcome): r for r in reported.section_7_5_readings}

    def test_on_the_all_pass_gate_both_are_stated_and_neither_is_demoted(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        reported = assemble_reported_outcome(
            _inputs(**_EIGHT_AND_THIRTEEN), _gate(verdict_dir, config_path)
        )
        assert reported.standing is LockInStanding.NO_NAMED_OUTCOME
        readings = self._readings(reported)
        assert list(readings) == [8, 13]
        for reading in readings.values():
            assert reading.satisfied is True
            assert reading.demoted is False and reading.unreachable_reasons == ()

    @pytest.mark.parametrize(
        ("deleted", "demoted", "standing"),
        [("outcome8_set.json", 8, 13), ("phase4_enrichment_control.json", 13, 8)],
    )
    def test_one_demoted_leaves_the_routing_and_the_other_where_they_were(
        self, verdict_dir: Path, config_path: Path, deleted: str, demoted: int, standing: int
    ) -> None:
        """With one demoted the pattern still satisfies both and is still §7.5: the other is not
        thereby the one named outcome, and the base result is the clean gate's, unchanged."""
        inputs = _inputs(**_EIGHT_AND_THIRTEEN)
        clean = assemble_reported_outcome(inputs, _gate(verdict_dir, config_path))
        (verdict_dir / deleted).unlink()
        gate = _gate(verdict_dir, config_path)
        assert gate.lock_in_permitted
        reported = assemble_reported_outcome(inputs, gate)
        assert reported.standing is LockInStanding.NO_NAMED_OUTCOME
        assert reported.outcome is None
        assert reported.base == clean.base
        readings = self._readings(reported)
        assert readings[demoted].demoted_by == tuple(gate.demoted_by[demoted])
        assert readings[demoted].unreachable_reasons == tuple(gate.unreachable_outcomes[demoted])
        assert readings[standing].demoted is False
        assert set(reported.failed_controls) >= set(gate.demoted_by[demoted])

    def test_a_base_pattern_is_stated_with_its_standing_and_not_as_satisfied(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§7.7's base pattern of a rejection the gate has no verdict on (Outcome 1 here), with
        §6.8.4's verdict deleted (§10: demotes 1, 4, 6, 12)."""
        inputs = _inputs(genuineness_gate=GenuinenessGate.NOT_APPLICABLE)
        (verdict_dir / "xor_ablation.json").unlink()
        reported = assemble_reported_outcome(inputs, _gate(verdict_dir, config_path))
        assert reported.standing is LockInStanding.NO_NAMED_OUTCOME
        (reading,) = reported.section_7_5_readings
        assert reading.outcome is BaseOutcome.STRONG_CONFIRMATION
        assert reading.satisfied is False
        assert reading.demoted_by == (XOR_ABLATION_CONTROL_ID,)

    def test_a_result_naming_an_outcome_carries_no_readings(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        for outcome in (1, 8, 13):
            reported = assemble_reported_outcome(_pattern(outcome), _gate(verdict_dir, config_path))
            assert reported.section_7_5_readings == (), outcome

    def test_a_named_standing_refuses_readings(self) -> None:
        reading = Section75Reading(outcome=BaseOutcome(8), satisfied=True)
        with pytest.raises(ValueError):
            ReportedOutcome(
                base=assemble_base_outcome(_inputs()),
                standing=LockInStanding.CONFIRMATORY,
                section_7_5_readings=(reading,),
            )

    def test_a_demotion_states_its_reason(self) -> None:
        with pytest.raises(ValueError):
            Section75Reading(
                outcome=BaseOutcome(8), satisfied=True, demoted_by=(OUTCOME8_SET_CONTROL_ID,)
            )
        Section75Reading(
            outcome=BaseOutcome(8),
            satisfied=True,
            demoted_by=(OUTCOME8_SET_CONTROL_ID,),
            unreachable_reasons=("failed",),
        )
