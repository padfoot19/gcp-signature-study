"""§12.1 — the multiple-comparison ledger: every analysis the protocol labels exploratory.

What it is
----------
§12.1 defines "A single, exhaustive register of every analysis in this protocol that is labelled
exploratory", whose purpose is "disclosure of multiplicity in one place". Each entry is reported
with the statistic its section states and the ledger's total entry count, with its **uncorrected**
p where its section names a test (amendment 2026-11-28, sixth entry), whatever its result; no
entry gates a §7.4 outcome; and an entry is promoted to confirmatory only by amendment.
:func:`assemble_ledger` builds that register as one record (:class:`MultipleComparisonLedger`),
from the producers that are built and from the lock-in join's reading of the outcome.

The entries
-----------
:data:`LEDGER_ITEMS` holds the eleven the document labels exploratory, in §12.1's four categories
(:class:`Category`), derived on 2026-11-28 from ``docs/pre_registration.md`` as it stands:

- §6.7's D² ("D² is **exploratory**, sits in the multiple-comparison ledger");
- §7.8-B1's 1/IPR diagnostic, read from M_b by §6.7 step 2;
- §7.8's five supplementary analyses, one per bullet under "**Supplementary analyses (all
  exploratory; descriptive; do not gate any §7.4 outcome).**";
- §6.9.5 to §6.9.8, the four headings marked "— *exploratory*".

Every section of the document that uses the word was read for this, and the reading is executable:
``tests/supervised/test_ledger.py`` classifies each such section, so one that starts using the
word fails until it is read. The ledger's labels are the document's own words, so an entry leaves
the ledger only when the document stops labelling it, which after lock-in is an amendment.

To those the ledger adds each outcome the lock-in join reports as exploratory
(:func:`gcpsig.supervised.outcome.assemble_reported_outcome`), one entry naming its failed
controls (§12.1, "What enters it", as amended 2026-11-28, sixth entry): the named outcome it
demotes, or, beside a §7.5 result whose pattern satisfies Outcomes 8 and 13 together, each of the
two a control demotes (§7.5, seventh entry). Where §7.7's rules 1 to 3 attribute the base outcome
to Outcome 10, 9 or 7, the outcome reported is the attributed one, so its entry is keyed by the
attributed number and stands on the attributed standing
(:func:`gcpsig.supervised.outcome.attributed_standing`, fork B): exploratory where either side
is demoted, naming every control that demoted either, the base's first (2026-12-06; until then
the entry was keyed by the base number, and an attributed number the gate demoted alone made no
entry). Where a substantial residual at the least-exposed unit makes an Outcome-9 attribution a
§7.5 mixed pattern, Outcome 9 is stated beside that result on the same attributed standing (§7.7,
amendment 2026-12-06, ninth entry; ``docs/preregistration_design_notes.md`` 2026-12-06, tenth
entry), and its entry says so (:data:`ATTRIBUTED_BESIDE_SECTION_7_5`; 2026-12-07, until when it
read as a reported attribution). A demoted *phase* adds none: its tests are reported
in its own tables, descriptively (§10, seventh entry). Not entries: §12's open class, §7.5's
interpretive discussion, and the calibration streams of §6.8 and §9.

And it adds each primary battery test the lock-in gate demoted to exploratory at K (§10: a test
short of its §9.4 power target, §6.9.3 with κ below 0.6 after its one recode, §6.9.9 by its
validation), one entry naming the gate keys that demoted it, read from the gate's record
(``LockInVerdict.demoted_tests``, persisted in K's demotions file,
:mod:`gcpsig.supervised.lock_in_demotions`). §10 demotes such a test "to exploratory: reported
descriptively", so it is an analysis the protocol labels exploratory (§12.1, "What enters it").
A primary test the battery's archive run left out for another cause is an entry too, in the same
form, with the reason its record states and no statistic (the owner's decision of 2026-12-06): one
whose auxiliary dataset failed, which §10 treats as a demotion (the record's
:mod:`gcpsig.alternatives.battery_run` demotes the dataset's readers), and §6.9.9 where its
statistic is undefined, which reads "not evaluable" and is "left out, as a demoted test is"
(amendment 2026-12-06, first entry). Until that decision neither was an entry. A test K demoted
and the record also left out is one entry, naming the gate's keys and carrying the record's reason.
Without a battery record the ledger lists no such entry; where the composed outcome engages the
battery (:func:`battery_run_owed`), the run's record is owed and the tests it would leave out are
unread (:data:`UNREAD_BATTERY_RUN`), and elsewhere nothing is owed (the owner's decision of
2026-12-06, ``docs/preregistration_design_notes.md`` fifth entry, item 2).

What a built entry carries
--------------------------
Nine producers are built, and only one of them computes a p:

- **D²** (:class:`gcpsig.network.phase5.SecondMomentTest`): its MMD² and its permutation p, the
  one entry whose section names a test.
- **1/IPR** (:class:`gcpsig.network.phase5.Phase5Diagnostics`): its event and baseline means, and
  no p: §7.8-B1 names no test (:data:`NO_P_INVERSE_IPR`).
- **§6.9.5 and §6.9.6** (:mod:`gcpsig.alternatives.day_of_week`,
  :mod:`gcpsig.alternatives.spectral_band`): their effect sizes, and no p: each states "no
  pre-committed sharp null" (:data:`NO_P_EXPLORATORY_BATTERY`). §6.9.5 is read under both its
  schemes (:data:`DAY_OF_WEEK_SCHEMES`), which its section has both reported: the weekday/weekend
  contrast once, its MMD² difference, then each scheme's "per-stratum effect size" (§6.9.5's
  Analysis), two for weekday/weekend and seven for seven-way, each named by scheme and stratum
  (:func:`day_of_week_failures`; the owner's decision of 2026-12-06,
  ``docs/preregistration_design_notes.md`` fifth entry, item 1). Until that decision each scheme
  carried the contrast and its two MMD² values, which the seven-way scheme repeated, the producer
  computing the contrast whatever the scheme; its two MMD² values are the weekday/weekend strata.
- **§7.8's five supplementaries** (:mod:`gcpsig.network.lagged` for A1,
  :mod:`gcpsig.supervised.supplementary` for A2, C2, C1 and B1): the statistics each bullet
  names, and no p: they are "all exploratory; descriptive" and name no test
  (:data:`NO_P_SUPPLEMENTARY`).

Where an entry has no p the record says why, in a constant citing the rule, and no p is invented.
A demoted outcome's entry names the outcome and its controls and carries no statistic of its own
(:data:`NO_P_DEMOTED_OUTCOME`), and a demoted battery test's the same (:data:`NO_P_DEMOTED_TEST`;
:data:`NO_P_LEFT_OUT_TEST` for one the battery's run alone left out, named by its reason).
Unbuilt producers are listed :attr:`EntryState.OWED`, and a built one whose result the caller does
not supply is :attr:`EntryState.NOT_RUN`: neither is dropped.

**The count says when it is incomplete** (:attr:`MultipleComparisonLedger.unread_sources`). A caller
that gives no record of the gate's battery-test demotions leaves them unread
(:data:`UNREAD_BATTERY_DEMOTIONS`), an outcome engaging the battery with no record of its run
given leaves the tests that run leaves out unread (:data:`UNREAD_BATTERY_RUN`), and an outcome the
join gives no standing leaves its own entry unknown (:data:`UNREAD_UNDETERMINED_STANDING`); for an
attributed outcome, the join is the attributed standing, which is undetermined where a side has no
reading and neither is demoted. The last fired for a triggered gate's Outcome 7 until 2026-12-06,
when the lock-in gate stopped holding 7, 9 and 10 not yet implementable; the gate holds none so
since, and it fires only on a record that does. While any source is unread, the total
is a lower bound and :attr:`~MultipleComparisonLedger.count_is_complete` is ``False``.

It gates nothing
----------------
The ledger reads the outcome; nothing on the outcome's path or the lock-in gate's reads the ledger
(``s1-ledger-entries-gate-nothing``), and no type here carries a verdict.

References
----------
- ``docs/pre_registration.md`` §12.1 (the ledger), §12 (the document's exploratory content), §6.7
  (D²), §7.8-B1 (1/IPR) and §7.8's supplementary analyses, §6.9 and §6.9.5–§6.9.8, §10 (the
  lock-in demotions).
- ``docs/amendments.md`` 2026-08-16 (second entry: §12.1 defined), 2026-09-01 (third entry: the
  §6.9 preamble's obligations scoped to the primary tests), 2026-10-08 (second entry: 1/IPR added
  to §12's list), 2026-11-28 (sixth entry: a p only where a test is named, and the ledger's
  scope; seventh entry: what a demotion adds, and a §7.5 result's demotions).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final, get_args

from gcpsig.alternatives.day_of_week import STRATA, DayOfWeekResult, Scheme
from gcpsig.alternatives.spectral_band import SpectralBandResult
from gcpsig.network.lagged import LaggedCorrelationResult, LaggedPeriodResult
from gcpsig.network.phase5 import Phase5Result
from gcpsig.supervised.lock_in_demotions import BATTERY_PRIMARY_TESTS
from gcpsig.supervised.outcome import AttributedStanding, LockInStanding, ReportedOutcome
from gcpsig.supervised.supplementary import (
    CategoryLevel1,
    OriginStratification,
    PerEventContributions,
    SubWindowScanResult,
)


class Category(str, Enum):
    """§12.1's four categories, in its words and order, and the lock-in demotions §10 adds."""

    D2 = "§6.7 D²"
    INVERSE_IPR = "the §6.7 1/IPR participation-ratio variant"
    SUPPLEMENTARY = "the §7.8 supplementary analyses"
    EXPLORATORY_BATTERY = "the exploratory battery tests §6.9.5–§6.9.8"  # noqa: RUF001 (§12.1's dash)
    #: An outcome §10's first bullet reports as exploratory.
    LOCK_IN_DEMOTION = "an outcome §10 reports as exploratory"
    #: A primary battery test §10 demotes to exploratory at lock-in.
    BATTERY_TEST_DEMOTION = "a primary battery test §10 demotes to exploratory"


#: The categories whose entries name the controls that demoted them, and only they.
_DEMOTIONS: Final[frozenset[Category]] = frozenset(
    {Category.LOCK_IN_DEMOTION, Category.BATTERY_TEST_DEMOTION}
)


class EntryState(str, Enum):
    """What the ledger holds for an entry."""

    #: Its producer ran: the entry carries what the producer reports.
    REPORTED = "reported"
    #: Its producer is built and the caller supplied no result: the analysis was not run.
    NOT_RUN = "not_run"
    #: No producer is built. Listed and counted, not dropped.
    OWED = "owed"


@dataclass(frozen=True)
class LedgerItem:
    """One analysis the document labels exploratory."""

    #: A stable identifier.
    key: str
    #: The pre-registration section that labels it.
    section: str
    #: The document's own words for it: a heading's title or a bullet's bold label.
    label: str
    category: Category
    #: The dotted name of its built producer, or ``None`` where none is built.
    producer: str | None


def _supplementary(key: str, label: str, producer: str) -> LedgerItem:
    return LedgerItem(key, "7.8", label, Category.SUPPLEMENTARY, producer)


def _battery(key: str, section: str, label: str, producer: str | None) -> LedgerItem:
    return LedgerItem(key, section, label, Category.EXPLORATORY_BATTERY, producer)


#: The analyses ``docs/pre_registration.md`` labels exploratory, derived 2026-11-28 (the module
#: docstring says how). The registry's count at the §12.1 reconciliation (2026-10-08) was also 11.
LEDGER_ITEMS: Final[tuple[LedgerItem, ...]] = (
    LedgerItem(
        "d2",
        "6.7",
        "Nature of the coupling (D²)",
        Category.D2,
        "gcpsig.network.phase5.SecondMomentTest",
    ),
    LedgerItem(
        "inverse_ipr",
        "7.8",
        "Leading-eigenvector inverse participation ratio 1/IPR",
        Category.INVERSE_IPR,
        "gcpsig.network.phase5.Phase5Diagnostics",
    ),
    _supplementary(
        "lagged_correlation",
        "Lagged correlation (probes A1)",
        "gcpsig.network.lagged.run_lagged_correlation",
    ),
    _supplementary(
        "sub_window_scan",
        "Sub-window scan (probes A2)",
        "gcpsig.supervised.supplementary.run_sub_window_scan",
    ),
    _supplementary(
        "per_category_level1",
        "Per-category level-1 MMD (probes C2)",
        "gcpsig.supervised.supplementary.per_category_level1",
    ),
    _supplementary(
        "per_event_distribution",
        "Per-event effect-size distribution (probes C1)",
        "gcpsig.supervised.supplementary.per_event_contributions",
    ),
    _supplementary(
        "origin_type_stratification",
        "Event-origin-type stratification (probes B1)",
        "gcpsig.supervised.supplementary.origin_type_stratification",
    ),
    _battery(
        "day_of_week",
        "6.9.5",
        "Day-of-week stratification (calendar-activity confound)",
        "gcpsig.alternatives.day_of_week.run_day_of_week_analysis",
    ),
    _battery(
        "spectral_band",
        "6.9.6",
        "Observable-band spectral comparison (temporal-structure localisation)",
        "gcpsig.alternatives.spectral_band.run_spectral_band_analysis",
    ),
    _battery("local_time", "6.9.7", "Local-time-at-egg (diurnal-activity confound)", None),
    _battery(
        "distance_decay",
        "6.9.8",
        "Distance-decay from event origin (local-response concentration)",
        None,
    ),
)

#: §6.9.5-§6.9.8 carry no p: their sections name no test.
NO_P_EXPLORATORY_BATTERY: Final[str] = (
    "No test named: the exploratory battery tests §6.9.5-§6.9.8 each state 'no pre-committed sharp "
    "null' and report what their subsections state, and enter the ledger without a p (§12.1 and "
    "the §6.9 preamble, amendment 2026-11-28, sixth entry)."
)
#: 1/IPR carries no p: §7.8-B1 names no test of it.
NO_P_INVERSE_IPR: Final[str] = (
    "No test named: §7.8-B1 logs 1/IPR as an exploratory diagnostic read from M_b (§6.7 step 2) and "
    "names no test of it, so it enters the ledger with its statistic only (§12.1, amendment "
    "2026-11-28, sixth entry)."
)
#: §7.8's supplementaries carry no p: the section names no test of any of them.
NO_P_SUPPLEMENTARY: Final[str] = (
    "No test named: §7.8's supplementary analyses are 'all exploratory; descriptive; do not gate "
    "any §7.4 outcome', and each enters the ledger with the statistics its bullet names and no p "
    "(§12.1, amendment 2026-11-28, sixth entry)."
)
#: A demoted outcome carries no statistic of its own.
NO_P_DEMOTED_OUTCOME: Final[str] = (
    "A demoted outcome's entry names the outcome and its failed controls and carries no statistic "
    "of its own: its tests' statistics and p-values are those reported in their phases' tables "
    "(§12.1, amendment 2026-11-28, sixth entry)."
)

#: §6.9.5's two schemes, in its order. "The weekday/weekend contrast is the headline descriptive
#: comparison" and the section has both schemes reported; the battery's archive run reads both
#: (:data:`gcpsig.alternatives.battery_run.DAY_OF_WEEK_SCHEMES`, pinned to these by a test).
DAY_OF_WEEK_SCHEMES: Final[tuple[str, ...]] = get_args(Scheme)

#: A primary battery test the battery's run alone left out carries no statistic of its own.
NO_P_LEFT_OUT_TEST: Final[str] = (
    "A primary battery test the battery's archive run left out, for a failed auxiliary dataset "
    "(§10) or because §6.9.9's statistic is undefined ('not evaluable', amendment 2026-12-06, "
    "first entry), enters as a demoted test does: named with the reason its record states and "
    "carrying no statistic of its own (the owner's decision of 2026-12-06; §12.1's form for a "
    "demoted outcome, amendment 2026-11-28, sixth entry)."
)

#: A demoted battery test carries no statistic of its own.
NO_P_DEMOTED_TEST: Final[str] = (
    "A demoted primary battery test's entry names the test and the lock-in gate's keys that "
    "demoted it, and carries no statistic of its own: §10 reports the test descriptively, beside the "
    "battery's other results, and leaves it out of §7.7's rules. §12.1 states this form for a "
    "demoted outcome (amendment 2026-11-28, sixth entry), and a demoted test's entry takes it."
)

#: Entries §10 makes at lock-in that the caller gave no record of.
UNREAD_BATTERY_DEMOTIONS: Final[str] = (
    "§10's demotions of primary battery tests to exploratory at lock-in: a test under its §9.4 "
    "power target, §6.9.3 if its κ stays below 0.6 after the one recode, and §6.9.9 by its "
    "validation. The lock-in gate records them (LockInVerdict.demoted_tests, K's demotions file), "
    "and no record of them was given to this assembly, so the count does not hold them."
)
#: The composed outcome engages the battery and no record of its archive run was given.
UNREAD_BATTERY_RUN: Final[str] = (
    "The §6.9 battery's archive run (scripts/study1_battery_run.py): the composed base outcome "
    "engages the battery, as §7.7's rule 4 engages it (§6.9.1-§6.9.4 on a base Outcome 1, 4, 6 or "
    "12, §6.9.9 on a base Outcome 8), and no record of the run was given, so the primary tests it "
    "leaves out, each an entry (§10, §12.1), were not read and the count does not hold them (the "
    "owner's decision of 2026-12-06, docs/preregistration_design_notes.md fifth entry, item 2)."
)
#: How the entry of the outcome §7.7 attributed reads where it is not the reported outcome but
#: stated beside a §7.5 result: a substantial residual at the least-exposed unit makes an Outcome-9
#: attribution a §7.5 mixed pattern, and Outcome 9 is stated beside it with its own standing, the
#: attributed standing (§7.7, amendment 2026-12-06, ninth entry; the owner's decision,
#: ``docs/preregistration_design_notes.md`` 2026-12-06, tenth entry). ``{base}`` is the base
#: outcome. Every other attributed outcome's entry reads "attributed by §7.7 from a base Outcome N,
#: reported as exploratory".
ATTRIBUTED_BESIDE_SECTION_7_5: Final[str] = (
    "attributed by §7.7 from a base Outcome {base}, reported as exploratory beside a §7.5 mixed "
    "pattern: §7.7's residual at the least-exposed unit is substantial (amendment 2026-12-06, "
    "ninth entry)"
)
#: The one attributed outcome a residual can state beside a §7.5 result: §7.7 estimates the residual
#: only for an Outcome-9 attribution (amendment 2026-12-06, fifth entry).
RESIDUAL_ATTRIBUTED_OUTCOME: Final[int] = 9

#: The join gave the outcome no standing, so whether it is an entry is not known.
UNREAD_UNDETERMINED_STANDING: Final[str] = (
    "The lock-in join gives the outcome no standing (LockInStanding.UNDETERMINED), so whether it is "
    "an entry of the ledger is not known."
)


@dataclass(frozen=True)
class LedgerStatistic:
    """One statistic an entry reports, named as its producer reports it."""

    name: str
    #: ``None`` where the producer reports none (a stratum with no events, say).
    value: float | None


@dataclass(frozen=True)
class LedgerEntry:
    """One row of the ledger."""

    key: str
    section: str
    label: str
    category: Category
    state: EntryState
    statistics: tuple[LedgerStatistic, ...] = ()
    #: The uncorrected p, where the entry has one.
    p_value: float | None = None
    #: Why a reported entry has no p: one of the ``NO_P_*`` constants, naming the clauses.
    no_p_value: str | None = None
    #: For a lock-in demotion, the gate keys of the controls that demoted it.
    demoted_by: tuple[str, ...] = ()
    #: For a primary battery test the battery's archive run left out, the reason its record states,
    #: as it states it; empty where no record left it out.
    reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a row whose fields disagree with its state.

        Raises
        ------
        ValueError
            If a reported entry does not carry exactly one of a p and the reason it has none; an
            owed or unrun entry carries anything; a p is not a probability; ``demoted_by`` is set
            for anything but a lock-in demotion, or a demotion names nothing (an outcome's names
            its controls; a battery test's its gate keys, the reason its record left it out, or
            both); or ``reasons`` is set for anything but a battery test, or holds an empty one.
        """
        if self.state is EntryState.REPORTED:
            if (self.p_value is None) is (self.no_p_value is None):
                raise ValueError(
                    f"{self.key}: a reported entry carries a p or says why it has none, not both "
                    f"or neither; got p {self.p_value!r}, reason {self.no_p_value!r}"
                )
        elif self.statistics or self.p_value is not None or self.no_p_value is not None:
            raise ValueError(f"{self.key}: a {self.state.value} entry carries no result")
        if self.p_value is not None and not (
            math.isfinite(self.p_value) and 0.0 <= self.p_value <= 1.0
        ):
            raise ValueError(f"{self.key}: p must be a probability; got {self.p_value!r}")
        if bool((*self.demoted_by, *self.reasons)) is not (self.category in _DEMOTIONS):
            raise ValueError(
                f"{self.key}: only a lock-in demotion names what demoted it, and it names it; got "
                f"{self.demoted_by!r}, {self.reasons!r}"
            )
        if self.reasons and (
            self.category is not Category.BATTERY_TEST_DEMOTION
            or not all(isinstance(r, str) and r.strip() for r in self.reasons)
        ):
            raise ValueError(f"{self.key}: only a battery test carries reasons, none empty")


@dataclass(frozen=True)
class MultipleComparisonLedger:
    """The ledger: every entry, and what the count cannot yet hold."""

    entries: tuple[LedgerEntry, ...]
    #: The sources of entries this assembly cannot read, each saying why. While any is listed the
    #: total is a lower bound.
    unread_sources: tuple[str, ...]

    @property
    def total_entry_count(self) -> int:
        """§12.1's "the ledger's total entry count", over the entries held."""
        return len(self.entries)

    @property
    def count_is_complete(self) -> bool:
        """Whether every source of entries was read, so the count is the ledger's."""
        return not self.unread_sources


def _stat(name: str, value: float | None) -> LedgerStatistic:
    return LedgerStatistic(name, None if value is None else float(value))


@dataclass(frozen=True)
class Phase5LedgerValues:
    """What §12.1's two Phase-5 entries read: D²'s test, and the 1/IPR means beside it.

    Phase 5's result carries them (:meth:`from_result`), and so does its real-run record, each
    central block's ``second_moment`` and ``diagnostics``, from which the post-lock composer reads
    them (:func:`gcpsig.supervised.main_set_outcome.read_phase5_record`). Either way the entries
    are the same: the ledger reads these six numbers and nothing else of Phase 5.

    Where D² is not run (fewer than two windows on a side of its contrast have a D²; §6.7,
    amendment 2026-12-06, eighth entry), its four numbers are ``None`` and ``d2_not_run`` says why;
    its entry is then listed not run, and 1/IPR's is reported as before.
    """

    #: D²'s permutation p (:class:`gcpsig.network.phase5.SecondMomentTest`), uncorrected.
    d2_p: float | None
    #: D²'s MMD² on the off-diagonal means.
    d2_statistic: float | None
    d2_event_mean: float | None
    d2_baseline_mean: float | None
    #: The event and baseline means of 1/IPR (:class:`gcpsig.network.phase5.Phase5Diagnostics`).
    event_inverse_participation: float
    baseline_inverse_participation: float
    #: Why D² is not run, or ``None`` where it ran.
    d2_not_run: str | None = None

    def __post_init__(self) -> None:
        """Refuse D²'s numbers given beside a reason it is not run, or missing without one."""
        numbers = (self.d2_p, self.d2_statistic, self.d2_event_mean, self.d2_baseline_mean)
        if self.d2_not_run is None and any(v is None for v in numbers):
            raise ValueError("D² ran, so its p, statistic and means are numbers")
        if self.d2_not_run is not None and any(v is not None for v in numbers):
            raise ValueError("D² is not run, so it has no p, statistic or means")

    @classmethod
    def from_result(cls, result: Phase5Result) -> Phase5LedgerValues:
        """Return the six numbers as Phase 5's result carries them, D²'s ``None`` where not run."""
        moment, diagnostics = result.second_moment, result.diagnostics
        test = moment.result
        return cls(
            d2_p=None if test is None else float(test.p_value),
            d2_statistic=None if test is None else float(test.observed),
            d2_event_mean=None if moment.event_mean is None else float(moment.event_mean),
            d2_baseline_mean=None if moment.baseline_mean is None else float(moment.baseline_mean),
            event_inverse_participation=float(diagnostics.event_inverse_participation),
            baseline_inverse_participation=float(diagnostics.baseline_inverse_participation),
            d2_not_run=None if test is not None else (moment.not_run or "D² is not run"),
        )


def _phase5_entry(item: LedgerItem, phase5: Phase5LedgerValues) -> LedgerEntry:
    if item.category is Category.D2:
        statistic, event, baseline = (
            phase5.d2_statistic,
            phase5.d2_event_mean,
            phase5.d2_baseline_mean,
        )
        if phase5.d2_not_run is not None or statistic is None or event is None or baseline is None:
            # §6.7 (amendment 2026-12-06, eighth entry): D² recorded not run decides nothing.
            return _listed(item, EntryState.NOT_RUN)
        return _reported(
            item,
            (
                _stat("MMD² (D² off-diagonal mean)", statistic),
                _stat("event mean of the D² off-diagonal mean", event),
                _stat("baseline mean of the D² off-diagonal mean", baseline),
            ),
            p_value=phase5.d2_p,
        )
    return _reported(
        item,
        (
            _stat("event mean of 1/IPR", phase5.event_inverse_participation),
            _stat("baseline mean of 1/IPR", phase5.baseline_inverse_participation),
        ),
        no_p_value=NO_P_INVERSE_IPR,
    )


def _reported(
    item: LedgerItem,
    statistics: tuple[LedgerStatistic, ...],
    *,
    p_value: float | None = None,
    no_p_value: str | None = None,
) -> LedgerEntry:
    return LedgerEntry(
        key=item.key,
        section=item.section,
        label=item.label,
        category=item.category,
        state=EntryState.REPORTED,
        statistics=statistics,
        p_value=p_value,
        no_p_value=no_p_value,
    )


def _listed(item: LedgerItem, state: EntryState) -> LedgerEntry:
    return LedgerEntry(item.key, item.section, item.label, item.category, state)


#: A §7.8 supplementary's result.
Supplementary = (
    LaggedCorrelationResult
    | SubWindowScanResult
    | CategoryLevel1
    | PerEventContributions
    | OriginStratification
)

#: Each §7.8 supplementary's ledger key and the result type its producer returns, in the bullets'
#: order (A1, A2, C2, C1, B1).
_SUPPLEMENTARY_TYPES: Final[dict[str, type]] = {
    "lagged_correlation": LaggedCorrelationResult,
    "sub_window_scan": SubWindowScanResult,
    "per_category_level1": CategoryLevel1,
    "per_event_distribution": PerEventContributions,
    "origin_type_stratification": OriginStratification,
}


def _supplementary_statistics(result: Supplementary) -> tuple[LedgerStatistic, ...]:
    """Return the statistics each §7.8 bullet names, read off its producer's result."""
    if isinstance(result, LaggedCorrelationResult):
        return tuple(
            stat
            for s in result.summaries
            for stat in (
                _stat(f"lag-augmented {s.name}: event mean", s.event_mean),
                _stat(f"lag-augmented {s.name}: baseline mean", s.baseline_mean),
                _stat(f"lag-augmented {s.name}: event less baseline", s.difference),
            )
        )
    if isinstance(result, SubWindowScanResult):
        return (
            _stat("mean event maximum sub-window MMD²", result.event_mean_maximum),
            _stat("mean matched-baseline maximum", result.matched_baseline_mean_maximum),
            _stat("event less matched-baseline maximum", result.difference),
            _stat("difference over the baseline maxima's SD", result.standardised_difference),
        )
    if isinstance(result, CategoryLevel1):
        return (
            _stat("pooled level-1 MMD²", result.pooled),
            *(_stat(f"level-1 MMD², {s.name}", s.statistic) for s in result.categories),
            *(_stat(f"level-1 MMD², {s.name} valence", s.statistic) for s in result.valence),
        )
    if isinstance(result, PerEventContributions):
        return (
            _stat("headline MMD², the contributions' sum", result.statistic),
            _stat("median per-event contribution", result.median),
            _stat("largest per-event contribution", result.largest),
            _stat("smallest per-event contribution", result.smallest),
        )
    return (
        _stat("pooled headline MMD²", result.pooled),
        _stat("localised-origin MMD²", result.localised.statistic),
        _stat("diffuse-origin MMD²", result.diffuse.statistic),
        _stat("localised less diffuse", result.difference),
    )


def _lagged_period_statistics(result: LaggedPeriodResult) -> tuple[LedgerStatistic, ...]:
    """Return A1's period half's statistics: each summary's event and shadow means and difference."""
    return tuple(
        stat
        for s in result.summaries
        for stat in (
            _stat(f"lag-augmented {s.name}, period tiles: event mean", s.event_mean),
            _stat(f"lag-augmented {s.name}, period tiles: shadow mean", s.shadow_mean),
            _stat(f"lag-augmented {s.name}, period tiles: event less shadow", s.difference),
        )
    )


def _contrast(result: DayOfWeekResult) -> tuple[float | None, float | None, float | None]:
    return (
        result.weekday_weekend_difference,
        result.weekday_mmd_squared,
        result.weekend_mmd_squared,
    )


def day_of_week_failures(results: Mapping[str, DayOfWeekResult]) -> list[str]:
    """Return every reason §12.1's ledger cannot read ``results`` as §6.9.5's; empty is a pass.

    The ledger enters the weekday/weekend contrast once and each scheme's per-stratum effect sizes
    (the owner's decision of 2026-12-06, ``docs/preregistration_design_notes.md`` fifth entry,
    item 1), so it reads:

    - **both schemes**, each under its own name (:data:`DAY_OF_WEEK_SCHEMES`; §6.9.5 has both
      reported);
    - **each scheme's own strata**, in their order
      (:data:`gcpsig.alternatives.day_of_week.STRATA`): the names the ledger reports them under;
    - **one contrast**: its MMD² difference and its two MMD² values the same under both schemes,
      and the weekday/weekend scheme's two strata its two MMD² values.
      :func:`~gcpsig.alternatives.day_of_week.run_day_of_week_analysis` computes the contrast
      from the weekday/weekend strata whatever the scheme, so a contrast that differs was read on
      other inputs, and the ledger, entering it once, would report one and drop the other.

    The battery record's audit reads it too
    (:func:`gcpsig.supervised.main_set_outcome.battery_record_failures`), so a record failing it is
    refused as the battery's input before the ledger is assembled.
    """
    if set(results) != set(DAY_OF_WEEK_SCHEMES) or any(
        result.scheme != scheme for scheme, result in results.items()
    ):
        return [
            f"§6.9.5 has both schemes {DAY_OF_WEEK_SCHEMES} reported, each under its own name; "
            f"got {sorted((k, v.scheme) for k, v in results.items())}"
        ]
    failures = []
    for scheme in DAY_OF_WEEK_SCHEMES:
        names = tuple(stratum.name for stratum in results[scheme].strata)
        if names != STRATA[scheme]:
            failures.append(f"§6.9.5's {scheme} strata are {names}, not {STRATA[scheme]}")
    pair, seven = results["weekday_weekend"], results["seven_way"]
    if _contrast(pair) != _contrast(seven):
        failures.append(
            f"§6.9.5's weekday/weekend contrast is one, whatever the scheme; the weekday_weekend "
            f"scheme's is {_contrast(pair)} and the seven_way scheme's {_contrast(seven)}"
        )
    # Read only where the strata are the weekday and weekend ones (the names, checked above).
    arms = tuple(stratum.mmd_squared for stratum in pair.strata)
    if len(arms) == 2 and arms != _contrast(pair)[1:]:
        failures.append(
            f"§6.9.5's weekday and weekend strata read {arms}, not the contrast's "
            f"{_contrast(pair)[1:]}"
        )
    return failures


def _day_of_week_statistics(results: Mapping[str, DayOfWeekResult]) -> tuple[LedgerStatistic, ...]:
    """Return §6.9.5's statistics: the contrast once, then each scheme's strata, by scheme."""
    return (
        _stat(
            "weekday/weekend contrast (MMD² difference)",
            results["weekday_weekend"].weekday_weekend_difference,
        ),
        *(
            _stat(f"{scheme}: {stratum.name} MMD²", stratum.mmd_squared)
            for scheme in DAY_OF_WEEK_SCHEMES
            for stratum in results[scheme].strata
        ),
    )


def battery_run_owed(reported: ReportedOutcome) -> bool:
    """Whether the composed outcome engages the §6.9 battery, so its archive run's record is owed.

    §7.7's rule 4 engages it on a base Outcome 1, 4, 6 or 12 (§6.9.1–§6.9.4) and 8 (§6.9.9), read
    here as the outcome's assembly states it
    (:attr:`~gcpsig.supervised.outcome.BaseOutcomeResult.battery_overlay_applies`, set on
    :data:`~gcpsig.supervised.outcome.BATTERY_OVERLAY_OUTCOMES`). The composer's attribution reads
    the same predicate (:func:`gcpsig.supervised.main_set_outcome.battery_attribution_report`), so
    the ledger lists the run unread (:data:`UNREAD_BATTERY_RUN`) exactly where the report states
    the attribution not run.
    """
    base = reported.base
    return base.battery_overlay_applies and base.outcome is not None


def assemble_ledger(
    *,
    phase5: Phase5Result | Phase5LedgerValues | None,
    day_of_week: Mapping[str, DayOfWeekResult] | None,
    spectral_band: SpectralBandResult | None,
    lagged_correlation: LaggedCorrelationResult | None,
    lagged_correlation_period: LaggedPeriodResult | None,
    sub_window_scan: SubWindowScanResult | None,
    per_category_level1: CategoryLevel1 | None,
    per_event_distribution: PerEventContributions | None,
    origin_type_stratification: OriginStratification | None,
    battery_demotions: Mapping[str, Sequence[str]] | None,
    battery_left_out: Mapping[str, str] | None,
    reported: ReportedOutcome,
    attributed: AttributedStanding | None,
    attributed_beside_section_7_5: bool,
) -> MultipleComparisonLedger:
    """Assemble the §12.1 multiple-comparison ledger.

    Every keyword is required, with no default: ``None`` is the caller's statement that the
    analysis was not run, and an entry is listed whether or not its result is supplied.

    Parameters
    ----------
    phase5
        Phase 5's result on the main set (:func:`gcpsig.network.phase5.run_phase5`), whose D² test
        and 1/IPR diagnostics are two entries, or those two as its record carries them
        (:class:`Phase5LedgerValues`); ``None`` if they were not run.
    day_of_week
        §6.9.5's results by scheme, both of :data:`DAY_OF_WEEK_SCHEMES` (its section has both
        reported); ``None`` if not run.
    spectral_band
        §6.9.6's result; ``None`` if not run.
    lagged_correlation, sub_window_scan, per_category_level1, per_event_distribution
        §7.8's A1, A2, C2 and C1 (:func:`gcpsig.network.lagged.run_lagged_correlation`,
        :func:`gcpsig.supervised.supplementary.run_sub_window_scan`,
        :func:`~gcpsig.supervised.supplementary.per_category_level1` and
        :func:`~gcpsig.supervised.supplementary.per_event_contributions`); ``None`` if not run.
    lagged_correlation_period
        A1's period half (:func:`gcpsig.network.lagged.lagged_period_reading`), run where Phase
        5's period reading carried (``docs/preregistration_design_notes.md`` 2026-12-05, item 1);
        ``None`` if not run. It is A1's entry, not one of its own: §7.8 names one analysis, read
        on both window sets, so its statistics join the central half's under A1's one entry, which
        is reported where either half ran.
    origin_type_stratification
        §7.8's B1 (:func:`gcpsig.supervised.supplementary.origin_type_stratification`); ``None``
        if not run.
    battery_demotions
        The primary battery tests the lock-in gate demoted to exploratory at K, by section, each
        with the gate keys that demoted it (``LockInVerdict.demoted_tests``, as K's demotions file
        holds them, :mod:`gcpsig.supervised.lock_in_demotions`); empty where the gate demoted
        none. Each is an entry. ``None`` is the caller's statement that it has no record of them,
        which :data:`UNREAD_BATTERY_DEMOTIONS` then lists as unread.
    battery_left_out
        The primary battery tests the battery's archive run left out, by section, each with the
        reason its record states (§6.9.1-§6.9.4's ``demoted``, §6.9.9's): K's demotion, a failed
        auxiliary dataset (§10), §6.9.9 "not evaluable" (amendment 2026-12-06, first entry), or
        more than one. Each is an entry, carrying the reason as given; one ``battery_demotions``
        also names is one entry with both. ``None`` where no battery record was read: no entry is
        made, and where ``reported`` engages the battery (:func:`battery_run_owed`) the record was
        owed, so :data:`UNREAD_BATTERY_RUN` lists the run unread; elsewhere nothing is owed.
    reported
        The lock-in join's reading of the outcome
        (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`). An outcome it reports as
        exploratory is an entry, and so is each outcome a §7.5 result satisfies that a control
        demotes (Outcomes 8 and 13 together).
    attributed
        The standing of the outcome §7.7's rules 1 to 3 attributed ``reported`` to
        (:func:`gcpsig.supervised.outcome.attributed_standing`); ``None`` where no rule of the
        three applied (no battery overlay owed or given, rule 4 retaining the base, rule 5 or
        §6.9.9's routing naming none). Where given, the outcome reported is the attributed one:
        its entry is keyed ``outcome_<attributed number>``, made where the attributed standing is
        exploratory and naming its controls, the base's first; and its standing, not the base's,
        is the one read for :data:`UNREAD_UNDETERMINED_STANDING`.
    attributed_beside_section_7_5
        Whether the attributed outcome is stated beside a §7.5 result rather than reported: a
        substantial residual at the least-exposed unit makes an Outcome-9 attribution a §7.5 mixed
        pattern, with Outcome 9 stated beside it on the attributed standing (§7.7, amendment
        2026-12-06, ninth entry; the composer's
        :func:`gcpsig.supervised.main_set_outcome.battery_attribution_report`, ``outcome_beside``).
        Its entry, made as ``attributed``'s is, then reads :data:`ATTRIBUTED_BESIDE_SECTION_7_5`;
        every other entry's label is unchanged.

    Returns
    -------
    MultipleComparisonLedger
        The eleven document entries in :data:`LEDGER_ITEMS` order, then the demoted outcomes in
        §7.4's order, then the demoted or left-out battery tests in section order, and the sources
        the count does not hold.

    References
    ----------
    - ``docs/pre_registration.md`` §12.1, §10, §7.5, §7.8 (the supplementaries).
    - ``docs/amendments.md`` 2026-11-28, sixth and seventh entries.

    Raises
    ------
    TypeError
        If a supplementary's result is not its producer's type, or §6.9.5's results are not
        :class:`~gcpsig.alternatives.day_of_week.DayOfWeekResult` by scheme: an argument given
        another's result would be read under the wrong bullet.
    ValueError
        If ``battery_demotions`` or ``battery_left_out`` names a section that is not a primary
        battery test, or a test with no gate key or an empty reason; §6.9.5's results are not
        both schemes', each under its own name, with its own strata and one contrast
        (:func:`day_of_week_failures`); or ``attributed`` was not read from ``reported``
        (its base is another outcome, or another standing); or ``attributed_beside_section_7_5``
        is set with no attributed outcome, or one other than Outcome 9, the one attribution whose
        residual §7.7 reads.
    """
    supplementaries: dict[str, Supplementary | None] = {
        "lagged_correlation": lagged_correlation,
        "sub_window_scan": sub_window_scan,
        "per_category_level1": per_category_level1,
        "per_event_distribution": per_event_distribution,
        "origin_type_stratification": origin_type_stratification,
    }
    for key, value in supplementaries.items():
        if value is not None and not isinstance(value, _SUPPLEMENTARY_TYPES[key]):
            raise TypeError(
                f"{key}: expected {_SUPPLEMENTARY_TYPES[key].__name__}, got {type(value).__name__}"
            )
    if lagged_correlation_period is not None and not isinstance(
        lagged_correlation_period, LaggedPeriodResult
    ):
        raise TypeError(
            "lagged_correlation_period: expected LaggedPeriodResult, got "
            f"{type(lagged_correlation_period).__name__}"
        )
    if day_of_week is not None:
        if not isinstance(day_of_week, Mapping) or not all(
            isinstance(v, DayOfWeekResult) for v in day_of_week.values()
        ):
            raise TypeError(f"day_of_week: expected DayOfWeekResult by scheme, got {day_of_week!r}")
        unreadable = day_of_week_failures(day_of_week)
        if unreadable:
            raise ValueError("day_of_week: " + "; ".join(unreadable))
    values = Phase5LedgerValues.from_result(phase5) if isinstance(phase5, Phase5Result) else phase5
    entries: list[LedgerEntry] = []
    for item in LEDGER_ITEMS:
        if item.producer is None:
            entries.append(_listed(item, EntryState.OWED))
        elif item.category in (Category.D2, Category.INVERSE_IPR):
            entries.append(
                _listed(item, EntryState.NOT_RUN) if values is None else _phase5_entry(item, values)
            )
        elif item.key == "day_of_week":
            entries.append(
                _listed(item, EntryState.NOT_RUN)
                if day_of_week is None
                else _reported(
                    item, _day_of_week_statistics(day_of_week), no_p_value=NO_P_EXPLORATORY_BATTERY
                )
            )
        elif item.key == "spectral_band":
            entries.append(
                _listed(item, EntryState.NOT_RUN)
                if spectral_band is None
                else _reported(
                    item,
                    tuple(
                        _stat(f"{band.name} band share difference", band.share_difference)
                        for band in spectral_band.bands
                    ),
                    no_p_value=NO_P_EXPLORATORY_BATTERY,
                )
            )
        elif item.key == "lagged_correlation":
            statistics = (
                *(
                    ()
                    if lagged_correlation is None
                    else _supplementary_statistics(lagged_correlation)
                ),
                *(
                    ()
                    if lagged_correlation_period is None
                    else _lagged_period_statistics(lagged_correlation_period)
                ),
            )
            entries.append(
                _reported(item, statistics, no_p_value=NO_P_SUPPLEMENTARY)
                if statistics
                else _listed(item, EntryState.NOT_RUN)
            )
        elif item.category is Category.SUPPLEMENTARY and item.key in supplementaries:
            result = supplementaries[item.key]
            entries.append(
                _listed(item, EntryState.NOT_RUN)
                if result is None
                else _reported(
                    item, _supplementary_statistics(result), no_p_value=NO_P_SUPPLEMENTARY
                )
            )
        else:
            # An item given a producer without a reader here would otherwise be listed as if read.
            raise RuntimeError(f"{item.key}: a built producer this assembly does not read")

    if attributed_beside_section_7_5 and (
        attributed is None or attributed.outcome != RESIDUAL_ATTRIBUTED_OUTCOME
    ):
        raise ValueError(
            "an attributed outcome is stated beside a §7.5 result only where a substantial residual "
            f"routes an Outcome-{RESIDUAL_ATTRIBUTED_OUTCOME} attribution there; the attributed "
            f"outcome is {None if attributed is None else attributed.outcome!r}"
        )
    demoted: list[tuple[int, tuple[str, ...], str]] = []
    if attributed is not None:
        base = attributed.base
        if (
            reported.outcome is None
            or base.outcome != int(reported.outcome)
            or base.standing is not reported.standing
            or base.demoted_by != reported.demoted_by
        ):
            raise ValueError(
                f"the attributed standing was read from a base Outcome {base.outcome} "
                f"({base.standing.value}, {list(base.demoted_by)}), not from the outcome reported "
                f"({reported.outcome!r}, {reported.standing.value}, {list(reported.demoted_by)})"
            )
        # Fork B (2026-12-06): the attributed outcome is the one reported, on the join of the
        # gate's standing for its own number and the base's; its entry names both sides' controls.
        # A substantial residual makes an Outcome-9 attribution a §7.5 mixed pattern, with Outcome
        # 9 stated beside it on the same standing (amendment 2026-12-06, ninth entry; design notes
        # 2026-12-06, tenth entry): the same entry, labelled as stated beside the §7.5 result.
        if attributed.standing is LockInStanding.EXPLORATORY:
            demoted.append(
                (
                    attributed.outcome,
                    attributed.demoted_by,
                    ATTRIBUTED_BESIDE_SECTION_7_5.format(base=base.outcome)
                    if attributed_beside_section_7_5
                    else f"attributed by §7.7 from a base Outcome {base.outcome}, reported as "
                    "exploratory",
                )
            )
    elif reported.standing is LockInStanding.EXPLORATORY and reported.outcome is not None:
        demoted.append((int(reported.outcome), reported.demoted_by, "reported as exploratory"))
    # §7.5 (amendment 2026-11-28, seventh entry): beside a result whose pattern satisfies Outcomes
    # 8 and 13 together, an outcome a control demotes is stated as demoted; the data meet its
    # conditions, so §10 reports it as exploratory and §12.1 counts it. A base pattern is not
    # satisfied, so its demotion is stated beside the result and is not an entry.
    for reading in reported.section_7_5_readings:
        if reading.satisfied and reading.demoted:
            demoted.append(
                (
                    int(reading.outcome),
                    reading.demoted_by,
                    "reported as exploratory beside a §7.5 result",
                )
            )
    for number, controls, how in demoted:
        entries.append(
            LedgerEntry(
                key=f"outcome_{number}",
                section="10",
                label=f"§7.4 Outcome {number}, {how}",
                category=Category.LOCK_IN_DEMOTION,
                state=EntryState.REPORTED,
                no_p_value=NO_P_DEMOTED_OUTCOME,
                demoted_by=controls,
            )
        )

    gate_tests = {} if battery_demotions is None else dict(battery_demotions)
    left_out = {} if battery_left_out is None else dict(battery_left_out)
    strangers = sorted((set(gate_tests) | set(left_out)) - set(BATTERY_PRIMARY_TESTS))
    if strangers:
        raise ValueError(f"{strangers} are not primary battery tests {BATTERY_PRIMARY_TESTS}")
    for section in BATTERY_PRIMARY_TESTS:
        keys = tuple(gate_tests.get(section, ()))
        if section in gate_tests and not keys:
            raise ValueError(f"{section} is demoted by no gate key")
        reason = left_out.get(section)
        if not keys and reason is None:
            continue
        # §10: a test short of its §9.4 power target, or §6.9.3 with κ below 0.6 after its recode,
        # "is demoted to exploratory: reported descriptively", so it is an entry, naming the gate's
        # keys as a demoted outcome's entry names its controls (§12.1, sixth entry). One the
        # battery's run left out (a failed dataset; §6.9.9 not evaluable) enters in the same form
        # with the reason its record states (the owner's decision of 2026-12-06).
        entries.append(
            LedgerEntry(
                key=f"test_{section.removeprefix('§')}",
                section="10",
                label=(
                    f"{section}, a primary battery test demoted to exploratory at lock-in"
                    if keys
                    else f"{section}, a primary battery test the battery's run left out, as a "
                    "demoted test is"
                ),
                category=Category.BATTERY_TEST_DEMOTION,
                state=EntryState.REPORTED,
                no_p_value=NO_P_DEMOTED_TEST if keys else NO_P_LEFT_OUT_TEST,
                demoted_by=keys,
                reasons=() if reason is None else (reason,),
            )
        )

    unread = [] if battery_demotions is not None else [UNREAD_BATTERY_DEMOTIONS]
    if battery_left_out is None and battery_run_owed(reported):
        unread.append(UNREAD_BATTERY_RUN)
    standing = reported.standing if attributed is None else attributed.standing
    if standing is LockInStanding.UNDETERMINED:
        unread.append(UNREAD_UNDETERMINED_STANDING)
    return MultipleComparisonLedger(entries=tuple(entries), unread_sources=tuple(unread))
