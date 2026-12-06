"""§7.4/§7.7 — assembling a named base outcome from the verdicts the protocol names.

What this is
------------
:func:`assemble_base_outcome` is the layer above :mod:`gcpsig.supervised.combination`. The
combination rule turns per-test zones into Study 1's Phase-3 verdict (§7.2); this turns that
verdict, **the §7.6 level locus**, the Phase-4 readings, the Phase-5 resolution and the §6.8.6
genuineness gate into the named outcome §7.4 commits to. It is the caller the §7.6 rule was
missing: until this module, `classify_level_locus` was computed by nothing on the confirmatory
path, which is how a directional region unreachable at the GCP's scale sat in the protocol for
seven weeks (``docs/amendments.md`` 2026-09-18).

The sources, per §7.7: the §7.2 {A, B, C, D} combination yields Outcomes 2, 3 and 11 and the
Phase-3-rejection outcomes {1, 4, 6, 8, 12}; Phase 4 supplies Outcome 5 and the enrichment
conjunct of Outcome 1; Phase 5 resolves the 1 / 6 / 8 split; the §6.8.6 gate runs **first** and
yields Outcome 7 when it triggers. Outcome 1 is the *conjunction* of a network rejection, Phase-4
enrichment and the Phase-5 relational resolution — the intersection, not a triple listing.

What it deliberately does not do
--------------------------------
- **The §6.9 battery overlay (Outcomes 7 via rule 3, 9 and 10) is not applied here.** §7.7 makes
  it a modifier on rejection leaves, keyed on the §6.9.1–§6.9.4 verdicts, and those runners are
  mostly unbuilt (registry: ``s1-battery-*``, absent). :attr:`BaseOutcomeResult.battery_overlay_applies`
  says whether the overlay is owed on this result; applying it is a separate layer.
- **It invents nothing where the protocol is in tension with itself.** Five input patterns are
  returned as :attr:`BaseOutcomeResult.undetermined` with the clauses that disagree quoted. They
  are protocol findings for the owner, not implementation choices; see the ``UNDETERMINED_*``
  constants below. A pattern the protocol itself sends to §7.5 is not one of them: it is
  returned in :attr:`BaseOutcomeResult.section_7_5`, with what the report must state and the
  §7.5 label it is reported under (:attr:`BaseOutcomeResult.section_7_5_label`).

  *Outcome 4, found unreachable and given its cell (2026-09-18).* As first transcribed, Outcome 4
  had no cell: written as the locus alone and subordinated to Outcome 1, its territory went to
  Outcome 1 (enrichment present, Phase 5 relational) and Outcome 6 (Phase 5 null), and the cell
  the proposal's §8 tree gives it — enrichment failing, Phase 5 relational — was also claimed by
  §7.4's Outcome 3. ``docs/amendments.md`` 2026-09-18 (third entry) wrote Outcome 4 as that
  "partial" leaf, so its conjuncts contain Outcome 3's and the preamble's precedence gives it the
  cell: 64 of the 7,200 enumerated input cells, the mirror of Outcome 1's 64.

  *Correction, 2026-09-18.* As first written, the enrichment question was read only where the
  code happened to reach it: a Phase-5-null correlation rejection went to Outcome 6 before
  enrichment was looked at, taking §7.7's side of the question for 64 input cells without saying
  so. Enrichment is now read before the locus and before Phase 5 (d17049f).

  *Outcome 3's Phase-4 arm, decided (2026-09-26).* A fifth refused pattern was every other
  rejection that failed Phase-4 enrichment — 512 cells, where §7.4's Outcome 3 ("… or fails Phase
  4 enrichment") and §7.7's assembly disagreed. ``docs/amendments.md`` 2026-09-26 (fourth entry)
  removed the arm: such a rejection is routed by its locus and Phase 5 like any other, and
  :attr:`BaseOutcomeResult.phase4_corroborated` carries the absence of corroboration to the
  report. Phase 4 cannot see a directional shift, so the other reading would have left Outcome 12
  unreachable.

  *A rejection the gate has no verdict on, decided (2026-10-30).* §6.8.6's third verdict routed
  exactly as a survival, so Outcome 6 came back reading "gate survived" for a gate that had not
  run its rule, on 320 of the 7,200 cells: half of each of Outcomes 1, 4, 6 and 12, so Outcome 1's
  and Outcome 4's 64 above are 32 each now. ``docs/amendments.md`` 2026-10-30 (eighth entry) sends
  them to §7.5 and gives Outcome 1 the gate conjunct the other three carried, with every other
  rejection whose locus was read and localised (ninth entry; 2026-11-05, second entry), 384 cells
  in all.
  :attr:`BaseOutcomeResult.base_pattern` names the pattern for the report, where it has one.

  *Outcomes 2 and 11 read the three zones, decided (2026-11-06).* Both were read off the §7.2
  verdict alone. Class Z takes an indeterminate B or C with a clean-null one and class P makes a
  clean rejection Inconclusive beside a non-rejecting Test A, so a true null with an indeterminate
  Test C read Outcome 2, "all tests clean null", on about 28 % of its replicates, and a clean
  Test C read Outcome 11, which has no clean rejection. ``docs/amendments.md`` 2026-11-06 keeps
  Outcome 2 as written and makes Outcome 11 the residual short of a clean rejection and of Phase-4
  enrichment; a clean B or C with no combination satisfied, and enrichment beside a marginal
  Test A, go to §7.5. A true null now reads Outcome 11 about 45 % of the time rather than 24 %
  (``docs/phase6_diagnostics.md`` 2026-11-06), and about 37 % since amendment 2026-11-09 read
  Test C's tension cell on one side. The two zones make the enumerated space 180,000
  cells; the counts above are of the 7,200 before them.

  *Phase 5's verdict is its zone, decided (2026-11-10).* :class:`Phase5Resolution` had no producer:
  nothing said which §7.1 zones of the joint-RBF test "rejects", "confirms", "relational" and
  "null" name. ``docs/amendments.md`` 2026-11-10 (sixth entry) reads the first three as the
  clean-rejection zone and "null" as the clean-null zone; any other zone gives no Phase-5 verdict.
  :func:`read_phase5` zones the test on its p and §6.7's floor and :func:`phase5_resolution` is the
  map. A Phase 5 with no verdict routes as one that was not run, which §7.4 already wrote, so no
  cell moved; :class:`Phase5Reading` keeps the two apart for the report.

  *A clean Phase 5 beside a weak Test A is a mixed pattern, decided (2026-11-12).* With Test A
  marginal, indeterminate or in the tension cell and no §7.2 rejection, a relational Phase 5 read
  Outcome 11, "no primary test in the clean-rejection zone", though a clean rejection stood.
  ``docs/amendments.md`` 2026-11-12 reads Outcome 11's "primary test" as Phase 5's joint test too,
  so the cell goes to §7.5 unless Outcome 5 or 13 takes it, as a clean Test B or C does. A Phase 5
  short of a clean rejection still does not keep a result from Outcome 2.
- **It does not re-derive its inputs.** Zones come from §7.1 (``combination.zone_of``), the
  verdict from §7.2, the locus from §7.6 (``level_locus.classify_level_locus``), and the Phase-4,
  §6.8.6 and §11 readings from their own runners. Phase 5's zone is read here from its own
  runner's p and statistic (:func:`read_phase5_result`); the floor and the interval reading are
  the caller's, from §9 and the §6.9.5 bootstrap.

The lock-in join (2026-11-28)
-----------------------------
:func:`assemble_base_outcome` names the outcome the data meet and knows nothing of lock-in, so on
the Outcome-8 pattern it returned Outcome 8 while the lock-in gate reported 8 unreachable, with no
field that could say "exploratory" (``s1-lock-in-exploratory-join``). :func:`assemble_reported_outcome`
is the entry point that reads both. §10's first bullet: an outcome a failed control demotes "is
reported as exploratory, naming the failed control, not in a modified confirmatory form". So the
join changes the outcome's **standing** (:class:`LockInStanding`) and nothing else: the routing
and the basis are the assembly's, a demoted outcome is not re-routed to one the failed control
does not touch, and the controls it names are the gate's typed keys
(``LockInVerdict.demoted_by``).

It reads the gate structurally (:class:`LockInDemotions`), never by importing
``gcpsig.controls.runners.aggregator``: the aggregator imports ``gcpsig.controls.anchor``, and
this module is outside the calibration code §7.8-D3 quarantines the anchor to.

One cell it refuses rather than reads: an outcome the gate holds unreachable and names no control
for. §10 gives no reading for that, so it is :attr:`LockInStanding.UNDETERMINED`, with
:data:`UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION`. Until 2026-12-06 the gate held Outcomes 7, 9 and
10 so, as not yet implementable, and this assembly names 7 when the §6.8.6 gate triggers; since then
the gate states their standing through §10's map like any other's (7 demoted by §6.8.6's validation
rows, 9 and 10 by no row), so a triggered gate's 7 is confirmatory or exploratory, and the cell is
read only on a record whose not-yet-implementable table is not empty. An outcome §7.7's rules 1 to 3
attribute takes the gate's standing for its own number joined with its base outcome's demotions
(:func:`attributed_standing`; the owner's decision of 2026-12-06, fork B). A
result naming no outcome (§7.5, or a refusal above) is :attr:`LockInStanding.NO_NAMED_OUTCOME`:
§10's map is over named outcomes, and the result keeps its routing. A §7.5 result carries the
standing of each named outcome it bears on (:class:`Section75Reading`): Outcomes 8 and 13 when its
pattern satisfies both, and its base pattern (§7.5, amendment 2026-11-28, seventh entry).

References
----------
- ``docs/pre_registration.md`` §7.4 (the named outcomes and their precedence), §7.7 (assembly,
  the genuineness gate's ordering, and the battery overlay), §7.6 (the locus), §7.1–§7.2 (zones,
  combination).
- ``docs/amendments.md`` 2026-07-08 (§7.4 declared normative over the proposal's decision tree;
  §7.7's attribution rules declared normative), 2026-06-24 and 2026-08-16 (Outcomes 8 and 13),
  2026-09-18 third entry (Outcome 4 written as the tree's "partial" leaf), 2026-09-26 fourth entry
  (Outcome 3's Phase-4 arm removed), 2026-11-06 (Outcome 11 made the residual), 2026-11-10 sixth
  entry (which zones of Phase 5's joint test the outcomes' words name), 2026-11-12 (a clean
  Phase 5 beside a weak Test A goes to §7.5).
- ``docs/phase6_diagnostics.md`` 2026-11-06 (what the routing does to a true null).
- ``docs/pre_registration.md`` §10 (the first bullet and its table: which failing control demotes
  which outcomes, and how a demoted outcome is reported), as amended 2026-09-25 (fourth entry).
- ``docs/preregistration_design_notes.md`` 2026-12-06 (second entry, fork B: an attributed
  outcome's standing).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING, Final, Literal, Protocol

import numpy as np

from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import LevelLocus, classify_level_locus
from gcpsig.supervised.test_b import TestBResult

if TYPE_CHECKING:
    from gcpsig.network.phase5 import Phase5Result


class BaseOutcome(int, Enum):
    """The §7.4 outcomes this layer can assemble, by their protocol numbers."""

    STRONG_CONFIRMATION = 1
    FULL_NULL = 2
    FRAGILE_SIGNAL = 3
    LOCALISED_TO_CORRELATION = 4
    EVENT_INDEPENDENT_ANOMALY = 5
    AGGREGATE_WITHOUT_COORDINATION = 6
    #: Reached here only by the §6.8.6 genuineness gate triggering (§7.7, "genuineness first").
    #: Its other route — §7.7 attribution rule 3, a gate *survivor* concentrated in one device
    #: family — belongs to the battery overlay and is not assembled here.
    INSTRUMENTAL_CONFOUNDS = 7
    STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE = 8
    INSUFFICIENT_RESOLUTION = 11
    DIRECTIONAL_SHIFT_SURVIVING_XOR = 12
    LABEL_FREE_ENRICHMENT = 13


class Phase5Resolution(str, Enum):
    """What §7.4's outcomes read from Phase 5 (§6.7; Outcomes 1, 4, 6 and 8).

    Each value is a §7.1 zone of the joint-RBF test, by amendment 2026-11-10 (sixth entry), and
    :func:`phase5_resolution` is the map. Build one with :func:`read_phase5` and not by hand.
    """

    #: The joint-RBF test is in the clean-rejection zone: genuine inter-egg correlation. What
    #: Outcomes 1, 4 and 8 mean by "confirms", "relational" and "rejects".
    RELATIONAL = "relational"
    #: It is in the clean-null zone: an aggregate rise carried by individual-egg variance. What
    #: Outcome 6 means by "null".
    NULL = "null"
    #: Phase 5 gives no verdict, and the 1 / 4 / 6 / 8 split cannot be made: its joint test is in
    #: the marginal or indeterminate zone or the §7.1 tension cell, or it was not run. §7.4 routes
    #: the two alike; :class:`Phase5Reading` says which it was. Named ``NOT_RUN`` until amendment
    #: 2026-11-10 (sixth entry), when a Phase 5 that ran could first have no verdict.
    NO_VERDICT = "no_verdict"


class GenuinenessGate(str, Enum):
    """The §6.8.6 gate, which §7.7 runs before anything else."""

    #: Read only on a network-path rejection surviving Test D, §7.7's antecedent. The gate runs
    #: regardless, so this value can exist on a null, which it does not route to Outcome 7.
    TRIGGERED = "triggered"
    SURVIVED = "survived"
    #: No network-path rejection surviving Test D, so the gate does not apply; or the gate read
    #: ES_full below its floor, or nothing that could trigger (§6.8.6, amendment 2026-10-30,
    #: seventh entry).
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class OutcomeInputs:
    """Everything §7.4/§7.7 reads, each from the section that produces it."""

    #: §7.2's verdict on the main set. It is the final one: §7.3's replication rule, which could
    #: downgrade it or reopen it through a ``replication`` input here, was removed with the
    #: replication set (amendment 2026-11-15).
    verdict: Verdict
    #: §7.1 zone of Test A alone. Outcome 8 turns on it, not on the combined verdict (§7.7).
    test_a_zone: Zone
    #: §7.1 zone of Test B. Outcomes 2 and 11 and two §7.5 routes turn on it, and no rejection or
    #: fragile signal reads it. Required: a default here would be a reading of a test.
    test_b_zone: Zone
    #: §7.1 zone of Test C, as Test B's. An unrun Test C has no zone, and a caller reading one in
    #: for it says so itself: read as a clean null, it decides Outcome 2 against Outcome 11.
    test_c_zone: Zone
    #: §7.6, read only conditional on a Test-A rejection; ``None`` when it was not read.
    locus: LevelLocus | None
    #: §6.6: the Phase-4 ranking meets the enrichment criterion.
    phase4_enrichment: bool
    #: §6.6/§7.4 Outcome 5: Phase 4 found anomalous periods that do not enrich for events.
    phase4_event_independent_anomalies: bool
    #: §6.7, as §7.4 reads it: :attr:`Phase5Reading.resolution` of :func:`read_phase5`.
    phase5: Phase5Resolution
    #: §6.8.6.
    genuineness_gate: GenuinenessGate
    #: §11: the published Stouffer Z = 7.31 reproduced on the same cleaned data — a conjunct of
    #: Outcome 2 as §7.4 writes it.
    phase1_integrity_reproduced: bool

    def __post_init__(self) -> None:
        """Refuse an input that is not of its type.

        These arrive from verdict JSON, where the types are not checked: the Phase-4 run reports
        Outcome 5's input as ``None`` when it cannot read it, and ``None`` read as falsy turned an
        unread criterion into Outcome 2 (review, controls/runners chunk 6, S5). The enums are read
        with ``is``, so a string, ``None`` or ``genuineness.GateVerdict`` matched no branch and a
        gate that triggered read as Outcome 1 (the ``controls/`` round, chunk 3, lens 3, I1).

        Raises
        ------
        TypeError
            If an enum input is not that enum, ``locus`` not a :class:`LevelLocus` or ``None``, or
            ``phase4_enrichment``, ``phase4_event_independent_anomalies`` or
            ``phase1_integrity_reproduced`` not a ``bool``.
        """
        for name, kind in (
            ("verdict", Verdict),
            ("test_a_zone", Zone),
            ("test_b_zone", Zone),
            ("test_c_zone", Zone),
            ("phase5", Phase5Resolution),
            ("genuineness_gate", GenuinenessGate),
        ):
            value = getattr(self, name)
            if not isinstance(value, kind):
                raise TypeError(f"{name} must be a {kind.__name__}; got {value!r}")
        if self.locus is not None and not isinstance(self.locus, LevelLocus):
            raise TypeError(f"locus must be a LevelLocus or None; got {self.locus!r}")
        for name in (
            "phase4_enrichment",
            "phase4_event_independent_anomalies",
            "phase1_integrity_reproduced",
        ):
            value = getattr(self, name)
            if type(value) is not bool:
                raise TypeError(f"{name} must be a bool; got {value!r}")


#: §7.5's two labels for a joint pattern no named outcome takes.
Section75Label = Literal["mixed patterns", "unanticipated patterns"]


@dataclass(frozen=True)
class BaseOutcomeResult:
    """The assembled outcome, a §7.5 routing the protocol itself makes, or a refusal.

    Exactly one of ``outcome``, ``undetermined`` and ``section_7_5`` is set.
    """

    outcome: BaseOutcome | None
    #: Set when the protocol's clauses disagree about this pattern: which, quoted. A finding for
    #: the owner, not a routing.
    undetermined: str | None
    #: §7.7: the §6.9 battery overlay is owed on Outcomes 1, 4, 6, 8 and 12.
    battery_overlay_applies: bool
    #: The clause this reading rests on, for the write-up and for review.
    basis: str
    #: Set when no named outcome is satisfied and §7.4's preamble sends the pattern to §7.5 —
    #: settled by the protocol, unlike ``undetermined``. What the report must state with it.
    section_7_5: str | None = None
    #: For a Phase-3 rejection routed to an outcome or to §7.5: whether Phase 4 enriched, which the
    #: report states — a rejection the scan does not enrich is "not corroborated by Phase 4"
    #: (amendment 2026-09-26, fourth entry). ``None`` for every other result.
    phase4_corroborated: bool | None = None
    #: The §7.5 label the report uses, set exactly when :attr:`section_7_5` is: "mixed patterns"
    #: for a pattern falling between or mixing named outcomes, "unanticipated patterns" for one
    #: no named outcome anticipates. §7.5 makes the label part of the report, and the routing gave
    #: only its reason until the §7.5 reconciliation (2026-10-07).
    section_7_5_label: Section75Label | None = None
    #: The named outcome whose other conditions this pattern meets, set only with
    #: :data:`SECTION_7_5_GATE_NOT_APPLICABLE`: §7.7 reports such a result "with its base pattern
    #: and the gate's readings beside it". ``None`` where the pattern has none, with no Phase-5
    #: verdict.
    base_pattern: BaseOutcome | None = None
    #: Outcome 5's criterion, the Phase-4 score field's day-to-day structure above its band, as
    #: Phase 4 read it. Set on every routed result: Outcome 5 is read only short of a §7.2
    #: rejection, a fragile signal and Outcome 8, and its criterion is reported beside every other
    #: outcome (amendment 2026-11-13, second entry). ``None`` on a refusal.
    phase4_q_above_band: bool | None = None
    #: The named outcomes a §7.5 pattern satisfies together, their satisfied conjunct sets
    #: incomparable (§7.4 preamble), in §7.4's order: set only with
    #: :data:`SECTION_7_5_OUTCOMES_8_AND_13`, as ``(8, 13)``. The lock-in join states each one's
    #: standing beside the result (amendment 2026-11-28, seventh entry). Empty for every other
    #: result.
    satisfied_outcomes: tuple[BaseOutcome, ...] = ()


#: §7.2 verdicts that are network-path rejections for §7.7's purposes.
REJECTION_VERDICTS: Final[frozenset[Verdict]] = frozenset(
    {Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION}
)
#: §7.7: the base outcomes the §6.9 battery modifies.
BATTERY_OVERLAY_OUTCOMES: Final[frozenset[BaseOutcome]] = frozenset(
    {
        BaseOutcome.STRONG_CONFIRMATION,
        BaseOutcome.LOCALISED_TO_CORRELATION,
        BaseOutcome.AGGREGATE_WITHOUT_COORDINATION,
        BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE,
        BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR,
    }
)

#: A rejection whose locus §7.6 does not localise. §7.4's rejection outcomes are each defined by
#: a locus (4 and 1 by the correlation share, 12 by the directional reading) or by a Phase-5 null
#: (6, which also says "level-2 variance elevated"), so a rejection reading "neither dominant"
#: matches none of them as written. It is refused whether the gate survived or has no verdict: a
#: gate with no verdict localises nothing (amendment 2026-11-05, second entry).
UNDETERMINED_UNLOCALISED_REJECTION: Final[str] = (
    "§7.6 returns 'neither dominant — no single mechanism localised' while §7.2 gives a "
    "rejection. §7.4's rejection outcomes are each written around a locus: Outcome 1 and "
    "Outcome 4 around the level-2 correlation share, Outcome 12 around the directional "
    "reading, Outcome 6 around 'level-2 variance elevated' with a Phase-5 null. No clause "
    "assigns an outcome to a rejection the decomposition does not localise."
)
#: A correlation-localised rejection with no Phase-5 verdict, enriched or not. Outcomes 1, 4 and 6
#: each need one (amendment 2026-09-18, third entry) and nothing else is satisfied, so §7.4's
#: preamble routes it to §7.5. Settled, not a tension — until that amendment it was one.
SECTION_7_5_NO_PHASE5_VERDICT: Final[str] = (
    "§7.4 Outcomes 1, 4 and 6 each need a Phase-5 verdict (relational for 1 and 4, null for "
    "6; amendment 2026-09-18, third entry), and this correlation-localised rejection has none "
    "while satisfying no other named outcome. Per the §7.4 preamble it is reported under §7.5, "
    "with its Phase-3 localisation (the §7.6 correlation locus) and whether Phase 4 corroborated "
    "it stated."
)
#: A rejection §6.8.6's gate has no verdict on: Outcomes 1, 4, 6 and 12 need it to survive and
#: Outcome 7 needs it to trigger (amendment 2026-10-30, eighth entry).
SECTION_7_5_GATE_NOT_APPLICABLE: Final[str] = (
    "§6.8.6's genuineness gate has no verdict on this rejection: ES_full is below the §9.2 floor, "
    "or nothing could trigger. Outcomes 1, 4, 6 and 12 each need the gate to survive and Outcome 7 "
    "needs it to trigger, so per §7.7 no named outcome follows. It is reported under §7.5, with "
    "its base pattern where it has one, ES_full, the floor and the gate's readings stated."
)
#: A clean B or C beside a Test A that does not reject, unless Outcome 5, 8 or 13 takes it.
SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A: Final[str] = (
    "Test B or Test C rejects cleanly while Test A does not reject, so §7.2 reads it Inconclusive: "
    "Test A is required for any rejection verdict. §7.4 Outcome 11 has no clean rejection "
    "(amendment 2026-11-06) and no other named outcome is satisfied, so per the §7.4 preamble it "
    "is reported under §7.5, with each test's zone stated."
)
#: A clean Phase 5 beside a Test A that is not in the null zone and does not reject, unless Outcome
#: 5 or 13 takes it (amendment 2026-11-12). Outcome 8 needs Test A in the null zone.
SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A: Final[str] = (
    "Phase 5's joint test rejects cleanly while Test A is marginal, indeterminate or in the "
    "tension cell, with no §7.2 rejection. Outcome 8 needs Test A in the null zone, and Outcome 11's "
    "'no primary test in the clean-rejection zone' reads Phase 5 too (amendment 2026-11-12). No "
    "other named outcome is satisfied, so per the §7.4 preamble it is reported under §7.5, with "
    "each test's zone and Phase 5's p and MMD² stated."
)
#: Outcome 8 and Outcome 13 both satisfied: Test A in the null zone, Phase 5 clean and Phase 4
#: enriched. Neither conjunct set contains the other (amendment 2026-11-13, second entry).
SECTION_7_5_OUTCOMES_8_AND_13: Final[str] = (
    "Test A is in the null zone, Phase 5's joint test rejects cleanly and Phase 4 meets the §6.6 "
    "enrichment criterion, so Outcome 8 and Outcome 13 are both satisfied and neither satisfied "
    "conjunct set contains the other. Per the §7.4 preamble it is reported under §7.5, with both "
    "readings stated (amendment 2026-11-13, second entry)."
)
#: Enrichment beside a marginal Test A. Outcome 13 takes only the null or indeterminate zone.
SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A: Final[str] = (
    "The Phase-4 ranking meets the §6.6 enrichment criterion with Test A in the marginal zone and "
    "no §7.2 rejection. §7.4 Outcome 13 needs the null or indeterminate zone, and Outcome 11 does "
    "not take an enriched scan (amendment 2026-11-06), so per the §7.4 preamble it is reported "
    "under §7.5, with each test's zone and the enrichment stated."
)
#: A non-rejecting verdict that §7.2's table does not give for these zones.
UNDETERMINED_VERDICT_AGAINST_ZONES: Final[str] = (
    "The §7.2 table does not give this suggestive-null or inconclusive verdict for these three "
    "zones. Outcomes 2 and 11 read the zones and §7.2 reads the verdict; the inputs are mutually "
    "inconsistent and no clause says which to believe."
)
#: A null-zone Test A with Phase 5 relational but a combined verdict that is not a null.
UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH: Final[str] = (
    "§7.4 Outcome 8 requires the network-path test to be 'in the null zone (§7.1)', which "
    "Test A is here, but the §7.2 combined verdict is a rejection or fragile — a combination "
    "Test A's own zone cannot produce. The inputs are mutually inconsistent; no clause says "
    "which to believe."
)


def phase5_resolution(zone: Zone | None) -> Phase5Resolution:
    """Return what §7.4 reads from Phase 5's §7.1 zone (amendment 2026-11-10, sixth entry).

    Clean rejection is relational, clean null is null, and every other zone is no verdict: the
    marginal and indeterminate zones and the §7.1 tension cell. ``None``, a Phase 5 that was not
    run, is no verdict too.

    Raises
    ------
    TypeError
        If ``zone`` is neither a :class:`~gcpsig.supervised.combination.Zone` nor ``None``.
    """
    if zone is None:
        return Phase5Resolution.NO_VERDICT
    if not isinstance(zone, Zone):
        raise TypeError(f"zone must be a Zone or None; got {zone!r}")
    if zone is Zone.CLEAN_REJECTION:
        return Phase5Resolution.RELATIONAL
    if zone is Zone.CLEAN_NULL:
        return Phase5Resolution.NULL
    return Phase5Resolution.NO_VERDICT


def _finite_number(name: str, value: object) -> float:
    """Return ``value`` as a float, refusing a non-number, a NaN and an infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError(f"{name} must be a number; got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite; got {value!r}")
    return number


@dataclass(frozen=True)
class Phase5Reading:
    """Phase 5's joint-RBF test as §7.4 reads it, with what the report states beside it.

    §7.4's preamble has Phase 5's zone, p and joint-RBF MMD² reported whichever zone it is. The
    fields are those three, the floor the MMD² was read against, and the resolution the outcomes
    route on. A Phase 5 that was not run has ``zone``, ``p_value`` and ``joint_mmd2`` all ``None``,
    which is how a report tells it from one that ran and gave no verdict.
    """

    #: §7.1 zone of the joint-RBF test; ``None`` when Phase 5 was not run.
    zone: Zone | None
    #: Its permutation p; ``None`` when Phase 5 was not run.
    p_value: float | None
    #: The joint-RBF MMD² on the coordinate-standardised M_b triples; ``None`` when not run.
    joint_mmd2: float | None
    #: §6.7's effect-size floor, or ``None`` where it does not exist: Phase 5 then has no
    #: clean-rejection zone (§6.8, "Replicate counts") and cannot be relational.
    effect_floor: float | None
    #: What the outcomes read: :func:`phase5_resolution` of ``zone``.
    resolution: Phase5Resolution

    def __post_init__(self) -> None:
        """Refuse a reading whose fields disagree with one another.

        Raises
        ------
        TypeError
            If ``resolution`` is not a :class:`Phase5Resolution`, or ``zone`` not a ``Zone`` or
            ``None``.
        ValueError
            If ``resolution`` is not the one ``zone`` maps to, if ``p_value`` and ``joint_mmd2``
            are not both set exactly when ``zone`` is, or if ``zone`` is not the §7.1 zone of
            ``p_value`` and ``joint_mmd2`` against ``effect_floor``: a clean rejection with no
            floor, or with a statistic at or under it, is refused here.
        """
        if not isinstance(self.resolution, Phase5Resolution):
            raise TypeError(f"resolution must be a Phase5Resolution; got {self.resolution!r}")
        if self.resolution is not phase5_resolution(self.zone):
            raise ValueError(
                f"a Phase 5 in zone {self.zone!r} reads {phase5_resolution(self.zone).value}, not "
                f"{self.resolution.value} (§7.4 preamble, amendment 2026-11-10, sixth entry)"
            )
        if self.zone is None or self.p_value is None or self.joint_mmd2 is None:
            if not (self.zone is None and self.p_value is None and self.joint_mmd2 is None):
                raise ValueError(
                    "zone, p_value and joint_mmd2 are all set for a Phase 5 that ran and all "
                    f"None for one that did not; got {self.zone!r}, {self.p_value!r}, "
                    f"{self.joint_mmd2!r}"
                )
            return
        # The zone is re-read from the numbers, so a reading typed by hand cannot carry a zone its
        # p and statistic do not give. The interval flag is not stored: at p >= 0.20 it is the one
        # thing that separates the clean null from the tension cell, so it is read off the zone.
        expected = zone_of(
            self.p_value,
            effect_exceeds_threshold=(
                self.effect_floor is not None and self.joint_mmd2 > self.effect_floor
            ),
            effect_ci_excludes_null=self.zone is Zone.POWER_ESTIMATION_TENSION,
        )
        if expected is not self.zone:
            raise ValueError(
                f"p = {self.p_value!r} and MMD² = {self.joint_mmd2!r} against the floor "
                f"{self.effect_floor!r} are the {expected.value} zone, not {self.zone.value}"
            )

    @property
    def was_run(self) -> bool:
        """Whether Phase 5 ran. ``False`` only for :data:`PHASE5_NOT_RUN`'s pattern."""
        return self.zone is not None


#: The reading of a Phase 5 that was not run: no zone, no verdict.
PHASE5_NOT_RUN: Final[Phase5Reading] = Phase5Reading(
    zone=None,
    p_value=None,
    joint_mmd2=None,
    effect_floor=None,
    resolution=Phase5Resolution.NO_VERDICT,
)


def read_phase5(
    p_value: float,
    joint_mmd2: float,
    *,
    effect_floor: float | None,
    effect_ci_excludes_null: bool | np.bool_,
) -> Phase5Reading:
    """Zone Phase 5's joint-RBF test and return what §7.4 reads from it.

    Implements §7.4's preamble as amended 2026-11-10 (sixth entry): Phase 5's verdict is the §7.1
    zone of its joint-RBF test, read on its permutation p and its effect-size floor. A clean
    rejection is relational (Outcomes 1, 4 and 8), a clean null is null (Outcome 6), and any other
    zone is no verdict.

    Parameters
    ----------
    p_value
        The joint-RBF test's permutation p (§6.7).
    joint_mmd2
        Its statistic, the RBF MMD² on the coordinate-standardised M_b triples. The unbiased
        estimator can be negative.
    effect_floor
        §6.7's effect-size floor, the one floor every outcome reads. ``None`` says it does not
        exist (§6.8, "Replicate counts"): Phase 5 then has no clean-rejection zone, and
        ``p < 0.005`` is the marginal zone whatever the statistic. Required, with no default: a
        missing floor is a statement the caller makes. The value is §9's and is read from the
        lock record, never typed here.
    effect_ci_excludes_null
        Whether the event-bootstrap 95% interval of the MMD² (the §6.9.5 convention) excludes 0.
        Read only at ``p ≥ 0.20``, where it separates the clean null from the tension cell.

    Returns
    -------
    Phase5Reading
        The zone, the two numbers, the floor and the resolution.

    Raises
    ------
    TypeError
        If ``p_value``, ``joint_mmd2`` or ``effect_floor`` is not a number (or ``None`` for the
        floor), or the flag is not a ``bool``.
    ValueError
        If ``p_value`` is not a probability, ``joint_mmd2`` is not finite, or ``effect_floor`` is
        not finite and positive.

    Notes
    -----
    The statistic exceeds the floor when it is strictly greater, §7.1's "exceeds".

    The complete-null rate of 1.6% (``docs/phase6_diagnostics.md`` 2026-10-10) was measured under
    this reading through its own script, which predates this function.

    References
    ----------
    - ``docs/pre_registration.md`` §7.4 (preamble), §7.1, §6.7 (the floor), §6.8 ("Replicate
      counts").
    - ``docs/amendments.md`` 2026-11-10 (sixth entry).
    """
    statistic = _finite_number("joint_mmd2", joint_mmd2)
    floor: float | None = None
    if effect_floor is not None:
        floor = _finite_number("effect_floor", effect_floor)
        if floor <= 0.0:
            raise ValueError(f"effect_floor must be positive; got {effect_floor!r}")
    zone = zone_of(
        p_value,
        effect_exceeds_threshold=floor is not None and statistic > floor,
        effect_ci_excludes_null=effect_ci_excludes_null,
    )
    return Phase5Reading(
        zone=zone,
        p_value=float(p_value),
        joint_mmd2=statistic,
        effect_floor=floor,
        resolution=phase5_resolution(zone),
    )


def read_phase5_result(
    result: Phase5Result,
    *,
    effect_floor: float | None,
    effect_ci_excludes_null: bool | np.bool_,
) -> Phase5Reading:
    """Read a :func:`gcpsig.network.phase5.run_phase5` result as §7.4 does.

    The test zoned is the **joint RBF headline** on the M_b triple (§6.7), not its linear
    companion and not a per-summary test.

    Parameters
    ----------
    result
        Phase 5's result on the set being read.
    effect_floor, effect_ci_excludes_null
        As for :func:`read_phase5`.

    Returns
    -------
    Phase5Reading
    """
    return read_phase5(
        result.joint_headline.p_value,
        result.joint_headline.observed,
        effect_floor=effect_floor,
        effect_ci_excludes_null=effect_ci_excludes_null,
    )


def locus_for(test_b: TestBResult | None, *, test_a_rejected: bool) -> LevelLocus | None:
    """Return the §7.6 locus of a Test-B result, or ``None`` when §7.6 is not read.

    §7.6 is headed "conditional on rejection", so the locus exists only where Test A rejects.
    This is the one place :func:`gcpsig.supervised.level_locus.classify_level_locus` is called for
    the outcome layer, so the assembly reads the rule rather than a transcription of its thresholds.
    Its caller is the real Phase-3 run, :func:`gcpsig.supervised.phase3.run.phase3_verdict`
    (through ``phase3.driver.run_phase3``, ``scripts/study1_phase3_run.py``), whose record carries
    the locus; :func:`assemble_base_outcome` takes the locus from its own caller, the main-set
    outcome composer (:mod:`gcpsig.supervised.main_set_outcome`), which reads it from that record
    and re-reads it from the record's quantities (``s1-level-locus-rule``). Until 2026-11-14 it had
    no caller (the ``supervised/`` round's chunk 2, lens 1, K3).

    Parameters
    ----------
    test_b
        The Test-B decomposition §7.6 reads: L = 5, T = 900 s, τ_s = 3 and c = 0.5 whatever c
        §9.1 locks for Test A (amendment 2026-10-01, second entry), or ``None`` if not run. It
        said "the locked c"; :func:`classify_level_locus` refuses any other c or τ_s.
    test_a_rejected
        Whether Test A rejected — §7.1's clean-rejection or marginal zone as §7.2 combines them.

    Returns
    -------
    LevelLocus or None
        ``None`` when Test A did not reject or no Test-B result is available.
    """
    if not test_a_rejected or test_b is None:
        return None
    return classify_level_locus(test_b)


def _rejection_outcome(inputs: OutcomeInputs) -> BaseOutcomeResult:
    """Assemble the §7.4 rejection outcomes {1, 4, 6, 12} (§7.7's sources)."""
    if inputs.locus is None:
        return BaseOutcomeResult(
            outcome=None,
            undetermined=(
                "§7.6 is read conditional on a Test-A rejection and the caller supplied no "
                "locus for one. Nothing in §7.4 assigns a rejection outcome without it."
            ),
            battery_overlay_applies=False,
            basis="§7.6 (conditional on rejection)",
        )
    # Outcome 4, written as the §8 tree's "partial" leaf by amendment 2026-09-18 (third entry): the
    # correlation locus, Phase 5 relational, no Phase-4 enrichment.
    if (
        inputs.locus is LevelLocus.CORRELATION
        and inputs.phase5 is Phase5Resolution.RELATIONAL
        and not inputs.phase4_enrichment
    ):
        return BaseOutcomeResult(
            outcome=BaseOutcome.LOCALISED_TO_CORRELATION,
            undetermined=None,
            battery_overlay_applies=True,
            basis="§7.4 Outcome 4 (amendment 2026-09-18, third entry) — a rejection surviving "
            "Test D and the gate, in the §7.6 correlation locus, Phase 5 relational, not "
            "corroborated by Phase 4",
            phase4_corroborated=False,
        )
    # Every other rejection is routed by its locus and Phase 5 whether or not Phase 4 enriched:
    # failing enrichment is an absence of corroboration, reported, not fragility (amendment
    # 2026-09-26, fourth entry). Until then §7.4's Outcome 3 arm and §7.7 disagreed here and these
    # 512 cells were refused.
    corroborated = inputs.phase4_enrichment
    if inputs.locus is LevelLocus.NEITHER:
        return BaseOutcomeResult(
            outcome=None,
            undetermined=UNDETERMINED_UNLOCALISED_REJECTION,
            battery_overlay_applies=False,
            basis="§7.6 'neither dominant'; §7.4 rejection outcomes",
            phase4_corroborated=corroborated,
        )
    if inputs.locus is LevelLocus.DIRECTIONAL:
        return BaseOutcomeResult(
            outcome=BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR,
            undetermined=None,
            battery_overlay_applies=True,
            basis="§7.4 Outcome 12 — rejection surviving Phase 6 and Test D with the §7.6 "
            "directional reading (sign-breaking share ≥ 0.5, amendment 2026-09-18)",
            phase4_corroborated=corroborated,
        )
    # Correlation locus: §7.7 hands the 1 / 4 / 6 split to Phase 5; the unenriched relational cell
    # (Outcome 4) is taken above.
    if inputs.phase5 is Phase5Resolution.NO_VERDICT:
        return BaseOutcomeResult(
            outcome=None,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 preamble — no named outcome satisfied (Outcomes 1, 4 and 6 need Phase 5)",
            section_7_5=SECTION_7_5_NO_PHASE5_VERDICT,
            # Between Outcomes 1, 4 and 6: it meets their Phase-3 conjuncts and lacks only the
            # Phase-5 verdict that tells them apart.
            section_7_5_label="mixed patterns",
            phase4_corroborated=corroborated,
        )
    if inputs.phase5 is Phase5Resolution.NULL:
        return BaseOutcomeResult(
            outcome=BaseOutcome.AGGREGATE_WITHOUT_COORDINATION,
            undetermined=None,
            battery_overlay_applies=True,
            basis="§7.4 Outcome 6 — level-2 variance elevated, gate survived, Phase-5 pairwise "
            "tests null",
            phase4_corroborated=corroborated,
        )
    return BaseOutcomeResult(
        outcome=BaseOutcome.STRONG_CONFIRMATION,
        undetermined=None,
        battery_overlay_applies=True,
        basis="§7.4 Outcome 1 — the conjunction of a §7.2 rejection, the §7.6 correlation "
        "locus, Phase-4 enrichment and the Phase-5 relational resolution (§7.7)",
        phase4_corroborated=True,
    )


def _non_rejection_outcome(inputs: OutcomeInputs) -> BaseOutcomeResult:
    """Assemble what is available without a network-path rejection: 2, 5, 8, 11, 13 or §7.5.

    Outcomes 2 and 11 read the three zones (amendment 2026-11-06), so a verdict the §7.2 table does
    not give for them is refused before anything is routed. Test D gates only a rejection, so
    ``window_robust`` cannot change the comparison with a verdict that is not one.
    """
    a, b, c = inputs.test_a_zone, inputs.test_b_zone, inputs.test_c_zone
    if combined_verdict(a, b, c, window_robust=True) is not inputs.verdict:
        return BaseOutcomeResult(
            outcome=None,
            undetermined=UNDETERMINED_VERDICT_AGAINST_ZONES,
            battery_overlay_applies=False,
            basis="§7.2; §7.4 Outcomes 2 and 11",
        )
    if a is Zone.CLEAN_NULL and inputs.phase5 is Phase5Resolution.RELATIONAL:
        if inputs.phase4_enrichment:
            return BaseOutcomeResult(
                outcome=None,
                undetermined=None,
                battery_overlay_applies=False,
                basis="§7.4 preamble — Outcomes 8 and 13 both satisfied, incomparable conjunct "
                "sets (amendment 2026-11-13, second entry)",
                section_7_5=SECTION_7_5_OUTCOMES_8_AND_13,
                section_7_5_label="mixed patterns",
                satisfied_outcomes=(
                    BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE,
                    BaseOutcome.LABEL_FREE_ENRICHMENT,
                ),
            )
        return BaseOutcomeResult(
            outcome=BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE,
            undetermined=None,
            battery_overlay_applies=True,
            basis="§7.4 Outcome 8 — Test A in the null zone while Phase 5 rejects on M_b "
            "(§7.7: the 1 / 8 split is fixed by the Test-A verdict)",
        )
    if inputs.phase4_enrichment:
        # The check above leaves Test A clean-null, marginal, indeterminate or the §7.1 gap cell,
        # which §7.2 treats as indeterminate. Only the marginal zone falls outside Outcome 13.
        if a is Zone.MARGINAL:
            return BaseOutcomeResult(
                outcome=None,
                undetermined=None,
                battery_overlay_applies=False,
                basis="§7.4 preamble — no named outcome satisfied (Outcome 13 needs the null or "
                "indeterminate zone; Outcome 11 does not take an enriched scan)",
                section_7_5=SECTION_7_5_ENRICHMENT_WITH_MARGINAL_TEST_A,
                # Between Outcomes 11 and 13: it meets each but for the one conjunct.
                section_7_5_label="mixed patterns",
            )
        return BaseOutcomeResult(
            outcome=BaseOutcome.LABEL_FREE_ENRICHMENT,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 Outcome 13 — the Phase-4 ranking meets the §6.6 enrichment criterion "
            "while the network-path test is in the null or indeterminate zone",
        )
    if inputs.phase4_event_independent_anomalies:
        return BaseOutcomeResult(
            outcome=BaseOutcome.EVENT_INDEPENDENT_ANOMALY,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 Outcome 5 — Phase 4 identifies anomalous periods that do not enrich "
            "for events",
        )
    if a is Zone.CLEAN_NULL and b is Zone.CLEAN_NULL and c is Zone.CLEAN_NULL:
        if not inputs.phase1_integrity_reproduced:
            return BaseOutcomeResult(
                outcome=None,
                undetermined=(
                    "§7.4 Outcome 2 is written as 'all tests clean null; original Stouffer "
                    "Z = 7.31 nonetheless reproduced on the same cleaned data'. The §11 "
                    "reproduction is reported as not achieved, so the conjunct fails and no "
                    "clause names the outcome for a clean null on an archive that did not "
                    "reproduce."
                ),
                battery_overlay_applies=False,
                basis="§7.4 Outcome 2; §11",
            )
        return BaseOutcomeResult(
            outcome=BaseOutcome.FULL_NULL,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 Outcome 2 — all tests clean null with the §11 reproduction achieved "
            "(scope: §6.8.7 and §7.8-A4 — a null is evidence against window-concentrated "
            "effects only)",
        )
    if Zone.CLEAN_REJECTION in (b, c):
        return BaseOutcomeResult(
            outcome=None,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 preamble — no named outcome satisfied (§7.2 needs Test A for a rejection; "
            "Outcome 11 has no clean rejection)",
            section_7_5=SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A,
            # Between a rejection and Outcome 11: a test rejects and the combination does not.
            section_7_5_label="mixed patterns",
        )
    if inputs.phase5 is Phase5Resolution.RELATIONAL:
        # Test A is not in the null zone here (Outcome 8 took that above) and does not reject.
        return BaseOutcomeResult(
            outcome=None,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 preamble — no named outcome satisfied (Outcome 8 needs Test A in the null "
            "zone; Outcome 11 has no clean rejection, Phase 5's included, amendment 2026-11-12)",
            section_7_5=SECTION_7_5_CLEAN_PHASE5_WITHOUT_TEST_A,
            # Between Outcome 8 and Outcome 11, as a clean B or C sits between a rejection and 11.
            section_7_5_label="mixed patterns",
        )
    return BaseOutcomeResult(
        outcome=BaseOutcome.INSUFFICIENT_RESOLUTION,
        undetermined=None,
        battery_overlay_applies=False,
        basis="§7.4 Outcome 11 (amendment 2026-11-06) — no primary test in the clean-rejection "
        "zone, not all of them clean null, no Phase-4 enrichment, no other named outcome satisfied",
    )


def _assemble(inputs: OutcomeInputs) -> BaseOutcomeResult:
    """Return the §7.4 base outcome for ``inputs``, or an explicit refusal.

    Order of reading, per §7.7: the §7.2 verdict names a rejection surviving Test D, the §6.8.6
    genuineness gate is read on it first, then §7.6 localises it and Phase 5 splits 1 / 6 / 8. The
    gate runs regardless and reads no verdict, so on anything else its reading routes nothing: "a
    null is not routed to Outcome 7" (§6.8.6). It was read before the verdict until the
    ``controls/`` round, chunk 3, lens 3, I2, which sent 1,632 of the 2,400 Outcome-7 cells to
    their own routes or a refusal.

    Parameters
    ----------
    inputs
        One reading from each source §7.4/§7.7 names. The caller is responsible for their
        mutual consistency. This function checks a rejection against Test A's zone
        (:data:`UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH`) and a suggestive null or inconclusive
        verdict against all three zones (:data:`UNDETERMINED_VERDICT_AGAINST_ZONES`), and reads
        the gate under §7.7's antecedent. A rejection or fragile signal's B and C zones are not
        checked against its verdict. Until amendment 2026-11-15 §7.3 could downgrade a strong
        rejection, so the verdict was not always the table's; it now is, and the check is not built.

    Returns
    -------
    BaseOutcomeResult
        With ``outcome`` set, with ``section_7_5`` where the protocol sends the pattern to §7.5, or
        with ``undetermined`` explaining which clauses disagree.
    """
    if inputs.verdict is Verdict.FRAGILE_SIGNAL:
        return BaseOutcomeResult(
            outcome=BaseOutcome.FRAGILE_SIGNAL,
            undetermined=None,
            battery_overlay_applies=False,
            basis="§7.4 Outcome 3 — a supervised rejection that fails Test D window robustness "
            "(§7.2 caps it there)",
        )
    if inputs.verdict in REJECTION_VERDICTS:
        if inputs.test_a_zone is Zone.CLEAN_NULL:
            return BaseOutcomeResult(
                outcome=None,
                undetermined=UNDETERMINED_OUTCOME_8_VERDICT_MISMATCH,
                battery_overlay_applies=False,
                basis="§7.4 Outcome 8; §7.2",
            )
        if inputs.genuineness_gate is GenuinenessGate.TRIGGERED:
            return BaseOutcomeResult(
                outcome=BaseOutcome.INSTRUMENTAL_CONFOUNDS,
                undetermined=None,
                battery_overlay_applies=False,
                basis="§7.7 — the §6.8.6 genuineness gate runs first on a rejection surviving "
                "Test D and, when it triggers, gives Outcome 7; the §6.9 attribution rules do not "
                "apply",
            )
        result = _rejection_outcome(inputs)
        # An unlocalised rejection has no base pattern and is refused as it is with a surviving gate
        # (amendment 2026-11-05, second entry); until then I7 labelled it a mixed pattern here.
        if inputs.genuineness_gate is GenuinenessGate.NOT_APPLICABLE and inputs.locus not in (
            None,
            LevelLocus.NEITHER,
        ):
            return BaseOutcomeResult(
                outcome=None,
                undetermined=None,
                battery_overlay_applies=False,
                basis=f"§7.7 — the §6.8.6 gate has no verdict, so no named outcome follows; "
                f"base pattern: {result.basis}",
                section_7_5=SECTION_7_5_GATE_NOT_APPLICABLE,
                section_7_5_label="mixed patterns",
                phase4_corroborated=inputs.phase4_enrichment,
                base_pattern=result.outcome,
            )
        return result
    return _non_rejection_outcome(inputs)


def assemble_base_outcome(inputs: OutcomeInputs) -> BaseOutcomeResult:
    """Return the §7.4 base outcome for ``inputs``, or an explicit refusal.

    The main analysis is assembled first (:func:`_assemble`, whose docstring gives the order of
    reading). One reading then applies to every routed result:

    - **Outcome 5's criterion is carried.** Outcome 5 is read only short of a §7.2 rejection, a
      fragile signal and Outcome 8, and Q's reading is reported beside every other outcome
      (amendment 2026-11-13, second entry).

    A refusal is returned as it stands. *(Until amendment 2026-11-15 a second reading applied:
    §7.3's reopening sent a null or inconclusive main to §7.5 when the replication set rejected.
    The rule and the set are removed.)*
    """
    result = _assemble(inputs)
    if result.undetermined is not None:
        return result
    return replace(result, phase4_q_above_band=inputs.phase4_event_independent_anomalies)


# ---------------------------------------------------------------------------
# The lock-in join (§10): an assembled outcome read against the lock-in gate's demotions
# ---------------------------------------------------------------------------


class LockInStanding(str, Enum):
    """Where §10's lock-in map leaves an assembled outcome."""

    #: The lock-in gate holds the outcome reachable: it is reported as the confirmatory outcome.
    CONFIRMATORY = "confirmatory"
    #: A failed or missing control demoted it (§10's table): it is reported as exploratory, naming
    #: the controls (:attr:`ReportedOutcome.demoted_by`), and not in a modified confirmatory form.
    EXPLORATORY = "exploratory"
    #: The gate holds it unreachable and names no control that demoted it: not yet implementable at
    #: the gate. §10 gives no reading for that, so none is given here
    #: (:data:`UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION`). A finding for the owner, not a routing.
    #: The gate's not-yet-implementable table is empty since 2026-12-06, when 7, 9 and 10 left it,
    #: so the gate writes no such outcome; the reading stays for a record that holds one.
    UNDETERMINED = "undetermined"
    #: The assembly named no outcome: a §7.5 routing or a refusal. §10's map is over named outcomes
    #: and is not read.
    NO_NAMED_OUTCOME = "no_named_outcome"


class LockInDemotions(Protocol):
    """What the join reads from the lock-in gate.

    :class:`gcpsig.controls.runners.aggregator.LockInVerdict` has these four fields. The join reads
    them through this protocol rather than importing the aggregator, which imports
    ``gcpsig.controls.anchor``: §7.8-D3 confines the anchor to the calibration code, and this
    module is not part of it.
    """

    @property
    def lock_in_permitted(self) -> bool:
        """Whether lock-in may proceed: no refusal and no blocking gate."""
        ...

    @property
    def reachable_outcomes(self) -> Mapping[int, bool]:
        """The §7.4 outcomes that remain confirmatory, each mapped to ``True``."""
        ...

    @property
    def unreachable_outcomes(self) -> Mapping[int, Sequence[str]]:
        """The §7.4 outcomes that do not, each with the gate's reasons."""
        ...

    @property
    def demoted_by(self) -> Mapping[int, tuple[str, ...]]:
        """For each outcome a failed or missing control demoted, the gate keys that demote it."""
        ...


#: §7.4's thirteen named outcomes, which the lock-in gate's two maps partition between them.
SECTION_7_4_OUTCOMES: Final[frozenset[int]] = frozenset(range(1, 14))

#: An outcome the gate holds unreachable with no control named (:attr:`LockInStanding.UNDETERMINED`).
UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION: Final[str] = (
    "The lock-in gate holds this outcome unreachable and names no control that demoted it: it is "
    "not yet implementable at the gate. §10 reports an outcome whose other conditions the data meet "
    "'as exploratory, naming the failed control' when a control's failure demoted it, and no clause "
    "says how an outcome unreachable for another reason is reported, so it is reported as neither "
    "confirmatory nor exploratory here."
)


@dataclass(frozen=True)
class Section75Reading:
    """A named outcome a §7.5 result bears on, with its standing at lock-in.

    §7.5, as amended 2026-11-28 (seventh entry): "Where its pattern satisfies more than one named
    outcome (Outcomes 8 and 13 together, §7.4 preamble), each one's reading is stated with its own
    standing: demoted, naming its failed controls, or not." The base pattern of a rejection
    §6.8.6's gate has no verdict on (§7.7, :data:`SECTION_7_5_GATE_NOT_APPLICABLE`) is read the same
    way, as the owner's decision on the question both came from asked.
    """

    outcome: BaseOutcome
    #: ``True`` for an outcome the pattern satisfies (Outcomes 8 and 13 together); ``False`` for a
    #: base pattern, whose other conditions the data meet while the gate gives no verdict.
    satisfied: bool
    #: The gate keys of the controls that demoted it, in the gate's order; empty where none did.
    demoted_by: tuple[str, ...] = ()
    #: The gate's reasons where it holds the outcome unreachable; empty where it is reachable.
    unreachable_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a demotion with no reason.

        Raises
        ------
        ValueError
            If ``demoted_by`` is set while ``unreachable_reasons`` is empty: the gate states a
            reason for every outcome it demotes.
        """
        if self.demoted_by and not self.unreachable_reasons:
            raise ValueError(
                f"outcome {int(self.outcome)} is demoted by {self.demoted_by!r} with no reason"
            )

    @property
    def demoted(self) -> bool:
        """Whether a failed or missing control demoted it (§10's table)."""
        return bool(self.demoted_by)


@dataclass(frozen=True)
class ReportedOutcome:
    """An assembled outcome with its standing at lock-in (§10).

    ``base`` is :func:`assemble_base_outcome`'s result, unchanged: a demoted outcome is reported as
    the outcome the data meet, never in a modified form. The fields beside it say what lock-in made
    of it.
    """

    base: BaseOutcomeResult
    standing: LockInStanding
    #: The gate keys of the controls that demoted the outcome, in the gate's order
    #: (``LockInVerdict.demoted_by``). Set exactly when :attr:`standing` is ``EXPLORATORY``: what
    #: §10's "naming the failed control" names.
    demoted_by: tuple[str, ...] = ()
    #: The gate's reasons for the outcome being unreachable, as it states them. Set exactly when
    #: :attr:`standing` is ``EXPLORATORY`` or ``UNDETERMINED``.
    unreachable_reasons: tuple[str, ...] = ()
    #: Set exactly when :attr:`standing` is ``UNDETERMINED``: why no reading is given.
    undetermined: str | None = None
    #: Every gate key the lock-in gate demotes any outcome by, sorted, whatever this outcome's
    #: standing. A demoted phase is "reported descriptively rather than inferentially" (§10) beside
    #: any outcome, so the report needs them even where this outcome stands.
    failed_controls: tuple[str, ...] = ()
    #: For a §7.5 result, the standing of each named outcome it bears on: those its pattern
    #: satisfies (:attr:`BaseOutcomeResult.satisfied_outcomes`), then its base pattern
    #: (:attr:`BaseOutcomeResult.base_pattern`). Set only when :attr:`standing` is
    #: ``NO_NAMED_OUTCOME``: a demotion is stated beside the result and never changes where it
    #: routes (§7.5, amendment 2026-11-28, seventh entry).
    section_7_5_readings: tuple[Section75Reading, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a standing its fields disagree with.

        Raises
        ------
        TypeError
            If ``standing`` is not a :class:`LockInStanding`.
        ValueError
            If ``standing`` is ``NO_NAMED_OUTCOME`` for a result naming an outcome or another
            standing for one naming none; ``demoted_by`` is not set exactly for ``EXPLORATORY``;
            ``undetermined`` is not set exactly for ``UNDETERMINED``; reasons are carried for a
            standing that has none; or §7.5 readings are carried by a result naming an outcome.
        """
        if not isinstance(self.standing, LockInStanding):
            raise TypeError(f"standing must be a LockInStanding; got {self.standing!r}")
        named = self.base.outcome is not None
        if named is (self.standing is LockInStanding.NO_NAMED_OUTCOME):
            raise ValueError(
                f"a result {'naming' if named else 'naming no'} outcome cannot stand "
                f"{self.standing.value}"
            )
        if bool(self.demoted_by) is not (self.standing is LockInStanding.EXPLORATORY):
            raise ValueError(
                f"demoted_by is set exactly for an exploratory outcome; got {self.demoted_by!r} "
                f"standing {self.standing.value}"
            )
        if (self.undetermined is not None) is not (self.standing is LockInStanding.UNDETERMINED):
            raise ValueError(
                f"undetermined is set exactly for an undetermined standing; got "
                f"{self.undetermined!r} standing {self.standing.value}"
            )
        if self.unreachable_reasons and self.standing not in (
            LockInStanding.EXPLORATORY,
            LockInStanding.UNDETERMINED,
        ):
            raise ValueError(
                f"a {self.standing.value} outcome carries no unreachable reasons; got "
                f"{self.unreachable_reasons!r}"
            )
        if self.section_7_5_readings and self.standing is not LockInStanding.NO_NAMED_OUTCOME:
            raise ValueError(
                f"only a result naming no outcome carries §7.5 readings; got standing "
                f"{self.standing.value}"
            )

    @property
    def outcome(self) -> BaseOutcome | None:
        """The named outcome, as the assembly named it."""
        return self.base.outcome

    @property
    def confirmatory(self) -> bool:
        """Whether the outcome is reported as the confirmatory §7.4 outcome."""
        return self.standing is LockInStanding.CONFIRMATORY


def _failed_controls(lock_in: LockInDemotions) -> tuple[str, ...]:
    """Check the gate's record and return every gate key it demotes by.

    Raises
    ------
    TypeError
        If ``lock_in_permitted`` is not a ``bool``.
    ValueError
        If the record does not permit lock-in, does not place each of §7.4's thirteen outcomes in
        exactly one of its two maps, maps a reachable outcome to anything but ``True``, or names a
        demotion that is empty or of an outcome it holds reachable.
    """
    permitted = lock_in.lock_in_permitted
    if type(permitted) is not bool:
        raise TypeError(f"lock_in_permitted must be a bool; got {permitted!r}")
    if not permitted:
        # §10: a Phase-3 calibration failure is "disqualifying rather than demoting"; "No main-set
        # analysis runs", so there is no outcome to report.
        raise ValueError(
            "the lock-in gate does not permit lock-in, so no main-set analysis runs (§10, the "
            "Lock-in clause) and no outcome is reported"
        )
    reachable = set(lock_in.reachable_outcomes)
    unreachable = set(lock_in.unreachable_outcomes)
    if reachable & unreachable or reachable | unreachable != SECTION_7_4_OUTCOMES:
        raise ValueError(
            "the lock-in record must place each of §7.4's thirteen outcomes in exactly one of its "
            f"two maps; reachable {sorted(reachable)}, unreachable {sorted(unreachable)}"
        )
    not_true = sorted(o for o, flag in lock_in.reachable_outcomes.items() if flag is not True)
    if not_true:
        raise ValueError(f"a reachable outcome maps to True; outcomes {not_true} do not")
    keys: set[str] = set()
    for outcome, demoting in lock_in.demoted_by.items():
        if outcome not in unreachable:
            raise ValueError(f"outcome {outcome} is demoted by {demoting!r} and held reachable")
        if not demoting or not all(isinstance(key, str) and key for key in demoting):
            raise ValueError(f"outcome {outcome}'s demotion names no control: {demoting!r}")
        keys.update(demoting)
    return tuple(sorted(keys))


def assemble_reported_outcome(inputs: OutcomeInputs, lock_in: LockInDemotions) -> ReportedOutcome:
    """Assemble the §7.4 outcome and read it against the lock-in gate's demotions.

    Implements §10's first bullet, as amended 2026-09-25 (fourth entry): a §6.8 failure other than
    a Phase-3 calibration's demotes the outcomes that depend on it, and "an outcome whose other
    conditions the data meet is reported as exploratory, naming the failed control, not in a
    modified confirmatory form". The outcome is :func:`assemble_base_outcome`'s, unchanged; the
    join reads the gate's record for its number (:func:`gate_standing`):

    - held reachable: :attr:`LockInStanding.CONFIRMATORY`;
    - held unreachable, with the controls that demoted it: :attr:`LockInStanding.EXPLORATORY`,
      naming them;
    - held unreachable with no control named, as the gate holds an outcome it cannot yet evaluate
      (none since 2026-12-06): :attr:`LockInStanding.UNDETERMINED`, which §10 does not read;
    - no named outcome (§7.5, or a refusal): :attr:`LockInStanding.NO_NAMED_OUTCOME`, with the
      standing of each named outcome a §7.5 result bears on
      (:attr:`ReportedOutcome.section_7_5_readings`): Outcomes 8 and 13 where the pattern
      satisfies both, and a base pattern.

    Parameters
    ----------
    inputs
        The main set's readings, as :func:`assemble_base_outcome` takes them.
    lock_in
        The lock-in gate's record:
        :func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`'s ``LockInVerdict``.

    Returns
    -------
    ReportedOutcome

    Raises
    ------
    TypeError
        If the record's ``lock_in_permitted`` is not a ``bool``.
    ValueError
        If the record does not permit lock-in (no main-set analysis runs), or is not one the gate
        writes: an outcome in neither map or in both, a reachable outcome not mapped to ``True``,
        or a demotion that is empty or of a reachable outcome.

    References
    ----------
    - ``docs/pre_registration.md`` §10 (the first bullet and its table), §7.4.
    - ``docs/amendments.md`` 2026-09-25 (fourth entry: "unreachable" chosen over "modified"),
      2026-11-28 (seventh entry: a §7.5 result states its demotions, which never change where it
      routes).
    """
    failed = _failed_controls(lock_in)
    base = assemble_base_outcome(inputs)
    if base.outcome is None:
        # §7.5 (amendment 2026-11-28, seventh entry): each named outcome the result bears on is
        # stated with its standing, and the routing is the assembly's whatever the gate says.
        bears_on = [(o, True) for o in base.satisfied_outcomes]
        if base.base_pattern is not None:
            bears_on.append((base.base_pattern, False))
        readings = tuple(
            Section75Reading(
                outcome=o,
                satisfied=satisfied,
                demoted_by=tuple(lock_in.demoted_by.get(int(o), ())),
                unreachable_reasons=tuple(lock_in.unreachable_outcomes.get(int(o), ())),
            )
            for o, satisfied in bears_on
        )
        return ReportedOutcome(
            base=base,
            standing=LockInStanding.NO_NAMED_OUTCOME,
            failed_controls=failed,
            section_7_5_readings=readings,
        )
    gate = gate_standing(int(base.outcome), lock_in)
    return ReportedOutcome(
        base=base,
        standing=gate.standing,
        demoted_by=gate.demoted_by,
        unreachable_reasons=gate.unreachable_reasons,
        undetermined=(
            UNDETERMINED_UNREACHABLE_WITHOUT_DEMOTION
            if gate.standing is LockInStanding.UNDETERMINED
            else None
        ),
        failed_controls=failed,
    )


@dataclass(frozen=True)
class GateStanding:
    """The lock-in gate's standing for one §7.4 outcome number, as its record states it (§10).

    Read for a number, whatever the assembly named: held reachable,
    :attr:`LockInStanding.CONFIRMATORY`; held unreachable with the controls that demoted it,
    :attr:`LockInStanding.EXPLORATORY`, naming them; held unreachable with no control named,
    :attr:`LockInStanding.UNDETERMINED`, which §10 does not read.
    """

    outcome: int
    standing: LockInStanding
    #: The gate keys of the controls that demoted it, in the gate's order; empty where none did.
    demoted_by: tuple[str, ...] = ()
    #: The gate's reasons where it holds the number unreachable; empty where it is reachable.
    unreachable_reasons: tuple[str, ...] = ()


def gate_standing(outcome: int, lock_in: LockInDemotions) -> GateStanding:
    """Return the lock-in gate's standing for the outcome numbered ``outcome``.

    The reading :func:`assemble_reported_outcome` gives a named outcome, and §7.7's attributed
    outcomes take for their own number (:func:`attributed_standing`). The record is read as it is:
    whether it is one the gate writes is :func:`assemble_reported_outcome`'s check.

    Raises
    ------
    KeyError
        If the record places ``outcome`` in neither of its two maps.
    """
    number = int(outcome)
    if number in lock_in.reachable_outcomes:
        return GateStanding(outcome=number, standing=LockInStanding.CONFIRMATORY)
    reasons = tuple(lock_in.unreachable_outcomes[number])
    demoting = tuple(lock_in.demoted_by.get(number, ()))
    return GateStanding(
        outcome=number,
        standing=LockInStanding.EXPLORATORY if demoting else LockInStanding.UNDETERMINED,
        demoted_by=demoting,
        unreachable_reasons=reasons,
    )


#: The outcomes §7.7's rules 1 to 3 attribute a base outcome to: 10 (archive handling), 9
#: (sociological-EM) and 7 (instrumental). Rule 4 retains the base outcome, and rule 5 names none.
ATTRIBUTED_OUTCOMES: Final[frozenset[int]] = frozenset({7, 9, 10})

#: How an attributed outcome's standing is read: the owner's decision of 2026-12-06 (fork B).
ATTRIBUTED_STANDING_RULE: Final[str] = (
    "§7.7's rules 1 to 3 turn a base outcome into Outcome 10, 9 or 7, and no clause says how §10's "
    "demotions apply to the attributed number. By the owner's decision of 2026-12-06 "
    "(docs/preregistration_design_notes.md, 2026-12-06 second entry, fork B), it takes the lock-in "
    "gate's standing for its own number joined with every demotion of the base outcome it was "
    "attributed from, so it is never more confirmatory than either."
)


@dataclass(frozen=True)
class AttributedStanding:
    """An outcome §7.7's rules 1 to 3 attribute, with its standing at lock-in.

    Both components and their join (:data:`ATTRIBUTED_STANDING_RULE`): the gate's standing for the
    attributed number, the base outcome's as the join read it, and the join. The join is
    :attr:`LockInStanding.EXPLORATORY` where either is demoted, naming every control that demoted
    either, base first; otherwise :attr:`LockInStanding.UNDETERMINED` where either is; otherwise
    :attr:`LockInStanding.CONFIRMATORY`.
    """

    #: The lock-in gate's standing for the attributed number (10, 9 or 7).
    gate: GateStanding
    #: The base outcome's standing, as :func:`assemble_reported_outcome` read it.
    base: GateStanding
    #: The join of the two.
    standing: LockInStanding
    #: Every control that demoted either, base first, each once: set exactly when ``standing`` is
    #: ``EXPLORATORY``, what §10's "naming the failed control" names.
    demoted_by: tuple[str, ...] = ()

    @property
    def outcome(self) -> int:
        """The attributed outcome's number."""
        return self.gate.outcome


def attributed_standing(
    attributed: int, reported: ReportedOutcome, lock_in: LockInDemotions
) -> AttributedStanding:
    """Return the standing at lock-in of the outcome §7.7's rules 1 to 3 attribute ``reported`` to.

    Implements the owner's decision of 2026-12-06 (fork B, :data:`ATTRIBUTED_STANDING_RULE`): the
    attributed outcome takes the lock-in gate's standing for its own number
    (:func:`gate_standing`), joined with every demotion of the base outcome it was attributed
    from (``reported.demoted_by``), so it is never more confirmatory than either. A demotion on
    either side makes it exploratory, naming both sides' controls; a side the gate gives no reading
    leaves it undetermined; otherwise it is confirmatory.

    Parameters
    ----------
    attributed
        The outcome the rules attributed: 10, 9 or 7 (:data:`ATTRIBUTED_OUTCOMES`).
    reported
        The base outcome read against the gate (:func:`assemble_reported_outcome`).
    lock_in
        The same record of the gate's demotions.

    Returns
    -------
    AttributedStanding

    Raises
    ------
    TypeError, ValueError
        As :func:`assemble_reported_outcome`, for a record the gate does not write or that refuses
        lock-in; ``ValueError`` too if ``attributed`` is not one of 7, 9 and 10, or ``reported``
        names no outcome or one the battery does not modify.

    References
    ----------
    - ``docs/preregistration_design_notes.md`` 2026-12-06 (second entry, fork B).
    - ``docs/pre_registration.md`` §7.7 (rules 1 to 3), §10 (the first bullet and its table).
    """
    _failed_controls(lock_in)
    if attributed not in ATTRIBUTED_OUTCOMES:
        raise ValueError(
            f"§7.7's rules 1 to 3 attribute Outcome 10, 9 or 7, not {attributed!r}: rule 4 retains "
            "the base outcome, whose standing is its own"
        )
    if reported.outcome is None or not reported.base.battery_overlay_applies:
        raise ValueError(
            f"the battery attributes only a base Outcome 1, 4, 6, 8 or 12, not {reported.outcome!r}"
        )
    gate = gate_standing(attributed, lock_in)
    base = GateStanding(
        outcome=int(reported.outcome),
        standing=reported.standing,
        demoted_by=reported.demoted_by,
        unreachable_reasons=reported.unreachable_reasons,
    )
    demoted_by = tuple(dict.fromkeys((*base.demoted_by, *gate.demoted_by)))
    if demoted_by:
        standing = LockInStanding.EXPLORATORY
    elif LockInStanding.UNDETERMINED in (gate.standing, base.standing):
        standing = LockInStanding.UNDETERMINED
    else:
        standing = LockInStanding.CONFIRMATORY
    return AttributedStanding(gate=gate, base=base, standing=standing, demoted_by=demoted_by)
