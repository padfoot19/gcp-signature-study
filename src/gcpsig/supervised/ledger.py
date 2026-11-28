"""§12.1 — the multiple-comparison ledger: every analysis the protocol labels exploratory.

What it is
----------
§12.1 defines "A single, exhaustive register of every analysis in this protocol that is labelled
exploratory", whose purpose is "disclosure of multiplicity in one place". Each entry is reported
with its statistic, its **uncorrected** p and the ledger's total entry count, whatever its result;
no entry gates a §7.4 outcome; and an entry is promoted to confirmatory only by amendment.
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

To those the ledger adds the outcome the lock-in join reports as exploratory
(:func:`gcpsig.supervised.outcome.assemble_reported_outcome`): §10 demotes it to exploratory, and
an analysis so labelled enters (§12.1, "if a section says 'exploratory', the analysis is in the
ledger").

What a built entry carries, and what the protocol leaves open
-------------------------------------------------------------
Four producers are built, and only one of them computes a p:

- **D²** (:class:`gcpsig.network.phase5.SecondMomentTest`): its MMD² and its permutation p.
- **1/IPR** (:class:`gcpsig.network.phase5.Phase5Diagnostics`): its event and baseline means. No
  test is run, and §7.8-B1 names none (:data:`NO_P_INVERSE_IPR`).
- **§6.9.5 and §6.9.6** (:mod:`gcpsig.alternatives.day_of_week`,
  :mod:`gcpsig.alternatives.spectral_band`): their effect sizes. §6.9's preamble says these tests
  have "no p-value to report", while §12.1 and the same preamble's last sentence report one for
  every test (:data:`NO_P_EXPLORATORY_BATTERY`).

Where an entry has no p the record says why, in a constant naming the clauses in tension, and no p
is invented. A demoted outcome is a joint pattern of tests, so its entry carries no statistic of
its own (:data:`NO_P_DEMOTED_OUTCOME`). Each of the three is a protocol question for the owner,
not an implementation choice. Unbuilt producers are listed :attr:`EntryState.OWED`, and a built
one whose result the caller does not supply is :attr:`EntryState.NOT_RUN`: neither is dropped.

**The count says when it is incomplete** (:attr:`MultipleComparisonLedger.unread_sources`). §10
also demotes primary battery tests to exploratory, and a failed control's phase, and no record of
either reaches this assembly: the battery's lock-in calibration is unbuilt, and §10's table names
the outcomes a control demotes, not its phase's tests. While any source is unread, the total is a
lower bound and :attr:`~MultipleComparisonLedger.count_is_complete` is ``False``.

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
  to §12's list).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Final

from gcpsig.alternatives.day_of_week import DayOfWeekResult
from gcpsig.alternatives.spectral_band import SpectralBandResult
from gcpsig.network.phase5 import Phase5Result
from gcpsig.supervised.outcome import LockInStanding, ReportedOutcome


class Category(str, Enum):
    """§12.1's four categories, in its words and order, and the lock-in demotions §10 adds."""

    D2 = "§6.7 D²"
    INVERSE_IPR = "the §6.7 1/IPR participation-ratio variant"
    SUPPLEMENTARY = "the §7.8 supplementary analyses"
    EXPLORATORY_BATTERY = "the exploratory battery tests §6.9.5–§6.9.8"  # noqa: RUF001 (§12.1's dash)
    #: An outcome §10's first bullet reports as exploratory.
    LOCK_IN_DEMOTION = "an outcome §10 reports as exploratory"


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


def _supplementary(key: str, label: str) -> LedgerItem:
    return LedgerItem(key, "7.8", label, Category.SUPPLEMENTARY, None)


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
    _supplementary("lagged_correlation", "Lagged correlation (probes A1)"),
    _supplementary("sub_window_scan", "Sub-window scan (probes A2)"),
    _supplementary("per_category_level1", "Per-category level-1 MMD (probes C2)"),
    _supplementary("per_event_distribution", "Per-event effect-size distribution (probes C1)"),
    _supplementary("origin_type_stratification", "Event-origin-type stratification (probes B1)"),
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

#: §6.9.5 and §6.9.6 carry no p. The protocol is in tension with itself on whether they have one.
NO_P_EXPLORATORY_BATTERY: Final[str] = (
    "§6.9's preamble, as amended 2026-09-01, says the exploratory tests §6.9.5-§6.9.8 'report "
    "effect sizes with CIs and narrative — there is no α for them to run at and no p-value to "  # noqa: RUF001
    "report', and §6.9.5 states 'no pre-committed sharp null'. §12.1 reports each ledger entry "
    "'with its test statistic and its uncorrected p-value', and the same preamble ends 'Uncorrected "
    "p-values are reported for every test, primary and exploratory.' No p is computed here: which "
    "clause governs is a question for the owner."
)
#: 1/IPR carries no p: no test of it is named anywhere.
NO_P_INVERSE_IPR: Final[str] = (
    "§7.8-B1 logs 1/IPR 'as an exploratory diagnostic (multiple-comparison ledger, §12.1; gating no "
    "outcome)', read from M_b (§6.7 step 2), and names no test of it; Phase 5 records its event and "
    "baseline means. §12.1 reports each ledger entry with its uncorrected p-value. No p is computed "
    "here: what test gives 1/IPR its p is a question for the owner."
)
#: A demoted outcome carries no statistic of its own.
NO_P_DEMOTED_OUTCOME: Final[str] = (
    "§10 reports this outcome as exploratory, naming the controls that demoted it, and §12.1 "
    "reports each ledger entry with its test statistic and uncorrected p-value. A §7.4 outcome is a "
    "joint pattern of the primary tests, each reported with its own statistic and p, and the "
    "protocol does not say what statistic or p a demoted outcome's entry carries, or whether the "
    "demoted phase's tests enter in its place. None is given here: a question for the owner."
)

#: Entries §10 makes at lock-in that no record yet carries to this assembly.
UNREAD_BATTERY_DEMOTIONS: Final[str] = (
    "§10's demotions of primary battery tests to exploratory: a test under its §9.4 power target, "
    "§6.9.3 if its κ stays below 0.6 after the one recode, a test whose locked auxiliary dataset "
    "cannot be obtained or fails verification, and §6.9.9 on a power shortfall. No record of them "
    "reaches this assembly (s1-battery-power-calibration is absent), so the count does not hold "
    "them."
)
#: The tests of the phases a failed control demotes; ``{controls}`` is the gate keys.
UNREAD_PHASE_DEMOTIONS: Final[str] = (
    "§10: a failed §6.8 control 'demotes its phase to exploratory supplementary analysis', and its "
    "table names the outcomes each control demotes, not the tests. The tests of the phases these "
    "controls demote are not in the count until the owner says which they are: {controls}."
)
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

    def __post_init__(self) -> None:
        """Refuse a row whose fields disagree with its state.

        Raises
        ------
        ValueError
            If a reported entry does not carry exactly one of a p and the reason it has none; an
            owed or unrun entry carries anything; a p is not a probability; or ``demoted_by`` is
            not set exactly for a lock-in demotion.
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
        if bool(self.demoted_by) is not (self.category is Category.LOCK_IN_DEMOTION):
            raise ValueError(
                f"{self.key}: only a lock-in demotion names the controls that demoted it, and it "
                f"names them; got {self.demoted_by!r}"
            )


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


def _phase5_entry(item: LedgerItem, phase5: Phase5Result) -> LedgerEntry:
    if item.category is Category.D2:
        moment = phase5.second_moment
        return _reported(
            item,
            (
                _stat("MMD² (D² off-diagonal mean)", moment.result.observed),
                _stat("event mean of the D² off-diagonal mean", moment.event_mean),
                _stat("baseline mean of the D² off-diagonal mean", moment.baseline_mean),
            ),
            p_value=float(moment.result.p_value),
        )
    diagnostics = phase5.diagnostics
    return _reported(
        item,
        (
            _stat("event mean of 1/IPR", diagnostics.event_inverse_participation),
            _stat("baseline mean of 1/IPR", diagnostics.baseline_inverse_participation),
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


def assemble_ledger(
    *,
    phase5: Phase5Result | None,
    day_of_week: DayOfWeekResult | None,
    spectral_band: SpectralBandResult | None,
    reported: ReportedOutcome,
) -> MultipleComparisonLedger:
    """Assemble the §12.1 multiple-comparison ledger.

    Every keyword is required, with no default: ``None`` is the caller's statement that the
    analysis was not run, and an entry is listed whether or not its result is supplied.

    Parameters
    ----------
    phase5
        Phase 5's result on the main set (:func:`gcpsig.network.phase5.run_phase5`), whose D² test
        and 1/IPR diagnostics are two entries; ``None`` if Phase 5 was not run.
    day_of_week, spectral_band
        §6.9.5's and §6.9.6's results; ``None`` if not run.
    reported
        The lock-in join's reading of the outcome
        (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`). An outcome it reports as
        exploratory is an entry.

    Returns
    -------
    MultipleComparisonLedger
        The eleven document entries in :data:`LEDGER_ITEMS` order, then the demoted outcome if
        there is one, and the sources the count does not hold.

    References
    ----------
    - ``docs/pre_registration.md`` §12.1, §10.
    """
    entries: list[LedgerEntry] = []
    for item in LEDGER_ITEMS:
        if item.producer is None:
            entries.append(_listed(item, EntryState.OWED))
        elif item.category in (Category.D2, Category.INVERSE_IPR):
            entries.append(
                _listed(item, EntryState.NOT_RUN) if phase5 is None else _phase5_entry(item, phase5)
            )
        elif item.key == "day_of_week":
            entries.append(
                _listed(item, EntryState.NOT_RUN)
                if day_of_week is None
                else _reported(
                    item,
                    (
                        _stat(
                            "weekday/weekend contrast (MMD² difference)",
                            day_of_week.weekday_weekend_difference,
                        ),
                        _stat("weekday MMD²", day_of_week.weekday_mmd_squared),
                        _stat("weekend MMD²", day_of_week.weekend_mmd_squared),
                    ),
                    no_p_value=NO_P_EXPLORATORY_BATTERY,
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
        else:
            # An item given a producer without a reader here would otherwise be listed as if read.
            raise RuntimeError(f"{item.key}: a built producer this assembly does not read")

    if reported.standing is LockInStanding.EXPLORATORY and reported.outcome is not None:
        number = int(reported.outcome)
        entries.append(
            LedgerEntry(
                key=f"outcome_{number}",
                section="10",
                label=f"§7.4 Outcome {number}, reported as exploratory",
                category=Category.LOCK_IN_DEMOTION,
                state=EntryState.REPORTED,
                no_p_value=NO_P_DEMOTED_OUTCOME,
                demoted_by=reported.demoted_by,
            )
        )

    unread = [UNREAD_BATTERY_DEMOTIONS]
    if reported.failed_controls:
        unread.append(UNREAD_PHASE_DEMOTIONS.format(controls=", ".join(reported.failed_controls)))
    if reported.standing is LockInStanding.UNDETERMINED:
        unread.append(UNREAD_UNDETERMINED_STANDING)
    return MultipleComparisonLedger(entries=tuple(entries), unread_sources=tuple(unread))
